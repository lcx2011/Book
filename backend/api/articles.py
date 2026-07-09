from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Article
from ..schemas import ArticleCreate, ArticleOut, ArticleSummary
from ..services.ai_layering import layer_article

router = APIRouter(prefix="/api/articles", tags=["articles"])


@router.get("", response_model=list[ArticleSummary])
def list_articles(session: Session = Depends(get_session)):
    articles = session.scalars(select(Article).order_by(Article.created_at.desc()))
    return [
        ArticleSummary(id=a.id, title=a.title, created_at=a.created_at.isoformat())
        for a in articles
    ]


@router.post("", response_model=ArticleOut)
def create_article(payload: ArticleCreate, response: Response, session: Session = Depends(get_session)):
    article = Article(title=payload.title, raw_text=payload.raw_text)
    session.add(article)
    session.flush()

    summary = layer_article(session, article)
    session.refresh(article)
    if summary["used_fallback"]:
        response.headers["X-Used-Fallback"] = "true"
    return article


@router.get("/{article_id}", response_model=ArticleOut)
def get_article(article_id: int, session: Session = Depends(get_session)):
    article = session.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="article not found")
    return article


@router.delete("/{article_id}")
def delete_article(article_id: int, session: Session = Depends(get_session)):
    article = session.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="article not found")
    session.delete(article)
    session.commit()
    return {"ok": True}
