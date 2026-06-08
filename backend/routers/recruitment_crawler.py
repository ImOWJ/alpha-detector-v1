"""
모듈 A: 채용 공고 트렌드 (선행 지표)

기능:
- 특정 상장사의 채용 공고 증가 추이 모의 데이터 생성
- 직무별(개발, 기획, 마케팅 등) 채용 공고 증가 추이 시뮬레이션
- 배치 스케줄러로 주기적 실행
- 추후 실제 API 연동을 위한 인터페이스 규격 유지
"""

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime, timedelta
import random
import sys
import os

# 캐시 스토어 직접 임포트
from scheduler import CACHE_STORE

router = APIRouter()

# 채용 공고 데이터 모델
class RecruitmentPost(BaseModel):
    company: str  # 회사명
    title: str    # 공고 제목
    platform: str  # 플랫폼 (사람인/잡코리아)
    url: str      # 공고 URL
    posted_date: str  # 게시일
    keywords: List[str]  # 매칭된 키워드

class RecruitmentStats(BaseModel):
    symbol: str  # 종목 코드
    company_name: str  # 회사명
    total_posts: int  # 총 공고 수
    daily_change: int  # 전일 대비 변화
    weekly_trend: List[int]  # 주간 트렌드 (7일)
    platforms: dict  # 플랫폼별 분포
    job_categories: dict  # 직무별 분포 (개발, 기획, 마케팅 등)

# 상장사별 채용 키워드 매핑
COMPANY_KEYWORDS = {
    "삼성전자": ["삼성전자", "Samsung", "반도체", "메모리", "파운드리"],
    "SK하이닉스": ["SK하이닉스", "Hynix", "반도체", "DRAM", "NAND"],
    "NAVER": ["NAVER", "네이버", "검색", "클라우드", "AI"],
    "카카오": ["카카오", "Kakao", "메신저", "게임", "플랫폼"],
    "셀트리온": ["셀트리온", "Celltrion", "바이오", "항체", "의약"],
    "에코프로": ["에코프로", "Ecopro", "배터리", "리튬", "양극재"],
    "제주반도체": ["제주반도체", "Jeju Semi", "파워", "반도체", "PMIC"],
    "한미반도체": ["한미반도체", "Hana Micron", "패키징", "반도체", "TSV"],
    "신성델타테크": ["신성델타테크", "Shinsung Delta", "냉각", "반도체", "쿨링"],
    "LG화학": ["LG화학", "LG Chem", "배터리", "소재", "화학"],
}

# 직무 카테고리
JOB_CATEGORIES = ["개발", "기획", "마케팅", "영업", "디자인", "운영", "인사", "재무"]

def generate_sophisticated_mock_recruitment_data(company_name: str) -> dict:
    """
    정교한 채용 공고 Mock 데이터 생성
    
    Args:
        company_name: 회사명
    
    Returns:
        채용 통계 데이터
    """
    # 기준값 설정 (회사별로 다른 기준값)
    base_values = {
        "삼성전자": {"base": 150, "volatility": 20},
        "SK하이닉스": {"base": 80, "volatility": 15},
        "NAVER": {"base": 60, "volatility": 12},
        "카카오": {"base": 50, "volatility": 10},
        "셀트리온": {"base": 40, "volatility": 8},
        "에코프로": {"base": 30, "volatility": 15},
        "제주반도체": {"base": 25, "volatility": 10},
        "한미반도체": {"base": 20, "volatility": 8},
        "신성델타테크": {"base": 15, "volatility": 6},
        "LG화학": {"base": 45, "volatility": 10},
    }
    
    config = base_values.get(company_name, {"base": 30, "volatility": 10})
    
    # 주간 트렌드 생성 (최근 7일)
    weekly_trend = []
    current_value = config["base"]
    
    for i in range(7):
        # 랜덤 변동 (-volatility ~ +volatility)
        change = random.randint(-config["volatility"], config["volatility"])
        current_value = max(5, current_value + change)  # 최소 5개 보장
        weekly_trend.append(current_value)
    
    # 전일 대비 변화
    daily_change = weekly_trend[-1] - weekly_trend[-2]
    
    # 총 공고 수 (최근 7일 합계)
    total_posts = sum(weekly_trend)
    
    # 플랫폼별 분포
    platforms = {
        "사람인": round(total_posts * random.uniform(0.4, 0.6)),
        "잡코리아": round(total_posts * random.uniform(0.3, 0.5)),
        "원티드": round(total_posts * random.uniform(0.1, 0.2)),
        "로켓펀치": round(total_posts * random.uniform(0.05, 0.15)),
    }
    
    # 직무별 분포
    job_categories = {}
    remaining = total_posts
    for i, category in enumerate(JOB_CATEGORIES):
        if i == len(JOB_CATEGORIES) - 1:
            job_categories[category] = remaining
        else:
            value = round(remaining * random.uniform(0.1, 0.3))
            job_categories[category] = value
            remaining -= value
    
    return {
        "company": company_name,
        "total_posts": total_posts,
        "daily_change": daily_change,
        "weekly_trend": weekly_trend,
        "platforms": platforms,
        "job_categories": job_categories,
        "crawled_at": datetime.now().isoformat()
    }

async def crawl_company_recruitment(company_name: str) -> List[RecruitmentPost]:
    """
    회사별 채용 공고 수집 (Mock 데이터)
    
    추후 실제 API 연동을 위한 인터페이스 유지
    
    Args:
        company_name: 회사명
    
    Returns:
        채용 공고 리스트
    """
    # Mock 데이터 생성
    stats = generate_sophisticated_mock_recruitment_data(company_name)
    
    # 캐시에 저장
    cache_store = get_cache_store()
    if 'recruitment_stats' not in cache_store:
        cache_store['recruitment_stats'] = {}
    cache_store['recruitment_stats'][company_name] = stats
    
    # Mock 채용 공고 생성
    posts = []
    total_posts = stats['total_posts']
    
    for i in range(min(total_posts, 50)):  # 최대 50개만 생성
        platform = random.choice(["사람인", "잡코리아", "원티드", "로켓펀치"])
        job_category = random.choice(JOB_CATEGORIES)
        
        post = RecruitmentPost(
            company=company_name,
            title=f"{company_name} {job_category} 채용 ({i+1})",
            platform=platform,
            url=f"https://example.com/{platform}/{company_name}/{i+1}",
            posted_date=(datetime.now() - timedelta(days=random.randint(0, 6))).strftime("%Y-%m-%d"),
            keywords=[company_name, job_category]
        )
        posts.append(post)
    
    return posts

@router.get("/posts/{company_name}")
async def get_recruitment_posts(company_name: str) -> List[RecruitmentPost]:
    """
    특정 회사의 채용 공고 조회
    
    Args:
        company_name: 회사명 (예: 삼성전자)
    
    Returns:
        채용 공고 리스트
    """
    try:
        posts = await crawl_company_recruitment(company_name)
        return posts
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"채용 공고 크롤링 실패: {str(e)}")

@router.get("/stats/{company_name}")
async def get_recruitment_stats(company_name: str):
    """
    특정 회사의 채용 통계 조회 (캐시에서 반환)
    
    Args:
        company_name: 회사명
    
    Returns:
        채용 통계 (총 공고 수, 일일 변화, 주간 트렌드)
    """
    try:
        # 캐시에서 데이터 조회
        cached_data = CACHE_STORE.get('recruitment_stats', {}).get(company_name)
        
        if cached_data:
            # 캐시 히트 - 즉시 반환
            return cached_data
        
        # 캐시에 데이터가 없는 경우 Mock 데이터 생성
        mock_data = generate_sophisticated_mock_recruitment_data(company_name)
        
        # 캐시에 저장
        if 'recruitment_stats' not in CACHE_STORE:
            CACHE_STORE['recruitment_stats'] = {}
        CACHE_STORE['recruitment_stats'][company_name] = mock_data
        
        return mock_data
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"채용 통계 조회 실패: {str(e)}")

@router.post("/batch/crawl")
async def batch_crawl(background_tasks: BackgroundTasks):
    """
    배치 크롤링 실행 (백그라운드 태스크)
    
    전체 상장사에 대해 채용 공고 Mock 데이터 생성
    """
    def crawl_all_companies():
        """모든 회사 Mock 데이터 생성"""
        for company_name in COMPANY_KEYWORDS.keys():
            try:
                stats = generate_sophisticated_mock_recruitment_data(company_name)
                if 'recruitment_stats' not in CACHE_STORE:
                    CACHE_STORE['recruitment_stats'] = {}
                CACHE_STORE['recruitment_stats'][company_name] = stats
                print(f"{company_name}: {stats['total_posts']}개 채용 공고 Mock 데이터 생성 완료")
            except Exception as e:
                print(f"{company_name} Mock 데이터 생성 실패: {e}")
    
    background_tasks.add_task(crawl_all_companies)
    
    return {
        "message": "배치 Mock 데이터 생성 시작",
        "target_companies": list(COMPANY_KEYWORDS.keys())
    }
