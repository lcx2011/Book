from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    raw_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    layers: Mapped[list["Layer"]] = relationship(
        back_populates="article", cascade="all, delete-orphan", order_by="Layer.order_index"
    )
    segments: Mapped[list["Segment"]] = relationship(
        back_populates="article", cascade="all, delete-orphan", order_by="Segment.order_index"
    )
    app_state: Mapped[Optional["AppState"]] = relationship(
        back_populates="article", cascade="all, delete-orphan"
    )


class Layer(Base):
    __tablename__ = "layers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id"))
    order_index: Mapped[int] = mapped_column(Integer)
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    article: Mapped["Article"] = relationship(back_populates="layers")
    segments: Mapped[list["Segment"]] = relationship(
        back_populates="layer", order_by="Segment.order_index"
    )


class Segment(Base):
    """The smallest memorization unit — one clause between punctuation marks.

    order_index is global across the whole article (not reset per layer) so that
    "next segment" lookups work seamlessly across layer boundaries.
    """

    __tablename__ = "segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id"))
    layer_id: Mapped[int] = mapped_column(ForeignKey("layers.id"))
    order_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    pinyin_normalized: Mapped[str] = mapped_column(Text)

    # Error tracking for the new deterministic learning flow
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    cleared_from_review: Mapped[bool] = mapped_column(Boolean, default=False)
    unlocked: Mapped[bool] = mapped_column(Boolean, default=False)

    article: Mapped["Article"] = relationship(back_populates="segments")
    layer: Mapped["Layer"] = relationship(back_populates="segments")
    review_logs: Mapped[list["ReviewLog"]] = relationship(
        back_populates="segment", cascade="all, delete-orphan"
    )


class ReviewLog(Base):
    __tablename__ = "review_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    segment_id: Mapped[int] = mapped_column(ForeignKey("segments.id"))
    accuracy: Mapped[float] = mapped_column(Float)
    result: Mapped[str] = mapped_column(String(16))  # correct | partial | wrong
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    segment: Mapped["Segment"] = relationship(back_populates="review_logs")


class AppState(Base):
    """Single-row table tracking learning progress per article."""

    __tablename__ = "app_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id"), unique=True)
    current_layer_index: Mapped[int] = mapped_column(Integer, default=0)
    stage: Mapped[str] = mapped_column(String(32), default="preview")

    article: Mapped["Article"] = relationship(back_populates="app_state")
