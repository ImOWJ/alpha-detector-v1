import { ref, watch, computed, type Ref } from 'vue'

interface SignalConfig {
  obiThreshold: number
  rsiThreshold: number
  sentimentThreshold: number
}

interface Signal {
  type: 'buy' | 'sell' | 'neutral'
  message: string
  timestamp: number
  symbol: string
  obi: number
  rsi: number
  sentiment: number
}

export function useSignalEngine(
  obiRatio: Ref<number>,
  rsiValue: Ref<number>,
  sentimentScore: Ref<number>,
  selectedStock: Ref<string>
) {
  const signals = ref<Signal[]>([])
  const latestSignal = ref<Signal | null>(null)
  
  // 기본 설정값
  const config = ref<SignalConfig>({
    obiThreshold: 20,
    rsiThreshold: 30,
    sentimentThreshold: -10
  })
  
  // 알파 시그널 판별 로직
  const calculateSignal = (): Signal | null => {
    const obi = obiRatio.value
    const rsi = rsiValue.value
    const sentiment = sentimentScore.value
    const symbol = selectedStock.value || 'N/A'
    
    // 매수 시그널: OBI > +20% AND RSI < 30 AND 센티먼트 > -10
    if (obi > config.value.obiThreshold && rsi < config.value.rsiThreshold && sentiment > config.value.sentimentThreshold) {
      return {
        type: 'buy',
        message: `🟢 매수 시그널: ${symbol}\nOBI: ${obi.toFixed(1)}%, RSI: ${rsi.toFixed(1)}, 센티먼트: ${sentiment.toFixed(1)}`,
        timestamp: Date.now(),
        symbol,
        obi,
        rsi,
        sentiment
      }
    }
    
    // 매도 시그널: OBI < -20% AND RSI > 70 AND 센티먼트 < -10
    if (obi < -config.value.obiThreshold && rsi > (100 - config.value.rsiThreshold) && sentiment < config.value.sentimentThreshold) {
      return {
        type: 'sell',
        message: `🔴 매도 시그널: ${symbol}\nOBI: ${obi.toFixed(1)}%, RSI: ${rsi.toFixed(1)}, 센티먼트: ${sentiment.toFixed(1)}`,
        timestamp: Date.now(),
        symbol,
        obi,
        rsi,
        sentiment
      }
    }
    
    return null
  }
  
  // 실시간 시그널 감시
  watch([obiRatio, rsiValue, sentimentScore, selectedStock], () => {
    const signal = calculateSignal()
    
    if (signal) {
      // 중복 시그널 방지 (10초 이내 동일 종목 시그널 무시)
      const lastSignal = signals.value[0]
      if (lastSignal && 
          lastSignal.symbol === signal.symbol && 
          lastSignal.type === signal.type &&
          Date.now() - lastSignal.timestamp < 10000) {
        return
      }
      
      latestSignal.value = signal
      signals.value.unshift(signal)
      
      // 최대 50개 시그널 유지
      if (signals.value.length > 50) {
        signals.value = signals.value.slice(0, 50)
      }
    }
  }, { deep: true })
  
  // 설정 업데이트 함수
  const updateConfig = (newConfig: Partial<SignalConfig>) => {
    config.value = { ...config.value, ...newConfig }
  }
  
  // 시그널 초기화
  const clearSignals = () => {
    signals.value = []
    latestSignal.value = null
  }
  
  return {
    signals,
    latestSignal,
    config,
    updateConfig,
    clearSignals
  }
}
