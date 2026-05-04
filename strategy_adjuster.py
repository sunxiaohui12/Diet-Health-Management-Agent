from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from .daily_summary import DailyNutritionSummary, build_daily_nutrition_summary, get_recent_daily_kcal, safe_float
from .memory import UserMemoryStore


@dataclass
class StrategyAdjustmentDecision:
    user_id: str
    date: str
    should_adjust_calories: bool
    calorie_adjustment: int
    current_target_calories: int
    adjusted_target_calories: int
    macro_ratio_current: Dict[str, float]
    macro_ratio_suggested: Dict[str, float]
    triggers: List[str] = field(default_factory=list)
    action_items: List[str] = field(default_factory=list)
    confidence: str = "medium"


def _normalize_ratios(protein: float, carbs: float, fat: float) -> Dict[str, float]:
    protein = max(0.15, protein)
    carbs = max(0.15, carbs)
    fat = max(0.15, fat)
    total = protein + carbs + fat
    if total <= 0:
        return {"protein": 0.3, "carbs": 0.4, "fat": 0.3}
    return {
        "protein": round(protein / total, 3),
        "carbs": round(carbs / total, 3),
        "fat": round(fat / total, 3),
    }


def _macro_ratio_from_summary(summary: DailyNutritionSummary) -> Dict[str, float]:
    total = summary.actual_protein_g + summary.actual_carbs_g + summary.actual_fat_g
    if total <= 0:
        return {"protein": 0.3, "carbs": 0.4, "fat": 0.3}
    return {
        "protein": round(summary.actual_protein_g / total, 3),
        "carbs": round(summary.actual_carbs_g / total, 3),
        "fat": round(summary.actual_fat_g / total, 3),
    }


def _weight_trend_signals(weight_history: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not weight_history:
        return {
            "delta_7d": 0.0,
            "stagnant_5d": False,
            "insufficient_history": True,
        }

    recent_7 = weight_history[-7:]
    first_w = safe_float(recent_7[0].get("weight_kg"))
    last_w = safe_float(recent_7[-1].get("weight_kg"))
    delta_7d = round(last_w - first_w, 2)

    recent_5 = weight_history[-5:]
    recent_5_weights = [safe_float(item.get("weight_kg")) for item in recent_5]
    stagnant_5d = len(recent_5_weights) >= 5 and (max(recent_5_weights) - min(recent_5_weights) <= 0.2)

    return {
        "delta_7d": delta_7d,
        "stagnant_5d": stagnant_5d,
        "insufficient_history": len(weight_history) < 5,
    }


class StrategyAdjuster:
    def __init__(self, memory_store: UserMemoryStore) -> None:
        self.memory_store = memory_store

    def adjust(
        self,
        user_id: str,
        target_date: Optional[str] = None,
        daily_summary: Optional[DailyNutritionSummary] = None,
    ) -> StrategyAdjustmentDecision:
        date_text = target_date or datetime.utcnow().date().isoformat()
        summary = daily_summary or build_daily_nutrition_summary(
            memory_store=self.memory_store,
            user_id=user_id,
            target_date=date_text,
        )
        weight_history = self.memory_store.get_weight_history(user_id)
        trend = _weight_trend_signals(weight_history)
        recent_3_days_kcal = get_recent_daily_kcal(self.memory_store, user_id=user_id, days=3)

        triggers: List[str] = []
        actions: List[str] = []
        calorie_adjustment = 0

        target = summary.target_calories
        if target > 0:
            delta_today = summary.actual_calories - target
            high_intake_3d = (
                len(recent_3_days_kcal) == 3
                and all(kcal > target + 200 for kcal in recent_3_days_kcal.values())
            )

            # 规则 1：连续 5 天体重不变，且最近 3 天摄入不低于目标 -> 自动下调 100kcal
            if trend["stagnant_5d"] and (
                len(recent_3_days_kcal) < 3 or sum(recent_3_days_kcal.values()) / max(len(recent_3_days_kcal), 1) >= target - 100
            ):
                calorie_adjustment -= 100
                triggers.append("连续 5 天体重波动 <= 0.2kg，减脂进入平台期")
                actions.append("下周起每日目标热量下调 100 kcal，优先减少晚餐精制碳水")

            # 规则 2：最近 3 天持续明显超标 -> 自动下调 100kcal（若已下调则不叠加）
            if high_intake_3d and calorie_adjustment == 0:
                calorie_adjustment -= 100
                triggers.append("最近 3 天实际摄入持续高于目标 200 kcal 以上")
                actions.append("每日目标热量下调 100 kcal，并取消高糖高脂加餐")

            # 规则 3：体重下降过快，避免过度限制
            if trend["delta_7d"] <= -1.0:
                calorie_adjustment += 100
                triggers.append("近 7 天体重下降过快（>=1.0kg）")
                actions.append("每日目标热量上调 100 kcal，避免过度节食导致代谢适应")

            if delta_today > 250:
                triggers.append("今日摄入较目标偏高")
                actions.append("明日优先控制晚餐主食份量，避免夜间加餐")
            elif delta_today < -300:
                triggers.append("今日摄入较目标偏低")
                actions.append("明日早餐补足优质碳水与蛋白，避免饥饿反弹")
        else:
            actions.append("尚未检测到有效目标热量，请先生成当日饮食计划")

        ratio_current = _macro_ratio_from_summary(summary)
        p, c, f = ratio_current["protein"], ratio_current["carbs"], ratio_current["fat"]

        # 蛋白不足时优先提高蛋白占比
        if summary.actual_protein_g < max(summary.target_protein_g, 1.0):
            p += 0.05
            c -= 0.03
            f -= 0.02
            triggers.append("蛋白质摄入低于目标")
            actions.append("宏量结构调整为更高蛋白：每餐增加瘦肉/蛋/豆制品")

        # 最近持续超标或体重上升时，压缩碳水与脂肪
        if trend["delta_7d"] > 0.3:
            c -= 0.04
            f -= 0.02
            p += 0.06
            triggers.append("近 7 天体重呈上升趋势")
            actions.append("减少精制碳水与油脂来源，保持高蛋白和高纤维")

        ratio_suggested = _normalize_ratios(p, c, f)
        adjusted_target = max(1200, target + calorie_adjustment) if target > 0 else 0
        should_adjust = calorie_adjustment != 0 or ratio_suggested != ratio_current

        confidence = "medium"
        if not trend["insufficient_history"] and len(recent_3_days_kcal) == 3:
            confidence = "high"
        elif trend["insufficient_history"] and len(recent_3_days_kcal) < 2:
            confidence = "low"

        if not triggers:
            triggers.append("当前数据未触发强调整条件")
        if not actions:
            actions.append("维持当前热量目标，持续记录 3-5 天后再评估")

        return StrategyAdjustmentDecision(
            user_id=user_id,
            date=date_text,
            should_adjust_calories=should_adjust,
            calorie_adjustment=calorie_adjustment,
            current_target_calories=target,
            adjusted_target_calories=adjusted_target,
            macro_ratio_current=ratio_current,
            macro_ratio_suggested=ratio_suggested,
            triggers=triggers.copy(),
            action_items=actions[:5],
            confidence=confidence,
        )


def generate_strategy_adjustment(
    memory_store: UserMemoryStore,
    user_id: str,
    target_date: Optional[str] = None,
    daily_summary: Optional[DailyNutritionSummary] = None,
) -> Dict[str, Any]:
    adjuster = StrategyAdjuster(memory_store=memory_store)
    decision = adjuster.adjust(
        user_id=user_id,
        target_date=target_date,
        daily_summary=daily_summary,
    )
    return asdict(decision)
