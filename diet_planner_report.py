from __future__ import annotations

from typing import Any, Dict

from .profile import UserProfile
from .diet_planner import create_daily_diet_plan, diet_plan_to_dict


DIET_REPORT_SYSTEM_PROMPT = """
你是一名健康饮食管理助手，擅长根据用户画像和结构化饮食规划结果，
生成自然、友好、可执行的一日饮食建议。

你的任务：
1. 基于给定的用户画像和饮食规划结果，生成一份清晰的自然语言饮食建议；
2. 所有热量、餐次、食物安排必须以输入结果为准，不要自行修改或重新计算；
3. 要结合用户的目标、饮食偏好、饮食限制和预算水平进行解释；
4. 不要进行医疗诊断，不要夸大效果；
5. 风格应专业但易懂，适合普通用户阅读。

输出时请使用以下结构：
1. 今日饮食目标总结
2. 三餐与加餐建议
3. 为什么这样安排
4. 可替换食物建议
5. 今日执行提醒

要求：
- 语言自然、清晰
- 建议尽量具体
- 不要输出“你必须”“绝对不能”这类过强措辞
- 不要重新发明新的餐次或改写已有食物方案
"""


def build_diet_report_prompt(profile: UserProfile, diet_plan: Dict[str, Any]) -> str:
    return f"""
请基于以下用户画像和饮食规划结果，生成一份自然语言饮食建议报告。

【用户画像】
{profile.to_dict()}

【饮食规划结果】
{diet_plan}

请注意：
- 所有数值、食物和餐次必须严格以饮食规划结果为准；
- 不要自行重新计算；
- 不要给出医疗诊断；
- 要结合用户的目标、偏好、限制和预算进行解释；
- 要让用户知道“为什么这么安排”以及“今天怎么执行更轻松”。
"""


class DietReportGenerator:
    """
    轻量级饮食建议报告生成器：
    UserProfile -> create_daily_diet_plan -> LLM -> 自然语言饮食建议
    """

    def __init__(self, llm: Any):
        self.llm = llm

    def generate_report(self, profile: UserProfile, **kwargs: Any) -> str:
        diet_plan = create_daily_diet_plan(profile)
        diet_plan_dict = diet_plan_to_dict(diet_plan)

        user_prompt = build_diet_report_prompt(profile, diet_plan_dict)

        messages = [
            {"role": "system", "content": DIET_REPORT_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]

        report = self.llm.invoke(messages, **kwargs)
        return report

    def generate_report_with_data(self, profile: UserProfile, **kwargs: Any) -> Dict[str, Any]:
        diet_plan = create_daily_diet_plan(profile)
        diet_plan_dict = diet_plan_to_dict(diet_plan)

        user_prompt = build_diet_report_prompt(profile, diet_plan_dict)

        messages = [
            {"role": "system", "content": DIET_REPORT_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]

        report = self.llm.invoke(messages, **kwargs)

        return {
            "profile": profile.to_dict(),
            "diet_plan": diet_plan_dict,
            "report": report,
        }