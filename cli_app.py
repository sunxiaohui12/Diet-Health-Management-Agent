from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from .langgraph_pipeline import HealthDietLangGraphPipeline
from .food_photo_pipeline import FoodPhotoAgentPipeline, normalize_meal_type
from .food_vision_agent import FoodVisionRecognizer
from .memory import UserMemoryStore
from .profile import UserProfile


def _extract_weight_change_summary(prompt: str) -> str:
    section_marker = "'weight_change':"
    if section_marker not in prompt:
        return ""
    prompt = prompt[prompt.find(section_marker) :]
    marker = "'summary': '"
    if marker not in prompt:
        return ""
    start = prompt.find(marker) + len(marker)
    end = prompt.find("'", start)
    if end == -1:
        return ""
    return prompt[start:end]


def _load_project_env() -> None:
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(env_path, override=False)
        return
    except Exception:
        pass

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class DummyLLM:
    def invoke(self, messages: List[Dict[str, Any]], **kwargs: Any) -> str:
        prompt = messages[-1]["content"] if messages else ""
        weight_change_summary = _extract_weight_change_summary(prompt)
        if "健康状态解读任务" in prompt:
            lines = []
            if weight_change_summary:
                lines.append(f"- 体重变化：{weight_change_summary}")
            lines.extend(
                [
                    "- 当前 BMI 处于正常区间，减脂重点应放在体脂管理和围度优化，而非单看体重。",
                    "- 当前热量建议相对 TDEE 为中等缺口，执行上可持续性较好。",
                    "- 建议每周固定 2-3 次记录体重与腰围，按趋势评估是否需要微调热量。",
                ]
            )
            return "\n".join(lines)
        if "饮食结构解读任务" in prompt:
            return (
                "- 目前总热量与目标接近，整体方向可用于减脂阶段稳定执行。\n"
                "- 蛋白质占比相对不错，有利于饱腹和保留瘦体重。\n"
                "- 建议优先长期执行一致性，若 2 周无变化再小幅调整主食份量。"
            )
        if "健康评估" in prompt:
            if weight_change_summary:
                return (
                    "健康评估建议：\n"
                    f"1) 体重变化：{weight_change_summary}建议结合饮食盐分、饮水、训练恢复等因素观察趋势，不因单次波动过度调整。\n"
                    "2) 当前体重状态整体可控，建议以温和且可持续的方式推进。\n"
                    "3) 未来2-4周重点关注体重趋势和腰围变化，而不是单日体重波动。"
                )
            return (
                "健康评估建议：\n"
                "1) 当前体重状态整体可控，建议以温和且可持续的方式推进。\n"
                "2) 未来2-4周重点关注体重趋势和腰围变化，而不是单日体重波动。\n"
                "3) 保持规律睡眠与每周3-4次中等强度活动，有助于提升减脂稳定性。"
            )
        return (
            "饮食执行建议：\n"
            "1) 维持三餐+加餐节奏，避免长时间空腹导致晚间补偿进食。\n"
            "2) 每餐优先蛋白质和蔬菜，再补充主食，减少油炸和高糖饮品。\n"
            "3) 若执行一周后饥饿感明显，可适当增加高纤维主食和低脂蛋白。"
        )


def _build_llm(demo_mode: bool) -> Any:
    if demo_mode:
        return DummyLLM()

    _load_project_env()
    from hello_agents import HelloAgentsLLM

    return HelloAgentsLLM(
        provider="deepseek",
        model=os.getenv("LLM_MODEL_ID"),
        api_key=os.getenv("LLM_API_KEY"),
        base_url=os.getenv("LLM_BASE_URL"),
    )


def _prompt_text(prompt: str, required: bool = True, default: Optional[str] = None) -> str:
    while True:
        raw = input(prompt).strip()
        if raw:
            return raw
        if default is not None:
            return default
        if not required:
            return ""
        print("输入不能为空，请重新输入。")


def _prompt_int(prompt: str, min_value: int, max_value: int) -> int:
    while True:
        raw = input(prompt).strip()
        try:
            value = int(raw)
        except ValueError:
            print("请输入整数。")
            continue
        if min_value <= value <= max_value:
            return value
        print(f"请输入 {min_value}-{max_value} 之间的值。")


def _prompt_float_optional(prompt: str) -> Optional[float]:
    raw = input(prompt).strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        print("格式错误，已忽略该字段。")
        return None
    return value


def _collect_profile(user_id_default: Optional[str] = None) -> UserProfile:
    print("\n=== 用户画像采集 ===")
    if user_id_default:
        user_id = _prompt_text(f"用户ID（回车使用 {user_id_default}）: ", required=False, default=user_id_default)
    else:
        user_id = _prompt_text("用户ID（如 u001）: ")
    name = _prompt_text("姓名: ", required=False, default="")
    gender = _prompt_text("性别（男/女）: ")
    age = _prompt_int("年龄: ", 10, 100)
    height_cm = float(_prompt_int("身高cm: ", 100, 250))
    weight_kg = float(_prompt_int("体重kg: ", 20, 300))
    activity_level = _prompt_text("活动水平（久坐/轻活动/中等活动/高活动/非常高活动）: ")
    goal = _prompt_text("目标（减脂/维持/塑形）: ")
    budget_level = _prompt_text("预算（低/中/高）: ", required=False, default="中")

    target_weight = _prompt_float_optional("目标体重kg（可留空）: ")
    waist = _prompt_float_optional("腰围cm（可留空）: ")
    hip = _prompt_float_optional("臀围cm（可留空）: ")
    shoulder = _prompt_float_optional("肩围cm（可留空）: ")
    thigh = _prompt_float_optional("大腿围cm（可留空）: ")
    calf = _prompt_float_optional("小腿围cm（可留空）: ")

    prefs_raw = _prompt_text("饮食偏好（逗号分隔，可留空）: ", required=False, default="")
    restrictions_raw = _prompt_text("饮食限制（逗号分隔，可留空）: ", required=False, default="")
    diet_preferences = [x.strip() for x in prefs_raw.split(",") if x.strip()]
    food_restrictions = [x.strip() for x in restrictions_raw.split(",") if x.strip()]

    return UserProfile(
        user_id=user_id,
        name=name,
        gender=gender,
        age=age,
        height_cm=height_cm,
        weight_kg=weight_kg,
        waist_cm=waist,
        hip_cm=hip,
        shoulder_cm=shoulder,
        thigh_cm=thigh,
        calf_cm=calf,
        activity_level=activity_level,
        goal=goal,
        target_weight_kg=target_weight,
        diet_preferences=diet_preferences,
        food_restrictions=food_restrictions,
        budget_level=budget_level,
    )


def _load_or_collect_profile(memory_store: UserMemoryStore) -> UserProfile:
    print("\n=== 画像读取策略 ===")
    reuse = _prompt_text("是否优先读取历史画像？(y/n，默认 y): ", required=False, default="y").strip().lower()
    if reuse in {"", "y", "yes", "是"}:
        user_id = _prompt_text("请输入用户ID: ")
        loaded = memory_store.load_profile(user_id)
        if loaded is not None:
            print(f"已加载用户 {user_id} 的历史画像。")
            weight_text = _prompt_text(
                f"今日体重kg（回车沿用 {loaded.weight_kg}）: ",
                required=False,
                default="",
            )
            if weight_text:
                try:
                    loaded.weight_kg = float(weight_text)
                except ValueError:
                    print("体重格式错误，已沿用历史体重。")
            return loaded
        print(f"未找到用户 {user_id} 的历史画像，将进入新建流程。")
        return _collect_profile(user_id_default=user_id)

    return _collect_profile()


def _build_health_interpretation(health: Dict[str, Any]) -> List[str]:
    bmi_info = health["bmi"]
    target = health["daily_calorie_target"]
    tdee = float(health["tdee"])
    rec = int((int(target["calorie_min"]) + int(target["calorie_max"])) / 2)
    gap = int(tdee - rec)
    body_shape_summary = health.get("body_shape", {}).get("summary", "")

    lines = [
        f"当前 BMI 为 {bmi_info['bmi']}（{bmi_info['category']}），{bmi_info['explanation']}",
        f"基础代谢约 {health['bmr']} kcal，总消耗约 {health['tdee']} kcal。",
        (
            f"建议热量区间为 {target['calorie_min']}-{target['calorie_max']} kcal，"
            f"推荐值约 {rec} kcal，较 TDEE 约 {'低' if gap >= 0 else '高'} {abs(gap)} kcal。"
        ),
    ]
    if body_shape_summary:
        lines.append(f"体型解读：{body_shape_summary}")
    return lines


def _build_diet_interpretation(diet: Dict[str, Any]) -> List[str]:
    rec = int(diet["calorie_target_recommended"])
    total = int(diet["daily_total_calories"])
    diff = total - rec
    protein = float(diet["daily_total_protein_g"])
    carbs = float(diet["daily_total_carbs_g"])
    fat = float(diet["daily_total_fat_g"])
    macro_total = max(protein * 4 + carbs * 4 + fat * 9, 1.0)
    p_ratio = round((protein * 4 / macro_total) * 100)
    c_ratio = round((carbs * 4 / macro_total) * 100)
    f_ratio = round((fat * 9 / macro_total) * 100)

    lines = [
        (
            f"当日方案总热量 {total} kcal，"
            f"相对推荐值 {rec} kcal {'高' if diff > 0 else '低' if diff < 0 else '持平'} {abs(diff)} kcal。"
        ),
        f"宏量营养估算：蛋白质 {protein}g，碳水 {carbs}g，脂肪 {fat}g（约 {p_ratio}/{c_ratio}/{f_ratio}）。",
    ]
    if diet.get("notes"):
        lines.extend([f"执行提示：{note}" for note in diet["notes"][:3]])
    return lines


def _llm_health_interpretation(llm: Any, health: Dict[str, Any]) -> Optional[str]:
    messages = [
        {
            "role": "system",
            "content": (
                "你是健康管理助手。请基于给定结构化评估结果做用户可读解读。"
                "不要重新计算数字，不要医学诊断。输出 3 条要点，每条一行，前缀用 '- '。"
            ),
        },
        {
            "role": "user",
            "content": f"健康状态解读任务\n评估结果：{health}",
        },
    ]
    try:
        text = llm.invoke(messages)
    except Exception:
        return None
    if isinstance(text, str) and text.strip():
        return text.strip()
    return None


def _llm_diet_interpretation(llm: Any, diet: Dict[str, Any]) -> Optional[str]:
    messages = [
        {
            "role": "system",
            "content": (
                "你是饮食管理助手。请基于给定饮食计划做用户可读结构解读。"
                "不要新增食物或重算数值。输出 3 条要点，每条一行，前缀用 '- '。"
            ),
        },
        {
            "role": "user",
            "content": f"饮食结构解读任务\n饮食计划：{diet}",
        },
    ]
    try:
        text = llm.invoke(messages)
    except Exception:
        return None
    if isinstance(text, str) and text.strip():
        return text.strip()
    return None


def _print_result(result: Dict[str, Any], llm: Any) -> None:
    health = result["health_evaluation"]
    diet = result["diet_plan"]
    snapshot = result["memory_snapshot"]
    body_shape = health.get("body_shape", {})

    print("\n==============================")
    print("健康评估摘要")
    print("==============================")
    print(f"BMI: {health['bmi']['bmi']} ({health['bmi']['category']})")
    print(f"BMR: {health['bmr']} kcal")
    print(f"TDEE: {health['tdee']} kcal")
    print(
        "建议热量区间: "
        f"{health['daily_calorie_target']['calorie_min']} - {health['daily_calorie_target']['calorie_max']} kcal"
    )
    if body_shape:
        shape_type = body_shape.get("shape_type", "unknown")
        shape_reason = body_shape.get("shape_reason", "")
        print(f"体型判定: {shape_type}")
        if shape_reason:
            print(f"体型依据: {shape_reason}")
    weight_change = health.get("weight_change", {})
    if weight_change.get("summary"):
        print(f"体重变化: {weight_change['summary']}")
    print("\n健康状态解读")
    health_text = _llm_health_interpretation(llm, health)
    if health_text:
        print(health_text)
    else:
        for line in _build_health_interpretation(health):
            print(f"- {line}")

    print("\n健康报告")
    print(result["health_report"])

    print("\n==============================")
    print("饮食规划摘要")
    print("==============================")
    print(
        f"推荐热量: {diet['calorie_target_recommended']} kcal, "
        f"方案总热量: {diet['daily_total_calories']} kcal"
    )
    for meal_type, meal in diet["meals"].items():
        foods = [f["name"] for f in meal["selected_foods"]]
        print(f"- {meal_type}: {', '.join(foods) if foods else '无推荐'}")
    print("\n饮食结构解读")
    diet_text = _llm_diet_interpretation(llm, diet)
    if diet_text:
        print(diet_text)
    else:
        for line in _build_diet_interpretation(diet):
            print(f"- {line}")

    print("\n饮食报告")
    print(result["diet_report"])

    print("\n==============================")
    print("Memory 写入状态")
    print("==============================")
    weight_history = snapshot.get("weight_history", [])
    print(f"profile 已保存: {bool(snapshot.get('profile'))}")
    print(f"weight_history 条数: {len(weight_history)}")
    print(f"最近更新时间: {snapshot.get('updated_at')}")


def _prompt_meal_type(default: str = "snack") -> str:
    options = "早餐/午餐/晚餐/加餐"
    while True:
        raw = _prompt_text(f"请选择餐次（{options}，默认 加餐）: ", required=False, default=default)
        try:
            return normalize_meal_type(raw)
        except ValueError:
            print("餐次格式错误，请输入 早餐、午餐、晚餐、加餐，或 breakfast/lunch/dinner/snack。")


def _run_food_photo_flow(
    image_path: str,
    memory_store: UserMemoryStore,
    user_id: str,
    demo_mode: bool,
    meal_type: str,
) -> None:
    recognizer = FoodVisionRecognizer(demo_mode=demo_mode)
    pipeline = FoodPhotoAgentPipeline(vision_recognizer=recognizer, memory_store=memory_store)
    try:
        result = pipeline.run(image_path=image_path, user_id=user_id, meal_type=meal_type, save_to_memory=True)
    except ValueError as exc:
        print("\n==============================")
        print("图片识别与热量估算")
        print("==============================")
        print(f"估算失败: {exc}")
        if "suggestions:" in str(exc):
            suggestions = str(exc).split("suggestions:", 1)[1].strip()
            print(f"你可以尝试这些候选食物名: {suggestions}")
        return

    print("\n==============================")
    print("图片识别与热量估算")
    print("==============================")
    print(f"图片路径: {result.image_path}")
    print(f"餐次: {result.meal_type_label}")
    print(f"识别食物: {result.recognition['food_name']}")
    print(f"份量标签: {result.recognition['portion_label']}")
    print(f"识别置信度: {round(float(result.recognition.get('confidence', 0.0)) * 100, 1)}%")
    print(
        "估算结果: "
        f"{result.estimate['estimated_kcal']} kcal, "
        f"蛋白质 {result.estimate['estimated_protein_g']}g, "
        f"碳水 {result.estimate['estimated_carbs_g']}g, "
        f"脂肪 {result.estimate['estimated_fat_g']}g"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="健康评估与饮食规划 CLI")
    parser.add_argument("--demo", action="store_true", help="使用内置 DummyLLM，不请求真实模型")
    parser.add_argument("--image", type=str, default="", help="食物图片路径：执行图片识别与热量估算模式")
    parser.add_argument("--user-id", type=str, default="", help="图片识别模式下用于写入 memory 的用户ID")
    parser.add_argument(
        "--meal-type",
        type=str,
        default="",
        help="图片饮食记录餐次：breakfast/lunch/dinner/snack 或 早餐/午餐/晚餐/加餐",
    )
    args = parser.parse_args()

    llm = _build_llm(demo_mode=args.demo)
    memory_store = UserMemoryStore()

    if args.image:
        uid = args.user_id or _prompt_text("请输入用于保存记录的用户ID: ")
        try:
            meal_type = normalize_meal_type(args.meal_type) if args.meal_type else _prompt_meal_type()
        except ValueError as exc:
            print(f"餐次参数错误: {exc}")
            return
        _run_food_photo_flow(
            image_path=args.image,
            memory_store=memory_store,
            user_id=uid,
            demo_mode=args.demo,
            meal_type=meal_type,
        )
        return

    pipeline = HealthDietLangGraphPipeline(llm=llm, memory_store=memory_store)

    profile = _load_or_collect_profile(memory_store)
    result = pipeline.run(profile=profile, user_id=profile.user_id)

    output = {
        "user_id": result.user_id,
        "health_evaluation": result.health["evaluation_result"],
        "health_report": result.health["report"],
        "diet_plan": result.diet["diet_plan"],
        "diet_report": result.diet["report"],
        "memory_snapshot": result.memory_snapshot,
    }
    _print_result(output, llm=llm)


if __name__ == "__main__":
    main()
