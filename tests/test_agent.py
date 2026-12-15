"""Unit tests for the CineScout Gemini agent loop using a fake model client."""

from typing import Any
from unittest.mock import MagicMock, patch
import pytest
from google.genai import types

from agent import MAX_STEPS, chat_with_agent


class FakeModelsService:
    """Mock models service that returns staged responses to emulate Gemini multi-turn reasoning."""

    def __init__(self, responses: list[types.GenerateContentResponse]):
        self.responses = list(responses)
        self.call_history: list[dict] = []

    def generate_content(self, model: str, contents: list, config: Any = None):
        self.call_history.append({"model": model, "contents": contents, "config": config})
        if self.responses:
            return self.responses.pop(0)
        # Default fallback response if responses list is exhausted
        text_part = types.Part(text="Default answer.")
        cand = types.Candidate(content=types.Content(role="model", parts=[text_part]))
        return types.GenerateContentResponse(candidates=[cand])


class FakeGenAIClient:
    """Mock genai.Client containing the fake models service."""

    def __init__(self, responses: list[types.GenerateContentResponse]):
        self.models = FakeModelsService(responses)


def _make_function_call_response(name: str, args: dict) -> types.GenerateContentResponse:
    """Create a GenerateContentResponse that triggers a function call."""
    fc = types.FunctionCall(name=name, args=args)
    part = types.Part(function_call=fc)
    cand = types.Candidate(content=types.Content(role="model", parts=[part]))
    return types.GenerateContentResponse(candidates=[cand])


def _make_text_response(text: str) -> types.GenerateContentResponse:
    """Create a GenerateContentResponse that returns a final text answer."""
    part = types.Part(text=text)
    cand = types.Candidate(content=types.Content(role="model", parts=[part]))
    return types.GenerateContentResponse(candidates=[cand])


class TestAgentLoop:
    """Tests covering the hand-written agent tool calling loop."""

    @patch("tools.search_movies")
    def test_single_tool_call_loop(self, mock_search):
        # Tool returns fake search results
        mock_search.return_value = {
            "movies": [
                {"id": 27205, "title": "Inception", "release_date": "2010-07-15", "vote_average": 8.4}
            ],
            "total_results": 1,
        }

        # Step 1: Model requests search_movies tool call
        resp1 = _make_function_call_response("search_movies", {"query": "Inception"})
        # Step 2: Model consumes tool result and provides final answer
        resp2 = _make_text_response("Inception was released in 2010 and received high ratings.")

        fake_client = FakeGenAIClient([resp1, resp2])

        result = chat_with_agent(
            message="Tell me about Inception.",
            history=[],
            client=fake_client,
        )

        assert result["answer"] == "Inception was released in 2010 and received high ratings."
        assert len(result["trace"]) == 1
        assert result["trace"][0]["tool"] == "search_movies"
        assert result["trace"][0]["args"] == {"query": "Inception"}
        assert "Found 1 movies: Inception" in result["trace"][0]["result_preview"]

        # Verify the client was called twice
        assert len(fake_client.models.call_history) == 2
        mock_search.assert_called_once_with(query="Inception")

    def test_direct_answer_without_tools(self):
        resp = _make_text_response("Hello! How can I help you pick a movie today?")
        fake_client = FakeGenAIClient([resp])

        result = chat_with_agent(
            message="Hi!",
            history=[],
            client=fake_client,
        )

        assert result["answer"] == "Hello! How can I help you pick a movie today?"
        assert result["trace"] == []
        assert len(fake_client.models.call_history) == 1

    def test_empty_message(self):
        fake_client = FakeGenAIClient([])
        result = chat_with_agent(message="", history=[], client=fake_client)
        assert "ask a question" in result["answer"]
        assert result["trace"] == []
        assert len(fake_client.models.call_history) == 0

    @patch("tools.get_trending")
    def test_max_steps_cap(self, mock_trending):
        # Mock tool that endlessly gets called
        mock_trending.return_value = {"movies": [{"id": 1, "title": "Trending Movie"}]}

        # Create infinite stream of function calls beyond MAX_STEPS
        infinite_responses = [
            _make_function_call_response("get_trending", {"time_window": "week"})
            for _ in range(MAX_STEPS + 3)
        ]
        fake_client = FakeGenAIClient(infinite_responses)

        result = chat_with_agent(
            message="Keep looping trending",
            history=[],
            client=fake_client,
        )

        assert len(result["trace"]) == MAX_STEPS
        assert len(fake_client.models.call_history) == MAX_STEPS
        assert "maximum" in result["answer"].lower()

    def test_missing_api_key_raises(self, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        with pytest.raises(ValueError) as excinfo:
            chat_with_agent(message="Hello", client=None)
        assert "Missing GEMINI_API_KEY" in str(excinfo.value)

    def test_unknown_tool_handled(self):
        resp1 = _make_function_call_response("non_existent_tool", {})
        resp2 = _make_text_response("Sorry, that tool wasn't available.")
        fake_client = FakeGenAIClient([resp1, resp2])

        result = chat_with_agent(
            message="Run bad tool",
            history=[],
            client=fake_client,
        )

        assert result["answer"] == "Sorry, that tool wasn't available."
        assert len(result["trace"]) == 1
        assert "not recognized" in result["trace"][0]["result_preview"]

    def test_history_preserved_in_contents(self):
        resp = _make_text_response("Sure, here are more comedies.")
        fake_client = FakeGenAIClient([resp])

        history = [
            {"role": "user", "content": "I like comedies."},
            {"role": "assistant", "content": "Great, do you prefer 90s or modern comedies?"},
        ]

        chat_with_agent(
            message="I prefer 90s comedies.",
            history=history,
            client=fake_client,
        )

        sent_contents = fake_client.models.call_history[0]["contents"]
        # History (2 items) + Current message (1 item) = 3 contents
        assert len(sent_contents) == 3
        assert sent_contents[0].role == "user"
        assert sent_contents[0].parts[0].text == "I like comedies."
        assert sent_contents[1].role == "model"
        assert sent_contents[1].parts[0].text == "Great, do you prefer 90s or modern comedies?"
        assert sent_contents[2].role == "user"
        assert sent_contents[2].parts[0].text == "I prefer 90s comedies."
