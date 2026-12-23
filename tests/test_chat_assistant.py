import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import pytest
from openai import BadRequestError
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from chat_assistant import (
    GROQ_MODEL,
    ask_hosted_model,
    build_comparison_context
)


def test_hosted_request_uses_context_and_conversation(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-token")
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content="Test answer.")
            )
        ]
    )

    with patch("chat_assistant.OpenAI", return_value=client) as openai_client:
        answer = ask_hosted_model(
            "Which policy is cheapest?",
            '{"companies": ["Example"]}',
            [{"role": "user", "content": "Compare the policies."}]
        )

    openai_client.assert_called_once_with(
        api_key="test-token",
        base_url="https://api.groq.com/openai/v1",
        timeout=120,
        max_retries=0
    )
    payload = client.chat.completions.create.call_args.kwargs
    assert answer == "Test answer."
    assert payload["model"] == GROQ_MODEL
    assert payload["max_completion_tokens"] == 2048
    assert set(payload) == {
        "model",
        "messages",
        "max_completion_tokens"
    }
    assert all(
        message["role"] != "system"
        for message in payload["messages"]
    )
    assert payload["messages"][-2]["content"] == "Compare the policies."
    assert "Which policy is cheapest?" in payload["messages"][-1]["content"]


def test_hosted_request_requires_api_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        ask_hosted_model("Question", "{}")


def test_hosted_request_shows_provider_validation_message(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-token")
    response = httpx.Response(
        400,
        request=httpx.Request(
            "POST",
            "https://api.groq.com/openai/v1/chat/completions"
        ),
        content=b'{"error":{"message":"Unsupported request parameter."}}'
    )
    error = BadRequestError(
        "Bad Request",
        response=response,
        body={"error": {"message": "Unsupported request parameter."}}
    )
    client = Mock()
    client.chat.completions.create.side_effect = error

    with patch("chat_assistant.OpenAI", return_value=client):
        with pytest.raises(
            RuntimeError,
            match="HTTP 400.*Unsupported request parameter"
        ):
            ask_hosted_model("Question", "{}")


def test_empty_provider_error_includes_request_id(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-token")
    response = httpx.Response(
        400,
        request=httpx.Request(
            "POST",
            "https://api.groq.com/openai/v1/chat/completions"
        ),
        headers={"x-request-id": "test-request"}
    )
    error = BadRequestError(
        "Bad Request",
        response=response,
        body=None
    )
    client = Mock()
    client.chat.completions.create.side_effect = error

    with patch("chat_assistant.OpenAI", return_value=client):
        with pytest.raises(
            RuntimeError,
            match="HTTP 400.*Request ID: test-request"
        ):
            ask_hosted_model("Question", "{}")


def test_comparison_chat_requires_consent(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-token")
    app = AppTest.from_file(
        str(ROOT / "src" / "app.py"),
        default_timeout=45
    )
    app.session_state["active_page"] = "Comparison Chat"
    app.session_state["extracted_documents"] = [{
        "insurer_name": "Example Insurer",
        "coverages": [],
        "premium_adjustments": []
    }]
    app.run()

    assert app.chat_input[0].disabled

    app.checkbox[0].set_value(True)
    app.run()
    assert not app.chat_input[0].disabled


def test_comparison_workspace_shows_one_chart_coverage_and_chat(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    app = AppTest.from_file(
        str(ROOT / "src" / "app.py"),
        default_timeout=45
    )
    app.session_state["active_page"] = "Compare Documents"
    app.session_state["extracted_documents"] = [
        {
            "insurer_name": "Example Insurer A",
            "base_premium": 1200,
            "declared_total": 1350,
            "coverages": [{
                "coverage_name": "Collision",
                "limit": "$20,000",
                "deductible": "$500",
                "base_premium": 450
            }],
            "premium_adjustments": []
        },
        {
            "insurer_name": "Example Insurer B",
            "base_premium": 1400,
            "declared_total": 1550,
            "coverages": [{
                "coverage_name": "Collision",
                "limit": "$25,000",
                "deductible": "$500",
                "base_premium": 550
            }],
            "premium_adjustments": []
        }
    ]
    app.run()

    assert not app.exception
    assert len(app.get("plotly_chart")) == 1
    assert len(app.chat_input) == 1
    assert any(
        "coverage-matrix" in element.value
        for element in app.markdown
    )


def test_connection_test_sends_no_document_data(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-token")
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content="OK")
            )
        ]
    )
    app = AppTest.from_file(
        str(ROOT / "src" / "app.py"),
        default_timeout=45
    )
    app.session_state["active_page"] = "Comparison Chat"
    app.session_state["extracted_documents"] = []

    with patch("chat_assistant.OpenAI", return_value=client):
        app.run()
        connection_test = next(
            button
            for button in app.button
            if button.label.startswith("Test Groq connection")
        )
        connection_test.click()
        app.run()

    sent_messages = client.chat.completions.create.call_args.kwargs[
        "messages"
    ]
    assert sent_messages == [{
        "role": "user",
        "content": "Reply only with OK."
    }]
    message_content = " ".join(
        message["content"]
        for message in sent_messages
    )
    assert "PRIVATE-POLICY-NUMBER" not in message_content
    assert "private-declaration.pdf" not in message_content


def test_cloud_context_includes_filename_but_excludes_file_data():
    context = build_comparison_context([{
        "insurer_name": "Example Insurer",
        "source_document": "private-declaration.pdf",
        "pdf_bytes": b"private PDF data",
        "coverages": [],
        "premium_adjustments": []
    }])

    assert "private PDF data" not in context
    assert "private-declaration.pdf" in context
