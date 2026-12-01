"""The one door to the language model that reads the trainer's documents.

Plain stdlib HTTP against an OpenAI-compatible endpoint (Groq today): one call,
JSON constrained by a schema, so the rest of the code never sees free text.
"""

import json
import logging
import math
import time
import urllib.error
import urllib.request
from typing import Any

from fastapi import HTTPException, status

from app.core.config import get_settings

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 120
# Only a short wait is worth sitting through: the request already takes up to
# half a minute, and the frontend proxy gives up not long after that.
MAX_RATE_LIMIT_WAIT_SECONDS = 10
# The provider counts the answer's ceiling against the per-minute allowance, so
# the ceiling is whatever the prompt leaves of it. Spanish runs at roughly three
# characters a token; the margin covers the estimate being short.
CHARS_PER_TOKEN = 3
TOKEN_MARGIN = 300
MIN_COMPLETION_TOKENS = 1000


class AIUnavailableError(HTTPException):
    def __init__(self, detail: str) -> None:
        super().__init__(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=detail)


def _post(url: str, api_key: str, body: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            # Cloudflare in front of Groq rejects urllib's default agent.
            "User-Agent": "josema-rb-backend",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


def _retry_after_seconds(error: urllib.error.HTTPError) -> float | None:
    raw = error.headers.get("retry-after")
    try:
        return float(raw) if raw is not None else None
    except ValueError:
        return None


def _completion_budget(
    tokens_per_request: int, system: str, user: str, schema: dict[str, Any]
) -> int:
    prompt_chars = len(system) + len(user) + len(json.dumps(schema))
    prompt_tokens = prompt_chars // CHARS_PER_TOKEN + TOKEN_MARGIN
    return max(tokens_per_request - prompt_tokens, MIN_COMPLETION_TOKENS)


def complete_json(
    *, system: str, user: str, schema_name: str, schema: dict[str, Any]
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.ai_api_key:
        raise AIUnavailableError("La lectura con IA no está configurada")

    url = f"{settings.ai_base_url.rstrip('/')}/chat/completions"
    body = {
        "model": settings.ai_model,
        "temperature": 0,
        # Transcribing needs little thought; the tokens are better spent on the
        # answer, which for a full diet runs to a few thousand.
        "reasoning_effort": "low",
        "max_completion_tokens": _completion_budget(
            settings.ai_tokens_per_request, system, user, schema
        ),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "strict": True, "schema": schema},
        },
    }

    for attempt in range(2):
        try:
            return _content(_post(url, settings.ai_api_key, body), schema_name)
        except urllib.error.HTTPError as error:
            error_body = error.read()
            salvaged = _salvaged_generation(error_body)
            if salvaged is not None:
                return salvaged
            wait = _retry_after_seconds(error)
            if attempt == 0 and _is_worth_retrying(error.code, error_body, wait):
                time.sleep(wait or 0)
                continue
            logger.warning("AI request failed: %s %s", error.code, error_body[:500])
            raise _unavailable_for(error.code, wait) from error
        except (urllib.error.URLError, TimeoutError) as error:
            logger.warning("AI request could not reach the provider: %s", error)
            raise AIUnavailableError("No se ha podido contactar con la IA") from error
    raise AIUnavailableError("La IA no ha podido leer el documento")


def _content(payload: dict[str, Any], schema_name: str) -> dict[str, Any]:
    logger.info("AI usage for %s: %s", schema_name, payload.get("usage"))
    try:
        return json.loads(payload["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as error:
        logger.warning("AI returned an unreadable answer: %s", str(payload)[:500])
        raise AIUnavailableError(
            "La IA ha devuelto una respuesta que no se entiende"
        ) from error


def _error_code(error_body: bytes) -> str | None:
    try:
        return json.loads(error_body)["error"].get("code")
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def _salvaged_generation(error_body: bytes) -> dict[str, Any] | None:
    """The answer the provider refused for straying from the schema, if whole.

    Groq rejects the entire answer over one field out of place (a null where a
    number goes) and hands it back in the error. The readers of these answers
    tolerate that much, so a complete one is still worth using.
    """
    if _error_code(error_body) != "json_validate_failed":
        return None
    try:
        generation = json.loads(json.loads(error_body)["error"]["failed_generation"])
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(generation, dict):
        return None
    logger.info("AI answer strayed from the schema; using it as it came")
    return generation


def _is_worth_retrying(code: int, error_body: bytes, wait: float | None) -> bool:
    if code == 429:
        return wait is not None and wait <= MAX_RATE_LIMIT_WAIT_SECONDS
    # A broken answer (cut short, malformed) is a bad draw: the next may be fine.
    return code == 400 and _error_code(error_body) == "json_validate_failed"


def _unavailable_for(code: int, wait: float | None) -> AIUnavailableError:
    if code == 429:
        seconds = math.ceil(wait) if wait else 60
        return AIUnavailableError(
            "La IA acaba de leer otro documento y necesita un respiro: "
            f"vuelve a intentarlo en {seconds} segundos"
        )
    if code == 413:
        return AIUnavailableError(
            "El documento es demasiado largo para leerlo de una vez"
        )
    return AIUnavailableError("La IA no ha podido leer el documento")
