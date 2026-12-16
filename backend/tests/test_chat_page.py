"""Checks for the customer chat page (app/static/chat.html, served at /chat).

These are structural checks, not a browser test. The real click-through is
done by hand in a browser. The main safety rule checked here: the page never
inserts text as raw HTML, so a complaint can't inject markup or script.
"""
from fastapi.testclient import TestClient

from app.main import app


def _get_page():
    with TestClient(app) as client:
        return client.get("/chat")


def test_chat_page_is_served_as_html():
    response = _get_page()

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert 'id="login-form"' in response.text
    assert 'id="chat-form"' in response.text
    assert 'id="done-button"' in response.text
    assert "What went wrong?" not in response.text


def test_chat_page_never_inserts_raw_html():
    text = _get_page().text

    assert "innerHTML" not in text
    assert "insertAdjacentHTML" not in text
    assert "document.write" not in text
