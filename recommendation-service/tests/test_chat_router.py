"""HTTP-level test for `POST /chat` — `TestClient` with the real
`ChatService` wiring, an `HttpxGeminiClient` built with an empty API key and a fake product
client, so no network is used.
"""
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.repositories.gemini_client import HttpxGeminiClient
from app.services.chat_service import ChatService, get_chat_service

client = TestClient(app)


class _FakeRecorder:
    def __init__(self) -> None:
        self.calls = 0

    async def record(self, status, result) -> None:
        self.calls += 1


class _FakeProductClient:
    def __init__(self) -> None:
        self.calls = 0

    async def list_catalog(self) -> list:
        self.calls += 1
        return []


def teardown_function() -> None:
    app.dependency_overrides.clear()


def test_chat_returns_503_when_the_gemini_api_key_is_empty() -> None:
    products = _FakeProductClient()
    recorder = _FakeRecorder()
    settings = Settings(GEMINI_API_KEY="", GEMINI_MODEL="some-model")
    app.dependency_overrides[get_chat_service] = lambda: ChatService(
        products, HttpxGeminiClient(settings), settings, recorder
    )

    response = client.post("/chat", json={"messages": [{"role": "user", "content": "Hello"}]})

    assert response.status_code == 503
    body = response.json()
    assert body["success"] is False
    assert body["message"] == "The AI assistant is not set up."
    assert body["error"]["code"] == "SERVICE_UNAVAILABLE"
    # Disabled chat answers before reading the catalog.
    assert products.calls == 0
    # No call was made, so there is no usage to save.
    assert recorder.calls == 0
