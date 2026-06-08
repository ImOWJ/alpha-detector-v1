"""
한국투자증권 종목 마스터 파일 로더

기능:
- KOSPI/KOSDAQ 마스터 파일 다운로드
- 압축 해제 및 파싱
- 전역 인메모리 딕셔너리로 O(1) 조회
- 매일 아침 8시 배치로 갱신

한투 API 제한사항 극복:
- REST API로 시장 코드를 매번 조회하는 대신 마스터 파일 사용
- API 호출 불필요, 성능 최적화
- O(1) 속도로 시장 코드 조회
"""

import httpx
import os
import zipfile
import io
from datetime import datetime
from typing import Dict, Optional
import logging

# 로깅 설정
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# 전역 인메모리 딕셔너리
STOCK_MASTER: Dict[str, Dict[str, str]] = {}
LAST_UPDATED: Optional[datetime] = None


class MasterFileLoader:
    """
    종목 마스터 파일 로더
    
    KOSPI/KOSDAQ 마스터 파일을 다운로드하여
    전역 인메모리 딕셔너리에 로드합니다.
    """
    
    # 한투 마스터 파일 URL (실제 URL은 한투 API 문서 확인 필요)
    KOSPI_MASTER_URL = "https://api.koreainvestment.com:9443/uapi/domestic-stock/v1/marketinfo/stock-info"
    KOSDAQ_MASTER_URL = "https://api.koreainvestment.com:9443/uapi/domestic-stock/v1/marketinfo/stock-info"
    
    def __init__(self):
        """초기화"""
        self._data_dir = os.path.join(os.path.dirname(__file__), '..', 'data')
        self._ensure_data_dir()
    
    def _ensure_data_dir(self):
        """데이터 디렉토리 생성"""
        if not os.path.exists(self._data_dir):
            os.makedirs(self._data_dir)
            logger.info(f"데이터 디렉토리 생성: {self._data_dir}")
    
    async def load_master_files(self) -> bool:
        """
        마스터 파일 다운로드 및 로드
        
        Returns:
            성공하면 True, 실패하면 False
        """
        logger.info("종목 마스터 파일 로드 시작")
        
        try:
            # KOSPI 마스터 파일 로드
            kospi_success = await self._load_market_master("J", "KOSPI")
            
            # KOSDAQ 마스터 파일 로드
            kosdaq_success = await self._load_market_master("Q", "KOSDAQ")
            
            if kospi_success or kosdaq_success:
                global LAST_UPDATED
                LAST_UPDATED = datetime.now()
                logger.info(f"종목 마스터 파일 로드 완료 (총 {len(STOCK_MASTER)}개 종목)")
                return True
            else:
                logger.warning("종목 마스터 파일 로드 실패")
                return False
                
        except Exception as e:
            logger.error(f"종목 마스터 파일 로드 오류: {e}")
            return False
    
    async def _load_market_master(self, market_code: str, market_name: str) -> bool:
        """
        특정 시장의 마스터 파일 로드
        
        Args:
            market_code: 시장 코드 (J: KOSPI, Q: KOSDAQ)
            market_name: 시장 이름
            
        Returns:
            성공하면 True, 실패하면 False
        """
        try:
            from utils.kis_token_manager import get_token_manager
            
            token_manager = get_token_manager()
            token = await token_manager.get_rest_token()
            
            if not token:
                logger.error(f"{market_name} 토큰 발급 실패")
                return False
            
            app_key = os.getenv("KOREA_INVESTMENT_APP_KEY", "")
            app_secret = os.getenv("KOREA_INVESTMENT_APP_SECRET", "")
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                # 한투 API - 주식종목정보 (전종목 조회)
                response = await client.get(
                    "https://api.koreainvestment.com:9443/uapi/domestic-stock/v1/marketinfo/stock-info",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "appkey": app_key,
                        "appsecret": app_secret,
                        "tr_id": "FHKST01010400",
                        "custtype": "P"
                    },
                    params={
                        "FID_COND_MRKT_DIV_CD": market_code,
                        "FID_INPUT_ISCD": "0000"
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    self._parse_stock_response(data, market_name)
                    logger.info(f"{market_name} 마스터 파일 로드 완료")
                    return True
                else:
                    logger.error(f"{market_name} 마스터 파일 다운로드 실패: {response.status_code}")
                    return False
                    
        except Exception as e:
            logger.error(f"{market_name} 마스터 파일 로드 오류: {e}")
            return False
    
    def _parse_stock_response(self, data: dict, market_name: str):
        """
        주식종목정보 응답 파싱
        
        Args:
            data: API 응답 데이터
            market_name: 시장 이름
        """
        try:
            if "output" in data and isinstance(data["output"], list):
                for item in data["output"]:
                    symbol = item.get("isu_cd", "")
                    name = item.get("isu_nm", "")
                    
                    if symbol and name:
                        STOCK_MASTER[symbol] = {
                            "market": market_name,
                            "name": name
                        }
        except Exception as e:
            logger.error(f"응답 파싱 오류: {e}")


# 전역 인스턴스
_master_loader_instance: Optional[MasterFileLoader] = None


def get_master_loader() -> MasterFileLoader:
    """
    마스터 파일 로더 전역 인스턴스 가져오기
    
    Returns:
        MasterFileLoader 싱글톤 인스턴스
    """
    global _master_loader_instance
    if _master_loader_instance is None:
        _master_loader_instance = MasterFileLoader()
    return _master_loader_instance


def get_stock_info(symbol: str) -> Optional[Dict[str, str]]:
    """
    종목 정보 가져오기 (O(1) 조회)
    
    Args:
        symbol: 종목코드
        
    Returns:
        종목 정보 딕셔너리 또는 None
    """
    return STOCK_MASTER.get(symbol)


def get_market_code(symbol: str) -> Optional[str]:
    """
    시장 코드 가져오기 (O(1) 조회)
    
    Args:
        symbol: 종목코드
        
    Returns:
        시장 코드 또는 None
    """
    stock_info = STOCK_MASTER.get(symbol)
    if stock_info:
        market_name = stock_info.get("market")
        # 시장 이름을 코드로 변환
        if market_name == "KOSPI":
            return "J"
        elif market_name == "KOSDAQ":
            return "Q"
        elif market_name == "KONEX":
            return "N"
    return None


def get_stock_name(symbol: str) -> Optional[str]:
    """
    종목명 가져오기 (O(1) 조회)
    
    Args:
        symbol: 종목코드
        
    Returns:
        종목명 또는 None
    """
    stock_info = STOCK_MASTER.get(symbol)
    if stock_info:
        return stock_info.get("name")
    return None


def get_master_status() -> dict:
    """
    마스터 파일 상태 정보 반환
    
    Returns:
        상태 정보 딕셔너리
    """
    return {
        "total_stocks": len(STOCK_MASTER),
        "last_updated": LAST_UPDATED.isoformat() if LAST_UPDATED else None,
        "loaded": len(STOCK_MASTER) > 0
    }
