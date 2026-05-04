from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from .calorie_estimator import CalorieEstimator
from .food_vision_agent import FoodVisionRecognizer
from .memory import UserMemoryStore
from .profile import UserProfile


MEAL_TYPE_LABELS = {
    "breakfast": "早餐",
    "lunch": "午餐",
    "dinner": "晚餐",
    "snack": "加餐",
}

MEAL_TYPE_ALIASES = {
    "早餐": "breakfast",
    "早饭": "breakfast",
    "breakfast": "breakfast",
    "午餐": "lunch",
    "午饭": "lunch",
    "lunch": "lunch",
    "晚餐": "dinner",
    "晚饭": "dinner",
    "dinner": "dinner",
    "加餐": "snack",
    "零食": "snack",
    "snack": "snack",
}


def normalize_meal_type(meal_type: str = "") -> str:
    key = str(meal_type).strip().lower()
    if not key:
        return "snack"
    normalized = MEAL_TYPE_ALIASES.get(key)
    if normalized is None:
        raise ValueError("meal_type must be one of: breakfast/lunch/dinner/snack or 早餐/午餐/晚餐/加餐")
    return normalized


@dataclass
class FoodPhotoResult:
    image_path: str
    meal_type: str
    meal_type_label: str
    recognition: Dict[str, Any]
    estimate: Dict[str, Any]


class FoodPhotoAgentPipeline:
    def __init__(
        self,
        vision_recognizer: FoodVisionRecognizer | None = None,
        calorie_estimator: CalorieEstimator | None = None,
        memory_store: UserMemoryStore | None = None,
    ) -> None:
        self.vision_recognizer = vision_recognizer or FoodVisionRecognizer()
        self.calorie_estimator = calorie_estimator or CalorieEstimator()
        self.memory_store = memory_store

    def run(
        self,
        image_path: str,
        user_id: str = "",
        profile: Optional[UserProfile] = None,
        quantity: float = 1.0,
        meal_type: str = "snack",
        save_to_memory: bool = True,
    ) -> FoodPhotoResult:
        normalized_meal_type = normalize_meal_type(meal_type)
        meal_type_label = MEAL_TYPE_LABELS[normalized_meal_type]
        recognition = self.vision_recognizer.recognize(image_path)
        estimate_obj = self.calorie_estimator.estimate(
            food_name=recognition["food_name"],
            portion_label=recognition["portion_label"],
            quantity=quantity,
        )
        estimate = estimate_obj.to_dict()

        if save_to_memory and self.memory_store and user_id:
            safe_profile = profile.to_dict() if profile else None
            summary = (
                f"用户上传{meal_type_label}图片并识别为 {estimate['food_name']}，"
                f"份量 {estimate['portion_label']}，估算热量约 {estimate['estimated_kcal']} kcal。"
            )
            self.memory_store.add_memory(
                user_id=user_id,
                memory_type="episodic",
                content=summary,
                importance=0.7,
                metadata={
                    "event_type": "food_photo_estimation",
                    "meal_type": normalized_meal_type,
                    "meal_type_label": meal_type_label,
                    "image_path": image_path,
                    "recognition": recognition,
                    "estimate": estimate,
                    "profile_snapshot": safe_profile,
                },
            )

        return FoodPhotoResult(
            image_path=image_path,
            meal_type=normalized_meal_type,
            meal_type_label=meal_type_label,
            recognition=recognition,
            estimate=estimate,
        )
