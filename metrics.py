from __future__ import annotations

from typing import Any, Dict

from .profile import UserProfile


ACTIVITY_FACTORS: Dict[str, float] = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "active": 1.725,
    "very_active": 1.9,
}


def normalize_gender(gender: str) -> str:
    """标准化性别字段，兼容中英文输入。"""
    g = gender.strip().lower()
    mapping = {
        "male": "male",
        "man": "male",
        "m": "male",
        "男": "male",
        "female": "female",
        "woman": "female",
        "f": "female",
        "女": "female",
        "other": "other",
        "其他": "other",
    }
    return mapping.get(g, g)


def normalize_goal(goal: str) -> str:
    """标准化目标字段，统一为 UserProfile 中使用的枚举。"""
    g = goal.strip().lower()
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
    return mapping.get(g, g)


def normalize_activity_level(activity_level: str) -> str:
    """标准化活动水平字段。"""
    a = activity_level.strip().lower()
    mapping = {
        "久坐": "sedentary",
        "轻活动": "light",
        "中等活动": "moderate",
        "高活动": "active",
        "非常高活动": "very_active",
        "sedentary": "sedentary",
        "light": "light",
        "moderate": "moderate",
        "active": "active",
        "very_active": "very_active",
        "high": "active",
        "very_high": "very_active",
    }
    return mapping.get(a, a)


def calculate_bmi(height_cm: float, weight_kg: float) -> Dict[str, Any]:
    """
    计算 BMI，并给出基础分类与解释。
    这里采用更适合中国成人常用参考的分段：
    <18.5 偏瘦, 18.5-23.9 正常, 24-27.9 超重, >=28 肥胖
    """
    if height_cm <= 0:
        raise ValueError("height_cm must be positive")
    if weight_kg <= 0:
        raise ValueError("weight_kg must be positive")

    height_m = height_cm / 100.0
    bmi = weight_kg / (height_m ** 2)

    if bmi < 18.5:
        category = "偏瘦"
        explanation = "建议优先保证总热量与蛋白质摄入，关注体能、恢复和肌肉量提升。"
    elif bmi < 24:
        category = "正常"
        explanation = "体重范围总体较理想，可根据目标进行轻微热量调整。"
    elif bmi < 28:
        category = "超重"
        explanation = "建议采用温和热量缺口，并结合规律活动，优先减脂保肌。"
    else:
        category = "肥胖"
        explanation = "建议控制总热量摄入，并逐步建立稳定的运动与作息习惯。"

    return {
        "bmi": round(bmi, 1),
        "category": category,
        "explanation": explanation,
    }


def calculate_bmr(gender: str, age: int, height_cm: float, weight_kg: float) -> float:
    """
    计算基础代谢率（BMR）。
    使用 Mifflin-St Jeor 公式。
    """
    normalized_gender = normalize_gender(gender)

    if age <= 0:
        raise ValueError("age must be positive")
    if height_cm <= 0:
        raise ValueError("height_cm must be positive")
    if weight_kg <= 0:
        raise ValueError("weight_kg must be positive")

    if normalized_gender == "male":
        return 10 * weight_kg + 6.25 * height_cm - 5 * age + 5
    if normalized_gender == "female":
        return 10 * weight_kg + 6.25 * height_cm - 5 * age - 161

    raise ValueError("Unsupported gender for BMR calculation. Use male/female or 男/女.")


def calculate_tdee(bmr: float, activity_level: str) -> float:
    """
    计算总日消耗热量（TDEE）。
    """
    if bmr <= 0:
        raise ValueError("bmr must be positive")

    normalized_activity = normalize_activity_level(activity_level)
    factor = ACTIVITY_FACTORS.get(normalized_activity)
    if factor is None:
        raise ValueError(f"Unsupported activity level: {activity_level}")

    return bmr * factor


def generate_calorie_target(tdee: float, goal: str) -> Dict[str, int]:
    """
    根据目标生成建议热量区间。
    - fat_loss: 轻中度热量缺口
    - body_recomp: 接近维持，给少量浮动
    - maintain: 维持热量
    未知 goal 会自动回退到 maintain。
    """
    if tdee <= 0:
        raise ValueError("tdee must be positive")

    normalized_goal = normalize_goal(goal)

    if normalized_goal == "fat_loss":
        lower = int(tdee - 500)
        upper = int(tdee - 300)
    elif normalized_goal == "body_recomp":
        lower = int(tdee - 150)
        upper = int(tdee + 150)
    else:
        normalized_goal = "maintain"
        lower = int(tdee - 100)
        upper = int(tdee + 100)

    lower = max(lower, 1200)
    upper = max(upper, lower)

    return {
        "goal_type": normalized_goal,
        "calorie_min": lower,
        "calorie_max": upper,
    }


def analyze_body_shape(profile: UserProfile) -> Dict[str, Any]:
    """
    基于 BMI、腰臀比、肩臀比做粗粒度体型分析。
    这是生活方式建议层面的判断，不是医学诊断。
    """
    bmi_info = calculate_bmi(profile.height_cm, profile.weight_kg)
    analysis_parts = [f"BMI 显示当前体重状态为：{bmi_info['category']}。"]

    metrics: Dict[str, float] = {}
    shape_type = "unknown"
    shape_reason = "围度信息不足，暂无法明确体型标签。"
    whr_value = None
    shoulder_hip_value = None

    if profile.waist_cm is not None and profile.hip_cm is not None and profile.hip_cm > 0:
        whr = profile.waist_cm / profile.hip_cm
        whr_value = whr
        metrics["waist_hip_ratio"] = round(whr, 2)

        gender = normalize_gender(profile.gender)
        apple_threshold = 0.9 if gender == "male" else 0.85

        if whr >= apple_threshold:
            analysis_parts.append(
                f"腰臀比约为 {whr:.2f}，脂肪可能更集中在腰腹区域，整体更接近苹果型特征。"
            )
        else:
            analysis_parts.append(
                f"腰臀比约为 {whr:.2f}，腰线相对更明显，下半身比例更突出，整体更接近梨形或匀称特征。"
            )

    if profile.shoulder_cm is not None and profile.hip_cm is not None and profile.hip_cm > 0:
        shoulder_hip_ratio = profile.shoulder_cm / profile.hip_cm
        shoulder_hip_value = shoulder_hip_ratio
        metrics["shoulder_hip_ratio"] = round(shoulder_hip_ratio, 2)

        if shoulder_hip_ratio >= 1.05:
            analysis_parts.append(
                f"肩臀比约为 {shoulder_hip_ratio:.2f}，上身相对更宽，穿搭上可重点关注纵向线条与比例平衡。"
            )
        elif shoulder_hip_ratio <= 0.95:
            analysis_parts.append(
                f"肩臀比约为 {shoulder_hip_ratio:.2f}，下身相对更宽，穿搭上可适当增强上半身存在感。"
            )
        else:
            analysis_parts.append(
                f"肩臀比约为 {shoulder_hip_ratio:.2f}，整体肩臀比例相对均衡。"
            )

    if len(analysis_parts) == 1:
        analysis_parts.append("目前围度数据较少，体型判断主要基于 BMI，建议后续补充腰围、臀围和肩围以提高分析质量。")

    if whr_value is not None and shoulder_hip_value is not None:
        if whr_value >= 0.9:
            shape_type = "apple_shape"
            shape_reason = "腰臀比偏高，脂肪分布更偏向腰腹。"
        elif shoulder_hip_value >= 1.05:
            shape_type = "inverted_triangle"
            shape_reason = "肩臀比偏高，上半身相对更宽。"
        elif shoulder_hip_value <= 0.95 and whr_value < 0.85:
            shape_type = "pear_shape"
            shape_reason = "腰臀比较低且肩臀比较低，下半身相对更突出。"
        else:
            shape_type = "h_shape"
            shape_reason = "肩臀与腰臀比例相对居中，整体轮廓更接近 H 型。"
    elif whr_value is not None:
        if whr_value >= 0.9:
            shape_type = "apple_shape"
            shape_reason = "腰臀比偏高，暂按苹果型倾向判断。"
        elif whr_value < 0.85:
            shape_type = "pear_shape"
            shape_reason = "腰臀比较低，暂按梨形倾向判断。"
        else:
            shape_type = "h_shape"
            shape_reason = "腰臀比处于中间区间，暂按 H 型倾向判断。"

    return {
        "shape_type": shape_type,
        "shape_reason": shape_reason,
        "summary": " ".join(analysis_parts),
        "metrics": metrics,
    }


def evaluate_profile(profile: UserProfile) -> Dict[str, Any]:
    """
    对用户画像做完整健康基础评估。
    输出可直接作为 Agent 的 tool result 或 prompt context。
    """
    profile.validate()

    bmi_info = calculate_bmi(profile.height_cm, profile.weight_kg)
    bmr = calculate_bmr(profile.gender, profile.age, profile.height_cm, profile.weight_kg)
    tdee = calculate_tdee(bmr, profile.activity_level)
    calorie_target = generate_calorie_target(tdee, profile.goal)
    body_shape = analyze_body_shape(profile)

    return {
        "basic_profile": {
            "user_id": profile.user_id,
            "name": profile.name,
            "gender": profile.gender,
            "age": profile.age,
            "height_cm": profile.height_cm,
            "weight_kg": profile.weight_kg,
            "activity_level": profile.activity_level,
            "goal": profile.goal,
            "target_weight_kg": profile.target_weight_kg,
        },
        "bmi": bmi_info,
        "bmr": round(bmr, 1),
        "tdee": round(tdee, 1),
        "daily_calorie_target": calorie_target,
        "body_shape": body_shape,
    }
