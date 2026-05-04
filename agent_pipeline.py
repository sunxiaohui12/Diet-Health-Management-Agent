from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional

from .diet_planner_report import DietReportGenerator
from .memory import UserMemoryStore
from .metrics_report import HealthReportGenerator
from .profile import UserProfile


@dataclass
class PipelineResult:
    user_id: str
    health: Dict[str, Any]
    diet: Dict[str, Any]
    memory_snapshot: Dict[str, Any]


class HealthDietAgentPipeline:
    """
    打通完整主线：
    用户画像 -> 健康评估 -> 健康报告 -> 饮食规划 -> 饮食报告 -> memory
    """

    def __init__(self, llm: Any, memory_store: Optional[UserMemoryStore] = None) -> None:
        self.llm = llm
        self.memory_store = memory_store or UserMemoryStore()
        self.health_report_generator = HealthReportGenerator(llm=llm)
        self.diet_report_generator = DietReportGenerator(llm=llm)

    def run(
        self,
        profile: UserProfile,
        user_id: Optional[str] = None,
        record_weight: bool = True,
        weight_record_date: Optional[str] = None,
        llm_kwargs: Optional[Dict[str, Any]] = None,
    ) -> PipelineResult:
        llm_kwargs = llm_kwargs or {}
        uid = user_id or profile.user_id
        if not uid:
            raise ValueError("user_id is required")

        profile.user_id = uid
        profile.validate()

        # 1) 保存/同步用户画像（结构化状态 + semantic memory）
        self.memory_store.save_profile(uid, profile)
        self.memory_store.sync_profile_to_semantic_memory(profile)

        # 2) 体重写入历史（weight history）
        if record_weight:
            record_date = weight_record_date or datetime.utcnow().date().isoformat()
            self.memory_store.save_weight_record(uid, profile.weight_kg, record_date=record_date, add_episode=True)

        # 3) 健康评估 + 健康报告 + episodic memory
        health_data = self.health_report_generator.generate_report_with_data(profile, **llm_kwargs)
        self.memory_store.save_health_evaluation_episode(
            user_id=uid,
            profile=profile,
            evaluation_result=health_data["evaluation_result"],
            report=health_data["report"],
        )

        # 4) 饮食规划 + 饮食报告 + episodic memory
        diet_data = self.diet_report_generator.generate_report_with_data(profile, **llm_kwargs)
        self.memory_store.save_diet_plan_episode(
            user_id=uid,
            profile=profile,
            diet_plan=diet_data["diet_plan"],
            report=diet_data["report"],
        )

        snapshot = self.memory_store.get_user_snapshot(uid)
        return PipelineResult(
            user_id=uid,
            health=health_data,
            diet=diet_data,
            memory_snapshot=snapshot,
        )
