# 알파 디텍터 V1 (Alpha Detector V1)

한국 주식(KOSPI/KOSDAQ) 시장을 타겟으로 하는 프리미엄 마이크로 SaaS의 핵심 프로토타입입니다. 무료 앱들과 차별화하기 위해 인프라 비용을 극단적으로 아끼는 **로컬 연산 구조**와 **대안 데이터 파이프라인**을 구현했습니다.

## 🎯 핵심 특징

### 비용 절감 아키텍처
- **로컬 연산**: 실시간 호가/체결 데이터 연산을 브라우저에서 수행 (서버 트래픽 비용 0원)
- **경량 백엔드**: FastAPI 비동기 구조로 가벼운 크롤링 및 API 중계만 수행
- **데이터 최소화**: 꼭 필요한 데이터만 저장하여 데이터베이스 용량 최적화

### 주요 기능
1. **실시간 호가 불균형 분석**: 한국투자증권 웹소켓으로 상하위 10호가 수신 및 OBI(호가 불균형 비율) 계산
2. **아이스버그 주문 탐지**: 평균 체결량의 5배 이상 대량 체결을 실시간 탐지하고 알림
3. **채용 공고 트렌드**: 사람인/잡코리아 채용 공고 수 변화로 선행 지표 파악
4. **소셜 센티먼트 분석**: 네이버 종토방, 주식 커뮤니티 게시글 수집
5. **AI 텍스트 분석**: OpenAI gpt-4o-mini로 노이즈 필터링 및 센티먼트 스코어링 (-100 ~ +100)

## 📁 프로젝트 구조

```
alpha-detector-v1/
├── frontend/                 # Nuxt 3 프론트엔드
│   ├── components/
│   │   └── IcebergAlertToast.vue      # 대량 체결 알림 토스트 컴포넌트
│   ├── composables/
│   │   └── useKoreaInvestmentWebSocket.ts  # 한국투자증권 웹소켓 컴포저블
│   ├── pages/
│   │   └── index.vue                    # 메인 대시보드
│   ├── nuxt.config.ts
│   └── package.json
│
├── backend/                  # FastAPI 백엔드
│   ├── routers/
│   │   ├── recruitment_crawler.py      # 채용 공고 크롤러
│   │   ├── social_sentiment.py         # 소셜 센티먼트 크롤러
│   │   └── ai_analysis.py              # AI 텍스트 분석 엔진
│   ├── main.py                          # FastAPI 메인 서버
│   └── requirements.txt
│
└── README.md
```

## 🚀 시작하기

### 사전 요구사항
- Node.js 18+
- Python 3.10+
- 한국투자증권 계정 및 API 키
- OpenAI API 키

### 백엔드 설정

1. **가상환경 생성 및 의존성 설치**
```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

2. **환경 변수 설정**
```bash
# .env 파일 생성
cp .env.example .env
```

`.env` 파일에 다음을 추가:
```env
OPENAI_API_KEY=your_openai_api_key_here
KOREA_INVESTMENT_APP_KEY=your_korea_investment_app_key
KOREA_INVESTMENT_APP_SECRET=your_korea_investment_app_secret
```

3. **백엔드 서버 실행**
```bash
python main.py
```

서버가 `http://localhost:8000`에서 실행됩니다.

API 문서: `http://localhost:8000/docs`

### 프론트엔드 설정

1. **의존성 설치**
```bash
cd frontend
npm install
```

2. **환경 변수 설정**
`frontend/.env` 파일 생성:
```env
API_BASE_URL=http://localhost:8000
```

3. **개발 서버 실행**
```bash
npm run dev
```

프론트엔드가 `http://localhost:3000`에서 실행됩니다.

## 📊 기능 상세

### 1. 실시간 호가 불균형 분석 (OBI)

**위치**: `frontend/composables/useKoreaInvestmentWebSocket.ts`

- 한국투자증권 웹소켓 API와 직접 연결
- 상하위 10호가 데이터 수신
- OBI 계산: `(매수잔량 - 매도잔량) / (매수잔량 + 매도잔량) * 100`
- 모든 연산은 브라우저 로컬에서 수행

### 2. 아이스버그 주문 탐지

**위치**: `frontend/composables/useKoreaInvestmentWebSocket.ts`, `frontend/components/IcebergAlertToast.vue`

- 최근 체결량 이동평균 계산
- 평균 체결량의 5배 이상 시 탐지
- 브라우저 Notification API 및 토스트 팝업 알림

### 3. 채용 공고 크롤러

**위치**: `backend/routers/recruitment_crawler.py`

- 사람인, 잡코리아 스크래핑
- IP 차단 방지: 랜덤 딜레이(1~3초) + User-Agent 로테이션
- 비동기 요청으로 빠른 수집
- 배치 스케줄러 지원

### 4. 소셜 센티먼트 크롤러

**위치**: `backend/routers/social_sentiment.py`

- 네이버 종토방, DC인사이드 주식 갤러리 스크래핑
- 실시간 게시글 제목과 본문 수집
- 조회수, 추천수, 댓글수 메타데이터 추출

### 5. AI 텍스트 분석 엔진

**위치**: `backend/routers/ai_analysis.py`

- OpenAI gpt-4o-mini API 연동
- 광고/찌라시 노이즈 필터링
- 센티먼트 스코어링 (-100 ~ +100)
- 카테고리 분류 (공급계약, 임상, 실적 등)
- 핵심 요약 1줄 추출
- JSON 형태 구조화 응답

## 🔧 API 엔드포인트

### 채용 공고 크롤러
- `GET /api/recruitment/posts/{company_name}` - 특정 회사 채용 공고 조회
- `GET /api/recruitment/stats/{company_name}` - 채용 통계 조회
- `POST /api/recruitment/batch/crawl` - 배치 크롤링 실행
- `GET /api/recruitment/cache/{company_name}` - 캐시된 데이터 조회

### 소셜 센티먼트 크롤러
- `GET /api/sentiment/posts/{symbol}` - 특정 종목 게시글 조회
- `GET /api/sentiment/summary/{symbol}` - 센티먼트 요약 조회
- `POST /api/sentiment/analyze/{symbol}` - AI 분석 요청

### AI 텍스트 분석
- `POST /api/ai/analyze` - 단일 텍스트 분석
- `POST /api/ai/batch` - 배치 텍스트 분석
- `GET /api/ai/health` - AI 모듈 헬스 체크

## 🎨 대시보드 UI

**위치**: `frontend/pages/index.vue`

- **좌측 패널**:
  - 호가 불균형 비율(OBI) 실시간 게이지
  - 대량 체결 알림 타임라인
  - 최근 체결 내역

- **우측 패널**:
  - 채용 공고 트렌드 차트
  - AI 센티먼트 스코어 시각화
  - AI 텍스트 분석 입력창

## 🔐 보안 및 주의사항

1. **API 키 관리**: `.env` 파일에 API 키를 저장하고 절대 커밋하지 마세요
2. **크롤링 에티켓**: 각 플랫폼의 robots.txt를 준수하고 과도한 요청을 피하세요
3. **IP 차단 방지**: 랜덤 딜레이와 User-Agent 로테이션을 필수 사용하세요
4. **한국투자증권 API**: 실제 사용 전 API 문서를 확인하고 TR ID를 수정하세요

## 🚧 향후 개발 계획

- [ ] Supabase 연동 (데이터베이스, 인증)
- [ ] 실시간 알림 푸시 서비스
- [ ] 백테스팅 엔진
- [ ] 사용자 포트폴리오 추적
- [ ] 프리미엄 구독 모델

## 📝 라이선스

이 프로젝트는 프로토타입으로 제공됩니다. 상업적 사용 전 관련 법규를 확인하세요.

## 🤝 기여

이 프로젝트는 개인 프로토타입입니다. 기여는 환영하지만 사전에 논의해주세요.

---

**개발자**: Senior Full-stack Engineer & Financial Software Architecture Expert
**버전**: 1.0.0 (Prototype)
