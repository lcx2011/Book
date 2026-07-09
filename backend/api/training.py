from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Article
from ..schemas import AdvanceStage, AnswerSubmit, ReciteSubmit
from ..services import scheduler

router = APIRouter(prefix="/api/training", tags=["training"])


def _require_article(session: Session, article_id: int) -> Article:
    article = session.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="article not found")
    return article


@router.get("/{article_id}/state")
def get_state(article_id: int, session: Session = Depends(get_session)):
    _require_article(session, article_id)
    return scheduler.get_state(session, article_id)


@router.post("/{article_id}/advance")
def advance_stage(article_id: int, payload: AdvanceStage, session: Session = Depends(get_session)):
    """Frontend notifies backend to switch to a new stage."""
    _require_article(session, article_id)
    try:
        return scheduler.advance_stage(session, article_id, payload.stage)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{article_id}/advance_layer")
def advance_layer(article_id: int, session: Session = Depends(get_session)):
    """Move to the next layer."""
    _require_article(session, article_id)
    return scheduler.advance_layer(session, article_id)


@router.post("/{article_id}/grade")
def grade_segment(article_id: int, payload: AnswerSubmit, session: Session = Depends(get_session)):
    """Grade a single segment answer."""
    _require_article(session, article_id)
    try:
        return scheduler.grade_segment(session, payload.segment_id, payload.recognized_text)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{article_id}/recite")
def recite_layer(article_id: int, payload: ReciteSubmit, session: Session = Depends(get_session)):
    """Grade a whole-layer recitation using the current layer."""
    _require_article(session, article_id)
    state = scheduler.get_state(session, article_id)
    layer_index = state["current_layer_index"]
    layers = state["layers"]
    if layer_index >= len(layers):
        raise HTTPException(status_code=400, detail="no current layer")
    layer_id = layers[layer_index]["id"]
    return scheduler.grade_recitation(session, article_id, layer_id, payload.recognized_text)


@router.post("/{article_id}/final_recite")
def final_recite(article_id: int, payload: ReciteSubmit, session: Session = Depends(get_session)):
    """Grade a full-article recitation."""
    _require_article(session, article_id)
    return scheduler.grade_full_recitation(session, article_id, payload.recognized_text)


@router.get("/{article_id}/cross_review")
def cross_review(article_id: int, session: Session = Depends(get_session)):
    """Get segments needing cross-layer review."""
    _require_article(session, article_id)
    state = scheduler.get_state(session, article_id)
    segments = scheduler.get_cross_review_segments(session, article_id, state["current_layer_index"])
    return {"segments": segments}


@router.post("/{article_id}/clear_review/{segment_id}")
def clear_review(article_id: int, segment_id: int, session: Session = Depends(get_session)):
    """Mark a segment as cleared from cross-layer review."""
    _require_article(session, article_id)
    scheduler.clear_from_review(session, segment_id)
    return {"ok": True}


@router.post("/{article_id}/unclear_review/{segment_id}")
def unclear_review(article_id: int, segment_id: int, session: Session = Depends(get_session)):
    """Mark a segment as needing review again."""
    _require_article(session, article_id)
    scheduler.unclear_from_review(session, segment_id)
    return {"ok": True}
