"""
한국투자증권 API를 통한 차트 데이터 조회 라우터
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import List, Optional
import httpx
import os
from datetime import datetime, timedelta

# KIS 토큰 매니저 임포트
from utils.kis_token_manager import get_token_manager

# 마스터 파일 로더 임포트
from utils.master_file_loader import get_market_code

router = APIRouter()


class ChartData(BaseModel):
    """차트 데이터 모델"""
    date: str  # 날짜 (YYYYMMDD)
    open: float  # 시가
    high: float  # 고가
    low: float  # 저가
    close: float  # 종가
    volume: int  # 거래량


class ChartResponse(BaseModel):
    """차트 응답 모델"""
    symbol: str
    market: str
    data: List[ChartData]


@router.get("/daily/{symbol}")
async def get_daily_chart(
    symbol: str,
    period: str = Query("D", description="기간: D(일), W(주), M(월)"),
    count: int = Query(100, description="조회 개수 (최대 1000)")
) -> ChartResponse:
    """
    일별 차트 데이터 조회
    
    Args:
        symbol: 종목코드 (6자리)
        period: 기간 (D: 일, W: 주, M: 월)
        count: 조회 개수
    
    Returns:
        차트 데이터
    """
    try:
        app_key = os.getenv("KOREA_INVESTMENT_APP_KEY")
        app_secret = os.getenv("KOREA_INVESTMENT_APP_SECRET")
        
        # 시장 코드 결정 (마스터 파일에서 O(1) 조회)
        market_code = get_market_code(symbol)
        if not market_code:
            # 마스터 파일에 없으면 기존 규칙 기반 폴백
            market_code = determine_market_code_fallback(symbol)
        
        # KIS 토큰 매니저로 토큰 가져오기
        token = None
        if app_key and app_secret:
            try:
                token_manager = get_token_manager()
                token = await token_manager.get_rest_token()
            except Exception as e:
                print(f"토큰 매니저 오류: {e}")
        
        # 토큰 발급 실패 시 모의 데이터 사용
        if not token:
            print("토큰 발급 실패, 모의 데이터 사용")
            chart_data = generate_mock_chart_data(symbol, count)
        else:
            # 차트 데이터 조회
            chart_data = await fetch_chart_data(token, symbol, market_code, period, count)
        
        return ChartResponse(
            symbol=symbol,
            market=market_code,
            data=chart_data
        )
        
    except Exception as e:
        print(f"차트 데이터 조회 실패: {e}")
        # 오류 발생 시 모의 데이터 반환
        market_code = determine_market_code(symbol)
        chart_data = generate_mock_chart_data(symbol, count)
        return ChartResponse(
            symbol=symbol,
            market=market_code,
            data=chart_data
        )


@router.get("/minute/{symbol}")
async def get_minute_chart(
    symbol: str,
    interval: str = Query("1", description="분 단위: 1, 3, 5, 10, 15, 30, 60"),
    count: int = Query(100, description="조회 개수 (최대 100)")
) -> ChartResponse:
    """
    분별 차트 데이터 조회
    
    Args:
        symbol: 종목코드 (6자리)
        interval: 분 단위 (1, 3, 5, 10, 15, 30, 60)
        count: 조회 개수
    
    Returns:
        차트 데이터
    """
    try:
        app_key = os.getenv("KOREA_INVESTMENT_APP_KEY")
        app_secret = os.getenv("KOREA_INVESTMENT_APP_SECRET")
        
        # 시장 코드 결정 (마스터 파일에서 O(1) 조회)
        market_code = get_market_code(symbol)
        if not market_code:
            # 마스터 파일에 없으면 기존 규칙 기반 폴백
            market_code = determine_market_code_fallback(symbol)
        
        # KIS 토큰 매니저로 토큰 가져오기
        token = None
        if app_key and app_secret:
            try:
                token_manager = get_token_manager()
                token = await token_manager.get_rest_token()
            except Exception as e:
                print(f"토큰 매니저 오류: {e}")
        
        # 토큰 발급 실패 시 모의 데이터 사용
        if not token:
            print("토큰 발급 실패, 모의 데이터 사용")
            chart_data = generate_mock_minute_chart_data(symbol, count, int(interval))
        else:
            # 분별 차트 데이터 조회
            chart_data = await fetch_minute_chart_data(token, symbol, market_code, interval, count)
        
        return ChartResponse(
            symbol=symbol,
            market=market_code,
            data=chart_data
        )
        
    except Exception as e:
        print(f"분별 차트 데이터 조회 실패: {e}")
        # 오류 발생 시 모의 데이터 반환
        market_code = determine_market_code_fallback(symbol)
        chart_data = generate_mock_minute_chart_data(symbol, count, int(interval) if interval.isdigit() else 1)
        return ChartResponse(
            symbol=symbol,
            market=market_code,
            data=chart_data
        )


def determine_market_code_fallback(symbol: str) -> str:
    """
    종목코드로 시장 코드 결정
    
    Args:
        symbol: 종목코드
    
    Returns:
        시장 코드 (J: KOSPI, Q: KOSDAQ)
    """
    # KOSPI 종목은 보통 6자리, KOSDAQ은 다양하지만
    # 실제로는 API 호출 시 자동으로 결정되거나
    # 별도의 종목정보 조회가 필요할 수 있음
    # 여기서는 간단히 규칙 적용
    if symbol.startswith("0") or symbol.startswith("1"):
        return "J"  # KOSPI
    else:
        return "Q"  # KOSDAQ


async def fetch_chart_data(
    token: str,
    symbol: str,
    market_code: str,
    period: str,
    count: int
) -> List[ChartData]:
    """
    일별/주별/월별 차트 데이터 조회
    
    TR_ID: FHKST03010100 (주식일봉차트조회)
    """
    try:
        async with httpx.AsyncClient() as client:
            # 기간별 TR_ID 매핑
            tr_id_map = {
                "D": "FHKST03010100",  # 일봉
                "W": "FHKST03010200",  # 주봉
                "M": "FHKST03010300"   # 월봉
            }
            
            tr_id = tr_id_map.get(period, "FHKST03010100")
            
            response = await client.get(
                "https://api.koreainvestment.com:9443/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice",
                headers={
                    "Authorization": f"Bearer {token}",
                    "appkey": os.getenv("KOREA_INVESTMENT_APP_KEY", ""),
                    "appsecret": os.getenv("KOREA_INVESTMENT_APP_SECRET", ""),
                    "tr_id": tr_id,
                    "custtype": "P"
                },
                params={
                    "FID_COND_MRKT_DIV_CD": market_code,
                    "FID_INPUT_ISCD": symbol,
                    "FID_PERIOD_DIV_CODE": period,
                    "FID_ORG_ADJ_PRC": "0000000001"  # 수정주가 여부
                },
                timeout=30.0
            )
            
            if response.status_code == 200:
                data = response.json()
                result = parse_chart_response(data, count)
                if result:
                    return result
                else:
                    print("API 응답 파싱 실패, 모의 데이터 반환")
                    return generate_mock_chart_data(symbol, count)
            else:
                print(f"차트 데이터 조회 실패: {response.status_code}")
                print(f"응답: {response.text}")
                return generate_mock_chart_data(symbol, count)
                
    except Exception as e:
        print(f"차트 데이터 조회 오류: {e}")
        return generate_mock_chart_data(symbol, count)


async def fetch_minute_chart_data(
    token: str,
    symbol: str,
    market_code: str,
    interval: str,
    count: int
) -> List[ChartData]:
    """
    분별 차트 데이터 조회
    
    TR_ID: FHKST03010200 (주식분봉차트조회)
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://api.koreainvestment.com:9443/uapi/domestic-stock/v1/quotations/inquire-time-itemchartprice",
                headers={
                    "Authorization": f"Bearer {token}",
                    "appkey": os.getenv("KOREA_INVESTMENT_APP_KEY", ""),
                    "appsecret": os.getenv("KOREA_INVESTMENT_APP_SECRET", ""),
                    "tr_id": "FHKST03010200",
                    "custtype": "P"
                },
                params={
                    "FID_COND_MRKT_DIV_CD": market_code,
                    "FID_INPUT_ISCD": symbol,
                    "FID_PERIOD_DIV_CODE": interval,
                    "FID_ORG_ADJ_PRC": "0000000001"
                },
                timeout=30.0
            )
            
            if response.status_code == 200:
                data = response.json()
                result = parse_chart_response(data, count, include_time=True)
                if result:
                    return result
                else:
                    print("분별 API 응답 파싱 실패, 모의 데이터 반환")
                    return generate_mock_minute_chart_data(symbol, count, int(interval))
            else:
                print(f"분별 차트 데이터 조회 실패: {response.status_code}")
                print(f"응답: {response.text}")
                return generate_mock_minute_chart_data(symbol, count, int(interval))
                
    except Exception as e:
        print(f"분별 차트 데이터 조회 오류: {e}")
        return generate_mock_minute_chart_data(symbol, count, int(interval) if interval.isdigit() else 1)


def _build_chart_datetime(item: dict, include_time: bool) -> str:
    """일봉: YYYYMMDD / 분봉: YYYYMMDDHHmm"""
    date_part = str(item.get("stck_bsop_date", "")).strip()
    if not include_time:
        return date_part

    hour_part = str(item.get("stck_cntg_hour", "")).replace(":", "").strip()
    if not hour_part:
        return date_part

    hour_part = hour_part.zfill(6)[:6]
    return f"{date_part}{hour_part[:4]}"


def parse_chart_response(data: dict, count: int, include_time: bool = False) -> List[ChartData]:
    """
    차트 응답 파싱
    """
    chart_data = []
    
    try:
        if "output" in data and isinstance(data["output"], list):
            rows = data["output"][:count]
            # API는 최신순으로 오는 경우가 많아 차트용으로 시간순 정렬
            rows = list(reversed(rows))
            for item in rows:
                close_price = item.get("stck_clpr") or item.get("stck_prpr") or 0
                volume = item.get("stck_cntg_vol") or item.get("cntg_vol") or 0
                chart_data.append(ChartData(
                    date=_build_chart_datetime(item, include_time),
                    open=float(item.get("stck_oprc", 0)),
                    high=float(item.get("stck_hgpr", 0)),
                    low=float(item.get("stck_lwpr", 0)),
                    close=float(close_price),
                    volume=int(volume)
                ))
    except Exception as e:
        print(f"차트 응답 파싱 오류: {e}")
    
    return chart_data


def generate_mock_chart_data(symbol: str, count: int) -> List[ChartData]:
    """
    모의 차트 데이터 생성
    """
    from datetime import datetime, timedelta
    import random
    
    chart_data = []
    base_price = 80000  # 기준 가격
    current_date = datetime.now()
    
    # 주말 체크 - 주말이면 금요일 기준으로 데이터 생성
    if current_date.weekday() >= 5:  # 토요일(5) 또는 일요일(6)
        # 가장 최근 금요일로 설정
        days_since_friday = current_date.weekday() - 4
        current_date = current_date - timedelta(days=days_since_friday)
    
    for i in range(count):
        date = current_date - timedelta(days=count - i)
        
        # 주말 건너뛰기
        if date.weekday() >= 5:  # 토요일(5) 또는 일요일(6)
            continue
        
        date_str = date.strftime("%Y%m%d")
        
        # 랜덤 가격 변동
        open_price = base_price + random.randint(-2000, 2000)
        close_price = open_price + random.randint(-1000, 1000)
        high_price = max(open_price, close_price) + random.randint(0, 500)
        low_price = min(open_price, close_price) - random.randint(0, 500)
        volume = random.randint(100000, 1000000)
        
        chart_data.append(ChartData(
            date=date_str,
            open=open_price,
            high=high_price,
            low=low_price,
            close=close_price,
            volume=volume
        ))
        
        base_price = close_price
    
    return chart_data


def generate_mock_minute_chart_data(symbol: str, count: int, interval_minutes: int = 1) -> List[ChartData]:
    """분봉용 모의 차트 데이터 (YYYYMMDDHHmm 형식)"""
    import random

    chart_data = []
    base_price = 80000
    now = datetime.now()
    interval_minutes = max(1, interval_minutes)

    for i in range(count):
        point_time = now - timedelta(minutes=interval_minutes * (count - 1 - i))
        date_str = point_time.strftime("%Y%m%d%H%M")

        open_price = base_price + random.randint(-500, 500)
        close_price = open_price + random.randint(-300, 300)
        high_price = max(open_price, close_price) + random.randint(0, 200)
        low_price = min(open_price, close_price) - random.randint(0, 200)
        volume = random.randint(1000, 50000)

        chart_data.append(ChartData(
            date=date_str,
            open=open_price,
            high=high_price,
            low=low_price,
            close=close_price,
            volume=volume
        ))
        base_price = close_price

    return chart_data


def is_weekend() -> bool:
    """주말인지 확인"""
    from datetime import datetime
    return datetime.now().weekday() >= 5


def get_last_friday_date() -> str:
    """가장 최근 금요일 날짜 반환"""
    from datetime import datetime, timedelta
    current_date = datetime.now()
    days_since_friday = current_date.weekday() - 4
    if days_since_friday < 0:
        days_since_friday += 7
    last_friday = current_date - timedelta(days=days_since_friday)
    return last_friday.strftime("%Y%m%d")
