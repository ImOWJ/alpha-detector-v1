"""
Alpha Detector V1 - 백엔드 메인 서버

비용 절감 아키텍처:
- 가벼운 비동기 처리 (FastAPI)
- 크롤링 및 외부 API 중계 역할만 수행
- 무거운 연산은 프론트엔드에서 로컬 처리
- 백그라운드 스케줄러로 IP 차단 방지
- 인메모리 캐싱으로 응답 속도 최적화
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import os
import logging
from dotenv import load_dotenv

# 로깅 레벨 낮추기
logging.basicConfig(level=logging.WARNING)

# 모듈 임포트
from routers import recruitment_crawler, social_sentiment, ai_analysis, stocks, chart, kis_websocket, kis_status
from scheduler import start_scheduler, stop_scheduler, CACHE_STORE

# 환경 변수 로드 (루트 .env → backend/.env 순, backend가 우선)
_backend_dir = os.path.dirname(__file__)
_project_root = os.path.dirname(_backend_dir)
load_dotenv(os.path.join(_project_root, '.env'))
load_dotenv(os.path.join(_backend_dir, '.env'), override=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """애플리케이션 라이프사이클 관리"""
    # 시작 시 초기화 작업
    print("Alpha Detector V1 백엔드 서버 시작")
    # 백그라운드 스케줄러 시작 (일시적으로 비활성화)
    # start_scheduler()
    yield
    # 종료 시 정리 작업
    print("Alpha Detector V1 백엔드 서버 종료")
    # 백그라운드 스케줄러 중지
    # stop_scheduler()

# FastAPI 앱 생성
app = FastAPI(
    title="Alpha Detector V1 API",
    description="한국 주식 시장 대안 데이터 분석 API",
    version="1.0.0",
    lifespan=lifespan
)

# CORS 미들웨어 설정 (프론트엔드와의 통신 허용)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 프로덕션에서는 특정 도메인만 허용하도록 수정 필요
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 라우터 등록
app.include_router(recruitment_crawler.router, prefix="/api/recruitment", tags=["채용 공고 크롤러"])
app.include_router(social_sentiment.router, prefix="/api/sentiment", tags=["소셜 센티먼트"])
app.include_router(ai_analysis.router, prefix="/api/ai", tags=["AI 텍스트 분석"])
app.include_router(stocks.router, prefix="/api/stocks", tags=["종목 목록"])
app.include_router(chart.router, prefix="/api/chart", tags=["차트 데이터"])
app.include_router(kis_websocket.router, prefix="/api/kis", tags=["KIS 웹소켓"])
app.include_router(kis_status.router, prefix="/api/kis", tags=["KIS 상태"])

# 헬스 체크 엔드포인트
@app.get("/health")
async def health_check():
    """서버 헬스 체크"""
    return {
        "status": "healthy",
        "service": "alpha-detector-v1",
        "version": "1.0.0"
    }

# 루트 엔드포인트
@app.get("/")
async def root():
    """API 루트 엔드포인트"""
    return {
        "message": "Alpha Detector V1 API",
        "docs": "/docs",
        "health": "/health"
    }

# 간단한 테스트 엔드포인트
@app.get("/ping")
async def ping():
    """간단한 테스트 엔드포인트"""
    return {"pong": True}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8001,
        reload=True  # 개발 모드에서 핫 리로드
    )
