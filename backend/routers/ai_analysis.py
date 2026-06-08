"""
모듈 C: AI 텍스트 분석 및 스코어링 엔진

기능:
- 다중 AI 폴백 체인 (Groq -> Jina -> Gemini -> 키워드 기반)
- 광고/찌라시 노이즈 필터링
- 재료 기반 긍정/부정 점수 산정 (-100 ~ +100)
- 핵심 요약 1줄 추출
- JSON 형태로 구조화된 응답
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import os
from dotenv import load_dotenv
import json
import re
import httpx
from openai import AsyncOpenAI
import google.generativeai as genai

# 환경 변수 로드 (백엔드 디렉토리의 .env 파일)
backend_dir = os.path.dirname(os.path.dirname(__file__))
env_path = os.path.join(backend_dir, '.env')
load_dotenv(env_path)
print(f"Loading .env from: {env_path}")
print(f"GROQ_API_KEY exists: {bool(os.getenv('GROQ_API_KEY'))}")
print(f"GEMINI_API_KEY exists: {bool(os.getenv('GEMINI_API_KEY'))}")
print(f"JINA_API_KEY exists: {bool(os.getenv('JINA_API_KEY'))}")

router = APIRouter()

# Groq 클라이언트 초기화 (OpenAI 호환 API)
groq_client = AsyncOpenAI(
    api_key=os.getenv("GROQ_API_KEY", "gsk_dummy"),
    base_url="https://api.groq.com/openai/v1"
)

# Gemini 초기화
gemini_api_key = os.getenv("GEMINI_API_KEY")
if gemini_api_key and gemini_api_key != "your_gemini_api_key_here":
    genai.configure(api_key=gemini_api_key)

# 분석 요청 모델
class AnalysisRequest(BaseModel):
    text: str  # 분석할 텍스트
    symbol: Optional[str] = None  # 종목 코드 (선택)

# 분석 응답 모델
class AnalysisResponse(BaseModel):
    score: int  # 센티먼트 점수 (-100 ~ +100)
    summary: str  # 핵심 요약 1줄
    is_noise: bool  # 노이즈(광고/찌라시) 여부
    category: str  # 카테고리 (공급계약, 임상, 실적, 기타)
    confidence: float  # 분석 신뢰도 (0 ~ 1)
    model: str = "keyword-based"  # 사용된 모델

# 배치 분석 요청 모델
class BatchAnalysisRequest(BaseModel):
    posts: List[dict]  # 게시글 리스트 (title, content 등)
    symbol: str  # 종목 코드

# 배치 분석 응답 모델
class BatchAnalysisResponse(BaseModel):
    symbol: str
    total_analyzed: int
    average_score: float
    posts: List[AnalysisResponse]
    key_insights: List[str]  # 주요 인사이트

# 시스템 프롬프트 - 주식 센티먼트 분석 전문
SYSTEM_PROMPT = """
당신은 한국 주식 시장의 센티먼트 분석 전문가입니다.

주어진 텍스트를 분석하여 다음 기준에 따라 평가하세요:

1. 노이즈 필터링 (is_noise):
   - 광고성 게시글: 무료 수강, 추천인, 링크 클릭 유도 등 -> true
   - 찌라시/루머: 근거 없는 소문, 확실하지 않은 정보 -> true
   - 의미 있는 정보: 재료, 뉴스, 분석, 토론 -> false

2. 센티먼트 점수 (score: -100 ~ +100):
   - +100: 매우 강력한 호재 (공급계약 체결, 임상 성공, 실적 턴어라운드 확정)
   - +50 ~ +80: 긍정적 재료 (실적 개선 징후, 신제품 출시, 규제 완화)
   - +20 ~ +50: 약간 긍정적 (관련 업호 재료, 기술 개발 진전)
   - -20 ~ +20: 중립 (사실 전달, 일반적인 토론)
   - -50 ~ -20: 약간 부정적 (실적 부진 징후, 경쟁사 강화)
   - -80 ~ -50: 부정적 재료 (실적 부진 확정, 규제 강화, 소송)
   - -100: 매우 강력한 악재 (회계 부정, 상장 폐지 위험, 대형 사고)

3. 카테고리 분류 (category):
   - 공급계약: 납품 계약, 파트너십
   - 임상: 임상 진행, FDA 승인, 의약품 개발
   - 실적: 실적 발표, 매출, 영업이익
   - 기술: 기술 개발, 특허, R&D
   - 규제: 규제 변경, 정책 영향
   - 기타: 그 외

4. 핵심 요약 (summary):
   - 텍스트의 핵심 내용을 1문장으로 요약
   - 한국어로 작성
   - 간결하고 명확하게

5. 신뢰도 (confidence: 0 ~ 1):
   - 정보의 신뢰성과 명확성에 따라 0~1 사이 값 부여
   - 공식 발표, 확실한 정보: 0.8 ~ 1.0
   - 일반적인 토론, 분석: 0.5 ~ 0.8
   - 루머, 불확실한 정보: 0.2 ~ 0.5

반드시 JSON 형식으로만 응답하세요:
{
  "score": int,
  "summary": string,
  "is_noise": boolean,
  "category": string,
  "confidence": float
}
"""

# 키워드 기반 센티먼트 분석 (백업 - API 키 없을 때)
POSITIVE_KEYWORDS = [
    '상승', '오름', '급등', '호재', '매수', '목표가', '실적', '증가', '성장',
    '계약', '체결', '승인', '개발', '혁신', '확대', '확보', '개선', '회복',
    '파트너', '협력', '투자', '자금', '지원', '혜택', '우대', '성공', '달성'
]

NEGATIVE_KEYWORDS = [
    '하락', '떨어짐', '급락', '악재', '매도', '손실', '하한', '감소', '축소',
    '부진', '위기', '리스크', '우려', '걱정', '부실', '적자', '감소', '축소',
    '규제', '제재', '소송', '분쟁', '조사', '위반', '단속', '패널티', '벌금'
]

NOISE_KEYWORDS = [
    '무료', '수강', '추천인', '링크', '클릭', '광고', '홍보', '마케팅',
    '할인', '쿠폰', '이벤트', '당첨', '선물', '지급', '혜택', '무료수강'
]

CATEGORY_KEYWORDS = {
    '공급계약': ['계약', '체결', '납품', '공급', '파트너', '협력'],
    '임상': ['임상', 'FDA', '승인', '의약', '바이오', '치료', '개발'],
    '실적': ['실적', '매출', '영업이익', '순이익', '분기', '결산'],
    '기술': ['기술', '특허', 'R&D', '연구', '개발', '혁신'],
    '규제': ['규제', '정책', '법', '제도', '승인', '허가'],
    '기타': []
}

async def analyze_news_sentiment(news_titles: List[str]) -> dict:
    """
    뉴스 제목 리스트를 통한 센티먼트 분석
    
    Args:
        news_titles: 뉴스 제목 리스트
    
    Returns:
        센티먼트 분석 결과
    """
    try:
        if not news_titles:
            return {
                'average_score': 0,
                'positive_count': 0,
                'neutral_count': 0,
                'negative_count': 0,
                'summary': '분석할 뉴스가 없습니다',
                'keywords': []
            }
        
        # 각 뉴스 제목 분석
        scores = []
        positive_count = 0
        negative_count = 0
        neutral_count = 0
        
        for title in news_titles:
            result = analyze_text_keywords(title)
            scores.append(result['score'])
            
            if result['score'] > 20:
                positive_count += 1
            elif result['score'] < -20:
                negative_count += 1
            else:
                neutral_count += 1
        
        # 평균 점수 계산
        average_score = sum(scores) / len(scores) if scores else 0
        
        # 주요 키워드 추출
        all_keywords = []
        for title in news_titles:
            for keyword in POSITIVE_KEYWORDS + NEGATIVE_KEYWORDS:
                if keyword in title:
                    all_keywords.append(keyword)
        
        # 키워드 빈도 계산
        from collections import Counter
        keyword_counts = Counter(all_keywords)
        top_keywords = [kw for kw, count in keyword_counts.most_common(5)]
        
        # 요약 생성
        if average_score > 30:
            summary = "전반적으로 긍정적인 뉴스가 많습니다"
        elif average_score < -30:
            summary = "전반적으로 부정적인 뉴스가 많습니다"
        else:
            summary = "중립적인 뉴스가 주를 이룹니다"
        
        return {
            'average_score': round(average_score, 2),
            'positive_count': positive_count,
            'neutral_count': neutral_count,
            'negative_count': negative_count,
            'summary': summary,
            'keywords': top_keywords,
            'crawled_at': None
        }
        
    except Exception as e:
        print(f"뉴스 센티먼트 분석 에러: {e}")
        return {
            'average_score': 0,
            'positive_count': 0,
            'neutral_count': len(news_titles),
            'negative_count': 0,
            'summary': '분석 실패',
            'keywords': [],
            'crawled_at': None
        }

def analyze_text_keywords(text: str) -> dict:
    """키워드 기반 텍스트 분석 (최종 폴백)"""
    text_lower = text.lower()
    
    # 노이즈 필터링
    is_noise = any(kw in text for kw in NOISE_KEYWORDS)
    
    # 센티먼트 점수 계산
    positive_count = sum(1 for kw in POSITIVE_KEYWORDS if kw in text)
    negative_count = sum(1 for kw in NEGATIVE_KEYWORDS if kw in text)
    
    if is_noise:
        score = 0
    elif positive_count > negative_count:
        score = min(50 + (positive_count - negative_count) * 10, 100)
    elif negative_count > positive_count:
        score = max(-50 - (negative_count - positive_count) * 10, -100)
    else:
        score = 0
    
    # 카테고리 분류
    category = '기타'
    for cat, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in text for kw in keywords):
            category = cat
            break
    
    # 요약 (첫 문장 또는 앞부분)
    sentences = re.split(r'[.!?。]', text)
    summary = sentences[0].strip() if sentences and sentences[0].strip() else text[:100]
    
    # 신뢰도 (키워드 수에 따라)
    total_keywords = positive_count + negative_count
    confidence = min(0.5 + total_keywords * 0.1, 0.9)
    
    return {
        'score': int(score),
        'summary': summary,
        'is_noise': is_noise,
        'category': category,
        'confidence': round(confidence, 2),
        'model': 'keyword-based'
    }

async def analyze_with_groq(text: str, symbol: str = None) -> dict:
    """Groq API (Llama 3.1) 기반 분석"""
    try:
        print(f"Groq API 호출 시작 - 텍스트 길이: {len(text)}")
        print(f"Groq API 키: {os.getenv('GROQ_API_KEY')[:10]}...")
        
        response = await groq_client.chat.completions.create(
            model="llama-3.1-8b-instant",  # 현재 사용 가능한 Groq 모델
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"종목: {symbol or '미지정'}\n\n텍스트:\n{text}"}
            ],
            temperature=0.3,
            response_format={"type": "json_object"}
        )
        
        print(f"Groq API 응답 수신")
        result_json = response.choices[0].message.content
        print(f"Groq API 응답: {result_json[:100]}...")
        result = json.loads(result_json)
        result['model'] = 'Groq Llama 3.1'
        print(f"Groq 분석 완료 - 점수: {result.get('score')}")
        return result
    except Exception as e:
        print(f"Groq API 실패: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return None

async def analyze_with_gemini(text: str, symbol: str = None) -> dict:
    """Google Gemini 기반 분석"""
    try:
        if not gemini_api_key or gemini_api_key == "your_gemini_api_key_here":
            return None
        
        model = genai.GenerativeModel('gemini-pro')
        prompt = f"{SYSTEM_PROMPT}\n\n종목: {symbol or '미지정'}\n\n텍스트:\n{text}\n\n반드시 JSON 형식으로 응답하세요."
        
        response = model.generate_content(prompt)
        result_text = response.text
        
        # JSON 파싱
        if '```json' in result_text:
            result_text = result_text.split('```json')[1].split('```')[0].strip()
        elif '```' in result_text:
            result_text = result_text.split('```')[1].split('```')[0].strip()
        
        result = json.loads(result_text)
        result['model'] = 'Google Gemini'
        return result
    except Exception as e:
        print(f"Gemini API 실패: {e}")
        return None

async def analyze_with_jina(text: str, symbol: str = None) -> dict:
    """Jina AI 기반 분석 (Reader API + Embedding)"""
    try:
        jina_api_key = os.getenv("JINA_API_KEY")
        if not jina_api_key or jina_api_key == "your_jina_api_key_here":
            return None
        
        # Jina는 주로 Reader API와 Embedding을 제공
        # 여기서는 키워드 기반 분석을 Jina API를 통해 처리하는 것으로 구현
        # 실제로는 Jina Reader를 통해 텍스트 정제 후 다른 모델에 전달하는 방식이 일반적
        
        # 임시로 키워드 기반 반환 (Jina Reader는 크롤링용)
        result = analyze_text_keywords(text)
        result['model'] = 'Jina AI (keyword fallback)'
        return result
    except Exception as e:
        print(f"Jina API 실패: {e}")
        return None

@router.post("/analyze")
async def analyze_text(request: AnalysisRequest) -> AnalysisResponse:
    """
    단일 텍스트 AI 분석 (다중 폴백 체인)
    
    폴백 순서: Groq -> Gemini -> Jina -> 키워드 기반
    
    Args:
        request: 분석할 텍스트와 종목 코드
    
    Returns:
        분석 결과 (점수, 요약, 카테고리 등)
    """
    try:
        result = None
        
        # 1. Groq 시도
        groq_api_key = os.getenv("GROQ_API_KEY")
        print(f"Groq API key check: {bool(groq_api_key and groq_api_key != 'your_groq_api_key_here')}")
        if groq_api_key and groq_api_key != "your_groq_api_key_here":
            print("Groq 시도 중...")
            result = await analyze_with_groq(request.text, request.symbol)
            if result:
                print(f"Groq로 분석 완료: {result.get('model')}")
            else:
                print("Groq 실패, 다음 모델 시도")
        
        # 2. Gemini 시도
        if not result:
            print("Gemini 시도 중...")
            result = await analyze_with_gemini(request.text, request.symbol)
            if result:
                print(f"Gemini로 분석 완료: {result.get('model')}")
            else:
                print("Gemini 실패, 다음 모델 시도")
        
        # 3. Jina 시도
        if not result:
            print("Jina 시도 중...")
            result = await analyze_with_jina(request.text, request.symbol)
            if result:
                print(f"Jina로 분석 완료: {result.get('model')}")
            else:
                print("Jina 실패, 다음 모델 시도")
        
        # 4. 키워드 기반 폴백
        if not result:
            print("키워드 기반 폴백 사용")
            result = analyze_text_keywords(request.text)
            print(f"키워드 기반으로 분석 완료: {result.get('model')}")
        
        return AnalysisResponse(
            score=result.get("score", 0),
            summary=result.get("summary", ""),
            is_noise=result.get("is_noise", False),
            category=result.get("category", "기타"),
            confidence=result.get("confidence", 0.5),
            model=result.get("model", "keyword-based")
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"텍스트 분석 실패: {str(e)}")

@router.post("/batch")
async def analyze_batch(request: BatchAnalysisRequest) -> BatchAnalysisResponse:
    """
    배치 텍스트 AI 분석 (키워드 기반 무료)
    
    여러 게시글을 한번에 분석하여 종목별 센티먼트를 종합 평가
    
    Args:
        request: 게시글 리스트와 종목 코드
    
    Returns:
        배치 분석 결과 (평균 점수, 개별 분석, 주요 인사이트)
    """
    try:
        analyses = []
        total_score = 0
        valid_count = 0
        
        # 각 게시글 분석
        for post in request.posts:
            text = post.get('title', '') + '\n' + post.get('content', '')
            
            try:
                result = analyze_text_keywords(text)
                
                analysis = AnalysisResponse(
                    score=result.get("score", 0),
                    summary=result.get("summary", ""),
                    is_noise=result.get("is_noise", False),
                    category=result.get("category", "기타"),
                    confidence=result.get("confidence", 0.5)
                )
                
                # 노이즈가 아닌 경우만 통계에 포함
                if not analysis.is_noise:
                    total_score += analysis.score
                    valid_count += 1
                
                analyses.append(analysis)
                
            except Exception as e:
                print(f"게시글 분석 실패: {e}")
                continue
        
        # 평균 점수 계산
        average_score = total_score / valid_count if valid_count > 0 else 0
        
        # 주요 인사이트 추출 (높은 신뢰도의 요약만)
        key_insights = [
            a.summary for a in analyses 
            if not a.is_noise and a.confidence >= 0.7
        ][:5]  # 상위 5개
        
        return BatchAnalysisResponse(
            symbol=request.symbol,
            total_analyzed=len(analyses),
            average_score=round(average_score, 2),
            posts=analyses,
            key_insights=key_insights
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"배치 분석 실패: {str(e)}")

@router.post("/sentiment/{symbol}")
async def analyze_symbol_sentiment(symbol: str, background_tasks):
    """
    특정 종목의 센티먼트 종합 분석
    
    소셜 크롤러에서 수집한 게시글을 AI로 분석하여
    종목별 센티먼트 스코어를 산출
    
    Args:
        symbol: 종목 코드
        background_tasks: 백그라운드 태스크
    
    Returns:
        분석 작업 시작 확인
    """
    # 실제 구현에서는 소셜 크롤러 모듈을 호출하여
    # 게시글을 수집한 후 배치 분석을 수행
    return {
        "message": "센티먼트 분석 시작",
        "symbol": symbol,
        "note": "실제 구현에서는 소셜 크롤러와 연동 필요"
    }

@router.get("/health")
async def health_check():
    """AI 분석 모듈 헬스 체크"""
    groq_api_key = os.getenv("GROQ_API_KEY")
    gemini_api_key = os.getenv("GEMINI_API_KEY")
    jina_api_key = os.getenv("JINA_API_KEY")
    openai_api_key = os.getenv("OPENAI_API_KEY")
    
    available_models = []
    
    if groq_api_key and groq_api_key != "your_groq_api_key_here" and groq_api_key != "gsk_dummy":
        available_models.append("Groq Llama 3 (free)")
    if gemini_api_key and gemini_api_key != "your_gemini_api_key_here":
        available_models.append("Google Gemini (free)")
    if jina_api_key and jina_api_key != "your_jina_api_key_here":
        available_models.append("Jina AI (free)")
    if openai_api_key:
        available_models.append("OpenAI GPT-4o-mini")
    
    available_models.append("Keyword-based (fallback)")
    
    return {
        "status": "healthy",
        "available_models": available_models,
        "fallback_chain": "Groq -> Gemini -> Jina -> Keyword-based",
        "chrome_ai_note": "프론트엔드에서 Chrome Built-in AI 사용 가능 (크롬 브라우저 필요)",
        "api_keys_configured": len([k for k in [groq_api_key, gemini_api_key, jina_api_key, openai_api_key] if k and k not in ["your_groq_api_key_here", "your_gemini_api_key_here", "your_jina_api_key_here", "your_openai_api_key_here", "gsk_dummy"]]),
        "debug": {
            "groq_key_set": bool(groq_api_key and groq_api_key not in ["your_groq_api_key_here", "gsk_dummy"]),
            "gemini_key_set": bool(gemini_api_key and gemini_api_key != "your_gemini_api_key_here"),
            "jina_key_set": bool(jina_api_key and jina_api_key != "your_jina_api_key_here"),
            "openai_key_set": bool(openai_api_key)
        }
    }
