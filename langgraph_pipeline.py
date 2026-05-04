from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional, TypedDict

from .agent_pipeline import PipelineResult
from .diet_planner_report import DietReportGenerator
from .memory import UserMemoryStore
from .metrics_report import HealthReportGenerator
from .profile import UserProfile


class DietGraphState(TypedDict, total=False):
    profile: UserProfile
    user_id: str
    record_weight: bool
    weight_record_date: Optional[str]
    llm_kwargs: Dict[str, Any]
    weight_change: Dict[str, Any]
    health: Dict[str, Any]
    diet: Dict[str, Any]
    memory_snapshot: Dict[str, Any]


@dataclass
class LangGraphPipelineResult(PipelineResult):
    """
    Result object kept compatible with PipelineResult while marking the graph runner.
    """

    graph_name: str = "health_diet_langgraph"


def _stringify_report_payload(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Some LLM clients return response objects instead of plain strings. Normalize only
    the report field so memory JSON writes and downstream displays stay predictable.
    """
    normalized = dict(data)
    if "report" in normalized and not isinstance(normalized["report"], str):
        normalized["report"] = str(normalized["report"])
    return normalized


def _build_weight_change_context(
    profile: UserProfile,
    previous_snapshot: Dict[str, Any],
    record_date: str,
) -> Dict[str, Any]:
    history = previous_snapshot.get("weight_history", [])
    previous_record = history[-1] if history else None
    current_weight = round(float(profile.weight_kg), 2)
    target_weight = profile.target_weight_kg

    context: Dict[str, Any] = {
        "record_date": record_date,
        "current_weight_kg": current_weight,
        "target_weight_kg": round(float(target_weight), 2) if target_weight is not None else None,
    }

    if not previous_record:
        context.update(
            {
                "status": "first_record",
                "direction": "unknown",
                "previous_weight_kg": None,
                "change_kg": None,
                "summary": f"本次记录体重 {current_weight} kg，暂无历史记录可比较。",
            }
        )
        return context

    previous_weight = round(float(previous_record["weight_kg"]), 2)
    change = round(current_weight - previous_weight, 2)
    if change > 0:
        direction = "increase"
        direction_text = "上升"
    elif change < 0:
        direction = "decrease"
        direction_text = "下降"
    else:
        direction = "stable"
        direction_text = "持平"

    context.update(
        {
            "status": "compared_with_previous",
            "direction": direction,
            "previous_record_date": previous_record.get("date"),
            "previous_weight_kg": previous_weight,
            "change_kg": change,
            "summary": (
                f"本次记录体重 {current_weight} kg，较上次"
                f"（{previous_record.get('date')}，{previous_weight} kg）"
                f"{direction_text} {abs(change)} kg。"
            ),
        }
    )
    return context


class HealthDietLangGraphPipeline:
    """
    LangGraph version of the existing health-diet pipeline.

    Flow:
    profile -> save profile/weight -> health report -> diet report -> memory snapshot

    The business logic still comes from the existing modules. LangGraph is used only
    as the orchestration layer, so this can run next to HealthDietAgentPipeline.
    """

    def __init__(self, llm: Any, memory_store: Optional[UserMemoryStore] = None) -> None:
        self.llm = llm
        self.memory_store = memory_store or UserMemoryStore()
        self.health_report_generator = HealthReportGenerator(llm=llm)
        self.diet_report_generator = DietReportGenerator(llm=llm)
        self.graph = self._build_graph()

    def _build_graph(self) -> Any:
        try:
            from langgraph.graph import END, StateGraph
        except ImportError as exc:
            raise ImportError(
                "langgraph is required for HealthDietLangGraphPipeline. "
                "Install it in the active environment with: pip install langgraph"
            ) from exc

        workflow = StateGraph(DietGraphState)
        workflow.add_node("prepare_user", self._prepare_user)
        workflow.add_node("generate_health_report", self._generate_health_report)
        workflow.add_node("generate_diet_report", self._generate_diet_report)
        workflow.add_node("load_memory_snapshot", self._load_memory_snapshot)

        workflow.set_entry_point("prepare_user")
        workflow.add_edge("prepare_user", "generate_health_report")
        workflow.add_edge("generate_health_report", "generate_diet_report")
        workflow.add_edge("generate_diet_report", "load_memory_snapshot")
        workflow.add_edge("load_memory_snapshot", END)
        return workflow.compile()

    def _prepare_user(self, state: DietGraphState) -> Dict[str, Any]:
        profile = state["profile"]
        uid = state.get("user_id") or profile.user_id
        if not uid:
            raise ValueError("user_id is required")

        profile.user_id = uid
        profile.validate()
        record_weight = state.get("record_weight", True)
        record_date = state.get("weight_record_date") or datetime.utcnow().date().isoformat()
        previous_snapshot = self.memory_store.get_user_snapshot(uid)
        weight_change: Dict[str, Any] = {}

        if record_weight:
            weight_change = _build_weight_change_context(profile, previous_snapshot, record_date)
            self.memory_store.save_weight_record(uid, profile.weight_kg, record_date=record_date, add_episode=True)

        self.memory_store.save_profile(uid, profile)
        self.memory_store.sync_profile_to_semantic_memory(profile)

        return {"profile": profile, "user_id": uid, "weight_change": weight_change}

    def _generate_health_report(self, state: DietGraphState) -> Dict[str, Any]:
        profile = state["profile"]
        uid = state["user_id"]
        llm_kwargs = state.get("llm_kwargs", {})
        health_data = _stringify_report_payload(
            self.health_report_generator.generate_report_with_data(
                profile,
                extra_context={"weight_change": state.get("weight_change", {})},
                **llm_kwargs,
            )
        )
        self.memory_store.save_health_evaluation_episode(
            user_id=uid,
            profile=profile,
            evaluation_result=health_data["evaluation_result"],
            report=health_data["report"],
        )
        return {"health": health_data}

    def _generate_diet_report(self, state: DietGraphState) -> Dict[str, Any]:
        profile = state["profile"]
        uid = state["user_id"]
        llm_kwargs = state.get("llm_kwargs", {})
        diet_data = _stringify_report_payload(
            self.diet_report_generator.generate_report_with_data(profile, **llm_kwargs)
        )
        self.memory_store.save_diet_plan_episode(
            user_id=uid,
            profile=profile,
            diet_plan=diet_data["diet_plan"],
            report=diet_data["report"],
        )
        return {"diet": diet_data}

    def _load_memory_snapshot(self, state: DietGraphState) -> Dict[str, Any]:
        return {"memory_snapshot": self.memory_store.get_user_snapshot(state["user_id"])}

    def run(
        self,
        profile: UserProfile,
        user_id: Optional[str] = None,
        record_weight: bool = True,
        weight_record_date: Optional[str] = None,
        llm_kwargs: Optional[Dict[str, Any]] = None,
    ) -> LangGraphPipelineResult:
        initial_state: DietGraphState = {
            "profile": profile,
            "user_id": user_id or profile.user_id,
            "record_weight": record_weight,
            "weight_record_date": weight_record_date,
            "llm_kwargs": llm_kwargs or {},
        }
        final_state = self.graph.invoke(initial_state)
        return LangGraphPipelineResult(
            user_id=final_state["user_id"],
            health=final_state["health"],
            diet=final_state["diet"],
            memory_snapshot=final_state["memory_snapshot"],
        )
