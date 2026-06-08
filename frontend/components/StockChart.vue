<template>
  <div class="bg-gray-800/50 backdrop-blur-sm rounded-xl p-6 border border-gray-700/50 shadow-lg">
    <div class="flex items-center justify-between mb-4">
      <h2 class="text-lg font-semibold flex items-center gap-2">
        <span>📊</span>
        주가 차트
      </h2>
      <div class="flex gap-4 items-center">
        <!-- 기간 선택 -->
        <select
          v-model="selectedPeriod"
          @change="changePeriod(selectedPeriod)"
          class="bg-gray-700/50 border border-gray-600 rounded-lg px-3 py-1 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all"
        >
          <option v-for="period in periods" :key="period.value" :value="period.value">
            {{ period.label }}
          </option>
        </select>
        
        <!-- 보조지표 선택 -->
        <select
          v-model="selectedIndicator"
          @change="changeIndicator(selectedIndicator)"
          class="bg-gray-700/50 border border-gray-600 rounded-lg px-3 py-1 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all"
        >
          <option value="none">보조지표 없음</option>
          <option value="ma20">이동평균선 20</option>
          <option value="rsi">RSI (14)</option>
        </select>
      </div>
    </div>
    
    <div ref="chartContainer" class="w-full" style="height: 400px;">
      <canvas ref="chartCanvas"></canvas>
    </div>
    
    <div v-if="loading" class="text-center text-gray-400 py-8">
      차트 데이터 로딩 중...
    </div>
    
    <div v-if="error" class="text-center text-red-400 py-8">
      {{ error }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, shallowRef, onMounted, onUnmounted, watch } from 'vue'
import { Chart } from 'chart.js/auto'

interface ChartData {
  date: string
  open: number
  high: number
  low: number
  close: number
  volume: number
}

interface Props {
  symbol: string
  livePrice?: number
}

const props = withDefaults(defineProps<Props>(), {
  livePrice: 0,
})

const chartContainer = ref<HTMLDivElement>()
const chartCanvas = ref<HTMLCanvasElement>()
const chart = shallowRef<Chart | null>(null)

const loading = ref(false)
const error = ref('')
const selectedPeriod = ref('D')
const selectedIndicator = ref('none')
const chartDataCache = ref<ChartData[]>([])
let refreshTimer: ReturnType<typeof setInterval> | null = null

const periods = [
  { value: '1', label: '1분' },
  { value: '3', label: '3분' },
  { value: '5', label: '5분' },
  { value: '15', label: '15분' },
  { value: '30', label: '30분' },
  { value: '60', label: '1시간' },
  { value: 'D', label: '일별' },
  { value: 'W', label: '주별' },
  { value: 'M', label: '월별' }
]

const apiBase = 'http://127.0.0.1:8002'

// 보조지표 계산 유틸리티 함수
const calculateMA = (data: number[], period: number): number[] => {
  const result: number[] = []
  for (let i = period - 1; i < data.length; i++) {
    let sum = 0
    for (let j = 0; j < period; j++) {
      sum += data[i - j]
    }
    result.push(sum / period)
  }
  return result
}

const calculateRSI = (data: number[], period: number): number[] => {
  const result: number[] = []
  if (data.length < period + 1) return result
  
  let gains = 0
  let losses = 0
  
  for (let i = 1; i < data.length; i++) {
    const change = data[i] - data[i - 1]
    if (change > 0) {
      gains += change
    } else {
      losses -= change
    }
    
    if (i >= period) {
      const avgGain = gains / period
      const avgLoss = losses / period
      const rs = avgLoss === 0 ? 100 : avgGain / avgLoss
      const rsi = 100 - (100 / (1 + rs))
      result.push(rsi)
      
      // 이동평균 업데이트
      if (i >= period + 1) {
        const oldChange = data[i - period] - data[i - period - 1]
        gains = gains - (oldChange > 0 ? oldChange : 0) + (change > 0 ? change : 0)
        losses = losses - (oldChange < 0 ? -oldChange : 0) + (change < 0 ? -change : 0)
      }
    }
  }
  
  return result
}

const isMinutePeriod = (period: string) => ['1', '3', '5', '15', '30', '60'].includes(period)

// 동적 X축 시간 포맷 (일봉: MM-DD, 분봉: HH:mm)
const formatXAxisLabel = (date: string, period: string): string => {
  const digits = date.replace(/\D/g, '')

  if (isMinutePeriod(period)) {
    if (digits.length >= 12) {
      return `${digits.slice(8, 10)}:${digits.slice(10, 12)}`
    }
    if (digits.length >= 6) {
      return `${digits.slice(0, 4)}-${digits.slice(4, 6)}`
    }
    return date
  }

  if (digits.length >= 8) {
    return `${digits.slice(4, 6)}-${digits.slice(6, 8)}`
  }
  return date
}

const clearRefreshTimer = () => {
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
}

const setupRefreshTimer = () => {
  clearRefreshTimer()
  if (!isMinutePeriod(selectedPeriod.value)) return

  refreshTimer = setInterval(() => {
    if (props.symbol) fetchChartData(false)
  }, 30000)
}

const initChart = () => {
  if (!chartCanvas.value) return
  
  try {
    // 기존 차트 제거
    if (chart.value) {
      chart.value.destroy()
      chart.value = null
    }
    
    const ctx = chartCanvas.value.getContext('2d')
    if (!ctx) return
    
    // 보조지표에 따른 차트 구성
    const isRSI = selectedIndicator.value === 'rsi'
    
    chart.value = new Chart(ctx, {
      type: 'line',
      data: {
        labels: [],
        datasets: [
          {
            label: '종가',
            data: [],
            borderColor: '#3b82f6',
            backgroundColor: 'rgba(59, 130, 246, 0.1)',
            fill: true,
            tension: 0.1,
            yAxisID: isRSI ? 'y' : 'y'
          },
          // 보조지표 데이터셋
          ...(selectedIndicator.value === 'ma20' ? [{
            label: 'MA 20',
            data: [],
            borderColor: '#fbbf24',
            backgroundColor: 'transparent',
            fill: false,
            tension: 0.1,
            yAxisID: 'y'
          }] : []),
          ...(selectedIndicator.value === 'rsi' ? [{
            label: 'RSI (14)',
            data: [],
            borderColor: '#a855f7',
            backgroundColor: 'rgba(168, 85, 247, 0.1)',
            fill: true,
            tension: 0.1,
            yAxisID: 'y1'
          }, {
            label: '과매수 (70)',
            data: [],
            borderColor: '#ef4444',
            backgroundColor: 'transparent',
            borderDash: [5, 5],
            fill: false,
            pointRadius: 0,
            yAxisID: 'y1'
          }, {
            label: '과매도 (30)',
            data: [],
            borderColor: '#22c55e',
            backgroundColor: 'transparent',
            borderDash: [5, 5],
            fill: false,
            pointRadius: 0,
            yAxisID: 'y1'
          }] : [])
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
          mode: 'index',
          intersect: false,
        },
        plugins: {
          legend: {
            display: true,
            labels: {
              color: '#9ca3af'
            }
          }
        },
        scales: {
          x: {
            grid: {
              color: '#374151'
            },
            ticks: {
              color: '#9ca3af'
            }
          },
          y: {
            type: 'linear',
            display: true,
            position: 'left',
            grid: {
              color: '#374151'
            },
            ticks: {
              color: '#9ca3af'
            }
          },
          ...(isRSI ? {
            y1: {
              type: 'linear',
              display: true,
              position: 'right',
              min: 0,
              max: 100,
              grid: {
                color: '#374151'
              },
              ticks: {
                color: '#9ca3af'
              }
            }
          } : {})
        }
      }
    })
  } catch (err) {
    console.error('차트 초기화 실패:', err)
    error.value = '차트 초기화 실패'
  }
}

const fetchChartData = async (showLoading = true) => {
  if (!props.symbol) {
    error.value = '종목 코드가 없습니다'
    return
  }
  
  if (showLoading) loading.value = true
  error.value = ''
  
  try {
    const isMinute = ['1', '3', '5', '15', '30', '60'].includes(selectedPeriod.value)
    const endpoint = isMinute 
      ? `/api/chart/minute/${props.symbol}?interval=${selectedPeriod.value}&count=100`
      : `/api/chart/daily/${props.symbol}?period=${selectedPeriod.value}&count=100`
    
    console.log('차트 데이터 요청:', `${apiBase}${endpoint}`)
    
    const response = await fetch(`${apiBase}${endpoint}`)
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`)
    }
    
    const data = await response.json()
    
    console.log('차트 데이터 응답:', data)
    
    if (data.data && data.data.length > 0) {
      updateChart(data.data)
    } else {
      error.value = '차트 데이터가 없습니다'
      console.log('차트 데이터가 없습니다:', data)
    }
  } catch (err) {
    console.error('차트 데이터 조회 실패:', err)
    error.value = '데이터를 불러올 수 없습니다'
  } finally {
    loading.value = false
  }
}

const applyLivePrice = (price: number) => {
  if (!chart.value || !price || price <= 0) return
  if (!chartDataCache.value.length) return

  const lastIndex = chartDataCache.value.length - 1
  chartDataCache.value[lastIndex].close = price
  chartDataCache.value[lastIndex].high = Math.max(chartDataCache.value[lastIndex].high, price)
  chartDataCache.value[lastIndex].low = Math.min(chartDataCache.value[lastIndex].low, price)

  if (chart.value.data?.datasets?.[0]) {
    const dataset = chart.value.data.datasets[0].data as number[]
    if (dataset.length > 0) {
      dataset[lastIndex] = price
      chart.value.update('none')
    }
  }
}

const updateChart = (data: ChartData[]) => {
  if (!chart.value) return
  
  try {
    chartDataCache.value = [...data]
    const labels = data.map(item => formatXAxisLabel(item.date, selectedPeriod.value))
    const closePrices = data.map(item => item.close)
    
    // 차트 데이터 안전하게 업데이트
    if (chart.value.data) {
      chart.value.data.labels = labels
      if (chart.value.data.datasets && chart.value.data.datasets[0]) {
        chart.value.data.datasets[0].data = closePrices
      }
      
      // 보조지표 적용
      if (selectedIndicator.value === 'ma20') {
        const ma20 = calculateMA(closePrices, 20)
        // MA20 데이터 추가 (데이터 길이 맞추기 위해 앞에 null 추가)
        const ma20Padded = Array(20 - 1).fill(null).concat(ma20)
        
        if (chart.value.data.datasets[1]) {
          chart.value.data.datasets[1].data = ma20Padded
        }
      } else if (selectedIndicator.value === 'rsi') {
        const rsi = calculateRSI(closePrices, 14)
        // RSI 데이터 추가 (데이터 길이 맞추기 위해 앞에 null 추가)
        const rsiPadded = Array(14).fill(null).concat(rsi)
        
        if (chart.value.data.datasets[1]) {
          chart.value.data.datasets[1].data = rsiPadded
        }
        
        // 과매수/과매도 기준선 추가
        const overboughtLine = Array(labels.length).fill(70)
        const oversoldLine = Array(labels.length).fill(30)
        
        if (chart.value.data.datasets[2]) {
          chart.value.data.datasets[2].data = overboughtLine
        }
        if (chart.value.data.datasets[3]) {
          chart.value.data.datasets[3].data = oversoldLine
        }
      }
    }
    
    // 차트 인스턴스 유효성 확인 후 업데이트
    if (chart.value) {
      chart.value.update()
    }
  } catch (err) {
    console.error('차트 업데이트 실패:', err)
    error.value = '차트 업데이트 실패'
    
    // 에러 발생 시 차트 파괴 후 재초기화
    if (chart.value) {
      chart.value.destroy()
      chart.value = null
      initChart()
    }
  }
}

const changePeriod = (period: string) => {
  selectedPeriod.value = period
  setupRefreshTimer()
  fetchChartData()
}

const changeIndicator = (indicator: string) => {
  selectedIndicator.value = indicator
  // 차트를 다시 그려서 보조지표를 적용
  if (chart.value) {
    chart.value.destroy()
    chart.value = null
    initChart()
    fetchChartData()
  }
}

watch(() => props.symbol, () => {
  if (props.symbol) {
    fetchChartData()
  }
})

watch(() => props.livePrice, (price) => {
  if (price && price > 0) {
    applyLivePrice(price)
  }
})

onMounted(() => {
  initChart()
  setupRefreshTimer()
  if (props.symbol) {
    fetchChartData()
  }
})

onUnmounted(() => {
  clearRefreshTimer()
  if (chart.value) {
    try {
      chart.value.destroy()
      chart.value = null
    } catch (err) {
      console.error('차트 파괴 실패:', err)
    }
  }
})
</script>
