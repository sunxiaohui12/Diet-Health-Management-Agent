from __future__ import annotations

import base64
import json
import mimetypes
import os
from pathlib import Path
from typing import Any, Dict


def _looks_like_local_vllm(base_url: str) -> bool:
    lower = base_url.lower()
    return "127.0.0.1:8000" in lower or "localhost:8000" in lower


def _normalize_base_url(base_url: str) -> str:
    # vLLM OpenAI-compatible endpoint is typically served under /v1.
    if _looks_like_local_vllm(base_url) and not base_url.rstrip("/").endswith("/v1"):
        return base_url.rstrip("/") + "/v1"
    return base_url


def _normalize_portion_label(label: str) -> str:
    value = label.strip().lower()
    mapping = {
        "small": "small",
        "medium": "medium",
        "large": "large",
        "小份": "small",
        "中份": "medium",
        "大份": "large",
    }
    return mapping.get(value, "medium")


def _extract_json_object(text: str) -> Dict[str, Any]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        raw = raw.replace("json", "", 1).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        raw = raw[start : end + 1]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


class FoodVisionRecognizer:
    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        demo_mode: bool = False,
    ) -> None:
        resolved_base_url = base_url or os.getenv("VISION_BASE_URL") or os.getenv("LLM_BASE_URL")
        use_local_vllm = os.getenv("VISION_USE_LOCAL_VLLM", "1").strip().lower() in {"1", "true", "yes", "y"}
        if not resolved_base_url and use_local_vllm:
            resolved_base_url = "http://127.0.0.1:8000/v1"

        resolved_base_url = _normalize_base_url(resolved_base_url) if resolved_base_url else None
        resolved_model = model or os.getenv("VISION_MODEL_ID")
        if not resolved_model and resolved_base_url and _looks_like_local_vllm(resolved_base_url):
            resolved_model = "Qwen/Qwen2.5-VL-7B-Instruct-AWQ"
        self.model = resolved_model or "qwen2.5-vl-7b-instruct"

        resolved_api_key = api_key or os.getenv("VISION_API_KEY") or os.getenv("LLM_API_KEY")
        if not resolved_api_key and resolved_base_url and _looks_like_local_vllm(resolved_base_url):
            resolved_api_key = "EMPTY"
        self.api_key = resolved_api_key
        self.base_url = resolved_base_url
        self.demo_mode = demo_mode

    def _demo_recognize(self, image_path: str) -> Dict[str, Any]:
        filename = Path(image_path).name.lower()
        guess = "米饭"
        if "apple" in filename or "苹果" in filename:
            guess = "苹果"
        elif "egg" in filename or "鸡蛋" in filename:
            guess = "鸡蛋"
        elif "chicken" in filename or "鸡胸" in filename:
            guess = "鸡胸肉"
        elif "milk" in filename or "奶" in filename:
            guess = "牛奶"
        return {
            "food_name": guess,
            "portion_label": "medium",
            "confidence": 0.65,
            "raw_model_output": "demo_mode_by_filename",
        }

    def _image_to_data_url(self, image_path: str) -> str:
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"image not found: {image_path}")
        mime_type, _ = mimetypes.guess_type(str(path))
        mime_type = mime_type or "image/jpeg"
        b64 = base64.b64encode(path.read_bytes()).decode("utf-8")
        return f"data:{mime_type};base64,{b64}"

    def recognize(self, image_path: str) -> Dict[str, Any]:
        if self.demo_mode:
            return self._demo_recognize(image_path)

        if not self.api_key or not self.base_url:
            raise ValueError("VISION_API_KEY/LLM_API_KEY or VISION_BASE_URL/LLM_BASE_URL is missing")

        from openai import OpenAI

        client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        image_data_url = self._image_to_data_url(image_path)
        prompt = (
            "识别这张食物图片中的主要食物，并只返回 JSON："
            '{"food_name":"食物名称","portion_label":"small|medium|large","confidence":0-1}。'
            "不要返回额外文字。"
        )

        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": image_data_url}},
                    ],
                }
            ],
            temperature=0.1,
        )

        content = response.choices[0].message.content or ""
        parsed = _extract_json_object(content if isinstance(content, str) else str(content))
        food_name = str(parsed.get("food_name", "")).strip()
        portion_label = _normalize_portion_label(str(parsed.get("portion_label", "medium")))
        confidence = float(parsed.get("confidence", 0.0) or 0.0)

        if not food_name:
            raise ValueError(f"vision model did not return valid food_name: {content}")

        return {
            "food_name": food_name,
            "portion_label": portion_label,
            "confidence": max(0.0, min(confidence, 1.0)),
            "raw_model_output": content,
        }
