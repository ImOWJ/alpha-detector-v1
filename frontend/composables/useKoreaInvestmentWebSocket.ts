/**
 * 한국투자증권 웹소켓 API를 통한 실시간 호가/체결 데이터 수신 및 로컬 연산 모듈
 * 
 * 핵심 기능:
 * 1. 실시간 호가 데이터 수신 (상하위 10호가)
 * 2. 호가 불균형 비율(OBI) 실시간 계산
 * 3. 대량 체결(아이스버그 주문) 탐지
 * 4. 모든 연산은 브라우저 로컬에서 수행 (서버 비용 0원)
 */

import { ref } from 'vue'
import { useRuntimeConfig } from '#app'

interface OrderBookData {
  symbol: string
  bidPrices: number[]      // 매수 호가 (상위 10개)
  bidVolumes: number[]     // 매수 잔량
  askPrices: number[]      // 매도 호가 (하위 10개)
  askVolumes: number[]     // 매도 잔량
  currentPrice: number     // 현재가
  timestamp: number
}

interface TradeData {
  symbol: string
  price: number
  volume: number
  buySell: 'buy' | 'sell'  // 매수/매도 구분
  timestamp: number
}

interface IcebergAlert {
  symbol: string
  volume: number
  avgVolume: number
  ratio: number
  price: number
  buySell: 'buy' | 'sell'
  timestamp: number
}

// 대량 체결 탐지 기준 (삼성전자 등 대형주에 맞게 보수적으로 설정)
const ICEBERG_MIN_VOLUME = 1000           // 최소 1,000주
const ICEBERG_MIN_NOTIONAL_KRW = 50_000_000 // 최소 5천만 원
const ICEBERG_MIN_RATIO = 8               // 최근 체결 중앙값 대비 8배 이상
const ICEBERG_MIN_HISTORY = 15
const ICEBERG_COOLDOWN_MS = 30_000

const lastIcebergAlertAt = new Map<string, number>()

// 한투 웹소켓 구독/해지 메시지 생성
const buildKISWsMessage = (
  approvalKey: string,
  trId: string,
  trKey: string,
  trType: '1' | '2' = '1'
) => ({
  header: {
    approval_key: approvalKey,
    custtype: 'P',
    tr_type: trType,
    'content-type': 'utf-8',
  },
  body: {
    input: {
      tr_id: trId,
      tr_key: trKey,
    },
  },
})

const toNumber = (value: string) => {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : 0
}

const normalizeSymbol = (symbol: string) => symbol.trim().padStart(6, '0')

// 호가(H0STASP0) 실시간 데이터 파싱 - ^ 구분
const parseOrderBookCaret = (raw: string) => {
  const fields = raw.split('^')
  if (fields.length < 23) return null

  const askPrices = fields.slice(3, 13).map(toNumber)
  const askVolumes = fields.slice(23, 33).map(toNumber)
  const bidPrices = fields.slice(13, 23).map(toNumber)
  const bidVolumes = fields.slice(33, 43).map(toNumber)

  // 개별 잔량이 비어 있으면 총잔량 필드(43, 44)로 OBI 계산
  const volumeSum = [...askVolumes, ...bidVolumes].reduce((sum, vol) => sum + vol, 0)
  if (volumeSum === 0 && fields.length > 44) {
    askVolumes[0] = toNumber(fields[43])
    bidVolumes[0] = toNumber(fields[44])
  }

  return {
    symbol: fields[0],
    bidPrices,
    bidVolumes,
    askPrices,
    askVolumes,
    currentPrice: bidPrices[0] || askPrices[0] || toNumber(fields[47] || '0'),
  }
}

// 체결(H0STCNT0) 필드 인덱스 (한투 실시간 체결 menulist 기준)
const TRADE_IDX = {
  SYMBOL: 0,
  PRICE: 2,
  VOLUME: 12,
  SIDE: 21,
} as const
const TRADE_FIELD_COUNT = 46

const parseTradeSide = (code: string): 'buy' | 'sell' | null => {
  // 한투 H0STCNT0 체결구분: 1=매수, 2=매도
  if (code === '1') return 'buy'
  if (code === '2') return 'sell'
  return null
}

const parseTradeCaret = (raw: string, count: number) => {
  const fields = raw.split('^')
  const trades = []
  const safeCount = Math.max(1, count)

  for (let i = 0; i < safeCount; i++) {
    const offset = i * TRADE_FIELD_COUNT
    if (offset + TRADE_IDX.VOLUME >= fields.length) break

    const symbol = (fields[offset + TRADE_IDX.SYMBOL] || '').trim()
    const price = toNumber(fields[offset + TRADE_IDX.PRICE])
    const volume = toNumber(fields[offset + TRADE_IDX.VOLUME])
    const buySell = parseTradeSide(fields[offset + TRADE_IDX.SIDE] || '')

    if (!symbol || price <= 0 || volume <= 0 || !buySell) continue
    // 국내 주식 가격 상식 범위 (파싱 오류 필터)
    if (price < 100 || price > 30_000_000) continue

    trades.push({
      symbol,
      price,
      volume,
      buySell,
      timestamp: Date.now(),
    })
  }

  return trades
}

// 전역 상태 (window 객체에 저장)
declare global {
  interface Window {
    __alphaDetectorMockMode?: boolean
    __alphaDetectorMockInterval?: number | null
    __alphaDetectorMockSymbol?: string
  }
}

// 전역 상태 초기화
if (typeof window !== 'undefined') {
  if (window.__alphaDetectorMockMode === undefined) {
    window.__alphaDetectorMockMode = false
  }
  if (window.__alphaDetectorMockInterval === undefined) {
    window.__alphaDetectorMockInterval = null
  }
  if (window.__alphaDetectorMockSymbol === undefined) {
    window.__alphaDetectorMockSymbol = ''
  }
}

// 싱글톤 상태 (컴포저블 여러 번 호출해도 동일 데이터 공유)
const ws = ref<WebSocket | null>(null)
const isConnected = ref(false)
const isMockMode = ref(false)
const currentSymbol = ref('')
const orderBook = ref<OrderBookData | null>(null)
const recentTrades = ref<TradeData[]>([])
const obiRatio = ref<number>(0)
const icebergAlerts = ref<IcebergAlert[]>([])
const volumeBuffer = ref<number[]>([])
const priceBuffer = ref<number[]>([])
const maxBufferSize = 100
const maxSubscriptions = 40
const subscribedSymbols = ref<Set<string>>(new Set())
const subscriptionQueue = ref<string[]>([])
const reconnectAttempts = ref(0)
const maxReconnectAttempts = 5
const reconnectDelay = ref(1000)
const reconnectTimer = ref<number | null>(null)
const pingTimer = ref<number | null>(null)

let connectGeneration = 0

const clearReconnectTimer = () => {
  if (reconnectTimer.value) {
    clearTimeout(reconnectTimer.value)
    reconnectTimer.value = null
  }
}

const stopMockInterval = () => {
  if (typeof window !== 'undefined' && window.__alphaDetectorMockInterval) {
    clearInterval(window.__alphaDetectorMockInterval)
    window.__alphaDetectorMockInterval = null
  }
}

// 의도적 종료 시 onclose/onerror 핸들러가 재연결을 트리거하지 않도록 제거 후 close
const closeActiveSocket = () => {
  const socket = ws.value
  if (!socket) return

  socket.onopen = null
  socket.onmessage = null
  socket.onerror = null
  socket.onclose = null

  try {
    if (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING) {
      socket.close()
    }
  } catch {
    // ignore
  }

  ws.value = null
  isConnected.value = false
}

export const useKoreaInvestmentWebSocket = () => {
  const config = useRuntimeConfig()
  
  // Mock 데이터 생성 (주말/장마감 테스트용)
  const generateMockOrderBook = (symbol: string): OrderBookData => {
    const basePrice = 50000 + Math.random() * 50000  // 50,000 ~ 100,000원
    const bidPrices: number[] = []
    const bidVolumes: number[] = []
    const askPrices: number[] = []
    const askVolumes: number[] = []
    
    for (let i = 0; i < 10; i++) {
      const bidPrice = basePrice - (i + 1) * 50
      const askPrice = basePrice + (i + 1) * 50
      bidPrices.push(bidPrice)
      bidVolumes.push(Math.floor(Math.random() * 1000) + 100)
      askPrices.push(askPrice)
      askVolumes.push(Math.floor(Math.random() * 1000) + 100)
    }
    
    // 주말 체크 - 주말이면 금요일 시간외 마감 시간 사용 (23:30)
    let timestamp = Date.now()
    const now = new Date()
    if (now.getDay() >= 6) {  // 토요일(6) 또는 일요일(0)
      const daysSinceFriday = now.getDay() === 0 ? 2 : 1
      const lastFriday = new Date(now)
      lastFriday.setDate(now.getDate() - daysSinceFriday)
      lastFriday.setHours(23, 30, 0, 0)  // 시간외 마감 시간
      timestamp = lastFriday.getTime()
    }
    
    return {
      symbol,
      bidPrices,
      bidVolumes,
      askPrices,
      askVolumes,
      currentPrice: basePrice,
      timestamp
    }
  }
  
  const generateMockTrade = (symbol: string): TradeData => {
    const price = 50000 + Math.random() * 50000
    const volume = Math.floor(Math.random() * 100) + 1
    const buySell = Math.random() > 0.5 ? 'buy' : 'sell'
    
    // 주말 체크 - 주말이면 금요일 시간외 마감 시간 사용 (23:30)
    let timestamp = Date.now()
    const now = new Date()
    if (now.getDay() >= 6) {  // 토요일(6) 또는 일요일(0)
      const daysSinceFriday = now.getDay() === 0 ? 2 : 1
      const lastFriday = new Date(now)
      lastFriday.setDate(now.getDate() - daysSinceFriday)
      lastFriday.setHours(23, 30, 0, 0)  // 시간외 마감 시간
      timestamp = lastFriday.getTime()
    }
    
    return {
      symbol,
      price: Math.floor(price),
      volume,
      buySell,
      timestamp
    }
  }
  
  // Mock 데이터 모드 시작
  const startMockMode = (symbol: string) => {
    const normalized = normalizeSymbol(symbol)
    currentSymbol.value = normalized
    window.__alphaDetectorMockSymbol = normalized
    console.log('Mock 데이터 모드 시작:', normalized)

    stopMockInterval()
    isConnected.value = true

    const emitMockTick = () => {
      if (!window.__alphaDetectorMockMode) return
      const activeSymbol = window.__alphaDetectorMockSymbol || normalized
      const mockOrderBook = generateMockOrderBook(activeSymbol)
      processOrderBook(mockOrderBook)
      const mockTrade = generateMockTrade(activeSymbol)
      processTrade(mockTrade)
      if (Math.random() < 0.15) {
        processTrade({
          symbol: activeSymbol,
          price: mockTrade.price,
          volume: Math.floor(Math.random() * 1000) + 500,
          buySell: mockTrade.buySell,
          timestamp: Date.now(),
        })
      }
    }

    emitMockTick()
    window.__alphaDetectorMockInterval = window.setInterval(emitMockTick, 500)
  }
  
  // Mock 데이터 모드 중지
  const stopMockMode = () => {
    console.log('Mock 데이터 모드 중지')
    stopMockInterval()
    isConnected.value = false
  }
  
  // 한국투자증권 웹소켓 연결
  const connect = async (symbol: string, appKey: string, appSecret: string) => {
    const generation = ++connectGeneration
    const normalizedSymbol = normalizeSymbol(symbol)

    if (currentSymbol.value !== normalizedSymbol) {
      volumeBuffer.value = []
      priceBuffer.value = []
      recentTrades.value = []
      icebergAlerts.value = []
    }
    currentSymbol.value = normalizedSymbol

    clearReconnectTimer()
    reconnectAttempts.value = 0
    reconnectDelay.value = 1000
    stopPingPong()
    stopMockInterval()
    closeActiveSocket()
    subscribedSymbols.value.clear()
    subscriptionQueue.value = []

    // Mock 모드인 경우 실제 웹소켓 연결 대신 Mock 데이터 사용
    if (isMockMode.value) {
      startMockMode(normalizedSymbol)
      return
    }
    
    // 백엔드에서 접속키(Approval Key) 및 웹소켓 URL 가져오기
    let approvalKey = ''
    let wsUrl = ''
    try {
      const response = await fetch(`${config.public.apiBase}/api/kis/ws-approval-key`)
      const data = await response.json()
      
      if (!response.ok) {
        const detail = data.detail || `HTTP ${response.status}`
        console.error('접속키 발급 실패:', detail)
        return
      }
      
      approvalKey = data.approval_key
      appKey = data.app_key
      wsUrl = data.ws_url
      
      if (!approvalKey || !wsUrl) {
        console.error('접속키 발급 실패: approval_key 또는 ws_url이 없습니다.', data)
        return
      }
      
      console.log('웹소켓 URL:', wsUrl)
    } catch (error) {
      console.error('접속키 발급 실패:', error)
      return
    }

    if (generation !== connectGeneration) return
    
    try {
      const socket = new WebSocket(wsUrl)
      ws.value = socket
      
      socket.onopen = () => {
        if (generation !== connectGeneration || ws.value !== socket) return
        console.log('웹소켓 연결 성공')
        isConnected.value = true
        reconnectAttempts.value = 0
        reconnectDelay.value = 1000
        startPingPong()
        manageSubscription(normalizedSymbol, appKey, approvalKey)
      }
      
      socket.onmessage = (event) => {
        if (generation !== connectGeneration || ws.value !== socket) return
        const data = String(event.data)

        if (data === 'PINGPONG') return

        // 실시간 시세: 0|TR_ID|건수|데이터^...
        if (data[0] === '0') {
          const parts = data.split('|')
          const trId = parts[1]

          if (trId === 'H0STASP0') {
            const parsed = parseOrderBookCaret(parts[3] || '')
            if (parsed) {
              processOrderBook({ body: parsed })
            }
            return
          }

          if (trId === 'H0STCNT0') {
            const count = parseInt(parts[2] || '1', 10)
            const trades = parseTradeCaret(parts[3] || '', Number.isFinite(count) ? count : 1)
            trades.forEach((trade) => processTrade({ body: trade }))
          }
          return
        }

        // 구독 응답 / 에러 (JSON)
        if (data.startsWith('{')) {
          try {
            const json = JSON.parse(data)
            const rtCd = json.body?.rt_cd
            if (rtCd && rtCd !== '0') {
              console.error('한투 웹소켓 오류:', json.body?.msg1 || json)
            }
          } catch {
            console.warn('한투 웹소켓 JSON 파싱 실패:', data)
          }
        }
      }
      
      socket.onerror = (error) => {
        if (generation !== connectGeneration || ws.value !== socket) return
        console.error('웹소켓 에러:', error)
        isConnected.value = false
      }
      
      socket.onclose = () => {
        if (generation !== connectGeneration || ws.value !== socket) return
        console.log('웹소켓 연결 종료')
        isConnected.value = false
        stopPingPong()
        ws.value = null
        if (!isMockMode.value) {
          scheduleReconnect(normalizedSymbol, appKey, appSecret)
        }
      }
      
    } catch (error) {
      console.error('웹소켓 연결 실패:', error)
      if (generation === connectGeneration && !isMockMode.value) {
        scheduleReconnect(normalizedSymbol, appKey, appSecret)
      }
    }
  }
  
  // 구독 제한 관리 (최대 40개)
  const manageSubscription = (symbol: string, appKey: string, approvalKey: string) => {
    if (subscribedSymbols.value.has(symbol)) {
      // 이미 구독 중
      return
    }
    
    if (subscribedSymbols.value.size >= maxSubscriptions) {
      // 40개 초과 시 가장 오래된 구독 해지 (FIFO)
      const oldestSymbol = subscriptionQueue.value.shift()
      if (oldestSymbol) {
        unsubscribeSymbol(oldestSymbol, appKey, approvalKey)
        subscribedSymbols.value.delete(oldestSymbol)
      }
    }
    
    // 새 종목 구독
    subscribeOrderBook(symbol, appKey, approvalKey)
    subscribeTrades(symbol, appKey, approvalKey)
    subscribedSymbols.value.add(symbol)
    subscriptionQueue.value.push(symbol)
  }
  
  // 종목 구독 해지
  const unsubscribeSymbol = (symbol: string, _appKey: string, approvalKey: string) => {
    if (!ws.value) return

    for (const trId of ['H0STASP0', 'H0STCNT0'] as const) {
      ws.value.send(JSON.stringify(buildKISWsMessage(approvalKey, trId, symbol, '2')))
    }
  }
  
  // 실시간 호가 데이터 구독
  const subscribeOrderBook = (symbol: string, _appKey: string, approvalKey: string) => {
    if (!ws.value) return
    const trKey = normalizeSymbol(symbol)
    ws.value.send(JSON.stringify(buildKISWsMessage(approvalKey, 'H0STASP0', trKey, '1')))
  }
  
  // 실시간 체결 데이터 구독
  const subscribeTrades = (symbol: string, _appKey: string, approvalKey: string) => {
    if (!ws.value) return
    const trKey = normalizeSymbol(symbol)
    ws.value.send(JSON.stringify(buildKISWsMessage(approvalKey, 'H0STCNT0', trKey, '1')))
  }
  
  // 호가 데이터 처리 및 OBI 계산
  const processOrderBook = (data: any) => {
    // Mock 데이터 형식 (직접 OrderBookData) 또는 실제 WebSocket 형식 (data.body)
    let parsedData: OrderBookData
    
    if (data.body) {
      // 실제 WebSocket 형식
      parsedData = {
        symbol: data.body.symbol,
        bidPrices: data.body.bidPrices || data.body.bid_prices || [],
        bidVolumes: data.body.bidVolumes || data.body.bid_volumes || [],
        askPrices: data.body.askPrices || data.body.ask_prices || [],
        askVolumes: data.body.askVolumes || data.body.ask_volumes || [],
        currentPrice: data.body.currentPrice ?? data.body.current_price ?? 0,
        timestamp: Date.now()
      }
    } else {
      // Mock 데이터 형식 (직접 OrderBookData)
      parsedData = data
    }
    
    orderBook.value = parsedData
    
    // 호가 불균형 비율(OBI) 실시간 계산
    calculateOBI(parsedData)
  }
  
  // 호가 불균형 비율(OBI) 계산: (매수잔량 - 매도잔량) / (매수잔량 + 매도잔량) * 100
  const calculateOBI = (data: OrderBookData) => {
    const totalBidVolume = data.bidVolumes.reduce((sum, vol) => sum + vol, 0)
    const totalAskVolume = data.askVolumes.reduce((sum, vol) => sum + vol, 0)
    
    if (totalBidVolume + totalAskVolume === 0) {
      obiRatio.value = 0
      return
    }
    
    const ratio = ((totalBidVolume - totalAskVolume) / (totalBidVolume + totalAskVolume)) * 100
    obiRatio.value = Math.round(ratio * 100) / 100  // 소수점 2자리 반올림
  }
  
  const isValidTradePrice = (price: number) => price >= 100 && price <= 30_000_000

  const isPriceOutlier = (price: number) => {
    if (priceBuffer.value.length < 5) return false
    const recentPrices = priceBuffer.value.slice(-10)
    const medianPrice = [...recentPrices].sort((a, b) => a - b)[Math.floor(recentPrices.length / 2)]
    return medianPrice > 0 && (price > medianPrice * 2.5 || price < medianPrice * 0.4)
  }

  // 체결 데이터 처리 및 아이스버그 탐지
  const processTrade = (data: any) => {
    let trade: TradeData
    
    if (data.body) {
      const side = data.body.buySell || parseTradeSide(String(data.body.buy_sell || ''))
      if (!side) return

      trade = {
        symbol: data.body.symbol,
        price: data.body.price,
        volume: data.body.volume,
        buySell: side,
        timestamp: data.body.timestamp || Date.now(),
      }
    } else {
      trade = data
    }

    if (!trade.symbol || trade.volume <= 0 || !isValidTradePrice(trade.price)) return
    if (isPriceOutlier(trade.price)) return
    
    recentTrades.value.unshift(trade)
    if (recentTrades.value.length > 50) {
      recentTrades.value.pop()
    }
    
    volumeBuffer.value.push(trade.volume)
    priceBuffer.value.push(trade.price)
    if (volumeBuffer.value.length > maxBufferSize) {
      volumeBuffer.value.shift()
      priceBuffer.value.shift()
    }
    
    detectIcebergOrder(trade)
  }
  
  // 아이스버그 주문(대량 체결) 탐지
  const detectIcebergOrder = (trade: TradeData) => {
    // 현재 체결은 버퍼에 이미 포함되어 있으므로 제외하고 비교
    const history = volumeBuffer.value.slice(0, -1).slice(-ICEBERG_MIN_HISTORY)
    if (history.length < 10) return

    const sorted = [...history].sort((a, b) => a - b)
    const medianVolume = sorted[Math.floor(sorted.length / 2)]
    if (medianVolume <= 0) return

    const baseline = medianVolume
    const ratio = trade.volume / baseline
    const notional = trade.volume * trade.price

    const isVolumeSpike = ratio >= ICEBERG_MIN_RATIO
    // 체결량·금액 조건 모두 충족해야 대량 체결로 판단
    const isLargeBlock =
      trade.volume >= ICEBERG_MIN_VOLUME &&
      notional >= ICEBERG_MIN_NOTIONAL_KRW

    if (!isVolumeSpike || !isLargeBlock) return

    const lastAlert = lastIcebergAlertAt.get(trade.symbol) ?? 0
    if (Date.now() - lastAlert < ICEBERG_COOLDOWN_MS) return
    lastIcebergAlertAt.set(trade.symbol, Date.now())

    const alert: IcebergAlert = {
      symbol: trade.symbol,
      volume: trade.volume,
      avgVolume: Math.round(baseline),
      ratio: Math.round(ratio * 100) / 100,
      price: trade.price,
      buySell: trade.buySell,
      timestamp: trade.timestamp,
    }

    icebergAlerts.value.unshift(alert)
    if (icebergAlerts.value.length > 20) {
      icebergAlerts.value.pop()
    }

    showIcebergNotification(alert)
  }
  
  // 브라우저 알림 표시
  const showIcebergNotification = (alert: IcebergAlert) => {
    // Notification API 사용 (사용자 허용 필요)
    if ('Notification' in window && Notification.permission === 'granted') {
      const side = alert.buySell === 'buy' ? '매수' : '매도'
      new Notification('알파 디텍터 - 대량 체결 탐지', {
        body: `${alert.symbol} ${side} ${alert.volume.toLocaleString()}주 (최근 중앙값의 ${alert.ratio}배)`,
      })
    }
    
    // 토스트 팝업 이벤트 발생
    const event = new CustomEvent('iceberg-alert', { detail: alert })
    window.dispatchEvent(event)
  }
  
  // Ping-Pong 시작
  const startPingPong = () => {
    stopPingPong()  // 기존 타이머 정지
    
    pingTimer.value = window.setInterval(() => {
      if (ws.value && ws.value.readyState === WebSocket.OPEN) {
        ws.value.send('PING')
      }
    }, 30000)  // 30초마다
  }
  
  // Ping-Pong 중지
  const stopPingPong = () => {
    if (pingTimer.value) {
      clearInterval(pingTimer.value)
      pingTimer.value = null
    }
  }
  
  // 재연결 스케줄링 (지수 백오프)
  const scheduleReconnect = (symbol: string, appKey: string, appSecret: string) => {
    if (isMockMode.value) return
    if (reconnectAttempts.value >= maxReconnectAttempts) {
      console.log('최대 재연결 시도 횟수 초과')
      return
    }

    clearReconnectTimer()

    const delay = reconnectDelay.value
    console.log(`${delay}ms 후 재연결 시도 (${reconnectAttempts.value + 1}/${maxReconnectAttempts})`)

    reconnectTimer.value = window.setTimeout(() => {
      reconnectAttempts.value++
      reconnectDelay.value = Math.min(delay * 2, 16000)
      connect(symbol, appKey, appSecret)
    }, delay)
  }
  
  // 연결 해제
  const disconnect = () => {
    connectGeneration++
    clearReconnectTimer()
    stopPingPong()
    stopMockInterval()
    closeActiveSocket()
    subscribedSymbols.value.clear()
    subscriptionQueue.value = []
    reconnectAttempts.value = 0
    reconnectDelay.value = 1000
    isConnected.value = false
  }
  
  // Mock 모드 설정
  const setMockMode = (enabled: boolean) => {
    console.log('Mock 모드 설정:', enabled, '이전 상태:', isMockMode.value)
    
    // 이미 같은 상태면 무시
    if (isMockMode.value === enabled) {
      console.log('상태가 이미 동일함, 무시')
      return
    }
    
    clearReconnectTimer()
    reconnectAttempts.value = 0
    reconnectDelay.value = 1000

    if (!enabled && isMockMode.value) {
      stopMockInterval()
      closeActiveSocket()
      isConnected.value = false
    }

    if (enabled) {
      closeActiveSocket()
    }

    isMockMode.value = enabled
    window.__alphaDetectorMockMode = enabled
  }
  
  // 알림 초기화
  const clearAlerts = () => {
    icebergAlerts.value = []
  }
  
  return {
    isConnected,
    orderBook,
    recentTrades,
    obiRatio,
    icebergAlerts,
    connect,
    disconnect,
    clearAlerts,
    isMockMode,
    setMockMode
  }
}
