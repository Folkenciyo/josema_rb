import io
import json
import urllib.error
from email.message import Message
from typing import Any

import pytest

from app.core.config import Settings
from app.services import ai_client


def _http_error(code: int, body: dict[str, Any], retry_after: str | None = None):
    headers = Message()
    if retry_after is not None:
        headers["retry-after"] = retry_after
    return urllib.error.HTTPError(
        "https://ai.test", code, "error", headers, io.BytesIO(json.dumps(body).encode())
    )


def _answer(content: dict[str, Any]) -> dict[str, Any]:
    return {"choices": [{"message": {"content": json.dumps(content)}}], "usage": {}}


def _invalid_json_error(generation: str) -> urllib.error.HTTPError:
    return _http_error(
        400,
        {
            "error": {
                "code": "json_validate_failed",
                "failed_generation": generation,
            }
        },
    )


@pytest.fixture()
def responses(monkeypatch: pytest.MonkeyPatch) -> list:
    """What each successive call to the provider returns or raises."""
    queue: list = []

    def post(url: str, api_key: str, body: dict[str, Any]) -> dict[str, Any]:
        outcome = queue.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(ai_client, "_post", post)
    monkeypatch.setattr(ai_client, "get_settings", lambda: Settings(ai_api_key="k"))
    monkeypatch.setattr(ai_client.time, "sleep", lambda _: None)
    return queue


def _call() -> dict[str, Any]:
    return ai_client.complete_json(
        system="s", user="u", schema_name="test", schema={"type": "object"}
    )


def test_returns_the_answer(responses: list) -> None:
    responses.append(_answer({"title": "Rutina"}))

    assert _call() == {"title": "Rutina"}


def test_an_answer_refused_for_the_schema_is_used_when_whole(responses: list) -> None:
    responses.append(_invalid_json_error('{"title": "Dieta", "kcal": null}'))

    assert _call() == {"title": "Dieta", "kcal": None}


def test_a_broken_answer_is_asked_for_again(responses: list) -> None:
    responses.extend(
        [_invalid_json_error('{"title": "Die'), _answer({"title": "Dieta"})]
    )

    assert _call() == {"title": "Dieta"}


def test_a_short_rate_limit_wait_is_sat_through(responses: list) -> None:
    responses.extend(
        [_http_error(429, {"error": {}}, retry_after="3"), _answer({"ok": True})]
    )

    assert _call() == {"ok": True}


def test_a_long_rate_limit_wait_says_how_long(responses: list) -> None:
    responses.append(_http_error(429, {"error": {}}, retry_after="41.4"))

    with pytest.raises(ai_client.AIUnavailableError) as raised:
        _call()

    assert "42 segundos" in raised.value.detail


def test_without_a_key_it_says_it_is_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ai_client, "get_settings", lambda: Settings(ai_api_key=None))

    with pytest.raises(ai_client.AIUnavailableError) as raised:
        _call()

    assert raised.value.status_code == 503


def test_the_answer_ceiling_is_what_the_prompt_leaves() -> None:
    budget = ai_client._completion_budget(7800, "s" * 3000, "u" * 3000, {})

    assert budget == 7800 - (6002 // 3 + ai_client.TOKEN_MARGIN)
