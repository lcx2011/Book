"""Unit tests for backend/services/scheduler.py"""

import pytest
from sqlalchemy.orm import Session

from backend.models import AppState, Article, Layer, ReviewLog, Segment
from backend.services import scheduler


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_article(db: Session, title: str = "Test") -> Article:
    article = Article(title=title, raw_text="天地玄黄。宇宙洪荒。日月盈昃。")
    db.add(article)
    db.flush()
    return article


def _add_layer(db: Session, article_id: int, order: int, segments: list[str]) -> Layer:
    layer = Layer(article_id=article_id, order_index=order, title=f"第{order + 1}层")
    db.add(layer)
    db.flush()
    order_offset = order * 10
    for idx, text in enumerate(segments):
        from backend.services.pinyin_match import text_to_normalized_pinyin
        seg = Segment(
            article_id=article_id,
            layer_id=layer.id,
            order_index=order_offset + idx,
            text=text,
            pinyin_normalized=" ".join(text_to_normalized_pinyin(text)),
        )
        db.add(seg)
    db.flush()
    return layer


def _seed_article(db: Session) -> Article:
    article = _make_article(db)
    _add_layer(db, article.id, 0, ["天地玄黄。", "宇宙洪荒。"])
    _add_layer(db, article.id, 1, ["日月盈昃。"])
    db.commit()
    return article


# ---------------------------------------------------------------------------
# get_state
# ---------------------------------------------------------------------------

class TestGetState:
    def test_creates_app_state_if_missing(self, db: Session):
        article = _seed_article(db)
        state = scheduler.get_state(db, article.id)
        assert state["stage"] == "preview"
        assert state["current_layer_index"] == 0

    def test_returns_all_layers(self, db: Session):
        article = _seed_article(db)
        state = scheduler.get_state(db, article.id)
        assert state["total_layers"] == 2
        assert len(state["layers"]) == 2

    def test_first_layer_auto_unlocked(self, db: Session):
        article = _seed_article(db)
        state = scheduler.get_state(db, article.id)
        assert state["layers"][0]["unlocked"] is True

    def test_second_layer_not_unlocked_initially(self, db: Session):
        article = _seed_article(db)
        state = scheduler.get_state(db, article.id)
        assert state["layers"][1]["unlocked"] is False


# ---------------------------------------------------------------------------
# advance_stage
# ---------------------------------------------------------------------------

class TestAdvanceStage:
    def test_valid_stage_transition(self, db: Session):
        article = _seed_article(db)
        result = scheduler.advance_stage(db, article.id, "quiz")
        assert result["stage"] == "quiz"

    def test_invalid_stage_raises(self, db: Session):
        article = _seed_article(db)
        with pytest.raises(ValueError, match="Invalid stage"):
            scheduler.advance_stage(db, article.id, "nonsense")

    def test_all_valid_stages_accepted(self, db: Session):
        article = _seed_article(db)
        for stage in scheduler.VALID_STAGES:
            result = scheduler.advance_stage(db, article.id, stage)
            assert result["stage"] == stage


# ---------------------------------------------------------------------------
# advance_layer
# ---------------------------------------------------------------------------

class TestAdvanceLayer:
    def test_increments_layer_index(self, db: Session):
        article = _seed_article(db)
        result = scheduler.advance_layer(db, article.id)
        assert result["current_layer_index"] == 1

    def test_resets_stage_to_preview(self, db: Session):
        article = _seed_article(db)
        scheduler.advance_stage(db, article.id, "quiz")
        result = scheduler.advance_layer(db, article.id)
        assert result["stage"] == "preview"

    def test_beyond_last_layer_sets_final_recite(self, db: Session):
        article = _seed_article(db)
        scheduler.advance_layer(db, article.id)  # → layer 1
        result = scheduler.advance_layer(db, article.id)  # → beyond last
        assert result["stage"] == "final_recite"

    def test_new_layer_segments_unlocked(self, db: Session):
        article = _seed_article(db)
        scheduler.advance_layer(db, article.id)
        state = scheduler.get_state(db, article.id)
        assert state["layers"][1]["unlocked"] is True


# ---------------------------------------------------------------------------
# grade_segment
# ---------------------------------------------------------------------------

class TestGradeSegment:
    def _get_first_segment(self, db: Session, article: Article) -> Segment:
        state = scheduler.get_state(db, article.id)
        seg_id = state["layers"][0]["segments"][0]["id"]
        return db.get(Segment, seg_id)

    def test_correct_answer_no_error_count_increase(self, db: Session):
        article = _seed_article(db)
        seg = self._get_first_segment(db, article)
        original_errors = seg.error_count
        result = scheduler.grade_segment(db, seg.id, seg.text)
        assert result["is_correct"] is True
        db.refresh(seg)
        assert seg.error_count == original_errors

    def test_wrong_answer_increments_error_count(self, db: Session):
        article = _seed_article(db)
        seg = self._get_first_segment(db, article)
        result = scheduler.grade_segment(db, seg.id, "一二三四五六七八九十")
        assert result["is_correct"] is False
        db.refresh(seg)
        assert seg.error_count == 1

    def test_grade_logs_review_entry(self, db: Session):
        article = _seed_article(db)
        seg = self._get_first_segment(db, article)
        scheduler.grade_segment(db, seg.id, seg.text)
        logs = db.query(ReviewLog).filter_by(segment_id=seg.id).all()
        assert len(logs) == 1

    def test_missing_segment_raises(self, db: Session):
        with pytest.raises(ValueError, match="not found"):
            scheduler.grade_segment(db, 99999, "test")

    def test_returns_per_char_breakdown(self, db: Session):
        article = _seed_article(db)
        seg = self._get_first_segment(db, article)
        result = scheduler.grade_segment(db, seg.id, seg.text)
        assert "per_char" in result
        assert len(result["per_char"]) == len(seg.text)


# ---------------------------------------------------------------------------
# cross-layer review
# ---------------------------------------------------------------------------

class TestCrossReview:
    def test_no_reviews_on_fresh_article(self, db: Session):
        article = _seed_article(db)
        scheduler.advance_layer(db, article.id)  # layer_index = 1
        segments = scheduler.get_cross_review_segments(db, article.id, 1)
        assert segments == []

    def test_segment_with_two_errors_appears(self, db: Session):
        article = _seed_article(db)
        state = scheduler.get_state(db, article.id)
        seg_id = state["layers"][0]["segments"][0]["id"]
        # Force two wrong answers
        scheduler.grade_segment(db, seg_id, "一二三四")
        scheduler.grade_segment(db, seg_id, "一二三四")
        scheduler.advance_layer(db, article.id)

        segments = scheduler.get_cross_review_segments(db, article.id, 1)
        assert any(s["id"] == seg_id for s in segments)

    def test_cleared_segment_not_returned(self, db: Session):
        article = _seed_article(db)
        state = scheduler.get_state(db, article.id)
        seg_id = state["layers"][0]["segments"][0]["id"]
        scheduler.grade_segment(db, seg_id, "一二三四")
        scheduler.grade_segment(db, seg_id, "一二三四")
        scheduler.advance_layer(db, article.id)
        scheduler.clear_from_review(db, seg_id)

        segments = scheduler.get_cross_review_segments(db, article.id, 1)
        assert not any(s["id"] == seg_id for s in segments)

    def test_unclear_restores_segment_and_increments_errors(self, db: Session):
        article = _seed_article(db)
        state = scheduler.get_state(db, article.id)
        seg_id = state["layers"][0]["segments"][0]["id"]
        scheduler.grade_segment(db, seg_id, "一二三四")
        scheduler.grade_segment(db, seg_id, "一二三四")
        scheduler.advance_layer(db, article.id)
        scheduler.clear_from_review(db, seg_id)
        scheduler.unclear_from_review(db, seg_id)

        seg = db.get(Segment, seg_id)
        assert seg.cleared_from_review is False
        assert seg.error_count == 3


# ---------------------------------------------------------------------------
# grade_recitation (multi-segment)
# ---------------------------------------------------------------------------

class TestGradeRecitation:
    def test_correct_full_recitation(self, db: Session):
        article = _seed_article(db)
        layer_id = scheduler.get_state(db, article.id)["layers"][0]["id"]
        full_text = "天地玄黄。宇宙洪荒。"
        result = scheduler.grade_recitation(db, article.id, layer_id, full_text)
        assert result["overall_accuracy"] > 0.9

    def test_wrong_full_recitation(self, db: Session):
        article = _seed_article(db)
        layer_id = scheduler.get_state(db, article.id)["layers"][0]["id"]
        result = scheduler.grade_recitation(db, article.id, layer_id, "一二三四五六七八九十")
        assert result["overall_accuracy"] < 0.5
        assert len(result["wrong_segment_ids"]) > 0
