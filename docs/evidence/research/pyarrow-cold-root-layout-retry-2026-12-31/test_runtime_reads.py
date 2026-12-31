import io
import json
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

import runtime_reads as reads


def test_absent_optional_fields_are_omitted_not_encoded_as_None(monkeypatch):
    calls = []
    monkeypatch.setattr(
        reads.subprocess, "check_output", lambda *a, **k: "synthetic-token"
    )

    def open_request(request, **_kwargs):
        calls.append(request)
        return io.BytesIO(b'{"ok":true}')

    monkeypatch.setattr(reads, "urlopen", open_request)
    assert reads.get(
        "v2beta/skus/fixture", None, host="cloudbilling.googleapis.com"
    ) == {"ok": True}
    assert "fields" not in parse_qs(urlsplit(calls[0].full_url).query)


def test_rate_limit_reason_is_retained_privately_without_token_or_retry(
    monkeypatch, tmp_path
):
    calls = []
    monkeypatch.setattr(reads, "ROOT", tmp_path)
    monkeypatch.setattr(
        reads.subprocess, "check_output", lambda *a, **k: "synthetic-token"
    )

    def open_request(request, **_kwargs):
        calls.append(request)
        raise HTTPError(
            request.full_url,
            429,
            "rate limited",
            {},
            io.BytesIO(b'{"error":{"status":"RESOURCE_EXHAUSTED"}}'),
        )

    monkeypatch.setattr(reads, "urlopen", open_request)
    with pytest.raises(HTTPError):
        reads.get("projects/fixture", "name")
    records = list(tmp_path.glob("api-read-failure-*-private.json"))
    assert len(calls) == len(records) == 1
    value = records[0].read_text()
    assert "synthetic-token" not in value and "Authorization" not in value
    assert json.loads(value)["automatic_retry"] is False
