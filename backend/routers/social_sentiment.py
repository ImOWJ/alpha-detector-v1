"""
모듈 B: 소셜 센티먼트 크롤러

기능:
- 구글 뉴스 RSS를 통한 종목 관련 뉴스 수집
- AI 분석 모듈을 통한 센티먼트 분석
- 안정적인 RSS 피드 파싱
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import httpx
import asyncio
import feedparser
from datetime import datetime
import sys
import os

# 캐시 스토어 직접 임포트
from scheduler import CACHE_STORE

router = APIRouter()

# 소셜 게시글 데이터 모델
class SocialPost(BaseModel):
    platform: str  # 플랫폼 (구글 뉴스)
    symbol: str  # 종목 코드/명
    title: str  # 게시글 제목
    content: str  # 게시글 본문
    author: str  # 작성자
    views: int  # 조회수
    likes: int  # 추천수
    comments: int  # 댓글수
    url: str  # 게시글 URL
    posted_time: str  # 게시 시간
    collected_at: str  # 수집 시간

class SentimentSummary(BaseModel):
    symbol: str
    total_posts: int
    positive_count: int
    neutral_count: int
    negative_count: int
    average_score: float  # -100 ~ 100
    top_posts: List[dict]
    crawled_at: str

async def fetch_google_news_rss(symbol: str) -> List[SocialPost]:
    """
    구글 뉴스 RSS를 통한 종목 관련 뉴스 수집
    
    Args:
        symbol: 종목 코드/명
    
    Returns:
        뉴스 게시글 리스트
    """
    posts = []
    
    try:
        # 구글 뉴스 RSS URL
        rss_url = f"https://news.google.com/rss/search?q={symbol}+주식&hl=ko&gl=KR&ceid=KR:ko"
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(rss_url)
            response.raise_for_status()
            
            # RSS 파싱
            feed = feedparser.parse(response.text)
            
            for entry in feed.entries[:10]:  # 최대 10개만 추출
                try:
                    post = SocialPost(
                        platform="구글 뉴스",
                        symbol=symbol,
                        title=entry.get('title', ''),
                        content=entry.get('summary', ''),
                        author=entry.get('author', '알 수 없음'),
                        views=0,  # RSS에는 조회수 정보 없음
                        likes=0,  # RSS에는 추천수 정보 없음
                        comments=0,  # RSS에는 댓글수 정보 없음
                        url=entry.get('link', ''),
                        posted_time=entry.get('published', ''),
                        collected_at=datetime.now().isoformat()
                    )
                    posts.append(post)
                except Exception as e:
                    print(f"RSS 파싱 에러: {e}")
                    continue
                    
    except Exception as e:
        print(f"구글 뉴스 RSS 수집 에러: {e}")
    
    return posts

async def analyze_sentiment_with_ai(posts: List[SocialPost]) -> dict:
    """
    AI 분석 모듈을 통한 센티먼트 분석
    
    Args:
        posts: 뉴스 게시글 리스트
    
    Returns:
        센티먼트 분석 결과
    """
    try:
        # AI 분석 모듈 임포트
        from routers.ai_analysis import analyze_news_sentiment
        
        # 뉴스 제목 추출
        news_titles = [post.title for post in posts]
        
        # AI 분석 요청
        analysis_result = await analyze_news_sentiment(news_titles)
        
        # top_posts 필드 추가 (게시글 정보 포함)
        top_posts = []
        for i, post in enumerate(posts[:5]):  # 상위 5개 게시글
            top_posts.append({
                'title': post.title,
                'url': post.url,
                'platform': post.platform,
                'views': post.views,
                'posted_time': post.posted_time
            })
        
        analysis_result['top_posts'] = top_posts
        
        return analysis_result
        
    except Exception as e:
        print(f"AI 센티먼트 분석 에러: {e}")
        # Fallback: 간단한 키워드 기반 분석
        top_posts = []
        for post in posts[:5]:
            top_posts.append({
                'title': post.title,
                'url': post.url,
                'platform': post.platform,
                'views': post.views,
                'posted_time': post.posted_time
            })
        
        return {
            'average_score': 0,
            'positive_count': 0,
            'neutral_count': len(posts),
            'negative_count': 0,
            'summary': 'AI 분석 실패, 기본 분석 사용',
            'keywords': [],
            'top_posts': top_posts
        }

async def scrape_social_posts(symbol: str) -> List[SocialPost]:
    """
    특정 종목의 소셜 게시글 수집
    
    Args:
        symbol: 종목 코드/명
    
    Returns:
        게시글 리스트
    """
    # 구글 뉴스 RSS 수집
    posts = await fetch_google_news_rss(symbol)
    
    return posts

@router.get("/posts/{symbol}")
async def get_social_posts(symbol: str, limit: int = 50) -> List[SocialPost]:
    """
    특정 종목의 소셜 게시글 조회
    
    Args:
        symbol: 종목 코드/명
        limit: 반환할 게시글 수 (기본 50)
    
    Returns:
        게시글 리스트
    """
    try:
        posts = await scrape_social_posts(symbol)
        return posts[:limit]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"소셜 게시글 크롤링 실패: {str(e)}")

@router.get("/summary/{symbol}")
async def get_sentiment_summary(symbol: str):
    """
    특정 종목의 센티먼트 요약 조회 (캐시에서 반환)
    
    Args:
        symbol: 종목 코드/명
    
    Returns:
        센티먼트 요약 (게시글 수, 긍정/부정/중립 분류)
    """
    try:
        # 캐시에서 데이터 조회
        cached_data = CACHE_STORE.get('sentiment_summary', {}).get(symbol)
        
        if cached_data:
            # 캐시 히트 - 즉시 반환
            return cached_data
        
        # 캐시에 데이터가 없는 경우 RSS 수집 및 AI 분석
        posts = await fetch_google_news_rss(symbol)
        
        if posts:
            # AI 분석
            analysis_result = await analyze_sentiment_with_ai(posts)
            
            # 캐시에 저장
            if 'sentiment_summary' not in CACHE_STORE:
                CACHE_STORE['sentiment_summary'] = {}
            CACHE_STORE['sentiment_summary'][symbol] = analysis_result
            
            return analysis_result
        else:
            # RSS 수집 실패 시 빈 데이터 반환
            return {
                'symbol': symbol,
                'average_score': 0,
                'positive_count': 0,
                'neutral_count': 0,
                'negative_count': 0,
                'top_posts': [],
                'summary': '뉴스 데이터 없음',
                'keywords': [],
                'crawled_at': None
            }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"센티먼트 요약 조회 실패: {str(e)}")

@router.post("/analyze/{symbol}")
async def analyze_sentiment(symbol: str):
    """
    특정 종목의 센티먼트 AI 분석 요청
    
    이 엔드포인트는 AI 분석 모듈을 호출하여
    게시글을 정밀 분석하고 스코어링합니다.
    """
    try:
        # RSS 수집
        posts = await fetch_google_news_rss(symbol)
        
        if not posts:
            return {
                "symbol": symbol,
                "error": "뉴스 데이터 없음",
                "average_score": 0,
                "summary": "분석할 뉴스가 없습니다"
            }
        
        # AI 분석
        analysis_result = await analyze_sentiment_with_ai(posts)
        
        # 캐시에 저장
        if 'sentiment_summary' not in CACHE_STORE:
            CACHE_STORE['sentiment_summary'] = {}
        CACHE_STORE['sentiment_summary'][symbol] = analysis_result
        
        return analysis_result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"센티먼트 분석 실패: {str(e)}")
