from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from .profile import UserProfile

if TYPE_CHECKING:
    from .diet_planner import DietPlanResult


@dataclass
class MemoryEntry:
    memory_id: str
    user_id: str
    memory_type: str  # semantic / episodic
    content: str
    importance: float
    created_at: str
    updated_at: str
    metadata: Dict[str, Any]


class UserMemoryStore:
    """
    一个适合健康管理 Agent 的轻量 memory store：
    1. 保存用户 profile / weight history 等结构化状态
    2. 支持 semantic memory（长期稳定信息）
    3. 支持 episodic memory（事件型记忆）
    """

    def __init__(self, storage_path: Optional[str] = None) -> None:
        if storage_path is None:
            storage_path = str(Path(__file__).resolve().parent / "data" / "user_memory.json")

        self.storage_path = Path(storage_path)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

        if not self.storage_path.exists():
            self._write(
                {
                    "users": {},
                    "memories": [],
                }
            )

        self._weight_min = 20.0
        self._weight_max = 300.0

    # -----------------------------
    # 基础 IO
    # -----------------------------
    def _read(self) -> Dict[str, Any]:
        try:
            with self.storage_path.open("r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"users": {}, "memories": []}
            self._write(data)
            return data

    def _write(self, data: Dict[str, Any]) -> None:
        with self.storage_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @staticmethod
    def _now_iso() -> str:
        return datetime.utcnow().isoformat() + "Z"

    @staticmethod
    def _validate_iso_date(date_str: str) -> str:
        parsed = date.fromisoformat(date_str)
        return parsed.isoformat()

    # -----------------------------
    # 结构化状态：体重历史
    # -----------------------------
    def _normalize_weight_history(self, history: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        dedup_by_date: Dict[str, Dict[str, Any]] = {}

        for item in history:
            if not isinstance(item, dict):
                continue

            raw_date = item.get("date")
            raw_weight = item.get("weight_kg")
            if raw_date is None or raw_weight is None:
                continue

            try:
                normalized_date = self._validate_iso_date(str(raw_date))
                normalized_weight = round(float(raw_weight), 2)
            except (ValueError, TypeError):
                continue
            if not (self._weight_min <= normalized_weight <= self._weight_max):
                continue

            dedup_by_date[normalized_date] = {
                "date": normalized_date,
                "weight_kg": normalized_weight,
            }

        sorted_history = sorted(dedup_by_date.values(), key=lambda x: str(x["date"]))
        return sorted_history[-90:]

    # -----------------------------
    # 用户状态层：Profile
    # -----------------------------
    def save_profile(self, user_id: str, profile: UserProfile) -> None:
        """
        保存用户画像。
        这里把 profile 作为结构化状态源。
        """
        if profile.user_id and profile.user_id != user_id:
            raise ValueError("profile.user_id does not match user_id")
        if not profile.user_id:
            profile.user_id = user_id

        profile.touch()
        profile.validate()

        data = self._read()
        users = data.setdefault("users", {})
        users[user_id] = users.get(user_id, {})

        # 如果 store 里已经有 weight_history，则同步给 profile 最近历史
        existing_weight_history = self._normalize_weight_history(users[user_id].get("weight_history", []))
        if existing_weight_history:
            profile.recent_weight_history = existing_weight_history[-30:]

            # 同步最新体重到 profile.weight_kg
            latest_weight = existing_weight_history[-1]["weight_kg"]
            profile.weight_kg = float(latest_weight)

        # 覆盖结构化字段后再做一次时间戳刷新与校验，避免写入脏数据。
        profile.touch()
        profile.validate()

        users[user_id]["profile"] = profile.to_dict()
        users[user_id]["updated_at"] = self._now_iso()

        self._write(data)

    def load_profile(self, user_id: str) -> Optional[UserProfile]:
        data = self._read()
        user = data.get("users", {}).get(user_id, {})
        profile_data = user.get("profile")
        if not profile_data:
            return None

        # 读取时，也把独立 weight_history 同步到 profile
        weight_history = self._normalize_weight_history(user.get("weight_history", []))
        profile_data["recent_weight_history"] = weight_history[-30:]

        if weight_history:
            profile_data["weight_kg"] = float(weight_history[-1]["weight_kg"])

        return UserProfile.from_dict(profile_data)

    def get_user_snapshot(self, user_id: str) -> Dict[str, Any]:
        data = self._read()
        user = data.get("users", {}).get(user_id, {})

        return {
            "profile": user.get("profile"),
            "weight_history": self._normalize_weight_history(user.get("weight_history", [])),
            "updated_at": user.get("updated_at"),
        }

    # -----------------------------
    # 用户状态层：体重记录
    # -----------------------------
    def save_weight_record(
        self,
        user_id: str,
        weight_kg: float,
        record_date: Optional[str] = None,
        add_episode: bool = True,
    ) -> None:
        """
        保存体重记录，并同步更新 profile 当前体重。
        """
        if not (self._weight_min <= float(weight_kg) <= self._weight_max):
            raise ValueError("weight_kg out of reasonable range")

        target_date = record_date or datetime.utcnow().date().isoformat()
        normalized_date = self._validate_iso_date(target_date)

        data = self._read()
        users = data.setdefault("users", {})
        users[user_id] = users.get(user_id, {})

        history = users[user_id].get("weight_history", [])
        history.append(
            {
                "date": normalized_date,
                "weight_kg": round(float(weight_kg), 2),
            }
        )
        normalized_history = self._normalize_weight_history(history)
        users[user_id]["weight_history"] = normalized_history
        users[user_id]["updated_at"] = self._now_iso()

        # 同步更新 profile
        profile_data = users[user_id].get("profile")
        if profile_data:
            profile_data["weight_kg"] = round(float(weight_kg), 2)
            profile_data["recent_weight_history"] = normalized_history[-30:]
            profile_data["updated_at"] = self._now_iso()

        self._write(data)

        # 可选：同时记录到 episodic memory
        if add_episode:
            self.add_memory(
                user_id=user_id,
                memory_type="episodic",
                content=f"用户在 {normalized_date} 记录了体重 {round(float(weight_kg), 2)} kg。",
                importance=0.65,
                metadata={
                    "event_type": "weight_record",
                    "date": normalized_date,
                    "weight_kg": round(float(weight_kg), 2),
                },
            )

    def _normalize_diet_plan_payload(self, diet_plan: Dict[str, Any] | "DietPlanResult") -> Dict[str, Any]:
        if isinstance(diet_plan, dict):
            return diet_plan

        from .diet_planner import DietPlanResult, diet_plan_to_dict

        if isinstance(diet_plan, DietPlanResult):
            return diet_plan_to_dict(diet_plan)
        raise ValueError("diet_plan must be Dict[str, Any] or DietPlanResult")

    def save_diet_plan_episode(
        self,
        user_id: str,
        profile: UserProfile,
        diet_plan: Dict[str, Any] | "DietPlanResult",
        report: str,
        importance: float = 0.8,
    ) -> str:
        """
        保存一次饮食计划事件到 episodic memory。
        """
        if profile.user_id and profile.user_id != user_id:
            raise ValueError("profile.user_id does not match user_id")
        if not profile.user_id:
            profile.user_id = user_id

        diet_plan_dict = self._normalize_diet_plan_payload(diet_plan)
        goal_type = diet_plan_dict.get("goal_type", "")
        calorie_target = diet_plan_dict.get("calorie_target_recommended", 0)
        daily_total_calories = diet_plan_dict.get("daily_total_calories", 0)
        meals = diet_plan_dict.get("meals", {})
        meals = meals if isinstance(meals, dict) else {}
        report_text = report.strip() if isinstance(report, str) and report.strip() else "未生成自然语言饮食报告。"

        meal_names = []
        for meal_type, meal_info in meals.items():
            if not isinstance(meal_info, dict):
                continue
            selected_foods = meal_info.get("selected_foods", [])
            selected_foods = selected_foods if isinstance(selected_foods, list) else []
            food_names = [
                food.get("name", "")
                for food in selected_foods
                if isinstance(food, dict) and food.get("name")
            ]
            if food_names:
                meal_names.append(f"{meal_type}: {', '.join(food_names)}")

        meal_summary = "；".join(meal_names) if meal_names else "已生成基础餐次安排"

        summary = (
            f"用户生成了一次饮食计划。目标为 {goal_type}，"
            f"推荐热量约 {calorie_target} kcal，"
            f"当前方案总热量约 {daily_total_calories} kcal。"
            f"餐次安排包括：{meal_summary}。"
        )

        return self.add_memory(
            user_id=user_id,
            memory_type="episodic",
            content=summary,
            importance=importance,
            metadata={
                "event_type": "diet_plan",
                "profile_snapshot": profile.to_dict(),
                "diet_plan": diet_plan_dict,
                "report": report_text,
            },
        )

    def get_weight_history(self, user_id: str) -> List[Dict[str, Any]]:
        data = self._read()
        user = data.get("users", {}).get(user_id, {})
        return self._normalize_weight_history(user.get("weight_history", []))

    # -----------------------------
    # memory 层：新增记忆
    # -----------------------------
    def add_memory(
        self,
        user_id: str,
        memory_type: str,
        content: str,
        importance: float = 0.5,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        新增记忆。
        memory_type: semantic / episodic
        """
        if memory_type not in {"semantic", "episodic"}:
            raise ValueError("memory_type must be 'semantic' or 'episodic'")

        if not content.strip():
            raise ValueError("content must not be empty")

        now = self._now_iso()
        entry = MemoryEntry(
            memory_id=str(uuid.uuid4()),
            user_id=user_id,
            memory_type=memory_type,
            content=content.strip(),
            importance=max(0.0, min(float(importance), 1.0)),
            created_at=now,
            updated_at=now,
            metadata=metadata or {},
        )

        data = self._read()
        memories = data.setdefault("memories", [])
        memories.append(asdict(entry))
        self._write(data)

        return entry.memory_id

    # -----------------------------
    # semantic memory：更新/覆盖式保存
    # -----------------------------
    def upsert_semantic_memory(
        self,
        user_id: str,
        key: str,
        content: str,
        importance: float = 0.8,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        对 semantic memory 做“按 key 更新”。
        例如：
        - key = user_profile_summary
        - key = diet_preference
        - key = food_restriction
        """
        data = self._read()
        memories = data.setdefault("memories", [])

        now = self._now_iso()
        metadata = metadata or {}
        target_key = key.strip()

        for memory in memories:
            if (
                memory.get("user_id") == user_id
                and memory.get("memory_type") == "semantic"
                and memory.get("metadata", {}).get("key") == target_key
            ):
                memory["content"] = content.strip()
                memory["importance"] = max(0.0, min(float(importance), 1.0))
                memory["updated_at"] = now
                merged_metadata = memory.get("metadata", {})
                merged_metadata.update(metadata)
                merged_metadata["key"] = target_key
                memory["metadata"] = merged_metadata
                self._write(data)
                return memory["memory_id"]

        entry = MemoryEntry(
            memory_id=str(uuid.uuid4()),
            user_id=user_id,
            memory_type="semantic",
            content=content.strip(),
            importance=max(0.0, min(float(importance), 1.0)),
            created_at=now,
            updated_at=now,
            metadata={**metadata, "key": target_key},
        )
        memories.append(asdict(entry))
        self._write(data)
        return entry.memory_id

    # -----------------------------
    # memory 检索
    # -----------------------------
    def _score_memory(self, memory: Dict[str, Any], query: str) -> float:
        """
        一个轻量级文本检索评分：
        - query 词命中 content / metadata
        - importance 加权
        - semantic memory 轻微加成
        """
        query_tokens = [t for t in query.lower().strip().split() if t]
        if not query_tokens:
            return 0.0

        content_text = str(memory.get("content", "")).lower()
        metadata_text = json.dumps(memory.get("metadata", {}), ensure_ascii=False).lower()

        token_hits = 0
        for token in query_tokens:
            if token in content_text:
                token_hits += 2
            elif token in metadata_text:
                token_hits += 1

        base_score = float(token_hits)
        importance = float(memory.get("importance", 0.5))

        memory_type = memory.get("memory_type", "")
        type_bonus = 0.2 if memory_type == "semantic" else 0.0

        return base_score + importance + type_bonus

    def search_memories(
        self,
        user_id: str,
        query: str,
        memory_types: Optional[List[str]] = None,
        limit: int = 5,
        min_importance: float = 0.0,
    ) -> List[Dict[str, Any]]:
        """
        检索用户记忆。
        当前是轻量关键词/文本评分版本，后续可替换成向量检索。
        """
        data = self._read()
        memories = data.get("memories", [])

        results: List[Dict[str, Any]] = []
        for memory in memories:
            if memory.get("user_id") != user_id:
                continue

            if memory_types and memory.get("memory_type") not in memory_types:
                continue

            importance = float(memory.get("importance", 0.5))
            if importance < min_importance:
                continue

            score = self._score_memory(memory, query)
            if score <= 0:
                continue

            enriched = dict(memory)
            enriched["_score"] = round(score, 4)
            results.append(enriched)

        results.sort(
            key=lambda x: (
                float(x.get("_score", 0.0)),
                x.get("updated_at", ""),
            ),
            reverse=True,
        )
        return results[:limit]

    # -----------------------------
    # 常用语义记忆写入辅助
    # -----------------------------
    def sync_profile_to_semantic_memory(self, profile: UserProfile) -> None:
        """
        把用户画像里的长期稳定信息同步到 semantic memory。
        """
        if not profile.user_id:
            raise ValueError("profile.user_id is required for semantic memory sync")
        profile.validate()

        summary_parts = [
            f"用户性别为 {profile.gender}",
            f"年龄 {profile.age} 岁",
            f"身高 {profile.height_cm} cm",
            f"当前体重 {profile.weight_kg} kg",
            f"活动水平为 {profile.activity_level}",
            f"当前目标为 {profile.goal}",
        ]

        if profile.target_weight_kg is not None:
            summary_parts.append(f"目标体重 {profile.target_weight_kg} kg")
        if profile.diet_preferences:
            summary_parts.append(f"饮食偏好包括：{', '.join(profile.diet_preferences)}")
        if profile.food_restrictions:
            summary_parts.append(f"饮食限制包括：{', '.join(profile.food_restrictions)}")
        if profile.budget_level:
            summary_parts.append(f"预算水平为 {profile.budget_level}")

        summary = "；".join(summary_parts) + "。"

        self.upsert_semantic_memory(
            user_id=profile.user_id,
            key="user_profile_summary",
            content=summary,
            importance=0.95,
            metadata={
                "profile_snapshot": profile.to_dict(),
            },
        )

    # -----------------------------
    # 常用 episodic 写入辅助
    # -----------------------------
    def save_health_evaluation_episode(
        self,
        user_id: str,
        profile: UserProfile,
        evaluation_result: Dict[str, Any],
        report: str,
        importance: float = 0.85,
    ) -> str:
        """
        保存一次健康评估事件到 episodic memory。
        """
        bmi_value = evaluation_result["bmi"]["bmi"]
        bmi_category = evaluation_result["bmi"]["category"]
        tdee = evaluation_result["tdee"]
        calorie_min = evaluation_result["daily_calorie_target"]["calorie_min"]
        calorie_max = evaluation_result["daily_calorie_target"]["calorie_max"]
        goal_type = evaluation_result["daily_calorie_target"]["goal_type"]

        summary = (
            f"用户完成了一次健康评估。当前体重 {profile.weight_kg}kg，"
            f"BMI {bmi_value}（{bmi_category}），"
            f"TDEE 约 {tdee} kcal，目标为 {goal_type}，"
            f"建议每日热量区间为 {calorie_min}-{calorie_max} kcal。"
        )

        return self.add_memory(
            user_id=user_id,
            memory_type="episodic",
            content=summary,
            importance=importance,
            metadata={
                "event_type": "health_evaluation",
                "profile_snapshot": profile.to_dict(),
                "evaluation_result": evaluation_result,
                "report": report,
            },
        )