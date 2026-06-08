/**
 * Chrome Built-in AI 컴포저블
 * 
 * Chrome 브라우저의 내장 AI 모델을 사용하여 로컬에서 텍스트 분석 수행
 * 비용: 0원 (사용자 브라우저 리소스 사용)
 * 
 * 사용 조건:
 * - Chrome 브라우저 (최신 버전)
 * - chrome://flags/#enable-ai-api 활성화
 */

interface ChromeAIAnalysis {
  score: number
  summary: string
  is_noise: boolean
  category: string
  confidence: number
  model: string
}

export const useChromeAI = () => {
  const isAvailable = ref(false)
  const isLoading = ref(false)
  const error = ref<string | null>(null)

  // Chrome Built-in AI 가용성 확인
  const checkAvailability = async () => {
    try {
      // @ts-ignore - Chrome AI API
      if (typeof window !== 'undefined' && window.ai) {
        // @ts-ignore
        const canCreate = await window.ai.canCreateTextSession()
        isAvailable.value = canCreate === 'readily'
      }
    } catch (e) {
      console.log('Chrome Built-in AI not available:', e)
      isAvailable.value = false
    }
  }

  // Chrome Built-in AI로 텍스트 분석
  const analyzeText = async (text: string, symbol?: string): Promise<ChromeAIAnalysis | null> => {
    if (!isAvailable.value) {
      error.value = 'Chrome Built-in AI가 사용 가능하지 않습니다'
      return null
    }

    isLoading.value = true
    error.value = null

    try {
      // @ts-ignore - Chrome AI API
      const session = await window.ai.createTextSession()
      
      const prompt = `당신은 한국 주식 시장의 센티먼트 분석 전문가입니다.
다음 텍스트를 분석하여 JSON 형식으로 응답하세요:

종목: ${symbol || '미지정'}
텍스트: ${text}

분석 기준:
1. 센티먼트 점수 (score: -100 ~ +100)
   - +100: 매우 강력한 호재
   - +50 ~ +80: 긍정적 재료
   - +20 ~ +50: 약간 긍정적
   - -20 ~ +20: 중립
   - -50 ~ -20: 약간 부정적
   - -80 ~ -50: 부정적 재료
   - -100: 매우 강력한 악재

2. 카테고리 (category): 공급계약, 임상, 실적, 기술, 규제, 기타

3. 노이즈 필터링 (is_noise): 광고/찌라시 여부

4. 요약 (summary): 핵심 내용 1문장

5. 신뢰도 (confidence: 0 ~ 1)

반드시 JSON 형식으로만 응답하세요:
{
  "score": int,
  "summary": string,
  "is_noise": boolean,
  "category": string,
  "confidence": float
}`

      const response = await session.prompt(prompt)
      
      // JSON 파싱
      let jsonStr = response
      if (jsonStr.includes('```json')) {
        jsonStr = jsonStr.split('```json')[1].split('```')[0].trim()
      } else if (jsonStr.includes('```')) {
        jsonStr = jsonStr.split('```')[1].split('```')[0].trim()
      }

      const result = JSON.parse(jsonStr)
      
      return {
        ...result,
        model: 'Chrome Built-in AI'
      }
    } catch (e) {
      error.value = `Chrome AI 분석 실패: ${e}`
      console.error('Chrome AI analysis failed:', e)
      return null
    } finally {
      isLoading.value = false
    }
  }

  // 컴포넌트 마운트 시 가용성 확인
  onMounted(() => {
    checkAvailability()
  })

  return {
    isAvailable,
    isLoading,
    error,
    analyzeText,
    checkAvailability
  }
}
