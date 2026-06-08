"""
한국투자증권 API 상태 조회 라우터

기능:
- 레이트 리미터 상태 조회
- 서킷 브레이커 상태 조회
- 토큰 상태 조회
- 사용자 알림 ("거래소 서버 지연")

한투 API 제한사항 극복:
- 사용자에게 현재 상태 전달로 UX 개선
- 서킷 브레이커 차단 시 사용자 알림
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
import logging

# 로깅 설정
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 레이트 리미터 임포트
from utils.rate_limiter import get_rate_limiter

# 토큰 매니저 임포트
from utils.kis_token_manager import get_token_manager

router = APIRouter()


class KISStatusResponse(BaseModel):
    """KIS API 상태 응답 모델"""
    rate_limiter: dict
    token_manager: dict
    is_blocked: bool
    message: Optional[str]


@router.get("/status", response_model=KISStatusResponse)
async def get_kis_status() -> KISStatusResponse:
    """
    KIS API 상태 조회
    
    Returns:
        KIS API 상태 응답
    """
    try:
        rate_limiter = get_rate_limiter()
        token_manager = get_token_manager()
        
        rate_limiter_status = rate_limiter.get_status()
        token_manager_status = token_manager.get_token_status()
        
        is_blocked = rate_limiter_status["is_blocked"]
        
        # 차단 상태에 따른 메시지
        message = None
        if is_blocked:
            message = "거래소 서버 지연 - 잠시 후 다시 시도해주세요"
        
        return KISStatusResponse(
            rate_limiter=rate_limiter_status,
            token_manager=token_manager_status,
            is_blocked=is_blocked,
            message=message
        )
        
    except Exception as e:
        logger.error(f"KIS 상태 조회 오류: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"KIS 상태 조회 실패: {str(e)}"
        )
