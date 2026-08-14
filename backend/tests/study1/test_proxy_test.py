from __future__ import annotations

import json

import requests

from study1.proxy_test import (
    build_proxy_test_session,
    exchange_realtime_sdp,
    save_proxy_test_transcript,
)


def test_proxy_preflight_uses_realtime_chinese_and_semantic_vad(monkeypatch):
    monkeypatch.delenv("OPENAI_REALTIME_MODEL", raising=False)
    session = build_proxy_test_session("zh-CN")

    assert session["model"] == "gpt-realtime-2.1"
    assert session["audio"]["output"]["voice"] == "marin"
    assert session["audio"]["input"]["transcription"]["language"] == "zh"
    assert session["audio"]["input"]["transcription"]["model"] == "gpt-4o-transcribe"
    assert session["audio"]["input"]["turn_detection"] == {
        "type": "semantic_vad",
        "eagerness": "low",
        "create_response": True,
        "interrupt_response": True,
    }
    assert "不要" in session["instructions"]


def test_proxy_preflight_transcript_is_saved_outside_experiment_export(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDY1_PROXY_TEST_LOG_DIR", str(tmp_path))
    result = save_proxy_test_transcript(
        {
            "test_id": "1b11a8ef-2978-4ad6-a39b-d31f6b928f90",
            "language": "zh-CN",
            "entries": [{"speaker": "researcher", "text": "你好"}],
        }
    )

    stored = json.loads((tmp_path / result["filename"]).read_text(encoding="utf-8"))
    assert stored["test_id"] == "1b11a8ef-2978-4ad6-a39b-d31f6b928f90"
    assert stored["entries"][0]["text"] == "你好"


def test_proxy_preflight_sends_sdp_as_multipart_field(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    captured = {}

    def fake_post(url, **kwargs):
        captured.update({"url": url, **kwargs})
        return requests.Response()

    monkeypatch.setattr("study1.proxy_test.requests.post", fake_post)
    exchange_realtime_sdp("v=0", "zh-CN")

    assert captured["files"]["sdp"] == (None, "v=0", "application/sdp")
    assert captured["files"]["session"][0] is None
