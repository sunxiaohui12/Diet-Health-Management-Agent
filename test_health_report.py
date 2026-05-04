from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = PROJECT_ROOT / ".env"


def _load_project_env() -> None:
    """
    优先用 python-dotenv；若环境未安装则用轻量兜底解析。
    """
    if not ENV_PATH.exists():
        return
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(ENV_PATH, override=False)
        return
    except Exception:
        pass

    with ENV_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


_load_project_env()

from hello_agents import HelloAgentsLLM

from .profile import UserProfile
from .metrics_report import HealthReportGenerator
from .diet_planner_report import DietReportGenerator


def build_sample_profile() -> UserProfile:
    """
    构造一个测试用用户画像。
    你后面可以替换成不同用户样例来测试报告效果。
    """
    profile = UserProfile(
        user_id="u001",
        name="小雨",
        gender="女",
        age=24,
        height_cm=165,
        weight_kg=60,
        waist_cm=72,
        hip_cm=95,
        shoulder_cm=92,
        thigh_cm=54,
        calf_cm=34,
        activity_level="中等活动",
        goal="减脂",
        target_weight_kg=55,
        diet_preferences=["高蛋白", "少油", "中餐"],
        food_restrictions=["不吃牛肉"],
        budget_level="中",
        recent_weight_history=[
            {"date": "2026-04-14", "weight_kg": 61.2},
            {"date": "2026-04-17", "weight_kg": 60.6},
            {"date": "2026-04-20", "weight_kg": 60.0},
        ],
    )
    profile.validate()
    return profile


def main() -> None:
    print("=== 初始化 LLM ===")
    llm = HelloAgentsLLM(
        provider="deepseek",
        model=os.getenv("LLM_MODEL_ID"),
        api_key=os.getenv("LLM_API_KEY"),
        base_url=os.getenv("LLM_BASE_URL"),
    )

    # print("=== 初始化健康报告生成器 ===")
    # report_generator = HealthReportGenerator(llm=llm)

    print("=== 构造测试用户画像 ===")
    profile = build_sample_profile()
    print("用户画像：")
    print(profile.to_dict())

    # print("\n=== 生成自然语言健康评估报告 ===")
    # report = report_generator.generate_report(profile)
    # print(report)

    # print("\n=== 生成带结构化评估结果的完整输出 ===")
    # result = report_generator.generate_report_with_data(profile)

    # print("\n[结构化评估结果]")
    # print(result["evaluation_result"])

    # print("\n[自然语言报告]")
    # print(result["report"])
    print("\n=== 生成自然语言饮食建议报告 ===")
    report = DietReportGenerator(llm=llm).generate_report(profile)
    print(report)


if __name__ == "__main__":
    main()