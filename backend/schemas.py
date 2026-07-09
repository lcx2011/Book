from typing import Optional

from pydantic import BaseModel


class ArticleCreate(BaseModel):
    title: str
    raw_text: str


class SegmentOut(BaseModel):
    id: int
    order_index: int
    text: str
    error_count: int
    unlocked: bool

    class Config:
        from_attributes = True


class LayerOut(BaseModel):
    id: int
    order_index: int
    title: Optional[str]
    segments: list[SegmentOut]

    class Config:
        from_attributes = True


class ArticleOut(BaseModel):
    id: int
    title: str
    raw_text: str
    layers: list[LayerOut]

    class Config:
        from_attributes = True


class ArticleSummary(BaseModel):
    id: int
    title: str
    created_at: str


class AnswerSubmit(BaseModel):
    segment_id: int
    recognized_text: str


class ReciteSubmit(BaseModel):
    recognized_text: str


class AdvanceStage(BaseModel):
    stage: str
