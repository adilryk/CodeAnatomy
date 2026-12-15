"""The single gateway for every LLM call: budget check → redaction → provider → usage ledger.

Providers:
* ``LiteLLMProvider`` – any model LiteLLM supports (OpenAI, Anthropic, Ollama, ...).
* ``OfflineProvider`` – deterministic, no network. Used when ``LLM_MODEL=offline`` or when
  no provider key is configured, so ``docker compose up`` works with zero setup. Each
  call site passes a ``fallback`` that computes an extractive answer from structured data.
Agents never import a provider SDK directly.
"""

from __future__ import annotations

import contextlib
import time
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.core.logging import get_logger
from app.llm.budget import Budget
from app.security.redact import redact_text

log = get_logger(__name__)
Message = dict[str, str]
OFFLINE_MODELS = frozenset({"offline", "fake", ""})


@dataclass
class LLMRequest:
    purpose: str
    messages: list[Message]
    model: str
    temperature: float
    max_tokens: int
    json_mode: bool = False
    fallback: Callable[[], str] | None = None


@dataclass
class LLMResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    model: str = ""
    offline: bool = False


@dataclass
class CallOptions:
    user_id: uuid.UUID | None = None
    api_key: str | None = None  # BYOK: kept in memory for this request only
    model: str | None = None


class Provider(Protocol):
    async def complete(self, req: LLMRequest, api_key: str | None) -> LLMResult: ...

    def stream(self, req: LLMRequest, api_key: str | None) -> AsyncIterator[str | LLMResult]: ...


def _approx_tokens(messages: list[Message]) -> int:
    return sum(len(m.get("content", "")) for m in messages) // 4


class OfflineProvider:
    async def complete(self, req: LLMRequest, api_key: str | None) -> LLMResult:
        text = req.fallback() if req.fallback else "Offline mode: no language model configured."
        return LLMResult(text, _approx_tokens(req.messages), len(text) // 4, 0.0, "offline", True)

    async def stream(self, req: LLMRequest, api_key: str | None) -> AsyncIterator[str | LLMResult]:
        res = await self.complete(req, api_key)
        words = res.text.split(" ")
        for i, w in enumerate(words):
            yield w + (" " if i < len(words) - 1 else "")
        yield res


class LiteLLMProvider:
    def __init__(self, timeout_s: float = 60.0) -> None:
        self.timeout_s = timeout_s

    def _kwargs(self, req: LLMRequest, api_key: str | None) -> dict[str, Any]:
        kw: dict[str, Any] = {
            "model": req.model,
            "messages": req.messages,
            "temperature": req.temperature,
            "max_tokens": req.max_tokens,
            "timeout": self.timeout_s,
            "drop_params": True,
            "num_retries": 2,
        }
        if api_key:
            kw["api_key"] = api_key
        if req.json_mode and req.model.startswith(("gpt-", "openai/", "o1", "o3", "o4")):
            kw["response_format"] = {"type": "json_object"}
        return kw

    async def complete(self, req: LLMRequest, api_key: str | None) -> LLMResult:
        import litellm

        resp = await litellm.acompletion(**self._kwargs(req, api_key))
        text = resp.choices[0].message.content or ""
        usage = getattr(resp, "usage", None)
        cost = 0.0
        with contextlib.suppress(Exception):  # unknown pricing is not an error
            cost = float(litellm.completion_cost(completion_response=resp))
        return LLMResult(
            text,
            getattr(usage, "prompt_tokens", 0) or 0,
            getattr(usage, "completion_tokens", 0) or 0,
            cost,
            req.model,
        )

    async def stream(self, req: LLMRequest, api_key: str | None) -> AsyncIterator[str | LLMResult]:
        import litellm

        kw = self._kwargs(req, api_key)
        resp = await litellm.acompletion(**kw, stream=True, stream_options={"include_usage": True})
        parts: list[str] = []
        in_tok = out_tok = 0
        async for chunk in resp:
            if getattr(chunk, "usage", None):
                in_tok = chunk.usage.prompt_tokens or in_tok
                out_tok = chunk.usage.completion_tokens or out_tok
            if chunk.choices:
                delta = chunk.choices[0].delta.content or ""
                if delta:
                    parts.append(delta)
                    yield delta
        text = "".join(parts)
        if not in_tok:
            in_tok, out_tok = _approx_tokens(req.messages), len(text) // 4
        cost = 0.0
        try:
            prompt_cost, completion_cost = litellm.cost_per_token(
                model=req.model, prompt_tokens=in_tok, completion_tokens=out_tok
            )
            cost = float(prompt_cost + completion_cost)
        except Exception:  # noqa: S110
            pass
        yield LLMResult(text, in_tok, out_tok, cost, req.model)


def provider_has_key(model: str) -> bool:
    if model in OFFLINE_MODELS:
        return False
    from app.config import scrub_empty_provider_keys

    scrub_empty_provider_keys()
    try:
        import litellm

        env = litellm.validate_environment(model=model)
        return bool(env.get("keys_in_environment"))
    except Exception:
        return False


@dataclass
class LLMClient:
    budget: Budget
    default_model: str
    cheap_model: str
    max_output_tokens: int = 1200
    online: Provider = field(default_factory=LiteLLMProvider)
    offline: Provider = field(default_factory=OfflineProvider)
    online_available: bool | None = None

    def _pick(self, model: str, api_key: str | None) -> tuple[Provider, str]:
        if api_key:
            return self.online, model
        if model in OFFLINE_MODELS:
            return self.offline, "offline"
        if self.online_available is None:
            self.online_available = provider_has_key(model)
            if not self.online_available:
                log.warning("llm_offline_mode", reason="no provider key configured")
        return (self.online, model) if self.online_available else (self.offline, "offline")

    @property
    def is_offline(self) -> bool:
        return self._pick(self.default_model, None)[1] == "offline"

    def _request(
        self,
        purpose: str,
        messages: list[Message],
        opts: CallOptions,
        cheap: bool,
        temperature: float,
        max_tokens: int | None,
        json_mode: bool,
        fallback: Callable[[], str] | None,
    ) -> tuple[Provider, LLMRequest]:
        model = opts.model or (self.cheap_model if cheap else self.default_model)
        provider, model = self._pick(model, opts.api_key)
        safe = [{**m, "content": redact_text(m["content"])} for m in messages]
        req = LLMRequest(
            purpose,
            safe,
            model,
            temperature,
            min(max_tokens or self.max_output_tokens, self.max_output_tokens),
            json_mode,
            fallback,
        )
        return provider, req

    async def complete(
        self,
        purpose: str,
        messages: list[Message],
        opts: CallOptions,
        *,
        cheap: bool = False,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        json_mode: bool = False,
        fallback: Callable[[], str] | None = None,
    ) -> LLMResult:
        provider, req = self._request(
            purpose, messages, opts, cheap, temperature, max_tokens, json_mode, fallback
        )
        await self.budget.check(
            opts.user_id, byok=bool(opts.api_key), estimated_tokens=_approx_tokens(req.messages)
        )
        t0 = time.perf_counter()
        res = await provider.complete(req, opts.api_key)
        await self._account(purpose, req, res, opts, t0)
        return res

    async def stream(
        self,
        purpose: str,
        messages: list[Message],
        opts: CallOptions,
        *,
        temperature: float = 0.3,
        max_tokens: int | None = None,
        fallback: Callable[[], str] | None = None,
    ) -> AsyncIterator[str | LLMResult]:
        provider, req = self._request(
            purpose, messages, opts, False, temperature, max_tokens, False, fallback
        )
        await self.budget.check(
            opts.user_id, byok=bool(opts.api_key), estimated_tokens=_approx_tokens(req.messages)
        )
        t0 = time.perf_counter()
        async for item in provider.stream(req, opts.api_key):
            if isinstance(item, LLMResult):
                await self._account(purpose, req, item, opts, t0)
            yield item

    async def _account(
        self, purpose: str, req: LLMRequest, res: LLMResult, opts: CallOptions, t0: float
    ) -> None:
        log.info(
            "llm_call",
            purpose=purpose,
            model=req.model,
            input_tokens=res.input_tokens,
            output_tokens=res.output_tokens,
            cost_usd=round(res.cost_usd, 6),
            latency_ms=int((time.perf_counter() - t0) * 1000),
            byok=bool(opts.api_key),
        )
        if not opts.api_key and not res.offline:
            await self.budget.record(
                opts.user_id, res.input_tokens, res.output_tokens, res.cost_usd
            )
