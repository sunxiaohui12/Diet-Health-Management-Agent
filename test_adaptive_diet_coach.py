from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import date, timedelta
from typing import Any, Dict, List

from Diet_Manage.calorie_estimator import CalorieEstimator
from Diet_Manage.daily_summary import build_daily_nutrition_summary
from Diet_Manage.diet_feedback_engine import DietFeedbackEngine
from Diet_Manage.memory import UserMemoryStore
from Diet_Manage.profile import UserProfile
from Diet_Manage.strategy_adjuster import generate_strategy_adjustment


def _prepare_store(storage_path: str | None = None) -> tuple[UserMemoryStore, str]:
    if storage_path:
        parent = os.path.dirname(storage_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        if os.path.exists(storage_path):
            os.remove(storage_path)
        store = UserMemoryStore(storage_path=storage_path)
    else:
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        os.remove(path)
        store = UserMemoryStore(storage_path=path)
    user_id = "adaptive_test_user"

    profile = UserProfile(
        user_id=user_id,
        name="Test User",
        gender="女",
        age=26,
        height_cm=165,
        weight_kg=60,
        activity_level="中等活动",
        goal="减脂",
        budget_level="中",
    )
    store.save_profile(user_id, profile)

    # 近5天体重平台期
    start_day = date.today() - timedelta(days=4)
    for i, w in enumerate([60.0, 60.02, 59.99, 60.01, 60.0]):
        store.save_weight_record(
            user_id=user_id,
            weight_kg=w,
            record_date=(start_day + timedelta(days=i)).isoformat(),
            add_episode=False,
        )

    # 今日饮食计划
    store.add_memory(
        user_id=user_id,
        memory_type="episodic",
        content="diet plan generated",
        metadata={
            "event_type": "diet_plan",
            "diet_plan": {"calorie_target_recommended": 1700, "goal_type": "fat_loss"},
        },
    )

    # 今日3餐摄入（蛋白偏低）
    for kcal, protein in [(700, 18), (650, 16), (520, 14)]:
        store.add_memory(
            user_id=user_id,
            memory_type="episodic",
            content="meal logged",
            metadata={
                "event_type": "food_photo_estimation",
                "estimate": {
                    "estimated_kcal": kcal,
                    "estimated_protein_g": protein,
                    "estimated_carbs_g": 70,
                    "estimated_fat_g": 20,
                    "food_name": "测试食物",
                    "portion_label": "medium",
                },
            },
        )
    return store, user_id


def _strategy_events(memories: List[Dict]) -> List[Dict]:
    out = []
    for m in memories:
        metadata = m.get("metadata", {})
        if isinstance(metadata, dict) and metadata.get("event_type") == "strategy_adjustment":
            out.append(m)
    return out


def run_tests(storage_path: str | None = None) -> Dict[str, Any]:
    store, user_id = _prepare_store(storage_path=storage_path)
    today = date.today().isoformat()

    # 1) daily summary
    summary = build_daily_nutrition_summary(store, user_id=user_id, target_date=today)
    assert summary.target_calories == 1700, "target calories should be loaded from diet plan"
    assert summary.meals_logged == 3, "should aggregate 3 meals"

    # 2) strategy adjuster
    adjustment = generate_strategy_adjustment(store, user_id=user_id, target_date=today, daily_summary=summary)
    assert adjustment["adjusted_target_calories"] > 0, "adjusted target should be valid"
    assert "macro_ratio_suggested" in adjustment, "macro adjustment should exist"

    # 2.5) calorie estimator with rag context
    estimator = CalorieEstimator()
    estimate = estimator.estimate(food_name="鸡胸肉", portion_label="medium")
    estimate_dict = estimate.to_dict()
    assert "rag_hits" in estimate_dict, "calorie estimator should return rag hits"
    assert len(estimate_dict["rag_hits"]) > 0, "rag hits should not be empty for known food"

    # 3) diet feedback + strategy auto save
    engine = DietFeedbackEngine(memory_store=store)
    result_1 = engine.generate_daily_feedback(user_id=user_id, target_date=today, save_to_memory=True)
    assert result_1.get("strategy_memory_id"), "first call should write strategy memory"
    assert "strategy_adjustment" in result_1, "feedback should include strategy adjustment"
    assert "rag_advice" in result_1, "feedback should include rag advice"
    assert len(result_1["rag_advice"]) > 0, "rag advice should not be empty"

    # 同一天再次调用，应该去重，只保留最后一次
    result_2 = engine.generate_daily_feedback(user_id=user_id, target_date=today, save_to_memory=True)
    assert result_2.get("strategy_memory_id"), "second call should still write strategy memory"

    data = store._read()  # noqa: SLF001 - test introspection
    strategy_events = _strategy_events(data.get("memories", []))
    assert len(strategy_events) == 1, "same day should keep only last strategy_adjustment"
    assert strategy_events[0].get("memory_id") == result_2["strategy_memory_id"], "kept event should be latest one"

    output = {
        "daily_summary": {
            "target_calories": summary.target_calories,
            "actual_calories": summary.actual_calories,
            "meals_logged": summary.meals_logged,
        },
        "strategy_adjustment": result_2["strategy_adjustment"],
        "strategy_memory_id": result_2["strategy_memory_id"],
        "storage_path": str(store.storage_path),
    }
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Adaptive Diet Coach integration test CLI")
    parser.add_argument(
        "--storage-path",
        default="",
        help="Optional memory json path for this test run",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print result as JSON",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Only print essential output",
    )
    args = parser.parse_args()

    try:
        result = run_tests(
            storage_path=args.storage_path or None,
        )
    except AssertionError as exc:
        print(f"Test failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # pragma: no cover - defensive for CLI mode
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif not args.quiet:
        print("All adaptive diet coach tests passed.")
        print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
