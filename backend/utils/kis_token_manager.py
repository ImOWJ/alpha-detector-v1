"""
한국투자증권(KIS) 토큰 매니저

기능:
- REST API용 OAuth 토큰과 웹소켓용 접속키(Approval Key) 분리 관리
- Cache Stampede 방지 (asyncio.Lock 사용)
- 백그라운드 자동 갱신 (만료 1시간 전)
- 싱글톤 패턴으로 전역 인스턴스 관리

한투 API 제한사항 극복:
- 토큰 만료 시 동시 요청이 재발급을 시도하는 Cache Stampede 방지
- 24시간 토큰 유효기간 고려한 자동 갱신
- REST API와 웹소켓의 다른 인증 방식 분리
"""

import asyncio
import httpx
import os
from datetime import datetime, timedelta
from typing import Optional
import logging

# 로깅 설정
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class KISTokenManager:
    """
    한국투자증권 토큰 매니저 (싱글톤)
    
    REST API용 OAuth 토큰과 웹소켓용 접속키(Approval Key)를
    분리 관리하고 Cache Stampede를 방지합니다.
    """
    
    _instance: Optional['KISTokenManager'] = None
    _lock = asyncio.Lock()
    
    def __new__(cls):
        """싱글톤 패턴 구현"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """초기화 (싱글톤이므로 한 번만 실행)"""
        if hasattr(self, '_initialized'):
            return
        
        self._initialized = True
        
        # REST API 토큰
        self._rest_token: Optional[str] = None
        self._rest_token_expiry: Optional[datetime] = None
        self._rest_token_lock = asyncio.Lock()
        
        # 웹소켓 접속키 (Approval Key)
        self._ws_approval_key: Optional[str] = None
        self._ws_approval_key_expiry: Optional[datetime] = None
        self._ws_approval_key_lock = asyncio.Lock()
        
        # 환경 변수
        self._app_key = os.getenv("KOREA_INVESTMENT_APP_KEY")
        self._app_secret = os.getenv("KOREA_INVESTMENT_APP_SECRET")
        self._mode = os.getenv("KOREA_INVESTMENT_MODE", "mock")  # mock 또는 real
        
        # API URL 설정 (모드별)
        if self._mode == "mock":
            self._rest_api_base = "https://openapivts.koreainvestment.com:29443"
            self._ws_url = "ws://ops.koreainvestment.com:31000"
            logger.info("모의투자 모드로 설정됨")
        else:
            self._rest_api_base = "https://openapi.koreainvestment.com:9443"
            self._ws_url = "ws://ops.koreainvestment.com:21000"
            logger.info("실전투자 모드로 설정됨")
        
        # 토큰 유효기간 (24시간)
        self._token_validity_hours = 24
        
        # 갱신 타이밍 (만료 1시간 전)
        self._renewal_threshold_hours = 1
        
        logger.info("KIS Token Manager 초기화 완료")
    
    async def get_rest_token(self) -> str:
        """
        REST API용 OAuth 토큰 가져오기
        
        Returns:
            유효한 OAuth 토큰
            
        Raises:
            ValueError: 환경 변수 미설정 시
            Exception: 토큰 발급 실패 시
        """
        if not self._app_key or not self._app_secret:
            raise ValueError("한국투자증권 API 키가 설정되지 않았습니다.")
        
        # 토큰이 유효하고 갱신이 필요 없으면 바로 반환
        if self._is_token_valid(self._rest_token, self._rest_token_expiry):
            return self._rest_token
        
        # 토큰 갱신 필요 (Cache Stampede 방지를 위해 Lock 사용)
        async with self._rest_token_lock:
            # Lock 획득 후 다시 확인 (다른 요청이 이미 갱신했을 수 있음)
            if self._is_token_valid(self._rest_token, self._rest_token_expiry):
                return self._rest_token
            
            # 토큰 재발급
            logger.info("REST API 토큰 재발급 시작")
            token = await self._issue_rest_token()
            
            if token:
                self._rest_token = token
                self._rest_token_expiry = datetime.now() + timedelta(hours=self._token_validity_hours)
                logger.info(f"REST API 토큰 재발급 완료 (만료: {self._rest_token_expiry})")
                return token
            else:
                # 발급 실패 시 기존 토큰이 있으면 반환 (폴백)
                if self._rest_token:
                    logger.warning("토큰 발급 실패, 기존 토큰 사용 (폴백)")
                    return self._rest_token
                else:
                    raise Exception("REST API 토큰 발급 실패")
    
    async def get_ws_approval_key(self) -> str:
        """
        웹소켓용 접속키(Approval Key) 가져오기
        
        Returns:
            유효한 접속키
            
        Raises:
            ValueError: 환경 변수 미설정 시
            Exception: 접속키 발급 실패 시
        """
        if not self._app_key or not self._app_secret:
            raise ValueError("한국투자증권 API 키가 설정되지 않았습니다.")
        
        # 접속키가 유효하고 갱신이 필요 없으면 바로 반환
        if self._is_token_valid(self._ws_approval_key, self._ws_approval_key_expiry):
            return self._ws_approval_key
        
        # 접속키 갱신 필요 (Cache Stampede 방지를 위해 Lock 사용)
        async with self._ws_approval_key_lock:
            # Lock 획득 후 다시 확인 (다른 요청이 이미 갱신했을 수 있음)
            if self._is_token_valid(self._ws_approval_key, self._ws_approval_key_expiry):
                return self._ws_approval_key
            
            # 접속키 재발급
            logger.info("웹소켓 접속키 재발급 시작")
            approval_key = await self._issue_ws_approval_key()
            
            if approval_key:
                self._ws_approval_key = approval_key
                self._ws_approval_key_expiry = datetime.now() + timedelta(hours=self._token_validity_hours)
                logger.info(f"웹소켓 접속키 재발급 완료 (만료: {self._ws_approval_key_expiry})")
                return approval_key
            else:
                # 발급 실패 시 기존 접속키가 있으면 반환 (폴백)
                if self._ws_approval_key:
                    logger.warning("접속키 발급 실패, 기존 접속키 사용 (폴백)")
                    return self._ws_approval_key
                else:
                    raise Exception("웹소켓 접속키 발급 실패")
    
    def _is_token_valid(self, token: Optional[str], expiry: Optional[datetime]) -> bool:
        """
        토큰 유효성 확인
        
        Args:
            token: 토큰 문자열
            expiry: 만료 시간
            
        Returns:
            유효하면 True, 그렇지 않으면 False
        """
        if not token or not expiry:
            return False
        
        # 만료 1시간 전부터 갱신 필요
        renewal_threshold = datetime.now() + timedelta(hours=self._renewal_threshold_hours)
        return expiry > renewal_threshold
    
    async def _issue_rest_token(self) -> Optional[str]:
        """
        REST API용 OAuth 토큰 발급
        
        한투 API 엔드포인트 (모드별):
        - 모의투자: https://openapivts.koreainvestment.com:29443/oauth2/tokenP
        - 실전투자: https://openapi.koreainvestment.com:9443/oauth2/tokenP
        
        Returns:
            발급된 토큰 또는 None (실패 시)
        """
        try:
            import json
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    f"{self._rest_api_base}/oauth2/tokenP",
                    headers={
                        "content-type": "application/json"
                    },
                    data=json.dumps({
                        "grant_type": "client_credentials",
                        "appkey": self._app_key,
                        "appsecret": self._app_secret
                    })
                )
                
                if response.status_code == 200:
                    data = response.json()
                    token = data.get("access_token", "")
                    if token:
                        logger.info(f"REST API 토큰 발급 성공 ({self._mode} 모드)")
                        return token
                    else:
                        logger.error("토큰 발급 응답에 access_token 없음")
                        return None
                else:
                    logger.error(f"토큰 발급 실패: {response.status_code}, {response.text}")
                    return None
                    
        except Exception as e:
            logger.error(f"토큰 발급 오류: {e}")
            return None
    
    async def _issue_ws_approval_key(self) -> Optional[str]:
        """
        웹소켓용 접속키(Approval Key) 발급
        
        한투 API 엔드포인트 (모드별):
        - 모의투자: https://openapivts.koreainvestment.com:29443/oauth2/Approval
        - 실전투자: https://openapi.koreainvestment.com:9443/oauth2/Approval
        
        Returns:
            발급된 접속키 또는 None (실패 시)
        """
        try:
            import json
            logger.info("웹소켓 접속키 발급 시도")
            
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    f"{self._rest_api_base}/oauth2/Approval",
                    headers={
                        "content-type": "application/json"
                    },
                    json={
                        "grant_type": "client_credentials",
                        "appkey": self._app_key,
                        "secretkey": self._app_secret,
                    }
                )
                
                logger.info(f"웹소켓 접속키 응답 - Status: {response.status_code}")
                
                if response.status_code == 200:
                    data = response.json()
                    approval_key = data.get("approval_key", "")
                    if approval_key:
                        logger.info(f"웹소켓 접속키 발급 성공 ({self._mode} 모드)")
                        return approval_key
                    else:
                        logger.error("접속키 발급 응답에 approval_key 없음")
                        return None
                else:
                    logger.error(f"접속키 발급 실패: {response.status_code}, {response.text}")
                    return None
                    
        except Exception as e:
            logger.error(f"접속키 발급 오류: {e}")
            return None
    
    async def renew_all_tokens(self) -> bool:
        """
        모든 토큰 강제 갱신 (백그라운드 스케줄러용)
        
        Returns:
            성공하면 True, 실패하면 False
        """
        logger.info("모든 토큰 강제 갱신 시작")
        
        try:
            # REST API 토큰 갱신
            async with self._rest_token_lock:
                new_rest_token = await self._issue_rest_token()
                if new_rest_token:
                    self._rest_token = new_rest_token
                    self._rest_token_expiry = datetime.now() + timedelta(hours=self._token_validity_hours)
                    logger.info("REST API 토큰 갱신 완료")
                else:
                    logger.warning("REST API 토큰 갱신 실패")
            
            # 웹소켓 접속키 갱신
            async with self._ws_approval_key_lock:
                new_ws_key = await self._issue_ws_approval_key()
                if new_ws_key:
                    self._ws_approval_key = new_ws_key
                    self._ws_approval_key_expiry = datetime.now() + timedelta(hours=self._token_validity_hours)
                    logger.info("웹소켓 접속키 갱신 완료")
                else:
                    logger.warning("웹소켓 접속키 갱신 실패")
            
            logger.info("모든 토큰 강제 갱신 완료")
            return True
            
        except Exception as e:
            logger.error(f"토큰 갱신 오류: {e}")
            return False
    
    def get_token_status(self) -> dict:
        """
        토큰 상태 정보 반환
        
        Returns:
            토큰 상태 딕셔너리
        """
        return {
            "rest_token": {
                "exists": self._rest_token is not None,
                "expiry": self._rest_token_expiry.isoformat() if self._rest_token_expiry else None,
                "needs_renewal": not self._is_token_valid(self._rest_token, self._rest_token_expiry)
            },
            "ws_approval_key": {
                "exists": self._ws_approval_key is not None,
                "expiry": self._ws_approval_key_expiry.isoformat() if self._ws_approval_key_expiry else None,
                "needs_renewal": not self._is_token_valid(self._ws_approval_key, self._ws_approval_key_expiry)
            }
        }


# 전역 인스턴스
_token_manager_instance: Optional[KISTokenManager] = None


def get_token_manager() -> KISTokenManager:
    """
    토큰 매니저 전역 인스턴스 가져오기
    
    Returns:
        KISTokenManager 싱글톤 인스턴스
    """
    global _token_manager_instance
    if _token_manager_instance is None:
        _token_manager_instance = KISTokenManager()
    return _token_manager_instance
