"""Tests for CineScout Flask routes and error handling."""

from unittest.mock import patch
import pytest

from app import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


class TestAppRoutes:
    """Tests for HTTP endpoints."""

    def test_index_page(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert b"CineScout" in response.data
        assert b"Tools used" in response.data or b"chat-wrapper" in response.data

    def test_health(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.get_json() == {"status": "ok"}

    def test_missing_message_returns_400(self, client):
        response = client.post("/api/chat", json={})
        assert response.status_code == 400
        assert "Missing message" in response.get_json()["error"]

    def test_missing_gemini_key_returns_500(self, client, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        response = client.post("/api/chat", json={"message": "Find movies"})
        assert response.status_code == 500
        data = response.get_json()
        assert "GEMINI_API_KEY" in data["error"]

    def test_missing_tmdb_key_returns_500(self, client, monkeypatch):
        monkeypatch.delenv("TMDB_API_KEY", raising=False)
        response = client.post("/api/chat", json={"message": "Find movies"})
        assert response.status_code == 500
        data = response.get_json()
        assert "TMDB_API_KEY" in data["error"]

    @patch("app.chat_with_agent")
    def test_chat_success(self, mock_chat, client):
        mock_chat.return_value = {
            "answer": "Here is Inception.",
            "trace": [
                {
                    "tool": "search_movies",
                    "args": {"query": "Inception"},
                    "result_preview": "Found 1 movies: Inception",
                }
            ],
        }

        payload = {
            "message": "Find Inception",
            "history": [{"role": "user", "content": "Hi"}],
        }
        response = client.post("/api/chat", json=payload)
        assert response.status_code == 200
        data = response.get_json()
        assert data["answer"] == "Here is Inception."
        assert len(data["trace"]) == 1
        assert data["trace"][0]["tool"] == "search_movies"

    @patch("app.chat_with_agent")
    def test_chat_agent_exception_returns_500(self, mock_chat, client):
        mock_chat.side_effect = RuntimeError("Gemini service unavailable")
        response = client.post("/api/chat", json={"message": "Hello"})
        assert response.status_code == 500
        assert "Gemini service unavailable" in response.get_json()["error"]
