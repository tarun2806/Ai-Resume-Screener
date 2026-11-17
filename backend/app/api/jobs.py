from fastapi import APIRouter, HTTPException, Request, Depends
from pydantic import BaseModel
from app.auth import get_current_user
from app.ratelimit import limiter
from app.services.nlp_processor import AdvancedNLPProcessor

router = APIRouter()
processor = AdvancedNLPProcessor()

class JobRequest(BaseModel):
    description: str

@router.post("/analyze")
@limiter.limit("30/minute")
async def analyze_job(
    request: Request,
    job: JobRequest,
    _user=Depends(get_current_user),
):
    if len(job.description) < 50:
        raise HTTPException(status_code=400, detail="Job description too short (min 50 chars)")

    try:
        result = processor.process_jd(job.description)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
