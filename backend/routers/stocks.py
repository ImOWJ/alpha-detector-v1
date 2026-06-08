"""
한국투자증권 API를 통한 전종목 목록 조회 라우터
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import httpx
import os
from datetime import datetime, timedelta
import asyncio

# KIS 토큰 매니저 임포트
from utils.kis_token_manager import get_token_manager

# 마스터 파일 로더 임포트
from utils.master_file_loader import get_market_code, get_stock_info

router = APIRouter()

# 캐시 저장소
STOCKS_CACHE = {
    "data": None,
    "updated_at": None
}

# 캐시 유효기간 (1시간)
CACHE_DURATION = timedelta(hours=1)


class StockInfo(BaseModel):
    """종목 정보 모델"""
    code: str
    name: str
    market: str  # KOSPI, KOSDAQ, KONEX


@router.get("/all")
async def get_all_stocks(force_refresh: bool = False) -> List[StockInfo]:
    """
    전종목 목록 조회
    
    Args:
        force_refresh: 캐시 무시하고 강제 새로고침
    
    Returns:
        종목 정보 리스트
    """
    # 캐시 확인
    now = datetime.now()
    if (not force_refresh and 
        STOCKS_CACHE["data"] is not None and 
        STOCKS_CACHE["updated_at"] is not None and
        now - STOCKS_CACHE["updated_at"] < CACHE_DURATION):
        print("캐시된 종목 목록 반환")
        return STOCKS_CACHE["data"]
    
    # 한국투자증권 API 호출
    try:
        app_key = os.getenv("KOREA_INVESTMENT_APP_KEY")
        app_secret = os.getenv("KOREA_INVESTMENT_APP_SECRET")
        
        if not app_key or not app_secret:
            raise HTTPException(
                status_code=500,
                detail="한국투자증권 API 키가 설정되지 않았습니다."
            )
        
        # KIS 토큰 매니저를 통한 API 호출
        stocks = await fetch_stocks_from_korea_investment(app_key, app_secret)
        
        # 캐시 업데이트
        STOCKS_CACHE["data"] = stocks
        STOCKS_CACHE["updated_at"] = now
        
        return stocks
        
    except Exception as e:
        print(f"종목 목록 조회 실패: {e}")
        # 오류 발생 시 캐시된 데이터 반환 (있는 경우)
        if STOCKS_CACHE["data"] is not None:
            print("캐시된 데이터 반환")
            return STOCKS_CACHE["data"]
        
        # 캐시도 없으면 기본 테마주 목록 반환
        return get_default_stocks()


@router.get("/search")
async def search_stocks(query: str) -> List[StockInfo]:
    """
    종목 검색
    
    Args:
        query: 검색어 (종목명 또는 종목코드)
    
    Returns:
        검색 결과 종목 리스트
    """
    all_stocks = await get_all_stocks()
    
    if not query:
        return all_stocks[:50]  # 검색어 없으면 상위 50개 반환
    
    query_lower = query.lower()
    filtered = [
        stock for stock in all_stocks
        if query_lower in stock.name.lower() or query_lower in stock.code.lower()
    ]
    
    return filtered[:50]  # 최대 50개 반환


async def fetch_stocks_from_korea_investment(app_key: str, app_secret: str) -> List[StockInfo]:
    """
    한국투자증권 API에서 전종목 목록 조회
    
    한국투자증권 API는 시장별로 종목 목록을 조회해야 합니다:
    - KOSPI: J
    - KOSDAQ: Q
    - KONEX: N
    """
    try:
        # KIS 토큰 매니저로 토큰 가져오기
        token_manager = get_token_manager()
        token = await token_manager.get_rest_token()
        
        if not token:
            print("한국투자증권 API 토큰 발급 실패")
            return get_default_stocks()
        
        # 시장별 종목 목록 조회
        markets = [
            {"code": "J", "name": "KOSPI"},
            {"code": "Q", "name": "KOSDAQ"},
            {"code": "N", "name": "KONEX"}
        ]
        
        all_stocks = []
        
        for market in markets:
            try:
                market_stocks = await fetch_market_stocks(token, market["code"], market["name"])
                all_stocks.extend(market_stocks)
                print(f"{market['name']} 종목 {len(market_stocks)}개 조회 완료")
            except Exception as e:
                print(f"{market['name']} 종목 조회 실패: {e}")
                continue
        
        if all_stocks:
            print(f"총 {len(all_stocks)}개 종목 조회 완료")
            return all_stocks
        else:
            print("종목 조회 실패, 기본 목록 반환")
            return get_default_stocks()
            
    except Exception as e:
        print(f"한국투자증권 API 호출 실패: {e}")
        return get_default_stocks()


async def fetch_market_stocks(token: str, market_code: str, market_name: str) -> List[StockInfo]:
    """
    특정 시장의 종목 목록 조회 (한국투자증권 API)
    
    Args:
        token: 한국투자증권 API 토큰
        market_code: 시장 코드 (J: KOSPI, Q: KOSDAQ, N: KONEX)
        market_name: 시장 이름
    
    Returns:
        종목 정보 리스트
    """
    try:
        token_manager = get_token_manager()
        app_key = os.getenv("KOREA_INVESTMENT_APP_KEY", "")
        app_secret = os.getenv("KOREA_INVESTMENT_APP_SECRET", "")
        
        async with httpx.AsyncClient() as client:
            # 한국투자증권 API - 주식종목정보 (전종목 조회)
            # TR_ID: FHKST01010400 (주식종목정보)
            response = await client.get(
                "https://api.koreainvestment.com:9443/uapi/domestic-stock/v1/marketinfo/stock-info",
                headers={
                    "Authorization": f"Bearer {token}",
                    "appkey": app_key,
                    "appsecret": app_secret,
                    "tr_id": "FHKST01010400",
                    "custtype": "P"  # 개인
                },
                params={
                    "FID_COND_MRKT_DIV_CD": market_code,  # J: KOSPI, Q: KOSDAQ, N: KONEX
                    "FID_INPUT_ISCD": "0000"  # 전체 조회
                },
                timeout=30.0
            )
            
            if response.status_code == 200:
                data = response.json()
                stocks = parse_stock_response(data, market_name)
                print(f"{market_name} 종목 {len(stocks)}개 조회 완료 (KIS API)")
                return stocks
            else:
                print(f"KIS API 종목 조회 실패: {response.status_code}")
                print(f"응답: {response.text}")
                return []
                
    except Exception as e:
        print(f"KIS API 시장 종목 조회 오류: {e}")
        # API 실패 시 마스터 파일에서 시도
        return await fetch_stocks_from_master(market_name)


async def fetch_stocks_from_master(market_name: str) -> List[StockInfo]:
    """
    마스터 파일에서 종목 목록 조회
    
    Args:
        market_name: 시장 이름 (KOSPI, KOSDAQ, KONEX)
    
    Returns:
        종목 정보 리스트
    """
    try:
        from utils.master_file_loader import STOCK_MASTER
        
        stocks = []
        for symbol, info in STOCK_MASTER.items():
            if info.get("market") == market_name:
                stocks.append(StockInfo(
                    code=symbol,
                    name=info.get("name", ""),
                    market=market_name
                ))
        
        print(f"{market_name} 종목 {len(stocks)}개 조회 완료 (마스터 파일)")
        return stocks
        
    except Exception as e:
        print(f"마스터 파일 종목 조회 오류: {e}")
        return []


async def fetch_krx_stocks(market_code: str, market_name: str) -> List[StockInfo]:
    """
    KRX API에서 종목 목록 조회 (대안)
    
    한국투자증권 API가 실패할 경우 KRX API를 사용합니다.
    """
    try:
        async with httpx.AsyncClient() as client:
            # KRS(Korean Registered Stock) API 또는 공공데이터포털 API 사용
            # 여기서는 공공데이터포털의 KRX 주식종목정보 API를 사용합니다
            
            market_map = {
                "J": "STK",  # KOSPI
                "Q": "KSQ",  # KOSDAQ
                "N": "KONEX"  # KONEX
            }
            
            krx_market = market_map.get(market_code, "STK")
            
            response = await client.get(
                f"https://apis.data.go.kr/1160100/service/GetKrxListedInfoService/getItemInfo",
                params={
                    "serviceKey": os.getenv("DATA_GO_KR_SERVICE_KEY", ""),
                    "numOfRows": "10000",
                    "pageNo": "1",
                    "resultType": "json",
                    "mrktCd": krx_market
                },
                timeout=30.0
            )
            
            if response.status_code == 200:
                data = response.json()
                stocks = parse_krx_response(data, market_name)
                return stocks
            else:
                print(f"KRX API 호출 실패: {response.status_code}")
                return []
                
    except Exception as e:
        print(f"KRX API 호출 오류: {e}")
        return []


def parse_stock_response(data: dict, market_name: str) -> List[StockInfo]:
    """
    한국투자증권 API 응답 파싱
    """
    stocks = []
    
    try:
        if "output" in data and isinstance(data["output"], list):
            for item in data["output"]:
                stocks.append(StockInfo(
                    code=item.get("isu_cd", ""),
                    name=item.get("isu_nm", ""),
                    market=market_name
                ))
    except Exception as e:
        print(f"응답 파싱 오류: {e}")
    
    return stocks


def parse_krx_response(data: dict, market_name: str) -> List[StockInfo]:
    """
    KRX API 응답 파싱
    """
    stocks = []
    
    try:
        if "response" in data and "body" in data["response"]:
            items = data["response"]["body"].get("items", {}).get("item", [])
            
            if isinstance(items, list):
                for item in items:
                    stocks.append(StockInfo(
                        code=item.get("srtnCd", ""),
                        name=item.get("itmsNm", ""),
                        market=market_name
                    ))
            elif isinstance(items, dict):
                # 단일 항목인 경우
                stocks.append(StockInfo(
                    code=items.get("srtnCd", ""),
                    name=items.get("itmsNm", ""),
                    market=market_name
                ))
    except Exception as e:
        print(f"KRX 응답 파싱 오류: {e}")
    
    return stocks


def get_default_stocks() -> List[StockInfo]:
    """
    기본 종목 목록 (테마주 + 주요 종목 + 인기 종목)
    """
    return [
        # 테마주
        StockInfo(code="086520", name="에코프로", market="KOSDAQ"),
        StockInfo(code="068976", name="제주반도체", market="KOSDAQ"),
        StockInfo(code="042700", name="한미반도체", market="KOSDAQ"),
        StockInfo(code="096530", name="신성델타테크", market="KOSDAQ"),
        # 주요 종목
        StockInfo(code="005930", name="삼성전자", market="KOSPI"),
        StockInfo(code="000660", name="SK하이닉스", market="KOSPI"),
        StockInfo(code="035420", name="NAVER", market="KOSPI"),
        StockInfo(code="035720", name="카카오", market="KOSPI"),
        StockInfo(code="068270", name="셀트리온", market="KOSPI"),
        StockInfo(code="051910", name="LG화학", market="KOSPI"),
        StockInfo(code="005380", name="현대차", market="KOSPI"),
        StockInfo(code="000270", name="기아", market="KOSPI"),
        StockInfo(code="012330", name="현대모비스", market="KOSPI"),
        StockInfo(code="207940", name="삼성바이오로직스", market="KOSPI"),
        StockInfo(code="105560", name="KB금융", market="KOSPI"),
        StockInfo(code="055550", name="신한지주", market="KOSPI"),
        StockInfo(code="096770", name="SK이노베이션", market="KOSPI"),
        StockInfo(code="328490", name="맥쿼리인프라", market="KOSPI"),
        # 반도체
        StockInfo(code="000670", name="SK텔레콤", market="KOSPI"),
        StockInfo(code="006400", name="삼성SDS", market="KOSPI"),
        StockInfo(code="005935", name="삼성전자우", market="KOSPI"),
        StockInfo(code="011200", name="HMM", market="KOSPI"),
        # 바이오
        StockInfo(code="008760", name="보령", market="KOSPI"),
        StockInfo(code="006280", name="동아에스티", market="KOSPI"),
        StockInfo(code="069260", name="동성사", market="KOSDAQ"),
        # IT/게임
        StockInfo(code="017670", name="SK텔레콤", market="KOSPI"),
        StockInfo(code="042660", name="웅진씽크스", market="KOSDAQ"),
        StockInfo(code="026960", name="넥슨", market="KOSPI"),
        StockInfo(code="056790", name="한빛소프트", market="KOSDAQ"),
        # 금융
        StockInfo(code="095500", name="하나금융지주", market="KOSPI"),
        StockInfo(code="086790", name="하나머티리얼즈", market="KOSPI"),
        StockInfo(code="003550", name="LG", market="KOSPI"),
        StockInfo(code="003670", name="포스코홀딩스", market="KOSPI"),
        # 배터리
        StockInfo(code="373220", name="LG에너지솔루션", market="KOSDAQ"),
        StockInfo(code="247540", name="에코프로비엠", market="KOSDAQ"),
        StockInfo(code="003410", name="에스엠", market="KOSDAQ"),
        # 자동차
        StockInfo(code="005490", name="POSCO홀딩스", market="KOSPI"),
        StockInfo(code="011760", name="한화솔루션", market="KOSPI"),
        StockInfo(code="024110", name="고려아연", market="KOSPI"),
        # 통신
        StockInfo(code="030200", name="KT", market="KOSPI"),
        StockInfo(code="033780", name="KT&G", market="KOSPI"),
        StockInfo(code="066570", name="LG전자", market="KOSPI"),
        # 건설
        StockInfo(code="035250", name="현대건설", market="KOSPI"),
        StockInfo(code="034310", name="대우건설", market="KOSPI"),
        StockInfo(code="014680", name="현대중공업", market="KOSPI"),
        # 유통
        StockInfo(code="004170", name="신세계", market="KOSPI"),
        StockInfo(code="035890", name="신세계이랜드", market="KOSPI"),
        StockInfo(code="027410", name="현대백화점", market="KOSPI"),
        # 식품
        StockInfo(code="003240", name="동서", market="KOSPI"),
        StockInfo(code="005180", name="오리온", market="KOSPI"),
        StockInfo(code="001800", name="CJ제일제당", market="KOSPI"),
        # 화장품
        StockInfo(code="090430", name="아모레퍼시픽", market="KOSPI"),
        StockInfo(code="002790", name="에스쁘아", market="KOSPI"),
        StockInfo(code="091990", name="LG생활건강", market="KOSPI"),
    ]
