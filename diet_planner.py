from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from .profile import UserProfile
from .metrics import evaluate_profile


@dataclass
class FoodItem:
    name: str
    calories: int
    protein_g: float
    carbs_g: float
    fat_g: float
    meal_tags: List[str] = field(default_factory=list)          # breakfast/lunch/dinner/snack
    diet_tags: List[str] = field(default_factory=list)          # 高蛋白/清淡/中餐/低脂/便捷...
    restriction_tags: List[str] = field(default_factory=list)   # 牛肉/乳制品/坚果...
    budget_level: str = "medium"                                # low/medium/high
    satiety: str = "medium"                                     # low/medium/high


@dataclass
class MealPlan:
    meal_type: str
    target_calories: int
    selected_foods: List[FoodItem] = field(default_factory=list)
    total_calories: int = 0
    total_protein_g: float = 0.0
    total_carbs_g: float = 0.0
    total_fat_g: float = 0.0

    def add_food(self, food: FoodItem) -> None:
        self.selected_foods.append(food)
        self.total_calories += food.calories
        self.total_protein_g += food.protein_g
        self.total_carbs_g += food.carbs_g
        self.total_fat_g += food.fat_g


@dataclass
class DietPlanResult:
    goal_type: str
    calorie_target_min: int
    calorie_target_max: int
    calorie_target_recommended: int
    meals: Dict[str, MealPlan]
    daily_total_calories: int
    daily_total_protein_g: float
    daily_total_carbs_g: float
    daily_total_fat_g: float
    notes: List[str] = field(default_factory=list)


FOOD_DATABASE: List[FoodItem] = [
    FoodItem("燕麦", 180, 6, 30, 4, ["breakfast"], ["高纤维", "便捷"], [], "low", "high"),
    FoodItem("牛奶", 120, 6, 10, 6, ["breakfast", "snack"], ["便捷"], ["乳制品"], "low", "medium"),
    FoodItem("无糖酸奶", 110, 9, 8, 4, ["breakfast", "snack"], ["高蛋白", "便捷"], ["乳制品"], "medium", "medium"),
    FoodItem("鸡蛋", 78, 6.5, 1, 5, ["breakfast", "lunch", "dinner"], ["高蛋白", "便捷"], ["蛋类"], "low", "medium"),
    FoodItem("全麦面包", 140, 6, 24, 2, ["breakfast", "snack"], ["便捷"], ["麸质"], "low", "medium"),
    FoodItem("香蕉", 105, 1, 27, 0, ["breakfast", "snack"], ["便捷"], [], "low", "medium"),
    FoodItem("苹果", 95, 0, 25, 0, ["snack"], ["便捷"], [], "low", "medium"),
    FoodItem("鸡胸肉", 165, 31, 0, 4, ["lunch", "dinner"], ["高蛋白", "低脂"], ["鸡肉"], "medium", "high"),
    FoodItem("米饭", 230, 4, 50, 1, ["lunch", "dinner"], ["中餐"], [], "low", "medium"),
    FoodItem("西兰花", 55, 4, 11, 0, ["lunch", "dinner"], ["清淡", "高纤维"], [], "low", "high"),
    FoodItem("豆腐", 90, 10, 3, 5, ["lunch", "dinner"], ["高蛋白", "清淡", "中餐"], ["大豆"], "low", "medium"),
    FoodItem("三文鱼", 220, 22, 0, 14, ["lunch", "dinner"], ["高蛋白"], ["鱼类"], "high", "high"),
    FoodItem("虾仁", 120, 24, 1, 1, ["lunch", "dinner"], ["高蛋白", "低脂", "清淡"], ["海鲜"], "high", "medium"),
    FoodItem("牛肉", 220, 26, 0, 12, ["lunch", "dinner"], ["高蛋白"], ["牛肉"], "high", "high"),
    FoodItem("红薯", 160, 2, 37, 0, ["breakfast", "lunch", "dinner"], ["高纤维"], [], "low", "high"),
    FoodItem("玉米", 130, 4, 29, 1, ["breakfast", "lunch"], ["中餐"], [], "low", "medium"),
    FoodItem("坚果", 180, 5, 6, 15, ["snack"], ["便捷"], ["坚果"], "high", "medium"),
    FoodItem("乳清蛋白", 120, 24, 3, 1, ["snack"], ["高蛋白", "便捷"], ["乳制品"], "high", "medium"),
    FoodItem("生菜沙拉", 80, 2, 10, 3, ["lunch", "dinner"], ["清淡", "高纤维"], [], "medium", "medium"),
    FoodItem("清炒时蔬", 100, 3, 12, 4, ["lunch", "dinner"], ["清淡", "中餐"], [], "low", "medium"),
]


MEAL_CALORIE_RATIOS: Dict[str, Dict[str, float]] = {
    "3_meals": {
        "breakfast": 0.25,
        "lunch": 0.40,
        "dinner": 0.30,
        "snack": 0.05,
    }
}


def _budget_rank(level: str) -> int:
    mapping = {"low": 1, "medium": 2, "high": 3}
    return mapping.get(level, 2)


def _matches_budget(food_budget: str, user_budget: str) -> bool:
    return _budget_rank(food_budget) <= _budget_rank(user_budget or "medium")


def _matches_restrictions(food: FoodItem, restrictions: List[str]) -> bool:
    alias_map = {
        "牛肉": ["牛肉", "不吃牛肉", "beef"],
        "乳制品": ["乳制品", "乳糖不耐", "乳糖不耐受", "奶", "milk", "dairy"],
        "坚果": ["坚果", "坚果过敏", "nuts", "nut"],
        "海鲜": ["海鲜", "虾", "鱼", "seafood"],
        "大豆": ["大豆", "豆制品", "soy"],
        "麸质": ["麸质", "gluten"],
        "蛋类": ["蛋", "鸡蛋", "蛋类", "egg"],
        "鸡肉": ["鸡肉", "鸡", "chicken"],
    }

    normalized_restrictions = [r.strip().lower() for r in restrictions if r.strip()]
    if not normalized_restrictions:
        return True

    normalized_food_restrictions = [r.strip().lower() for r in food.restriction_tags if r.strip()]
    if not normalized_food_restrictions:
        return True

    for food_tag in normalized_food_restrictions:
        for user_text in normalized_restrictions:
            # 1) 包含匹配，兼容“不吃牛肉” vs “牛肉”
            if food_tag in user_text or user_text in food_tag:
                return False
            # 2) 别名归一化匹配，兼容中英文和常见表达
            for canonical, aliases in alias_map.items():
                if (food_tag == canonical and any(alias in user_text for alias in aliases)) or (
                    user_text == canonical and any(alias in food_tag for alias in aliases)
                ):
                    return False
    return True


def _preference_score(food: FoodItem, preferences: List[str]) -> int:
    score = 0
    preference_set = {p.strip() for p in preferences}
    for tag in food.diet_tags:
        if tag in preference_set:
            score += 2
    if "高蛋白" in preference_set and food.protein_g >= 20:
        score += 2
    if "少油" in preference_set and food.fat_g <= 6:
        score += 1
    return score


def _get_candidate_foods(
    meal_type: str,
    preferences: List[str],
    restrictions: List[str],
    budget_level: str,
) -> List[FoodItem]:
    candidates = []
    for food in FOOD_DATABASE:
        if meal_type not in food.meal_tags:
            continue
        if not _matches_budget(food.budget_level, budget_level):
            continue
        if not _matches_restrictions(food, restrictions):
            continue
        candidates.append(food)

    candidates.sort(
        key=lambda x: (
            _preference_score(x, preferences),
            x.protein_g,
            -x.fat_g,
        ),
        reverse=True,
    )
    return candidates


def _fill_meal_plan(
    meal_type: str,
    target_calories: int,
    preferences: List[str],
    restrictions: List[str],
    budget_level: str,
) -> MealPlan:
    meal = MealPlan(meal_type=meal_type, target_calories=target_calories)
    candidates = _get_candidate_foods(meal_type, preferences, restrictions, budget_level)

    if not candidates:
        return meal

    # 简单贪心策略：优先选高分候选，直到接近目标热量
    for food in candidates:
        if meal.total_calories >= target_calories * 0.9:
            break
        if meal.total_calories + food.calories <= target_calories * 1.15:
            meal.add_food(food)

    # 如果还太少，补一个最适合的
    if meal.total_calories < target_calories * 0.6 and candidates:
        meal.add_food(candidates[0])

    return meal


def _backfill_daily_calories(
    meals: Dict[str, MealPlan],
    recommended_calories: int,
    preferences: List[str],
    restrictions: List[str],
    budget_level: str,
) -> None:
    current_total = sum(m.total_calories for m in meals.values())
    if current_total >= int(recommended_calories * 0.9):
        return

    snack_candidates = _get_candidate_foods("snack", preferences, restrictions, budget_level)
    fallback_candidates: List[FoodItem] = snack_candidates[:]
    for meal_type in ("breakfast", "lunch", "dinner"):
        fallback_candidates.extend(_get_candidate_foods(meal_type, preferences, restrictions, budget_level)[:2])

    # 去重，避免同一食物被重复加入候选池。
    unique_candidates: List[FoodItem] = []
    seen_names = set()
    for food in fallback_candidates:
        if food.name not in seen_names:
            seen_names.add(food.name)
            unique_candidates.append(food)

    if not unique_candidates:
        return

    snack_meal = meals["snack"]
    max_total = int(recommended_calories * 1.08)
    while current_total < int(recommended_calories * 0.9):
        added = False
        for food in unique_candidates:
            if current_total + food.calories <= max_total:
                snack_meal.add_food(food)
                current_total += food.calories
                added = True
                break
        if not added:
            break


def _recommend_calorie_target(evaluation_result: Dict[str, object]) -> int:
    target = evaluation_result["daily_calorie_target"]
    calorie_min = int(target["calorie_min"])
    calorie_max = int(target["calorie_max"])
    return int((calorie_min + calorie_max) / 2)


def create_daily_diet_plan(profile: UserProfile) -> DietPlanResult:
    """
    基于用户画像和健康评估结果，生成一日饮食计划。
    第一版采用规则驱动，不依赖外部数据库。
    """
    profile.validate()
    evaluation_result = evaluate_profile(profile)

    calorie_target_info = evaluation_result["daily_calorie_target"]
    recommended_calories = _recommend_calorie_target(evaluation_result)

    meal_ratios = MEAL_CALORIE_RATIOS["3_meals"]
    meals: Dict[str, MealPlan] = {}

    for meal_type, ratio in meal_ratios.items():
        target_calories = int(recommended_calories * ratio)
        meals[meal_type] = _fill_meal_plan(
            meal_type=meal_type,
            target_calories=target_calories,
            preferences=profile.diet_preferences,
            restrictions=profile.food_restrictions,
            budget_level=profile.budget_level or "medium",
        )

    _backfill_daily_calories(
        meals=meals,
        recommended_calories=recommended_calories,
        preferences=profile.diet_preferences,
        restrictions=profile.food_restrictions,
        budget_level=profile.budget_level or "medium",
    )

    daily_total_calories = sum(m.total_calories for m in meals.values())
    daily_total_protein = round(sum(m.total_protein_g for m in meals.values()), 1)
    daily_total_carbs = round(sum(m.total_carbs_g for m in meals.values()), 1)
    daily_total_fat = round(sum(m.total_fat_g for m in meals.values()), 1)

    notes: List[str] = []

    if profile.goal == "fat_loss":
        notes.append("当前目标为减脂，建议优先保持稳定热量缺口，不必追求过快下降。")
    elif profile.goal == "body_recomp":
        notes.append("当前目标为塑形，建议兼顾蛋白质摄入与训练恢复。")
    else:
        notes.append("当前目标为维持，建议保持饮食规律与热量相对稳定。")

    if profile.food_restrictions:
        notes.append(f"已根据饮食限制过滤食物：{', '.join(profile.food_restrictions)}。")

    if profile.diet_preferences:
        notes.append(f"饮食偏好已纳入规划：{', '.join(profile.diet_preferences)}。")

    if daily_total_protein < profile.weight_kg * 1.2:
        notes.append("当前方案蛋白质略低，后续可增加鸡蛋、豆腐、鸡胸肉或酸奶等高蛋白食物。")
    if daily_total_calories < int(recommended_calories * 0.9):
        notes.append("受饮食限制/预算影响，当前总热量偏低，可在加餐中补充主食或优质蛋白。")

    return DietPlanResult(
        goal_type=str(calorie_target_info["goal_type"]),
        calorie_target_min=int(calorie_target_info["calorie_min"]),
        calorie_target_max=int(calorie_target_info["calorie_max"]),
        calorie_target_recommended=recommended_calories,
        meals=meals,
        daily_total_calories=daily_total_calories,
        daily_total_protein_g=daily_total_protein,
        daily_total_carbs_g=daily_total_carbs,
        daily_total_fat_g=daily_total_fat,
        notes=notes,
    )


def diet_plan_to_dict(plan: DietPlanResult) -> Dict[str, object]:
    return {
        "goal_type": plan.goal_type,
        "calorie_target_min": plan.calorie_target_min,
        "calorie_target_max": plan.calorie_target_max,
        "calorie_target_recommended": plan.calorie_target_recommended,
        "daily_total_calories": plan.daily_total_calories,
        "daily_total_protein_g": plan.daily_total_protein_g,
        "daily_total_carbs_g": plan.daily_total_carbs_g,
        "daily_total_fat_g": plan.daily_total_fat_g,
        "notes": plan.notes,
        "meals": {
            meal_type: {
                "meal_type": meal.meal_type,
                "target_calories": meal.target_calories,
                "total_calories": meal.total_calories,
                "total_protein_g": round(meal.total_protein_g, 1),
                "total_carbs_g": round(meal.total_carbs_g, 1),
                "total_fat_g": round(meal.total_fat_g, 1),
                "selected_foods": [
                    {
                        "name": food.name,
                        "calories": food.calories,
                        "protein_g": food.protein_g,
                        "carbs_g": food.carbs_g,
                        "fat_g": food.fat_g,
                    }
                    for food in meal.selected_foods
                ],
            }
            for meal_type, meal in plan.meals.items()
        },
    }