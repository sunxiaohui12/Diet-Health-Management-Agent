from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from .daily_summary import DailyNutritionSummary, build_daily_nutrition_summary, get_recent_daily_kcal, safe_float
from .food_rag import FoodRAG
from .memory import UserMemoryStore
from .profile import UserProfile
from .strategy_adjuster import generate_strategy_adjustment


@dataclass
class DietFeedbackAnalysis:
    calorie_status: str
    protein_status: str
    logging_status: str
    main_issue: str
    suggestions: List[str] = field(default_factory=list)
    trend_notes: List[str] = field(default_factory=list)


class DietFeedbackEngine:
    def __init__(self, memory_store: UserMemoryStore, llm: Any | None = None, rag: FoodRAG | None = None) -> None:
        self.memory_store = memory_store
        self.llm = llm
        self.rag = rag or FoodRAG()

    def _get_profile(self, user_id: str) -> Optional[UserProfile]:
        return self.memory_store.load_profile(user_id)

    def _build_daily_summary(self, user_id: str, target_date: str) -> DailyNutritionSummary:
        profile = self._get_profile(user_id)
        return build_daily_nutrition_summary(
            memory_store=self.memory_store,
            user_id=user_id,
            target_date=target_date,
            profile=profile,
        )

    def _analyze_daily(self, summary: DailyNutritionSummary) -> DietFeedbackAnalysis:
        delta = summary.actual_calories - summary.target_calories if summary.target_calories > 0 else 0

        if summary.target_calories <= 0:
            calorie_status = "no_target"
        elif delta > 200:
            calorie_status = "high"
        elif delta < -200:
            calorie_status = "low"
        else:
            calorie_status = "ok"

        if summary.actual_protein_g < max(summary.target_protein_g, 1.0):
            protein_status = "low"
        else:
            protein_status = "ok"

        logged_main_meals = {row.get("meal_type") for row in summary.meal_breakdown}
        missing_main_meals = [
            label
            for meal_type, label in (("breakfast", "早餐"), ("lunch", "午餐"), ("dinner", "晚餐"))
            if meal_type not in logged_main_meals
        ]
        logging_status = "incomplete" if missing_main_meals else "complete"

        suggestions: List[str] = []
        if calorie_status == "high":
            suggestions.append("今日总热量偏高，晚间建议避免额外加餐或高糖饮品。")
            suggestions.append("明日可优先减少精制碳水份量，并保留蛋白质摄入。")
            main_issue = "热量超标"
        elif calorie_status == "low":
            suggestions.append("今日总热量偏低，建议适度补充主食和蛋白质，避免过度节食。")
            main_issue = "热量偏低"
        elif calorie_status == "no_target":
            suggestions.append("尚未获取今日目标热量，建议先生成当日饮食计划。")
            main_issue = "缺少目标"
        else:
            suggestions.append("今日热量基本在合理区间，可继续保持。")
            main_issue = "整体良好"

        if protein_status == "low":
            suggestions.append("蛋白质摄入偏低，可增加鸡蛋、鸡胸肉、豆腐或酸奶。")
        if logging_status == "incomplete":
            suggestions.append(f"今日记录餐次不完整，建议补全{', '.join(missing_main_meals)}以提高反馈准确度。")

        return DietFeedbackAnalysis(
            calorie_status=calorie_status,
            protein_status=protein_status,
            logging_status=logging_status,
            main_issue=main_issue,
            suggestions=suggestions[:4],
        )

    def _analyze_trend(self, user_id: str, summary: DailyNutritionSummary) -> List[str]:
        notes: List[str] = []
        history = self.memory_store.get_weight_history(user_id)
        if len(history) >= 3:
            recent = history[-7:]
            start_w = safe_float(recent[0].get("weight_kg"))
            end_w = safe_float(recent[-1].get("weight_kg"))
            delta = round(end_w - start_w, 2)
            if delta <= -0.3:
                notes.append(f"近 {len(recent)} 天体重下降约 {abs(delta)} kg，当前策略有效。")
            elif -0.3 < delta < 0.3:
                notes.append(f"近 {len(recent)} 天体重整体波动不大，可微调热量或活动量。")
            else:
                notes.append(f"近 {len(recent)} 天体重上升约 {delta} kg，建议复盘零食和晚餐热量。")

        if summary.target_calories > 0:
            day_deltas = get_recent_daily_kcal(self.memory_store, user_id=user_id, days=3)
            recent_days = sorted(day_deltas.keys())
            if len(recent_days) == 3:
                if all(day_deltas[d] > summary.target_calories + 200 for d in recent_days):
                    notes.append("最近 3 天摄入持续偏高，建议优先减少高脂高糖加餐。")
        return notes

    def _retrieve_rag_advice(self, analysis: DietFeedbackAnalysis) -> List[Dict[str, Any]]:
        query_parts = [analysis.main_issue]
        if analysis.calorie_status == "high":
            query_parts.append("减脂期晚餐调整建议")
            query_parts.append("减脂期饮品选择建议")
        elif analysis.calorie_status == "low":
            query_parts.append("高饱腹低热量食物建议")
        if analysis.protein_status == "low":
            query_parts.append("高蛋白食物替换建议")
            query_parts.append("训练后加餐建议")
        if analysis.logging_status == "incomplete":
            query_parts.append("减脂期外卖选择建议")

        query = " ".join(query_parts)
        hits = self.rag.retrieve(query=query, top_k=3, type_filter=["diet_knowledge"])
        return [hit.to_dict() for hit in hits]

    def _llm_feedback(
        self,
        profile: Optional[UserProfile],
        summary: DailyNutritionSummary,
        analysis: DietFeedbackAnalysis,
        rag_advice: List[Dict[str, Any]],
    ) -> str:
        if self.llm is None:
            rag_lines = [f"{item.get('title', '')}：{item.get('description', '')}" for item in rag_advice[:2]]
            return "；".join([*analysis.suggestions, *[line for line in rag_lines if line.strip()]])

        payload = {
            "profile": profile.to_dict() if profile else None,
            "daily_summary": asdict(summary),
            "analysis": asdict(analysis),
            "rag_advice": rag_advice,
        }
        messages = [
            {
                "role": "system",
                "content": (
                    "你是自适应饮食教练。请基于输入数据给出1段自然语言反馈，"
                    "需包含：今日表现、主要问题、明日可执行建议。不要重新计算数字。"
                ),
            },
            {"role": "user", "content": f"请生成今日反馈：{payload}"},
        ]
        try:
            text = self.llm.invoke(messages)
            if isinstance(text, str) and text.strip():
                return text.strip()
        except Exception:
            pass
        return "；".join(analysis.suggestions)

    def _dedupe_strategy_adjustment_for_day(self, user_id: str, target_date: str) -> int:
        data = self.memory_store._read()  # noqa: SLF001 - dedupe requires raw memory access
        memories = data.get("memories", [])
        kept: List[Dict[str, Any]] = []
        removed = 0
        for memory in memories:
            metadata = memory.get("metadata", {})
            if (
                memory.get("user_id") == user_id
                and isinstance(metadata, dict)
                and metadata.get("event_type") == "strategy_adjustment"
                and metadata.get("date") == target_date
            ):
                removed += 1
                continue
            kept.append(memory)
        if removed > 0:
            data["memories"] = kept
            self.memory_store._write(data)  # noqa: SLF001
        return removed

    def _save_strategy_adjustment_episode(
        self,
        user_id: str,
        target_date: str,
        daily_summary: DailyNutritionSummary,
        analysis: DietFeedbackAnalysis,
        strategy_adjustment: Dict[str, Any],
    ) -> str:
        removed_count = self._dedupe_strategy_adjustment_for_day(user_id=user_id, target_date=target_date)
        calorie_adjustment = int(strategy_adjustment.get("calorie_adjustment", 0))
        adjusted_target = int(strategy_adjustment.get("adjusted_target_calories", 0))
        triggers = strategy_adjustment.get("triggers", [])
        action_items = strategy_adjustment.get("action_items", [])

        change_text = (
            f"目标热量调整 {calorie_adjustment:+d} kcal，调整后目标 {adjusted_target} kcal。"
            if adjusted_target > 0
            else "当前未生成有效目标热量。"
        )
        summary_text = (
            f"{target_date} 的策略调整：{change_text}"
            f"主要问题为 {analysis.main_issue}，"
            f"今日实际/目标热量为 {daily_summary.actual_calories}/{daily_summary.target_calories} kcal。"
        )
        return self.memory_store.add_memory(
            user_id=user_id,
            memory_type="episodic",
            content=summary_text,
            importance=0.75,
            metadata={
                "event_type": "strategy_adjustment",
                "date": target_date,
                "dedup_removed_count": removed_count,
                "daily_summary": asdict(daily_summary),
                "analysis": asdict(analysis),
                "strategy_adjustment": strategy_adjustment,
                "triggers": triggers,
                "action_items": action_items,
            },
        )

    def generate_daily_feedback(
        self,
        user_id: str,
        target_date: Optional[str] = None,
        save_to_memory: bool = True,
    ) -> Dict[str, Any]:
        target_date = target_date or datetime.utcnow().date().isoformat()
        profile = self._get_profile(user_id)
        summary = self._build_daily_summary(user_id=user_id, target_date=target_date)
        analysis = self._analyze_daily(summary)
        trend_notes = self._analyze_trend(user_id, summary)
        analysis.trend_notes = trend_notes
        rag_advice = self._retrieve_rag_advice(analysis)
        feedback_text = self._llm_feedback(profile, summary, analysis, rag_advice)
        strategy_adjustment = generate_strategy_adjustment(
            memory_store=self.memory_store,
            user_id=user_id,
            target_date=target_date,
            daily_summary=summary,
        )
        strategy_memory_id = ""
        if save_to_memory:
            strategy_memory_id = self._save_strategy_adjustment_episode(
                user_id=user_id,
                target_date=target_date,
                daily_summary=summary,
                analysis=analysis,
                strategy_adjustment=strategy_adjustment,
            )

        return {
            "date": target_date,
            "user_id": user_id,
            "daily_summary": asdict(summary),
            "analysis": asdict(analysis),
            "feedback_text": feedback_text,
            "rag_advice": rag_advice,
            "strategy_adjustment": strategy_adjustment,
            "strategy_memory_id": strategy_memory_id,
        }
