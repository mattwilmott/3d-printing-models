"""Thin litellm wrapper with .env loading, JSON extraction and validation/retry.

``litellm`` and ``python-dotenv`` are optional at import time so offline tests,
validators and the template fallback run with the system Python. They are only
imported when an actual LLM call is attempted.

Environment resolution (highest priority first):
1. Explicit ``model`` / ``api_key`` / ``base_url`` arguments.
2. Process environment: ``LLM_MODEL``, ``LLM_API_KEY``, ``LLM_BASE_URL``.
3. Repo-root ``.env`` loaded via python-dotenv (does NOT override process env).
4. Provider-specific keys already known to litellm (``OPENAI_API_KEY``,
   ``ANTHROPIC_API_KEY``, ``GEMINI_API_KEY``, ...).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV_FILE = REPO_ROOT / ".env"

PROVIDER_KEY_VARS = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "MISTRAL_API_KEY",
    "GROQ_API_KEY",
    "TOGETHER_API_KEY",
    "OPENROUTER_API_KEY",
    "AZURE_API_KEY",
    "DEEPSEEK_API_KEY",
    "COHERE_API_KEY",
    "XAI_API_KEY",
)

_BLOCKED_ENV_OVERRIDE = object()


class LLMConfigError(RuntimeError):
    """Raised when the LLM is requested but not configured."""


class LLMResponseError(RuntimeError):
    """Raised when the model response cannot be parsed/validated after retries."""


@dataclass
class LLMSettings:
    model: str | None
    api_key: str | None
    base_url: str | None
    env_file: Path
    loaded_from_env: bool = False

    @property
    def configured(self) -> bool:
        return bool(self.model)


def load_env_file(env_file: str | Path | None = None, *, override: bool = False) -> dict[str, str]:
    """Load ``.env`` from the repo root without clobbering process env by default.

    Returns the mapping of values loaded from the file. If python-dotenv is not
    installed, falls back to a tiny KEY=VALUE parser so the behaviour is
    identical in tests and offline environments.
    """
    path = Path(env_file).expanduser() if env_file else DEFAULT_ENV_FILE
    if not path.is_file():
        return {}
    loaded: dict[str, str] = {}
    try:
        from dotenv import dotenv_values  # type: ignore

        values = dotenv_values(path)
        for key, value in values.items():
            if not key or value is None:
                continue
            if key in os.environ and not override:
                continue
            loaded[key] = value
            if override or key not in os.environ:
                os.environ[key] = value
        return loaded
    except ImportError:
        pass
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, raw_value = line.split("=", 1)
        key = key.strip()
        value = raw_value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if not key:
            continue
        if key in os.environ and not override:
            continue
        loaded[key] = value
        os.environ[key] = value
    return loaded


def resolve_settings(
    *,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    env_file: str | Path | None = None,
    load_env: bool = True,
) -> LLMSettings:
    """Resolve LLM settings with process env taking precedence over ``.env``."""
    path = Path(env_file).expanduser() if env_file else DEFAULT_ENV_FILE
    loaded_file = False
    if load_env:
        loaded = load_env_file(path)
        loaded_file = bool(loaded)
    resolved_model = (model or os.environ.get("LLM_MODEL") or "").strip() or None
    resolved_key = (api_key or os.environ.get("LLM_API_KEY") or "").strip() or None
    if resolved_key is None:
        for var in PROVIDER_KEY_VARS:
            value = os.environ.get(var)
            if value and value.strip():
                resolved_key = value.strip()
                break
    resolved_base = (base_url or os.environ.get("LLM_BASE_URL") or "").strip() or None
    return LLMSettings(
        model=resolved_model,
        api_key=resolved_key,
        base_url=resolved_base,
        env_file=path,
        loaded_from_env=loaded_file,
    )


def extract_json(text: str) -> Any:
    """Extract the first JSON object/array from a model response."""
    if not isinstance(text, str):
        text = str(text)
    cleaned = text.strip()
    if not cleaned:
        raise LLMResponseError("LLM returned an empty response")
    # Strip markdown code fences if present.
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, flags=re.DOTALL)
    candidates: list[str] = []
    if fence:
        candidates.append(fence.group(1).strip())
    candidates.append(cleaned)
    decoder = json.JSONDecoder()
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass
        for match in re.finditer(r"[\[{]", candidate):
            try:
                value, _end = decoder.raw_decode(candidate[match.start():])
                return value
            except json.JSONDecodeError:
                continue
    raise LLMResponseError(f"could not extract JSON from LLM response: {cleaned[:200]!r}")


def _call_litellm(
    model: str,
    messages: list[dict[str, str]],
    *,
    api_key: str | None,
    base_url: str | None,
    temperature: float = 0.2,
    max_tokens: int | None = None,
) -> str:
    try:
        import litellm  # type: ignore
    except ImportError as exc:  # pragma: no cover - exercised only without litellm
        raise LLMConfigError(
            "litellm is not installed. Install the optional LLM dependencies "
            "(`uv sync --extra llm` / `pip install litellm python-dotenv`) or use the "
            "offline template fallback (omit --llm-model / unset LLM_MODEL)."
        ) from exc
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    if api_key:
        kwargs["api_key"] = api_key
    if base_url:
        kwargs["api_base"] = base_url
    if max_tokens:
        kwargs["max_tokens"] = max_tokens
    response = litellm.completion(**kwargs)
    try:
        return response["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        try:
            return response.choices[0].message.content  # type: ignore[no-any-return]
        except Exception as exc:
            raise LLMResponseError(f"unexpected litellm response shape: {type(response).__name__}") from exc


def complete_json(
    system_prompt: str,
    user_prompt: str,
    *,
    validator: Callable[[Any], Any] | None = None,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    env_file: str | Path | None = None,
    temperature: float = 0.2,
    max_retries: int = 2,
    max_tokens: int | None = None,
    completion_fn: Callable[..., str] | None = None,
    settings: LLMSettings | None = None,
) -> tuple[Any, LLMSettings, str | None]:
    """Call the LLM, extract JSON, validate and retry with the error feedback.

    Returns ``(validated_value, settings, model_used)``. ``completion_fn`` lets
    tests inject a fake without litellm installed; if it is not supplied,
    ``litellm.completion`` is used. Retries append the previous response and
    the validation error so the model can correct itself.
    """
    resolved = settings or resolve_settings(model=model, api_key=api_key, base_url=base_url, env_file=env_file)
    if not resolved.model:
        raise LLMConfigError(
            "No LLM model configured. Set LLM_MODEL in the environment or repo-root .env "
            "(see .env.example), pass --llm-model, or use the offline template fallback."
        )
    if resolved.api_key is None and resolved.model.startswith(("gpt-", "o1", "o3", "anthropic/", "claude")):
        # litellm may still resolve provider env vars itself; only warn via message on failure.
        pass

    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    call = completion_fn
    if call is None:
        call = lambda m, msgs, **kw: _call_litellm(m, msgs, **kw)  # noqa: E731

    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            raw = call(
                resolved.model,
                messages,
                api_key=resolved.api_key,
                base_url=resolved.base_url,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except LLMConfigError:
            raise
        except Exception as exc:  # transport / provider failure -> retry, then report
            last_error = exc
            if attempt >= max_retries:
                break
            continue
        try:
            payload = extract_json(raw)
            value = validator(payload) if validator else payload
            return value, resolved, resolved.model
        except Exception as exc:  # validation or JSON failure -> retry
            last_error = exc
            if attempt >= max_retries:
                break
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
                {
                    "role": "assistant",
                    "content": raw if isinstance(raw, str) else json.dumps(raw),
                },
                {
                    "role": "user",
                    "content": (
                        f"That response was invalid: {exc}. "
                        "Reply with corrected JSON only, matching the required schema."
                    ),
                },
            ]
    raise LLMResponseError(
        f"LLM call/response failed after {max_retries + 1} attempt(s): {last_error}"
    ) from last_error


def describe_settings(settings: LLMSettings) -> dict[str, Any]:
    """Safe-to-log view of settings (never includes the API key)."""
    return {
        "model": settings.model,
        "has_api_key": bool(settings.api_key),
        "base_url": settings.base_url,
        "env_file": str(settings.env_file),
        "loaded_from_env": settings.loaded_from_env,
        "configured": settings.configured,
    }


def keys_from_env(environ: Iterable[str] | None = None) -> dict[str, bool]:
    source = os.environ if environ is None else environ
    return {var: bool(source.get(var)) for var in ("LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL", *PROVIDER_KEY_VARS)}
