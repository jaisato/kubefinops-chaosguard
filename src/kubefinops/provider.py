"""Provider boundary. Each inference performs at most one upstream request."""

from typing import Protocol

import httpx

from .domain import MAX_OUTPUT_TOKENS, Inference, Result, Usage


class Provider(Protocol):
    def infer(self, request: Inference, model: str) -> Result: ...


class Simulated:
    def infer(self, request: Inference, model: str) -> Result:
        tokens = len(request.prompt.encode())
        if request.prompt == "[simulated provider failure]":
            raise httpx.ConnectError("simulated failure")
        return Result(
            text=request.prompt,
            model=model,
            usage=Usage(input=tokens, cached=tokens // 2 if tokens >= 1024 else 0, output=1),
        )


class OpenAI:
    def __init__(self, api_key: str):
        self.api_key = api_key

    def infer(self, request: Inference, model: str) -> Result:
        response = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": model,
                "messages": [{"role": "user", "content": request.prompt}],
                "max_completion_tokens": MAX_OUTPUT_TOKENS,
            },
            timeout=25.0,
        )
        response.raise_for_status()
        payload = response.json()
        usage = payload["usage"]
        text = payload["choices"][0]["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError("provider returned no answer")
        return Result(
            text=text,
            model=payload["model"],
            usage=Usage(
                input=usage["prompt_tokens"],
                cached=(usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0),
                output=usage["completion_tokens"],
            ),
        )
