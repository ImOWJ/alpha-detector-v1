"""
백그라운드 스케줄러 - 데이터 수집 및 캐싱

기능:
- 20분 주기로 테마주 데이터 수집
- 채용 공고 Mock 데이터 생성
- 구글 뉴스 RSS 수집 및 AI 센티먼트 분석
- 인메모리 캐시에 데이터 저장
- Fallback 기본값 제공
- KIS 토큰 자동 갱신 (만료 1시간 전)
"""

import asyncio
import random
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
import os
import sys
from dotenv import load_dotenv

# 환경 변수 로드
load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

# KIS 토큰 매니저 임포트
from utils.kis_token_manager import get_token_manager

# 마스터 파일 로더 임포트
from utils.master_file_loader import get_master_loader

# 테마주 리스트 (프론트엔드와 동일)
THEME_STOCKS = [
  { 'code': '086520', 'name': '에코프로' },
  { 'code': '068976', 'name': '제주반도체' },
  { 'code': '042700', 'name': '한미반도체' },
  { 'code': '096530', 'name': '신성델타테크' },
  { 'code': '035720', 'name': '카카오' },
  { 'code': '035420', 'name': 'NAVER' },
  { 'code': '005930', 'name': '삼성전자' },
  { 'code': '000660', 'name': 'SK하이닉스' },
  { 'code': '068270', 'name': '셀트리온' },
  { 'code': '051910', 'name': 'LG화학' }
]

# 인메모리 캐시 스토어
CACHE_STORE = {
  'recruitment_stats': {},
  'sentiment_summary': {},
  'last_updated': None
}

# 스케줄러 인스턴스
scheduler = BackgroundScheduler()

async def crawl_recruitment_stats(company_name: str):
    """채용 공고 통계 Mock 데이터 생성"""
    try:
        # 지연 임포트로 순환 참조 방지
        from routers.recruitment_crawler import generate_sophisticated_mock_recruitment_data
        # Mock 데이터 생성
        recruitment_data = generate_sophisticated_mock_recruitment_data(company_name)
        return recruitment_data
    except Exception as e:
        print(f"채용 공고 데이터 생성 실패 ({company_name}): {e}")
        # Fallback 기본값
        return {
            'company': company_name,
            'total_posts': 0,
            'daily_change': 0,
            'weekly_trend': [0] * 7,
            'platforms': {},
            'job_categories': {},
            'crawled_at': datetime.now().isoformat()
        }

async def crawl_sentiment_summary(symbol: str):
    """센티먼트 요약 수집 (RSS + AI 분석)"""
    try:
        # 지연 임포트로 순환 참조 방지
        from routers.social_sentiment import fetch_google_news_rss, analyze_sentiment_with_ai
        # RSS 수집
        posts = await fetch_google_news_rss(symbol)
        
        if posts:
            # AI 분석
            analysis_result = await analyze_sentiment_with_ai(posts)
            return analysis_result
        else:
            # RSS 수집 실패 시 Fallback
            return {
                'symbol': symbol,
                'average_score': 0,
                'positive_count': 0,
                'neutral_count': 0,
                'negative_count': 0,
                'top_posts': [],
                'summary': '뉴스 데이터 없음',
                'keywords': [],
                'crawled_at': datetime.now().isoformat()
            }
    except Exception as e:
        print(f"센티먼트 분석 실패 ({symbol}): {e}")
        # Fallback 기본값
        return {
            'symbol': symbol,
            'average_score': 0,
            'positive_count': 0,
            'neutral_count': 0,
            'negative_count': 0,
            'top_posts': [],
            'summary': '분석 실패',
            'keywords': [],
            'crawled_at': datetime.now().isoformat()
        }

async def crawl_all_stocks():
    """모든 테마주 데이터 수집"""
    print(f"[{datetime.now()}] 백그라운드 데이터 수집 시작")
    
    for stock in THEME_STOCKS:
      try:
        # 채용 공고 통계 수집
        recruitment_data = await crawl_recruitment_stats(stock['name'])
        CACHE_STORE['recruitment_stats'][stock['name']] = recruitment_data
        print(f"{stock['name']} 채용 공고 데이터 수집 완료")
        
        # 센티먼트 요약 수집
        sentiment_data = await crawl_sentiment_summary(stock['name'])
        CACHE_STORE['sentiment_summary'][stock['name']] = sentiment_data
        
        print(f"[{datetime.now()}] {stock['name']} ({stock['code']}) 크롤링 완료")
        
        # IP 차단 방지를 위한 랜덤 딜레이 (3~5초)
        delay = random.uniform(3, 5)
        await asyncio.sleep(delay)
        
      except Exception as e:
        print(f"[{datetime.now()}] {stock['name']} 크롤링 실패: {e}")
    
    CACHE_STORE['last_updated'] = datetime.now().isoformat()
    print(f"[{datetime.now()}] 백그라운드 크롤링 완료")

async def renew_kis_tokens():
    """KIS 토큰 자동 갱신 (백그라운드 태스크)"""
    try:
        token_manager = get_token_manager()
        success = await token_manager.renew_all_tokens()
        if success:
            print(f"[{datetime.now()}] KIS 토큰 갱신 완료")
        else:
            print(f"[{datetime.now()}] KIS 토큰 갱신 실패")
    except Exception as e:
        print(f"[{datetime.now()}] KIS 토큰 갱신 오류: {e}")

async def reload_master_files():
    """종목 마스터 파일 갱신 (백그라운드 태스크)"""
    try:
        master_loader = get_master_loader()
        success = await master_loader.load_master_files()
        if success:
            print(f"[{datetime.now()}] 종목 마스터 파일 갱신 완료")
        else:
            print(f"[{datetime.now()}] 종목 마스터 파일 갱신 실패")
    except Exception as e:
        print(f"[{datetime.now()}] 종목 마스터 파일 갱신 오류: {e}")

def start_scheduler():
    """스케줄러 시작"""
    # 서버 구동 시 즉시 1회 실행 (별도 스레드에서 실행)
    import threading
    thread = threading.Thread(target=lambda: asyncio.run(crawl_all_stocks()))
    thread.start()
    
    # 서버 구동 시 마스터 파일 로드 (별도 스레드에서 실행)
    master_thread = threading.Thread(target=lambda: asyncio.run(reload_master_files()))
    master_thread.start()
    
    # 20분 주기로 반복 실행
    scheduler.add_job(
      lambda: asyncio.run(crawl_all_stocks()),
      trigger=IntervalTrigger(minutes=20),
      id='crawl_all_stocks',
      name='모든 테마주 크롤링',
      replace_existing=True
    )
    
    # KIS 토큰 갱신 (매일 오전 8시 실행)
    scheduler.add_job(
      lambda: asyncio.run(renew_kis_tokens()),
      trigger=CronTrigger(hour=8, minute=0),
      id='renew_kis_tokens',
      name='KIS 토큰 갱신',
      replace_existing=True
    )
    
    # 종목 마스터 파일 갱신 (매일 오전 8시 실행)
    scheduler.add_job(
      lambda: asyncio.run(reload_master_files()),
      trigger=CronTrigger(hour=8, minute=0),
      id='reload_master_files',
      name='종목 마스터 파일 갱신',
      replace_existing=True
    )
    
    scheduler.start()
    print("백그라운드 스케줄러 시작 (20분 주기 크롤링 + 매일 8시 토큰/마스터 파일 갱신)")

def stop_scheduler():
    """스케줄러 중지"""
    scheduler.shutdown()
    print("백그라운드 스케줄러 중지")
