from __future__ import annotations

from datetime import date, datetime
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

ALLOWED_GENDERS = {"male", "female"}
ALLOWED_ACTIVITY_LEVELS = {"sedentary", "light", "moderate", "active", "very_active"}
ALLOWED_GOALS = {"fat_loss", "maintain", "body_recomp"}
ALLOWED_BUDGET_LEVELS = {"low", "medium", "high"}


@dataclass
class UserProfile:
    user_id: str = ""
    name: str = ""
    gender: str = ""
    age: int = 0
    height_cm: float = 0.0
    weight_kg: float = 0.0
    waist_cm: Optional[float] = None
    hip_cm: Optional[float] = None
    shoulder_cm: Optional[float] = None
    thigh_cm: Optional[float] = None
    calf_cm: Optional[float] = None
    activity_level: str = ""
    goal: str = ""
    target_weight_kg: Optional[float] = None
    diet_preferences: List[str] = field(default_factory=list)
    food_restrictions: List[str] = field(default_factory=list)
    budget_level: str = ""
    recent_weight_history: List[Dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")

    @staticmethod
    def _normalize_gender(value: str) -> str:
        mapping = {
            "male": "male",
            "man": "male",
            "m": "male",
            "男": "male",
            "female": "female",
            "woman": "female",
            "f": "female",
            "女": "female",
        }
        return mapping.get(value.strip().lower(), value.strip().lower())

    @staticmethod
    def _normalize_activity_level(value: str) -> str:
        mapping = {
            "久坐": "sedentary",
            "轻活动": "light",
            "中等活动": "moderate",
            "高活动": "active",
            "非常高活动": "very_active",
            "high": "active",
            "very_high": "very_active",
            "sedentary": "sedentary",
            "light": "light",
            "moderate": "moderate",
            "active": "active",
            "very_active": "very_active",
        }
        return mapping.get(value.strip().lower(), value.strip().lower())

    @staticmethod
    def _normalize_goal(value: str) -> str:
        mapping = {
            "减脂": "fat_loss",
            "减重": "fat_loss",
            "fat_loss": "fat_loss",
            "lose_fat": "fat_loss",
            "维持": "maintain",
            "maintain": "maintain",
            "塑形": "body_recomp",
            "增肌": "body_recomp",
            "body_recomp": "body_recomp",
            "recomposition": "body_recomp",
        }
        return mapping.get(value.strip().lower(), value.strip().lower())

    @staticmethod
    def _normalize_budget_level(value: str) -> str:
        mapping = {
            "低": "low",
            "中": "medium",
            "高": "high",
            "low": "low",
            "medium": "medium",
            "high": "high",
        }
        return mapping.get(value.strip().lower(), value.strip().lower())

    @staticmethod
    def _parse_iso_date(value: str) -> date:
        return date.fromisoformat(value)

    def touch(self) -> None:
        self.updated_at = datetime.utcnow().isoformat() + "Z"

    def update_profile(self, **kwargs: Any) -> None:
        for key, value in kwargs.items():
            if not hasattr(self, key):
                raise ValueError(f"Unknown field: {key}")
            setattr(self, key, value)
        self.touch()
        self.validate()

    def validate(self) -> None:
        self.gender = self._normalize_gender(self.gender)
        self.activity_level = self._normalize_activity_level(self.activity_level)
        self.goal = self._normalize_goal(self.goal)
        self.budget_level = self._normalize_budget_level(self.budget_level)

        if self.gender not in ALLOWED_GENDERS:
            raise ValueError(f"gender must be one of {sorted(ALLOWED_GENDERS)}")
        if self.activity_level not in ALLOWED_ACTIVITY_LEVELS:
            raise ValueError(f"activity_level must be one of {sorted(ALLOWED_ACTIVITY_LEVELS)}")
        if self.goal not in ALLOWED_GOALS:
            raise ValueError(f"goal must be one of {sorted(ALLOWED_GOALS)}")
        if self.budget_level and self.budget_level not in ALLOWED_BUDGET_LEVELS:
            raise ValueError(f"budget_level must be one of {sorted(ALLOWED_BUDGET_LEVELS)}")

        if not (10 <= self.age <= 100):
            raise ValueError("age out of reasonable range")
        if not (100 <= self.height_cm <= 250):
            raise ValueError("height_cm out of reasonable range")
        if not (20 <= self.weight_kg <= 300):
            raise ValueError("weight_kg out of reasonable range")
        if self.target_weight_kg is not None and not (20 <= self.target_weight_kg <= 300):
            raise ValueError("target_weight_kg out of reasonable range")

        for field_name in ("waist_cm", "hip_cm", "shoulder_cm", "thigh_cm", "calf_cm"):
            value = getattr(self, field_name)
            if value is not None and value <= 0:
                raise ValueError(f"{field_name} must be positive when provided")
            if value is not None and not (20 <= value <= 250):
                raise ValueError(f"{field_name} out of reasonable range")

        if not isinstance(self.diet_preferences, list):
            raise ValueError("diet_preferences must be a list")
        if not isinstance(self.food_restrictions, list):
            raise ValueError("food_restrictions must be a list")
        for item in self.recent_weight_history:
            if not isinstance(item, dict):
                raise ValueError("recent_weight_history items must be dicts")
            if "date" not in item or "weight_kg" not in item:
                raise ValueError("recent_weight_history item must contain date and weight_kg")
            weight_kg = float(item["weight_kg"])
            if not (20 <= weight_kg <= 300):
                raise ValueError("recent_weight_history weight_kg out of reasonable range")
            if not isinstance(item["date"], str) or len(item["date"].strip()) == 0:
                raise ValueError("recent_weight_history date must be non-empty string")
            try:
                self._parse_iso_date(item["date"].strip())
            except ValueError as exc:
                raise ValueError("recent_weight_history date must be ISO format YYYY-MM-DD") from exc

        if self.created_at:
            datetime.fromisoformat(self.created_at.replace("Z", "+00:00"))
        if self.updated_at:
            datetime.fromisoformat(self.updated_at.replace("Z", "+00:00"))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserProfile":
        raw_history = data.get("recent_weight_history", [])
        normalized_history: List[Dict[str, Any]] = []
        for idx, item in enumerate(raw_history):
            # Backward compatibility with old List[float] format.
            if isinstance(item, (int, float)):
                normalized_history.append(
                    {
                        "date": date.today().isoformat(),
                        "weight_kg": float(item),
                    }
                )
            elif isinstance(item, dict):
                normalized_history.append(
                    {
                        "date": str(item.get("date", "")).strip(),
                        "weight_kg": float(item.get("weight_kg", 0)),
                    }
                )

        profile = cls(
            user_id=data.get("user_id", ""),
            name=data.get("name", ""),
            gender=data.get("gender", ""),
            age=int(data.get("age", 0)),
            height_cm=float(data.get("height_cm", 0.0)),
            weight_kg=float(data.get("weight_kg", 0.0)),
            waist_cm=float(data["waist_cm"]) if data.get("waist_cm") is not None else None,
            hip_cm=float(data["hip_cm"]) if data.get("hip_cm") is not None else None,
            shoulder_cm=float(data["shoulder_cm"]) if data.get("shoulder_cm") is not None else None,
            thigh_cm=float(data["thigh_cm"]) if data.get("thigh_cm") is not None else None,
            calf_cm=float(data["calf_cm"]) if data.get("calf_cm") is not None else None,
            activity_level=data.get("activity_level", ""),
            goal=data.get("goal", ""),
            target_weight_kg=float(data["target_weight_kg"]) if data.get("target_weight_kg") is not None else None,
            diet_preferences=list(data.get("diet_preferences", [])),
            food_restrictions=list(data.get("food_restrictions", [])),
            budget_level=data.get("budget_level", ""),
            recent_weight_history=normalized_history,
            created_at=data.get("created_at", datetime.utcnow().isoformat() + "Z"),
            updated_at=data.get("updated_at", datetime.utcnow().isoformat() + "Z"),
        )
        profile.validate()
        return profile
