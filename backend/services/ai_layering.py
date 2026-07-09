"""Splits a classical-Chinese article into layers (chunks) and segments (clauses)
using the DeepSeek API, with a deterministic fallback if the API is unavailable
or returns something that doesn't reconstruct the original text exactly.
"""

import json
import os
import re
from typing import Optional

import httpx

from ..models import Article, Layer, Segment
from .pinyin_match import text_to_normalized_pinyin

DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-v4-pro"

_CLAUSE_BOUNDARY = re.compile(r"([，。；：！？])")

_SYSTEM_PROMPT = (
    "你是文言文教学专家，负责把一篇古文拆分成便于背诵的层级结构。"
    "请把文章切分为若干“层”（layer），每层是若干相邻的完整分句，长度大致在20-40个汉字之间，"
    "并在语义/自然段落边界处断层。每层内部再按标点切分成分句（segment），"
    "每个 segment 必须以标点结尾（除非它是全文最后一个分句）。"
    "严格要求：所有 segment 依次拼接后必须与原文一字不差（包括全部标点符号），不得增删改任何字符。"
    "以 JSON 格式输出，schema 为: "
    '{"layers": [{"segments": ["...", "..."]}, ...]}'
    "，不要输出任何多余的文字或解释。"
)


def _normalize(text: str) -> str:
    return "".join(text.split())


def _split_into_clauses(text: str) -> list[str]:
    parts = _CLAUSE_BOUNDARY.split(text)
    clauses = []
    buf = ""
    for part in parts:
        if not part:
            continue
        buf += part
        if _CLAUSE_BOUNDARY.fullmatch(part):
            clauses.append(buf)
            buf = ""
    if buf:
        clauses.append(buf)
    return clauses


def _naive_split(raw_text: str) -> list[list[str]]:
    """Deterministic fallback: split on punctuation, then group into ~30-char layers."""
    normalized = _normalize(raw_text)
    clauses = _split_into_clauses(normalized)

    layers: list[list[str]] = []
    current: list[str] = []
    current_len = 0
    for clause in clauses:
        current.append(clause)
        current_len += len(clause)
        if current_len >= 30:
            layers.append(current)
            current = []
            current_len = 0
    if current:
        layers.append(current)
    return layers


def _call_deepseek(raw_text: str) -> Optional[list[list[str]]]:
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        return None

    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": raw_text},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.0,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    try:
        with httpx.Client(timeout=120.0) as client:
            resp = client.post(DEEPSEEK_API_URL, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        layers = [layer["segments"] for layer in parsed["layers"]]
    except (httpx.HTTPError, KeyError, ValueError, json.JSONDecodeError):
        return None

    reconstructed = "".join(seg for layer in layers for seg in layer)
    if reconstructed != _normalize(raw_text):
        return None
    return layers


def layer_article(session, article: Article) -> dict:
    """Segment the article, persist Layer/Segment rows, and return a summary.

    Tries DeepSeek first; falls back to a deterministic punctuation-based split
    if the API key is missing, the call fails, or the AI's output doesn't
    reconstruct the source text exactly.
    """
    layers_text = _call_deepseek(article.raw_text)
    used_fallback = False
    if layers_text is None:
        layers_text = _naive_split(article.raw_text)
        used_fallback = True
    else:
        # Enforce strict clause boundaries in case AI grouped multiple clauses
        refined_layers = []
        for layer in layers_text:
            refined = []
            for seg in layer:
                refined.extend(_split_into_clauses(seg))
            if refined:
                refined_layers.append(refined)
        layers_text = refined_layers

    order_index = 0
    for layer_pos, segment_texts in enumerate(layers_text):
        layer = Layer(article_id=article.id, order_index=layer_pos, title=f"第{layer_pos + 1}层")
        session.add(layer)
        session.flush()

        for seg_text in segment_texts:
            segment = Segment(
                article_id=article.id,
                layer_id=layer.id,
                order_index=order_index,
                text=seg_text,
                pinyin_normalized=" ".join(text_to_normalized_pinyin(seg_text)),
            )
            session.add(segment)
            order_index += 1

    session.commit()
    return {"layer_count": len(layers_text), "segment_count": order_index, "used_fallback": used_fallback}
