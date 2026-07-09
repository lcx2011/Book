from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from ..services import tts as tts_service

router = APIRouter(prefix="/api/tts", tags=["tts"])


class SynthesizeRequest(BaseModel):
    text: str
    voice: str = "Cherry"


@router.post("/synthesize")
def synthesize(payload: SynthesizeRequest):
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="text must not be empty")
    try:
        pcm_bytes = tts_service.synthesize(payload.text, payload.voice)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except TimeoutError as e:
        raise HTTPException(status_code=504, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TTS failed: {e}")
    return Response(content=pcm_bytes, media_type="audio/pcm")
