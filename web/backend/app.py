from __future__ import annotations

import os
import shutil
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ...daily_summary import build_daily_nutrition_summary
from ...diet_feedback_engine import DietFeedbackEngine
from ...food_photo_pipeline import FoodPhotoAgentPipeline, normalize_meal_type
from ...food_vision_agent import FoodVisionRecognizer
from ...langgraph_pipeline import HealthDietLangGraphPipeline
from ...memory import UserMemoryStore
from ...profile import UserProfile


BASE_DIR = Path(__file__).resolve().parents[1]
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


class ProfilePayload(BaseModel):
    user_id: str = Field(default="")
    name: str = Field(default="")
    gender: str
    age: int
    height_cm: float
    weight_kg: float
    waist_cm: Optional[float] = None
    hip_cm: Optional[float] = None
    shoulder_cm: Optional[float] = None
    thigh_cm: Optional[float] = None
    calf_cm: Optional[float] = None
    activity_level: str
    goal: str
    target_weight_kg: Optional[float] = None
    diet_preferences: List[str] = Field(default_factory=list)
    food_restrictions: List[str] = Field(default_factory=list)
    budget_level: str = Field(default="中")


class HealthRunRequest(BaseModel):
    profile: ProfilePayload
    record_weight: bool = True
    weight_record_date: Optional[str] = None


class HealthRunResponse(BaseModel):
    user_id: str
    health_evaluation: Dict[str, Any]
    health_report: str
    diet_plan: Dict[str, Any]
    diet_report: str
    memory_snapshot: Dict[str, Any]


class FoodUploadResponse(BaseModel):
    image_path: str
    meal_type: str
    meal_type_label: str
    recognition: Dict[str, Any]
    estimate: Dict[str, Any]
    daily_summary: Dict[str, Any]


def _memory_store() -> UserMemoryStore:
    return UserMemoryStore()


def _load_project_env() -> None:
    env_path = Path(__file__).resolve().parents[3] / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _build_llm() -> Any:
    _load_project_env()
    try:
        from hello_agents import HelloAgentsLLM
    except Exception as exc:  # pragma: no cover - depends on runtime env
        raise HTTPException(status_code=500, detail=f"hello_agents is not available: {exc}") from exc

    return HelloAgentsLLM(
        provider=os.getenv("LLM_PROVIDER", "deepseek"),
        model=os.getenv("LLM_MODEL_ID"),
        api_key=os.getenv("LLM_API_KEY"),
        base_url=os.getenv("LLM_BASE_URL"),
    )


def _profile_from_payload(payload: ProfilePayload) -> UserProfile:
    return UserProfile.from_dict(payload.model_dump())


def _save_upload(upload: UploadFile) -> Path:
    suffix = Path(upload.filename or "").suffix.lower() or ".jpg"
    target = UPLOAD_DIR / f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid4().hex}{suffix}"
    with target.open("wb") as f:
        shutil.copyfileobj(upload.file, f)
    return target


def _asdict(obj: Any) -> Dict[str, Any]:
    return asdict(obj)


app = FastAPI(title="Diet Manage API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/api/users/{user_id}/profile")
def get_profile(user_id: str) -> Dict[str, Any]:
    store = _memory_store()
    profile = store.load_profile(user_id)
    return {
        "user_id": user_id,
        "profile": profile.to_dict() if profile else None,
        "memory_snapshot": store.get_user_snapshot(user_id),
    }


@app.post("/api/health/run", response_model=HealthRunResponse)
def run_health(request: HealthRunRequest) -> HealthRunResponse:
    try:
        profile = _profile_from_payload(request.profile)
        pipe = HealthDietLangGraphPipeline(llm=_build_llm(), memory_store=_memory_store())
        result = pipe.run(
            profile=profile,
            user_id=profile.user_id,
            record_weight=request.record_weight,
            weight_record_date=request.weight_record_date,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return HealthRunResponse(
        user_id=result.user_id,
        health_evaluation=result.health["evaluation_result"],
        health_report=str(result.health["report"]),
        diet_plan=result.diet["diet_plan"],
        diet_report=str(result.diet["report"]),
        memory_snapshot=result.memory_snapshot,
    )


@app.post("/api/food/upload", response_model=FoodUploadResponse)
def upload_food(
    user_id: str = Form(...),
    meal_type: str = Form("snack"),
    quantity: float = Form(1.0),
    image: UploadFile = File(...),
) -> FoodUploadResponse:
    try:
        normalized_meal_type = normalize_meal_type(meal_type)
        target = _save_upload(image)
        store = _memory_store()
        profile = store.load_profile(user_id)
        pipeline = FoodPhotoAgentPipeline(
            vision_recognizer=FoodVisionRecognizer(demo_mode=False),
            memory_store=store,
        )
        result = pipeline.run(
            image_path=str(target),
            user_id=user_id,
            profile=profile,
            quantity=quantity,
            meal_type=normalized_meal_type,
            save_to_memory=True,
        )
        today = datetime.utcnow().date().isoformat()
        summary = build_daily_nutrition_summary(store, user_id=user_id, target_date=today, profile=profile)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return FoodUploadResponse(
        image_path=f"/uploads/{target.name}",
        meal_type=result.meal_type,
        meal_type_label=result.meal_type_label,
        recognition=result.recognition,
        estimate=result.estimate,
        daily_summary=_asdict(summary),
    )


@app.get("/api/daily-summary")
def daily_summary(
    user_id: str = Query(...),
    date: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    target_date = date or datetime.utcnow().date().isoformat()
    store = _memory_store()
    profile = store.load_profile(user_id)
    summary = build_daily_nutrition_summary(store, user_id=user_id, target_date=target_date, profile=profile)
    return {"date": target_date, "summary": _asdict(summary)}


@app.get("/api/daily-feedback")
def daily_feedback(
    user_id: str = Query(...),
    date: Optional[str] = Query(default=None),
    save_to_memory: bool = Query(default=False),
) -> Dict[str, Any]:
    target_date = date or datetime.utcnow().date().isoformat()
    try:
        return DietFeedbackEngine(memory_store=_memory_store()).generate_daily_feedback(
            user_id=user_id,
            target_date=target_date,
            save_to_memory=save_to_memory,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
