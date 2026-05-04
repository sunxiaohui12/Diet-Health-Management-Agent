from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

from .food_rag import FoodRAG
from .nutrition_mapper import NutritionMapper


@dataclass
class CalorieEstimateResult:
    food_name: str
    portion_label: str
    estimated_grams: float
    estimated_kcal: float
    estimated_protein_g: float
    estimated_carbs_g: float
    estimated_fat_g: float
    rag_hits: List[Dict[str, Any]] = field(default_factory=list)
    estimation_notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "food_name": self.food_name,
            "portion_label": self.portion_label,
            "estimated_grams": self.estimated_grams,
            "estimated_kcal": self.estimated_kcal,
            "estimated_protein_g": self.estimated_protein_g,
            "estimated_carbs_g": self.estimated_carbs_g,
            "estimated_fat_g": self.estimated_fat_g,
            "rag_hits": self.rag_hits,
            "estimation_notes": self.estimation_notes,
        }


class CalorieEstimator:
    def __init__(self, mapper: NutritionMapper | None = None, rag: FoodRAG | None = None) -> None:
        self.mapper = mapper or NutritionMapper()
        self.rag = rag or FoodRAG()

    def estimate(self, food_name: str, portion_label: str, quantity: float = 1.0) -> CalorieEstimateResult:
        data = self.mapper.estimate(food_name=food_name, portion_label=portion_label, quantity=quantity)
        rag_query = f"{food_name} {portion_label} 热量 份量"
        rag_hits = self.rag.retrieve(
            query=rag_query,
            top_k=3,
            type_filter=["food_alias", "composite_dish", "portion_rule"],
        )

        notes: List[str] = []
        for hit in rag_hits[:2]:
            if hit.portion_hint:
                notes.append(f"{hit.title} 份量提示：{hit.portion_hint}")
            if hit.notes:
                notes.append(f"{hit.title} 注意：{hit.notes}")

        return CalorieEstimateResult(
            food_name=str(data["food_name"]),
            portion_label=str(data["portion_label"]),
            estimated_grams=float(data["estimated_grams"]),
            estimated_kcal=float(data["estimated_kcal"]),
            estimated_protein_g=float(data["estimated_protein_g"]),
            estimated_carbs_g=float(data["estimated_carbs_g"]),
            estimated_fat_g=float(data["estimated_fat_g"]),
            rag_hits=[hit.to_dict() for hit in rag_hits],
            estimation_notes=notes[:4],
        )
