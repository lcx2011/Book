"""Deterministic learning engine — error-driven flow.

Replaces the old spaced-repetition scheduler with a simple, deterministic
learning mechanism:

  preview → shuffled quiz → error rounds → layer recitation →
  cross-layer review → next layer → ... → final full recitation

The backend is intentionally thin: it grades answers, tracks error counts,
manages layer unlocking, and exposes the current stage.  The front-end owns
the quiz queue, error collection, and retry logic.
"""

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AppState, Layer, ReviewLog, Segment
from .pinyin_match import compare

CORRECT_ACCURACY = 0.95


# ---------------------------------------------------------------------------
# AppState helpers
# ---------------------------------------------------------------------------

def _get_or_create_state(session: Session, article_id: int) -> AppState:
    state = session.scalar(select(AppState).where(AppState.article_id == article_id))
    if state is None:
        state = AppState(article_id=article_id, current_layer_index=0, stage="preview")
        session.add(state)
        session.flush()
    return state


def get_state(session: Session, article_id: int) -> dict:
    """Return the full training state for an article."""
    state = _get_or_create_state(session, article_id)

    layers = list(
        session.scalars(select(Layer).where(Layer.article_id == article_id).order_by(Layer.order_index))
    )

    # Auto-unlock the first layer if nothing is unlocked yet
    if layers and not any(seg.unlocked for l in layers for seg in l.segments):
        _unlock_layer(session, layers[0].id)
        session.commit()

    layer_data = []
    for layer in layers:
        segs = layer.segments
        layer_data.append({
            "id": layer.id,
            "order_index": layer.order_index,
            "title": layer.title,
            "segment_count": len(segs),
            "unlocked": any(s.unlocked for s in segs),
            "segments": [
                {
                    "id": s.id,
                    "order_index": s.order_index,
                    "text": s.text,
                    "error_count": s.error_count,
                }
                for s in segs
            ],
        })

    return {
        "stage": state.stage,
        "current_layer_index": state.current_layer_index,
        "total_layers": len(layers),
        "layers": layer_data,
    }


# ---------------------------------------------------------------------------
# Stage advancement
# ---------------------------------------------------------------------------

VALID_STAGES = {"preview", "quiz", "errors", "recite", "cross_review", "final_recite", "completed"}


def advance_stage(session: Session, article_id: int, new_stage: str) -> dict:
    """Set the current training stage."""
    if new_stage not in VALID_STAGES:
        raise ValueError(f"Invalid stage: {new_stage}")
    state = _get_or_create_state(session, article_id)
    state.stage = new_stage
    session.commit()
    return {"stage": state.stage, "current_layer_index": state.current_layer_index}


def advance_layer(session: Session, article_id: int) -> dict:
    """Move to the next layer, unlock its segments, and reset stage to preview."""
    state = _get_or_create_state(session, article_id)
    layers = list(
        session.scalars(select(Layer).where(Layer.article_id == article_id).order_by(Layer.order_index))
    )

    next_index = state.current_layer_index + 1
    if next_index >= len(layers):
        # All layers done → final recitation
        state.stage = "final_recite"
        session.commit()
        return {"stage": state.stage, "current_layer_index": state.current_layer_index}

    state.current_layer_index = next_index
    state.stage = "preview"
    _unlock_layer(session, layers[next_index].id)
    session.commit()
    return {"stage": state.stage, "current_layer_index": state.current_layer_index}


def _unlock_layer(session: Session, layer_id: int) -> None:
    segments = session.scalars(select(Segment).where(Segment.layer_id == layer_id))
    for seg in segments:
        seg.unlocked = True
    session.flush()


# ---------------------------------------------------------------------------
# Grading: single segment
# ---------------------------------------------------------------------------

def grade_segment(session: Session, segment_id: int, recognized_text: str) -> dict:
    """Grade a single segment answer. Updates error_count if wrong."""
    seg = session.get(Segment, segment_id)
    if seg is None:
        raise ValueError(f"Segment {segment_id} not found")

    match = compare(seg.text, recognized_text)
    is_correct = match.accuracy >= CORRECT_ACCURACY

    if not is_correct:
        seg.error_count += 1

    session.add(ReviewLog(
        segment_id=seg.id,
        accuracy=match.accuracy,
        result=match.result,
    ))
    session.commit()

    return {
        "segment_id": seg.id,
        "text": seg.text,
        "per_char": [
            {
                "char": c.char,
                "correct": c.correct,
                "recognized_char": c.recognized_char,
                "graded": c.graded,
            }
            for c in match.per_char
        ],
        "accuracy": match.accuracy,
        "result": match.result,
        "is_correct": is_correct,
    }


# ---------------------------------------------------------------------------
# Grading: layer recitation (all segments of a layer in one text block)
# ---------------------------------------------------------------------------

def grade_recitation(session: Session, article_id: int, layer_id: int, recognized_text: str) -> dict:
    """Grade a whole-layer recitation. Returns per-segment results and wrong IDs."""
    segments = list(
        session.scalars(
            select(Segment)
            .where(Segment.layer_id == layer_id)
            .order_by(Segment.order_index)
        )
    )
    return _grade_multi_segment(session, segments, recognized_text)


def grade_full_recitation(session: Session, article_id: int, recognized_text: str) -> dict:
    """Grade a full-article recitation."""
    segments = list(
        session.scalars(
            select(Segment)
            .where(Segment.article_id == article_id)
            .order_by(Segment.order_index)
        )
    )
    return _grade_multi_segment(session, segments, recognized_text)


def _grade_multi_segment(session: Session, segments: list[Segment], recognized_text: str) -> dict:
    """Core multi-segment grading: concatenate, compare, slice back."""
    block_text = "".join(seg.text for seg in segments)
    block_match = compare(block_text, recognized_text)

    results = []
    wrong_segment_ids = []
    cursor = 0

    for seg in segments:
        length = len(seg.text)
        char_slice = block_match.per_char[cursor: cursor + length]
        cursor += length

        graded_chars = [c for c in char_slice if c.graded]
        correct_count = sum(1 for c in graded_chars if c.correct)
        accuracy = correct_count / len(graded_chars) if graded_chars else 1.0
        is_correct = accuracy >= CORRECT_ACCURACY

        result_label = "correct" if accuracy >= CORRECT_ACCURACY else ("partial" if accuracy >= 0.6 else "wrong")

        if not is_correct:
            wrong_segment_ids.append(seg.id)
            seg.error_count += 1

        session.add(ReviewLog(
            segment_id=seg.id,
            accuracy=accuracy,
            result=result_label,
        ))

        results.append({
            "segment_id": seg.id,
            "text": seg.text,
            "per_char": [
                {
                    "char": c.char,
                    "correct": c.correct,
                    "recognized_char": c.recognized_char,
                    "graded": c.graded,
                }
                for c in char_slice
            ],
            "accuracy": accuracy,
            "result": result_label,
            "is_correct": is_correct,
        })

    overall_accuracy = sum(r["accuracy"] for r in results) / len(results) if results else 0.0
    session.commit()

    return {
        "results": results,
        "overall_accuracy": overall_accuracy,
        "wrong_segment_ids": wrong_segment_ids,
    }


# ---------------------------------------------------------------------------
# Cross-layer review
# ---------------------------------------------------------------------------

def get_cross_review_segments(session: Session, article_id: int, up_to_layer_index: int) -> list[dict]:
    """Return segments from layers 0..up_to_layer_index-1 with error_count >= 2
    and not yet cleared from review."""
    layers = list(
        session.scalars(
            select(Layer)
            .where(Layer.article_id == article_id, Layer.order_index < up_to_layer_index)
            .order_by(Layer.order_index)
        )
    )
    layer_ids = [l.id for l in layers]
    if not layer_ids:
        return []

    segments = list(
        session.scalars(
            select(Segment)
            .where(
                Segment.layer_id.in_(layer_ids),
                Segment.error_count >= 2,
                Segment.cleared_from_review.is_(False),
            )
            .order_by(Segment.order_index)
        )
    )
    return [
        {
            "id": s.id,
            "order_index": s.order_index,
            "text": s.text,
            "error_count": s.error_count,
            "layer_id": s.layer_id,
        }
        for s in segments
    ]


def clear_from_review(session: Session, segment_id: int) -> None:
    """Mark a segment as cleared from cross-layer review (answered correctly)."""
    seg = session.get(Segment, segment_id)
    if seg:
        seg.cleared_from_review = True
        session.commit()


def unclear_from_review(session: Session, segment_id: int) -> None:
    """Mark a segment as needing review again (answered incorrectly in cross-review)."""
    seg = session.get(Segment, segment_id)
    if seg:
        seg.cleared_from_review = False
        seg.error_count += 1
        session.commit()
