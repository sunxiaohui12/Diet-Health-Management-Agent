from __future__ import annotations

import json
from difflib import get_close_matches
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional


@dataclass
class FoodNutrition:
    name: str
    aliases: List[str]
    kcal_per_100g: float
    protein_per_100g: float
    carbs_per_100g: float
    fat_per_100g: float
    portion_to_grams: Dict[str, float]


class NutritionMapper:
    def __init__(self, db_path: Optional[str] = None) -> None:
        if db_path is None:
            db_path = str(Path(__file__).resolve().parent / "data" / "food_nutrition_db.json")
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            raise FileNotFoundError(f"nutrition db not found: {self.db_path}")
        self._foods = self._load()

    def _load(self) -> List[FoodNutrition]:
        raw = json.loads(self.db_path.read_text(encoding="utf-8"))
        foods: List[FoodNutrition] = []
        for item in raw:
            foods.append(
                FoodNutrition(
                    name=str(item["name"]),
                    aliases=[str(x).lower() for x in item.get("aliases", [])],
                    kcal_per_100g=float(item["kcal_per_100g"]),
                    protein_per_100g=float(item["protein_per_100g"]),
                    carbs_per_100g=float(item["carbs_per_100g"]),
                    fat_per_100g=float(item["fat_per_100g"]),
                    portion_to_grams={str(k): float(v) for k, v in item.get("portion_to_grams", {}).items()},
                )
            )
        return foods

    def resolve_food(self, food_name: str) -> Optional[FoodNutrition]:
        key = food_name.strip().lower()
        for food in self._foods:
            if key == food.name.lower() or key in food.aliases:
                return food
        for food in self._foods:
            if key in food.name.lower() or food.name.lower() in key:
                return food
            if any(alias in key or key in alias for alias in food.aliases):
                return food
        return None

    def suggest_foods(self, food_name: str, limit: int = 5) -> List[str]:
        key = food_name.strip().lower()
        if not key:
            return []

        candidates: List[str] = []
        name_map: Dict[str, str] = {}
        for food in self._foods:
            canonical = food.name
            name_map[food.name.lower()] = canonical
            for alias in food.aliases:
                name_map[alias.lower()] = canonical

        close = get_close_matches(key, list(name_map.keys()), n=max(limit * 2, 6), cutoff=0.3)
        for item in close:
            canonical = name_map[item]
            if canonical not in candidates:
                candidates.append(canonical)

        for food in self._foods:
            if key in food.name.lower() or food.name.lower() in key:
                if food.name not in candidates:
                    candidates.append(food.name)
            elif any(key in alias or alias in key for alias in food.aliases):
                if food.name not in candidates:
                    candidates.append(food.name)

        return candidates[:limit]

    def estimate(self, food_name: str, portion_label: str, quantity: float = 1.0) -> Dict[str, float | str]:
        food = self.resolve_food(food_name)
        if not food:
            suggestions = self.suggest_foods(food_name)
            suggestion_text = ", ".join(suggestions) if suggestions else "无可用候选"
            raise ValueError(
                f"food not found in local nutrition db: {food_name}. suggestions: {suggestion_text}"
            )

        portion = portion_label.strip().lower()
        grams = food.portion_to_grams.get(portion, food.portion_to_grams.get("medium", 150.0)) * max(quantity, 0.1)
        scale = grams / 100.0

        return {
            "food_name": food.name,
            "portion_label": portion,
            "estimated_grams": round(grams, 1),
            "estimated_kcal": round(food.kcal_per_100g * scale, 1),
            "estimated_protein_g": round(food.protein_per_100g * scale, 1),
            "estimated_carbs_g": round(food.carbs_per_100g * scale, 1),
            "estimated_fat_g": round(food.fat_per_100g * scale, 1),
        }
