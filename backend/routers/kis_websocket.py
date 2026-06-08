"""
한국투자증권 웹소켓 접속키 제공 라우터

기능:
- 웹소켓용 접속키(Approval Key) 발급
- 프론트엔드에 안전하게 접속키 전달

한투 API 제한사항 극복:
- 웹소켓 접속키는 REST API 토큰과 별도로 발급
- 프론트엔드에서 직접 발급하면 앱키/앱시크릿 노출 위험
- 백엔드를 통해 안전하게 접속키 전달
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
import logging

# 로깅 설정
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# KIS 토큰 매니저 임포트
from utils.kis_token_manager import get_token_manager

router = APIRouter()


class WSApprovalKeyResponse(BaseModel):
    """웹소켓 접속키 응답 모델"""
    approval_key: str
    app_key: str
    ws_url: str  # 웹소켓 URL
    expires_in: int  # 초 단위


@router.get("/ws-approval-key", response_model=WSApprovalKeyResponse)
async def get_ws_approval_key() -> WSApprovalKeyResponse:
    """
    웹소켓 접속키(Approval Key) 발급
    
    프론트엔드에서 웹소켓 연결 시 필요한 접속키를 발급합니다.
    
    Returns:
        웹소켓 접속키 응답
        
    Raises:
        HTTPException: 접속키 발급 실패 시
    """
    try:
        token_manager = get_token_manager()
        approval_key = await token_manager.get_ws_approval_key()
        
        if not approval_key:
            raise HTTPException(
                status_code=500,
                detail="웹소켓 접속키 발급 실패"
            )
        
        app_key = token_manager._app_key
        ws_url = token_manager._ws_url
        
        # 토큰 유효기간 (24시간 = 86400초)
        expires_in = 86400
        
        logger.info(f"웹소켓 접속키 발급 완료 (URL: {ws_url})")
        
        return WSApprovalKeyResponse(
            approval_key=approval_key,
            app_key=app_key,
            ws_url=ws_url,
            expires_in=expires_in
        )
        
    except ValueError as e:
        logger.error(f"웹소켓 접속키 설정 오류: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error(f"웹소켓 접속키 발급 오류: {e}")
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


@router.get("/token-status")
async def get_token_status():
    """
    토큰 상태 정보 조회
    
    Returns:
        토큰 상태 딕셔너리
    """
    try:
        token_manager = get_token_manager()
        status = token_manager.get_token_status()
        return status
    except Exception as e:
        logger.error(f"토큰 상태 조회 오류: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"토큰 상태 조회 실패: {str(e)}"
        )
