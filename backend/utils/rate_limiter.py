"""
한국투자증권 API 레이트 리미터 및 서킷 브레이커

기능:
- Token Bucket 알고리즘 기반 레이트 리미터 (초당 5회)
- 서킷 브레이커 패턴 (429 응답 시 1분 차단)
- 사용자 알림 ("거래소 서버 지연")

한투 API 제한사항 극복:
- 초당 5회 제한 준수하여 IP 차단 방지
- 429 응답 시 자동 차단으로 API 차단 방지
- 사용자에게 상태 전달으로 UX 개선
"""

import asyncio
import time
from enum import Enum
from typing import Optional
import logging

# 로깅 설정
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class CircuitState(Enum):
    """서킷 브레이커 상태"""
    CLOSED = "closed"  # 정상 상태
    OPEN = "open"  # 차단 상태
    HALF_OPEN = "half_open"  # 테스트 상태


class TokenBucket:
    """
    Token Bucket 알고리즘 구현
    
    버킷 크기: 5 (초당 최대 5회)
    리필 속도: 1 토큰/초
    """
    
    def __init__(self, capacity: int = 5, refill_rate: float = 1.0):
        """
        초기화
        
        Args:
            capacity: 버킷 최대 크기
            refill_rate: 초당 리필되는 토큰 수
        """
        self.capacity = capacity
        self.refill_rate = refill_rate
        self.tokens = capacity
        self.last_refill = time.time()
        self._lock = asyncio.Lock()
    
    async def consume(self, tokens: int = 1) -> bool:
        """
        토큰 소비
        
        Args:
            tokens: 소비할 토큰 수
            
        Returns:
            토큰 소비 성공하면 True, 실패하면 False
        """
        async with self._lock:
            self._refill()
            
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            return False
    
    async def wait_for_token(self, tokens: int = 1, max_wait: float = 10.0) -> bool:
        """
        토큰이 사용 가능할 때까지 대기
        
        Args:
            tokens: 필요한 토큰 수
            max_wait: 최대 대기 시간 (초)
            
        Returns:
            토큰 획득 성공하면 True, 실패하면 False
        """
        start_time = time.time()
        
        while time.time() - start_time < max_wait:
            if await self.consume(tokens):
                return True
            
            # 토큰이 부족하면 대기
            await asyncio.sleep(0.1)
        
        return False
    
    def _refill(self):
        """토큰 리필"""
        now = time.time()
        elapsed = now - self.last_refill
        
        if elapsed > 0:
            # 경과 시간만큼 토큰 리필
            refill_tokens = elapsed * self.refill_rate
            self.tokens = min(self.capacity, self.tokens + refill_tokens)
            self.last_refill = now


class CircuitBreaker:
    """
    서킷 브레이커 패턴 구현
    
    HTTP 429 또는 차단 응답 시 서킷 오픈
    1분 후 서킷 반-오픈 (Half-Open) 상태로 테스트
    """
    
    def __init__(self, failure_threshold: int = 3, recovery_timeout: float = 60.0):
        """
        초기화
        
        Args:
            failure_threshold: 실패 임계값 (연속 실패 횟수)
            recovery_timeout: 복구 타임아웃 (초)
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time: Optional[float] = None
        self._lock = asyncio.Lock()
    
    async def record_success(self):
        """성공 기록"""
        async with self._lock:
            if self.state == CircuitState.HALF_OPEN:
                # Half-Open 상태에서 성공하면 Closed로 전환
                self.state = CircuitState.CLOSED
                self.failure_count = 0
                logger.info("서킷 브레이커 상태: CLOSED")
            elif self.state == CircuitState.CLOSED:
                # Closed 상태에서 성공하면 실패 카운트 초기화
                self.failure_count = 0
    
    async def record_failure(self):
        """실패 기록"""
        async with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()
            
            if self.failure_count >= self.failure_threshold:
                self.state = CircuitState.OPEN
                logger.warning(f"서킷 브레이커 상태: OPEN (실패 {self.failure_count}회)")
    
    async def allow_request(self) -> bool:
        """
        요청 허용 여부 확인
        
        Returns:
            요청 허용하면 True, 차단하면 False
        """
        async with self._lock:
            if self.state == CircuitState.CLOSED:
                return True
            
            elif self.state == CircuitState.OPEN:
                # 복구 타임아웃 경과 시 Half-Open으로 전환
                if self.last_failure_time and (time.time() - self.last_failure_time) >= self.recovery_timeout:
                    self.state = CircuitState.HALF_OPEN
                    self.failure_count = 0
                    logger.info("서킷 브레이커 상태: HALF-OPEN (테스트)")
                    return True
                return False
            
            elif self.state == CircuitState.HALF_OPEN:
                # Half-Open 상태에서는 요청 허용 (테스트)
                return True
        
        return False
    
    def get_state(self) -> dict:
        """
        서킷 상태 정보 반환
        
        Returns:
            상태 정보 딕셔너리
        """
        return {
            "state": self.state.value,
            "failure_count": self.failure_count,
            "last_failure_time": self.last_failure_time,
            "is_blocked": self.state == CircuitState.OPEN
        }


class KISRateLimiter:
    """
    한국투자증권 API 레이트 리미터
    
    Token Bucket과 Circuit Breaker를 결합한
    종합적인 레이트 리미터
    """
    
    def __init__(self):
        """초기화"""
        self.token_bucket = TokenBucket(capacity=5, refill_rate=1.0)
        self.circuit_breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=60.0)
    
    async def acquire(self) -> bool:
        """
        요청 허용 획득
        
        Returns:
            요청 허용하면 True, 차단하면 False
        """
        # 서킷 브레이커 확인
        if not await self.circuit_breaker.allow_request():
            logger.warning("서킷 브레이커 차단으로 요청 거부")
            return False
        
        # 토큰 버킷 확인
        if await self.token_bucket.wait_for_token(tokens=1, max_wait=5.0):
            return True
        
        logger.warning("토큰 부족으로 요청 거부")
        return False
    
    async def record_success(self):
        """성공 기록"""
        await self.circuit_breaker.record_success()
    
    async def record_failure(self):
        """실패 기록"""
        await self.circuit_breaker.record_failure()
    
    def get_status(self) -> dict:
        """
        상태 정보 반환
        
        Returns:
            상태 정보 딕셔너리
        """
        return {
            "circuit_breaker": self.circuit_breaker.get_state(),
            "token_bucket": {
                "tokens": self.token_bucket.tokens,
                "capacity": self.token_bucket.capacity,
                "refill_rate": self.token_bucket.refill_rate
            },
            "is_blocked": self.circuit_breaker.state == CircuitState.OPEN
        }


# 전역 인스턴스
_rate_limiter_instance: Optional[KISRateLimiter] = None


def get_rate_limiter() -> KISRateLimiter:
    """
    레이트 리미터 전역 인스턴스 가져오기
    
    Returns:
        KISRateLimiter 싱글톤 인스턴스
    """
    global _rate_limiter_instance
    if _rate_limiter_instance is None:
        _rate_limiter_instance = KISRateLimiter()
    return _rate_limiter_instance
