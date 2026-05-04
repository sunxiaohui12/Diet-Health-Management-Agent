from __future__ import annotations

from typing import Any, Dict, Optional

from .profile import UserProfile
from .metrics import evaluate_profile


HEALTH_REPORT_SYSTEM_PROMPT = """
你是一名健康生活方式管理助手，擅长根据用户的基础身体数据和计算结果，
生成清晰、友好、可执行的健康评估报告。

你的任务：
1. 基于给定的用户画像和工具计算结果，生成自然语言报告；
2. 所有数值必须以输入结果为准，不要自行修改或重新计算；
3. 重点给出生活方式建议、减脂/维持/塑形方向建议；
4. 如果评估结果中包含体重变化信息，必须明确说明本次体重相对上次记录的变化，并给出温和解读；
5. 不要进行疾病诊断，不要声称替代医生或营养师；
6. 风格要专业但不生硬，适合普通用户阅读。

输出时请使用以下结构：
1. 用户概况总结
2. 身体指标解读
3. 体型与身材特征分析
4. 热量与目标建议
5. 接下来最值得优先执行的 3 条建议

要求：
- 语言简洁、自然
- 不夸大风险，不制造焦虑
- 建议要尽量具体
"""


def build_health_report_prompt(profile: UserProfile, evaluation_result: Dict[str, Any]) -> str:
    return f"""
请基于以下用户画像和健康评估结果，生成一份自然语言健康评估报告。

【用户画像】
{profile.to_dict()}

【工具评估结果】
{evaluation_result}

请注意：
- 所有数值必须严格以工具评估结果为准；
- 不要自行重新计算；
- 不要输出医学诊断；
- 给出具体、温和、可执行的建议；
- 用户的目标、活动水平、围度特征都应纳入分析。
- 如果有 weight_change 字段，请把体重变化作为当前状态变化重点之一，不要忽略。
"""


class HealthReportGenerator:
    """
    一个轻量级健康报告生成器：
    UserProfile -> evaluate_profile -> LLM -> 自然语言报告
    """

    def __init__(self, llm: Any):
        self.llm = llm

    @staticmethod
    def _attach_extra_context(evaluation_result: Dict[str, Any], extra_context: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if not extra_context:
            return evaluation_result
        enriched = dict(evaluation_result)
        for key, value in extra_context.items():
            if value:
                enriched[key] = value
        return enriched

    def generate_report(
        self,
        profile: UserProfile,
        extra_context: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> str:
        # 1. 先做结构化评估
        evaluation_result = self._attach_extra_context(evaluate_profile(profile), extra_context)

        # 2. 组织 prompt
        user_prompt = build_health_report_prompt(profile, evaluation_result)

        messages = [
            {"role": "system", "content": HEALTH_REPORT_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]

        # 3. 交给 LLM 生成自然语言报告
        report = self.llm.invoke(messages, **kwargs)

        return report

    def generate_report_with_data(
        self,
        profile: UserProfile,
        extra_context: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """
        如果你后面前端既想展示原始结构化结果，又想展示自然语言报告，
        可以用这个方法。
        """
        evaluation_result = self._attach_extra_context(evaluate_profile(profile), extra_context)
        user_prompt = build_health_report_prompt(profile, evaluation_result)

        messages = [
            {"role": "system", "content": HEALTH_REPORT_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]

        report = self.llm.invoke(messages, **kwargs)

        return {
            "profile": profile.to_dict(),
            "evaluation_result": evaluation_result,
            "report": report,
        }