from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from .memory import UserMemoryStore
from .profile import UserProfile


@dataclass
class DailyNutritionSummary:
    user_id: str
    target_calories: int
    actual_calories: int
    target_protein_g: float
    actual_protein_g: float
    actual_carbs_g: float
    actual_fat_g: float
    meals_logged: int
    meal_breakdown: List[Dict[str, Any]] = field(default_factory=list)
    meal_totals: Dict[str, Dict[str, Any]] = field(default_factory=dict)


def parse_memory_date(iso_text: str) -> Optional[str]:
    if not iso_text:
        return None
    try:
        if "T" in iso_text:
            return datetime.fromisoformat(iso_text.replace("Z", "+00:00")).date().isoformat()
        return datetime.fromisoformat(iso_text).date().isoformat()
    except ValueError:
        return None


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def get_today_intake_rows(memory_store: UserMemoryStore, user_id: str, target_date: str) -> List[Dict[str, Any]]:
    data = memory_store._read()  # noqa: SLF001 - requires cross-memory event scan
    memories = data.get("memories", [])
    rows: List[Dict[str, Any]] = []
    for m in memories:
        if m.get("user_id") != user_id:
            continue
        meta = m.get("metadata", {})
        if not isinstance(meta, dict) or meta.get("event_type") != "food_photo_estimation":
            continue

        record_date = parse_memory_date(str(m.get("created_at", "")))
        if record_date != target_date:
            continue

        estimate = meta.get("estimate", {}) if isinstance(meta.get("estimate"), dict) else {}
        meal_type = str(meta.get("meal_type") or "snack")
        meal_type_label = str(meta.get("meal_type_label") or "加餐")
        rows.append(
            {
                "meal_type": meal_type,
                "meal_type_label": meal_type_label,
                "kcal": safe_float(estimate.get("estimated_kcal")),
                "protein_g": safe_float(estimate.get("estimated_protein_g")),
                "carbs_g": safe_float(estimate.get("estimated_carbs_g")),
                "fat_g": safe_float(estimate.get("estimated_fat_g")),
                "food_name": estimate.get("food_name", ""),
                "portion_label": estimate.get("portion_label", ""),
                "created_at": m.get("created_at", ""),
            }
        )
    rows.sort(key=lambda x: str(x.get("created_at", "")))
    return rows


def build_meal_totals(intake_rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    labels = {
        "breakfast": "早餐",
        "lunch": "午餐",
        "dinner": "晚餐",
        "snack": "加餐",
    }
    totals: Dict[str, Dict[str, Any]] = {}
    for row in intake_rows:
        meal_type = str(row.get("meal_type") or "snack")
        meal_type_label = str(row.get("meal_type_label") or labels.get(meal_type, "加餐"))
        bucket = totals.setdefault(
            meal_type,
            {
                "meal_type": meal_type,
                "meal_type_label": meal_type_label,
                "calories": 0,
                "protein_g": 0.0,
                "carbs_g": 0.0,
                "fat_g": 0.0,
                "items": [],
            },
        )
        bucket["calories"] += safe_float(row.get("kcal"))
        bucket["protein_g"] += safe_float(row.get("protein_g"))
        bucket["carbs_g"] += safe_float(row.get("carbs_g"))
        bucket["fat_g"] += safe_float(row.get("fat_g"))
        bucket["items"].append(
            {
                "food_name": row.get("food_name", ""),
                "portion_label": row.get("portion_label", ""),
                "kcal": safe_float(row.get("kcal")),
                "created_at": row.get("created_at", ""),
            }
        )

    ordered: Dict[str, Dict[str, Any]] = {}
    for meal_type in ("breakfast", "lunch", "dinner", "snack"):
        if meal_type not in totals:
            continue
        data = totals[meal_type]
        data["calories"] = int(round(data["calories"]))
        data["protein_g"] = round(float(data["protein_g"]), 1)
        data["carbs_g"] = round(float(data["carbs_g"]), 1)
        data["fat_g"] = round(float(data["fat_g"]), 1)
        ordered[meal_type] = data
    return ordered


def get_latest_diet_plan(memory_store: UserMemoryStore, user_id: str, target_date: str) -> Dict[str, Any]:
    data = memory_store._read()  # noqa: SLF001
    memories = data.get("memories", [])
    same_day_plan: Optional[Dict[str, Any]] = None
    latest_plan: Optional[Dict[str, Any]] = None
    latest_ts = ""

    for m in memories:
        if m.get("user_id") != user_id:
            continue
        meta = m.get("metadata", {})
        if not isinstance(meta, dict) or meta.get("event_type") != "diet_plan":
            continue

        plan = meta.get("diet_plan", {})
        if not isinstance(plan, dict):
            continue

        ts = str(m.get("created_at", ""))
        if ts >= latest_ts:
            latest_ts = ts
            latest_plan = plan

        if parse_memory_date(ts) == target_date:
            same_day_plan = plan

    return same_day_plan or latest_plan or {}


def get_recent_daily_kcal(memory_store: UserMemoryStore, user_id: str, days: int = 3) -> Dict[str, float]:
    data = memory_store._read()  # noqa: SLF001
    memories = data.get("memories", [])
    day_kcal: Dict[str, float] = {}
    for m in memories:
        if m.get("user_id") != user_id:
            continue
        meta = m.get("metadata", {})
        if not isinstance(meta, dict) or meta.get("event_type") != "food_photo_estimation":
            continue

        day = parse_memory_date(str(m.get("created_at", "")))
        if not day:
            continue

        estimate = meta.get("estimate", {}) if isinstance(meta.get("estimate"), dict) else {}
        day_kcal[day] = day_kcal.get(day, 0.0) + safe_float(estimate.get("estimated_kcal"))

    if days <= 0:
        return day_kcal
    recent_days = sorted(day_kcal.keys())[-days:]
    return {d: day_kcal[d] for d in recent_days}


def build_daily_nutrition_summary(
    memory_store: UserMemoryStore,
    user_id: str,
    target_date: str,
    profile: Optional[UserProfile] = None,
) -> DailyNutritionSummary:
    current_profile = profile or memory_store.load_profile(user_id)
    intake_rows = get_today_intake_rows(memory_store, user_id, target_date)
    plan = get_latest_diet_plan(memory_store, user_id, target_date)

    target_calories = int(safe_float(plan.get("calorie_target_recommended"), 0))
    target_protein = safe_float(current_profile.weight_kg * 1.2 if current_profile else 0.0)

    actual_calories = int(round(sum(row["kcal"] for row in intake_rows)))
    actual_protein = round(sum(row["protein_g"] for row in intake_rows), 1)
    actual_carbs = round(sum(row["carbs_g"] for row in intake_rows), 1)
    actual_fat = round(sum(row["fat_g"] for row in intake_rows), 1)
    meal_totals = build_meal_totals(intake_rows)

    return DailyNutritionSummary(
        user_id=user_id,
        target_calories=target_calories,
        actual_calories=actual_calories,
        target_protein_g=round(target_protein, 1),
        actual_protein_g=actual_protein,
        actual_carbs_g=actual_carbs,
        actual_fat_g=actual_fat,
        meals_logged=len(intake_rows),
        meal_breakdown=intake_rows,
        meal_totals=meal_totals,
    )
