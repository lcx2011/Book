"""Integration tests for the articles and training REST endpoints."""

from unittest.mock import patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_FAKE_LAYER_RESULT = {
    "layer_count": 2,
    "segment_count": 4,
    "used_fallback": False,
}

# Patch path for layer_article used inside articles.py
_PATCH_LAYER = "backend.api.articles.layer_article"


def _create_article(client, title="论语节选", text="学而时习之，不亦说乎。有朋自远方来，不亦乐乎。"):
    """Helper: POST /api/articles with the AI call mocked."""
    with patch(_PATCH_LAYER) as mock_layer:
        mock_layer.side_effect = _real_layer_article
        resp = client.post("/api/articles", json={"title": title, "raw_text": text})
    return resp


def _real_layer_article(session, article):
    """Call the actual (fallback) layer_article so DB rows are created for real."""
    from backend.services.ai_layering import layer_article
    return layer_article(session, article)


# ---------------------------------------------------------------------------
# GET /api/articles
# ---------------------------------------------------------------------------

class TestListArticles:
    def test_empty(self, client):
        resp = client.get("/api/articles")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_returns_created_articles(self, client):
        _create_article(client)
        resp = client.get("/api/articles")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["title"] == "论语节选"

    def test_multiple_articles(self, client):
        _create_article(client, title="A", text="天地玄黄。")
        _create_article(client, title="B", text="宇宙洪荒。")
        resp = client.get("/api/articles")
        titles = {a["title"] for a in resp.json()}
        assert titles == {"A", "B"}


# ---------------------------------------------------------------------------
# POST /api/articles
# ---------------------------------------------------------------------------

class TestCreateArticle:
    def test_success(self, client):
        resp = _create_article(client)
        assert resp.status_code == 200
        body = resp.json()
        assert body["title"] == "论语节选"
        assert "layers" in body
        assert len(body["layers"]) > 0

    def test_creates_segments(self, client):
        resp = _create_article(client)
        assert resp.status_code == 200
        body = resp.json()
        all_segments = [seg for layer in body["layers"] for seg in layer["segments"]]
        assert len(all_segments) > 0

    def test_missing_title_returns_422(self, client):
        resp = client.post("/api/articles", json={"raw_text": "天地玄黄。"})
        assert resp.status_code == 422

    def test_missing_raw_text_returns_422(self, client):
        resp = client.post("/api/articles", json={"title": "Test"})
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# GET /api/articles/{id}
# ---------------------------------------------------------------------------

class TestGetArticle:
    def test_get_existing(self, client):
        created = _create_article(client).json()
        resp = client.get(f"/api/articles/{created['id']}")
        assert resp.status_code == 200
        assert resp.json()["id"] == created["id"]

    def test_get_nonexistent_returns_404(self, client):
        resp = client.get("/api/articles/99999")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /api/articles/{id}
# ---------------------------------------------------------------------------

class TestDeleteArticle:
    def test_delete_existing(self, client):
        created = _create_article(client).json()
        resp = client.delete(f"/api/articles/{created['id']}")
        assert resp.status_code == 200
        # Should be gone
        resp2 = client.get(f"/api/articles/{created['id']}")
        assert resp2.status_code == 404

    def test_delete_nonexistent_returns_404(self, client):
        resp = client.delete("/api/articles/99999")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Training endpoints
# ---------------------------------------------------------------------------

class TestTrainingState:
    def test_get_state(self, client):
        article = _create_article(client).json()
        resp = client.get(f"/api/training/{article['id']}/state")
        assert resp.status_code == 200
        state = resp.json()
        assert "stage" in state
        assert "layers" in state

    def test_state_nonexistent_article_returns_404(self, client):
        resp = client.get("/api/training/99999/state")
        assert resp.status_code == 404


class TestAdvanceStageEndpoint:
    def test_valid_stage(self, client):
        article = _create_article(client).json()
        resp = client.post(f"/api/training/{article['id']}/advance", json={"stage": "quiz"})
        assert resp.status_code == 200
        assert resp.json()["stage"] == "quiz"

    def test_invalid_stage_returns_400(self, client):
        article = _create_article(client).json()
        resp = client.post(f"/api/training/{article['id']}/advance", json={"stage": "INVALID"})
        assert resp.status_code == 400

    def test_nonexistent_article_returns_404(self, client):
        resp = client.post("/api/training/99999/advance", json={"stage": "quiz"})
        assert resp.status_code == 404


class TestGradeSegmentEndpoint:
    def _get_first_segment_id(self, client, article_id: int) -> int:
        state = client.get(f"/api/training/{article_id}/state").json()
        return state["layers"][0]["segments"][0]["id"]

    def _get_segment_text(self, client, article_id: int) -> tuple[int, str]:
        state = client.get(f"/api/training/{article_id}/state").json()
        seg = state["layers"][0]["segments"][0]
        return seg["id"], seg["text"]

    def test_correct_answer(self, client):
        article = _create_article(client).json()
        seg_id, seg_text = self._get_segment_text(client, article["id"])
        resp = client.post(
            f"/api/training/{article['id']}/grade",
            json={"segment_id": seg_id, "recognized_text": seg_text},
        )
        assert resp.status_code == 200
        result = resp.json()
        assert result["is_correct"] is True
        assert "per_char" in result

    def test_wrong_answer(self, client):
        article = _create_article(client).json()
        seg_id = self._get_first_segment_id(client, article["id"])
        resp = client.post(
            f"/api/training/{article['id']}/grade",
            json={"segment_id": seg_id, "recognized_text": "一二三四五六七八"},
        )
        assert resp.status_code == 200
        assert resp.json()["is_correct"] is False

    def test_nonexistent_article_returns_404(self, client):
        resp = client.post(
            "/api/training/99999/grade",
            json={"segment_id": 1, "recognized_text": "test"},
        )
        assert resp.status_code == 404

    def test_nonexistent_segment_returns_400(self, client):
        article = _create_article(client).json()
        resp = client.post(
            f"/api/training/{article['id']}/grade",
            json={"segment_id": 99999, "recognized_text": "test"},
        )
        assert resp.status_code == 400


class TestAdvanceLayerEndpoint:
    def test_advance_layer(self, client):
        article = _create_article(client).json()
        resp = client.post(f"/api/training/{article['id']}/advance_layer")
        assert resp.status_code == 200
        result = resp.json()
        assert result["current_layer_index"] == 1 or result["stage"] == "final_recite"

    def test_nonexistent_article_returns_404(self, client):
        resp = client.post("/api/training/99999/advance_layer")
        assert resp.status_code == 404


class TestHealthEndpoint:
    def test_health_ok(self, client):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}
