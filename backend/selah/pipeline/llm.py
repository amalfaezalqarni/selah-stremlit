"""Qwen3 over an OpenAI-compatible chat API, returning parsed JSON."""
import json
import re

from ..errors import PipelineError
from .http import post


def parse_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in the reply")
    value = json.loads(text[start:end + 1])
    if not isinstance(value, dict):
        raise ValueError("reply is not a JSON object")
    return value


def chat_json(system: str, user: dict, settings, max_tokens: int = 8000) -> dict:
    headers = {"Authorization": f"Bearer {settings.llm_key}"} if settings.llm_key else {}
    body = {
        "model": settings.llm_model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": json.dumps(user, ensure_ascii=False)}],
        "temperature": 0.1,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        **settings.llm_extra_body,
    }
    problem = ""
    for _ in range(2):
        try:
            response = post("llm", f"{settings.llm_url}/chat/completions",
                            timeout=settings.llm_timeout, headers=headers, json=body)
        except PipelineError as exc:
            # Some servers do not support JSON mode; the prompt already asks for JSON.
            if exc.code == "llm_rejected" and "response_format" in body and "response_format" in exc.detail:
                body.pop("response_format")
                continue
            raise
        try:
            choice = response.json()["choices"][0]
            if choice.get("finish_reason") == "length":
                body["max_tokens"] = min(body["max_tokens"] * 2, 32000)
                problem = "reply was cut off"
                continue
            return parse_json(choice["message"]["content"])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            problem = str(exc)
    raise PipelineError("llm_bad_response", problem or "No usable reply")
