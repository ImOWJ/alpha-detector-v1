<template>
  <div class="min-h-screen bg-gradient-to-br from-gray-900 via-gray-800 to-gray-900 text-white">
    <!-- 헤더 -->
    <header class="p-6 border-b border-gray-700 bg-gray-900/50 backdrop-blur-sm">
      <div class="flex items-center justify-between">
        <div>
          <h1 class="text-4xl font-bold mb-2 bg-gradient-to-r from-blue-400 to-purple-500 bg-clip-text text-transparent">
            알파 디텍터 V1
          </h1>
          <p class="text-lg text-gray-400">한국 주식 시장 대안 데이터 분석</p>
        </div>
        
        <!-- 서킷 브레이커 상태 경고 -->
        <div v-if="kisStatus.is_blocked" class="flex items-center gap-2 bg-red-900/50 border border-red-700 px-4 py-2 rounded-lg animate-pulse">
          <span class="text-red-400 text-sm">🔴 {{ kisStatus.message }}</span>
        </div>
        
        <!-- KIS 연결 상태 -->
        <div v-else class="flex items-center gap-2 bg-green-900/50 border border-green-700 px-4 py-2 rounded-lg">
          <span class="text-green-400 text-sm">🟢 KIS 연결됨</span>
        </div>
        
        <!-- Mock 모드 토글 버튼 -->
        <button
          @click="toggleMockData"
          class="flex items-center gap-2 bg-gray-700/50 border border-gray-600 px-4 py-2 rounded-lg hover:bg-gray-700/70 transition-colors"
        >
          <span>{{ isMockMode ? '🎭' : '📡' }}</span>
          <span class="text-sm">{{ isMockMode ? 'Mock 모드' : '실제 연결' }}</span>
        </button>
        
        <!-- 알림 설정 버튼 -->
        <button
          @click="showNotificationSettings = true"
          class="flex items-center gap-2 bg-gray-700/50 border border-gray-600 px-4 py-2 rounded-lg hover:bg-gray-700/70 transition-colors"
        >
          <span>⚙️</span>
          <span class="text-sm">알림 설정</span>
        </button>
      </div>
      
      <!-- 종목 선택 자동완성 -->
      <div class="mt-4 relative">
        <input
          v-model="stockSearchQuery"
          @input="handleStockSearch"
          @focus="showStockDropdown = true"
          @blur="hideStockDropdown"
          @keydown.down="moveStockSelection(1)"
          @keydown.up="moveStockSelection(-1)"
          @keydown.enter="selectStock"
          placeholder="종목 검색 (이름 또는 코드)"
          class="bg-gray-800/50 border border-gray-600 rounded-lg px-4 py-3 text-sm w-full max-w-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all"
        />
        
        <!-- 드롭다운 -->
        <div
          v-if="showStockDropdown && filteredStocks.length > 0"
          class="absolute z-10 w-full max-w-md mt-2 bg-gray-800/95 backdrop-blur-sm border border-gray-600 rounded-lg shadow-xl max-h-96 overflow-y-auto"
        >
          <div
            v-for="(stock, index) in filteredStocks"
            :key="stock.code"
            @mousedown="selectStockItem(stock)"
            :class="[
              'px-4 py-3 cursor-pointer hover:bg-gray-700/50 transition-colors',
              selectedStockIndex === index ? 'bg-blue-600/30' : ''
            ]"
          >
            <div class="flex items-center justify-between">
              <span class="font-semibold">{{ stock.name }}</span>
              <span class="text-gray-400 text-xs">{{ stock.code }}</span>
            </div>
            <div class="text-xs text-gray-500">{{ stock.market }}</div>
          </div>
        </div>
        
        <!-- 선택된 종목 표시 -->
        <div v-if="selectedStockData" class="mt-2 text-sm text-gray-400 flex items-center gap-2">
          <span class="text-blue-400">선택:</span>
          <span class="font-semibold">{{ selectedStockData.name }}</span>
          <span class="text-gray-500">({{ selectedStockData.code }})</span>
        </div>
      </div>
    </header>
    
    <!-- 메인 컨텐츠 -->
    <main class="p-6">
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
        
        <!-- 좌측: 실시간 호가 및 알림 -->
        <div class="space-y-6">
          
          <!-- 호가 불균형 비율 카드 -->
          <div class="bg-gray-800/50 backdrop-blur-sm rounded-xl p-6 border border-gray-700/50 shadow-lg">
            <h2 class="text-lg font-semibold mb-4 flex items-center gap-2">
              <span>⚖️</span>
              호가 불균형 비율 (OBI)
            </h2>
            
            <div class="flex items-center justify-center py-8">
              <div class="text-center">
                <div
                  :class="obiRatio > 20 ? 'text-green-400' : obiRatio < -20 ? 'text-red-400' : 'text-gray-400'"
                  class="text-7xl font-bold mb-2"
                >
                  {{ obiRatio > 0 ? '+' : '' }}{{ obiRatio.toFixed(1) }}%
                </div>
                <div class="text-gray-400 text-sm">
                  {{ obiRatio > 20 ? '매수 우위' : obiRatio < -20 ? '매도 우위' : '균형' }}
                </div>
                <p v-if="!isMockMode && isConnected && obiRatio === 0 && recentTrades.length === 0" class="text-xs text-yellow-500/80 mt-3">
                  실시간 데이터 대기 중 (장중 09:00~15:30에 수신됩니다)
                </p>
                <p v-else-if="isMockMode" class="text-xs text-purple-400/80 mt-3">
                  Mock 데이터 표시 중
                </p>
              </div>
            </div>
            
            <!-- OBI 게이지 -->
            <div class="mt-4">
              <div class="h-3 bg-gray-700 rounded-full overflow-hidden">
                <div
                  :class="obiRatio > 0 ? 'bg-gradient-to-r from-green-600 to-green-400' : 'bg-gradient-to-r from-red-600 to-red-400'"
                  :style="{ width: Math.abs(obiRatio) + '%' }"
                  class="h-full transition-all duration-500"
                />
              </div>
              <div class="flex justify-between text-xs text-gray-500 mt-1">
                <span>-100% (매도)</span>
                <span>0%</span>
                <span>+100% (매수)</span>
              </div>
            </div>
          </div>
          
          <!-- 대량 체결 알림 타임라인 -->
          <div class="bg-gray-800/50 backdrop-blur-sm rounded-xl p-6 border border-gray-700/50 shadow-lg">
            <div class="flex items-center justify-between mb-4">
              <h2 class="text-lg font-semibold flex items-center gap-2">
                <span>🚨</span>
                대량 체결 알림
              </h2>
              <button
                @click="clearAlerts"
                class="text-gray-400 hover:text-white text-sm transition-colors"
              >
                지우기
              </button>
            </div>
            
            <div class="space-y-3 max-h-96 overflow-y-auto">
              <div
                v-if="icebergAlerts.length === 0"
                class="text-center text-gray-500 py-8"
              >
                알림이 없습니다
              </div>
              
              <div
                v-for="(alert, index) in icebergAlerts"
                :key="`${alert.timestamp}-${index}`"
                class="bg-gray-700/50 backdrop-blur-sm rounded-lg p-4 border-l-4 border-red-500 hover:bg-gray-700/70 transition-colors"
              >
                <div class="flex items-center justify-between mb-2">
                  <div class="flex items-center gap-2">
                    <span class="font-bold text-lg">{{ alert.symbol }}</span>
                    <span
                      :class="alert.buySell === 'buy' ? 'bg-red-500/20 text-red-300' : 'bg-blue-500/20 text-blue-300'"
                      class="px-2 py-0.5 rounded text-xs font-semibold"
                    >
                      {{ alert.buySell === 'buy' ? '매수' : '매도' }}
                    </span>
                  </div>
                  <span class="text-xs text-gray-400">{{ formatTime(alert.timestamp) }}</span>
                </div>
                
                <div class="grid grid-cols-2 gap-2 text-sm">
                  <div>
                    <span class="text-gray-400">체결가:</span>
                    <span class="ml-2 font-semibold">{{ formatPrice(alert.price) }}원</span>
                  </div>
                  <div>
                    <span class="text-gray-400">체결량:</span>
                    <span class="ml-2 font-semibold text-yellow-400">{{ formatVolume(alert.volume) }}주</span>
                  </div>
                  <div>
                    <span class="text-gray-400">중앙값 대비:</span>
                    <span class="ml-2 font-semibold">{{ alert.ratio }}배</span>
                  </div>
                  <div>
                    <span class="text-gray-400">최근 중앙 체결량:</span>
                    <span class="ml-2">{{ formatVolume(alert.avgVolume) }}주</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
          
          <!-- 주가 차트 -->
          <StockChart
            v-if="selectedStock"
            :symbol="selectedStock"
            :live-price="orderBook?.currentPrice || recentTrades[0]?.price || 0"
          />
          
          <!-- 최근 체결 내역 -->
          <div class="bg-gray-800/50 backdrop-blur-sm rounded-xl p-6 border border-gray-700/50 shadow-lg">
            <h2 class="text-lg font-semibold mb-4 flex items-center gap-2">
              <span>📈</span>
              최근 체결 내역
            </h2>
            
            <div class="space-y-2 max-h-64 overflow-y-auto">
              <div
                v-if="recentTrades.length === 0"
                class="text-center text-gray-500 py-4"
              >
                체결 데이터가 없습니다
              </div>
              
              <div
                v-for="(trade, index) in recentTrades.slice(0, 20)"
                :key="`${trade.timestamp}-${index}`"
                class="flex items-center justify-between py-2 border-b border-gray-700/50 text-sm hover:bg-gray-700/30 transition-colors rounded px-2"
              >
                <div class="flex items-center gap-2">
                  <span
                    :class="trade.buySell === 'buy' ? 'bg-red-500' : 'bg-blue-500'"
                    class="px-2 py-1 rounded text-xs font-semibold"
                  >
                    {{ trade.buySell === 'buy' ? '매수' : '매도' }}
                  </span>
                  <span class="font-semibold">{{ formatPrice(trade.price) }}원</span>
                </div>
                <span class="text-gray-400">{{ formatVolume(trade.volume) }}주</span>
              </div>
            </div>
          </div>
        </div>
        
        <!-- 우측: 대안 데이터 및 AI 센티먼트 -->
        <div class="space-y-6">
          
          <!-- 채용 공고 트렌드 -->
          <div class="bg-gray-800/50 backdrop-blur-sm rounded-xl p-6 border border-gray-700/50 shadow-lg">
            <h2 class="text-lg font-semibold mb-4 flex items-center gap-2">
              <span>💼</span>
              채용 공고 트렌드 (선행 지표)
            </h2>
            
            <div v-if="isLoading" class="space-y-4">
              <!-- 스켈레톤 로더 -->
              <div class="grid grid-cols-2 gap-4">
                <div class="bg-gray-700/50 rounded-lg p-4 animate-pulse">
                  <div class="h-4 bg-gray-600 rounded mb-2"></div>
                  <div class="h-8 bg-gray-600 rounded"></div>
                </div>
                <div class="bg-gray-700/50 rounded-lg p-4 animate-pulse">
                  <div class="h-4 bg-gray-600 rounded mb-2"></div>
                  <div class="h-8 bg-gray-600 rounded"></div>
                </div>
              </div>
              <div class="h-24 bg-gray-700/50 rounded-lg animate-pulse"></div>
            </div>
            
            <div v-else-if="recruitmentStats" class="space-y-4">
              <div class="grid grid-cols-2 gap-4">
                <div class="bg-gray-700/50 rounded-lg p-4">
                  <div class="text-gray-400 text-sm mb-1">총 공고 수</div>
                  <div class="text-2xl font-bold">{{ recruitmentStats.total_posts }}</div>
                </div>
                <div class="bg-gray-700/50 rounded-lg p-4">
                  <div
                    :class="recruitmentStats.daily_change > 0 ? 'text-green-400' : 'text-red-400'"
                    class="text-gray-400 text-sm mb-1"
                  >
                    전일 대비
                  </div>
                  <div class="text-2xl font-bold">
                    {{ recruitmentStats.daily_change > 0 ? '+' : '' }}{{ recruitmentStats.daily_change }}
                  </div>
                </div>
              </div>
              
              <!-- 주간 트렌드 차트 -->
              <div>
                <div class="text-gray-400 text-sm mb-2">주간 트렌드</div>
                <div class="flex items-end gap-1 h-24">
                  <div
                    v-for="(value, index) in recruitmentStats.weekly_trend"
                    :key="index"
                    class="flex-1 bg-gradient-to-t from-blue-600 to-blue-400 rounded-t transition-all hover:from-blue-500 hover:to-blue-300"
                    :style="{ height: (value / 50 * 100) + '%' }"
                  />
                </div>
                <div class="flex justify-between text-xs text-gray-500 mt-1">
                  <span>6일전</span>
                  <span>오늘</span>
                </div>
              </div>
            </div>
            
            <div v-else class="text-center text-gray-500 py-8">
              회사를 선택하세요
            </div>
          </div>
          
          <!-- AI 센티먼트 스코어 -->
          <div class="bg-gray-800/50 backdrop-blur-sm rounded-xl p-6 border border-gray-700/50 shadow-lg">
            <h2 class="text-lg font-semibold mb-4 flex items-center gap-2">
              <span>🤖</span>
              AI 센티먼트 스코어
            </h2>
            
            <div v-if="isLoading" class="space-y-4">
              <!-- 스켈레톤 로더 -->
              <div class="text-center py-4 animate-pulse">
                <div class="h-16 bg-gray-600 rounded mx-auto w-32 mb-2"></div>
                <div class="h-4 bg-gray-600 rounded mx-auto w-24"></div>
              </div>
              <div class="grid grid-cols-3 gap-2 text-center">
                <div class="bg-gray-700/50 rounded-lg p-3 animate-pulse">
                  <div class="h-6 bg-gray-600 rounded"></div>
                  <div class="h-3 bg-gray-600 rounded mt-2"></div>
                </div>
                <div class="bg-gray-700/50 rounded-lg p-3 animate-pulse">
                  <div class="h-6 bg-gray-600 rounded"></div>
                  <div class="h-3 bg-gray-600 rounded mt-2"></div>
                </div>
                <div class="bg-gray-700/50 rounded-lg p-3 animate-pulse">
                  <div class="h-6 bg-gray-600 rounded"></div>
                  <div class="h-3 bg-gray-600 rounded mt-2"></div>
                </div>
              </div>
              <div class="h-32 bg-gray-700/50 rounded-lg animate-pulse"></div>
            </div>
            
            <div v-else-if="sentimentSummary" class="space-y-4">
              <!-- 센티먼트 스코어 -->
              <div class="text-center py-4">
                <div
                  :class="getSentimentColor(sentimentSummary.average_score)"
                  class="text-5xl font-bold mb-2"
                >
                  {{ sentimentSummary.average_score > 0 ? '+' : '' }}{{ sentimentSummary.average_score }}
                </div>
                <div class="text-gray-400 text-sm">
                  {{ getSentimentLabel(sentimentSummary.average_score) }}
                </div>
              </div>
              
              <!-- 게시글 분포 -->
              <div class="grid grid-cols-3 gap-2 text-center">
                <div class="bg-green-900/30 rounded-lg p-3">
                  <div class="text-green-400 text-lg font-bold">{{ sentimentSummary.positive_count }}</div>
                  <div class="text-gray-400 text-xs">긍정</div>
                </div>
                <div class="bg-gray-700/50 rounded-lg p-3">
                  <div class="text-gray-300 text-lg font-bold">{{ sentimentSummary.neutral_count }}</div>
                  <div class="text-gray-400 text-xs">중립</div>
                </div>
                <div class="bg-red-900/30 rounded-lg p-3">
                  <div class="text-red-400 text-lg font-bold">{{ sentimentSummary.negative_count }}</div>
                  <div class="text-gray-400 text-xs">부정</div>
                </div>
              </div>
              
              <!-- 주요 게시글 -->
              <div>
                <div class="text-gray-400 text-sm mb-2">주요 게시글</div>
                <div class="space-y-2 max-h-48 overflow-y-auto">
                  <div
                    v-for="post in (sentimentSummary.top_posts || []).slice(0, 5)"
                    :key="post.url"
                    class="bg-gray-700/50 rounded-lg p-3 text-sm hover:bg-gray-700/70 transition-colors"
                  >
                    <div class="font-semibold mb-1">{{ post.title }}</div>
                    <div class="flex items-center gap-2 text-xs text-gray-400">
                      <span>{{ post.platform }}</span>
                      <span>•</span>
                      <span>조회 {{ post.views }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            
            <div v-else class="text-center text-gray-500 py-8">
              종목을 선택하세요
            </div>
          </div>
          
          <!-- AI 텍스트 분석 -->
          <div class="bg-gray-800/50 backdrop-blur-sm rounded-xl p-6 border border-gray-700/50 shadow-lg">
            <h2 class="text-lg font-semibold mb-4 flex items-center gap-2">
              <span>🔍</span>
              AI 텍스트 분석
            </h2>
            
            <div class="space-y-4">
              <textarea
                v-model="analysisText"
                placeholder="분석할 텍스트를 입력하세요..."
                class="w-full bg-gray-700/50 border border-gray-600 rounded-lg p-3 text-sm h-24 resize-none focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent transition-all"
              />
              
              <button
                @click="analyzeText"
                :disabled="!analysisText || analyzing"
                class="w-full bg-gradient-to-r from-purple-600 to-purple-700 hover:from-purple-500 hover:to-purple-600 disabled:from-gray-600 disabled:to-gray-600 px-4 py-2 rounded-lg font-semibold transition-all"
              >
                {{ analyzing ? '분석 중...' : '분석하기' }}
              </button>
              
              <div v-if="analysisResult" class="bg-gray-700/50 rounded-lg p-4 space-y-2">
                <div class="flex items-center justify-between">
                  <span class="text-gray-400 text-sm">점수:</span>
                  <span
                    :class="getSentimentColor(analysisResult.score)"
                    class="font-bold text-lg"
                  >
                    {{ analysisResult.score > 0 ? '+' : '' }}{{ analysisResult.score }}
                  </span>
                </div>
                <div class="flex items-center justify-between">
                  <span class="text-gray-400 text-sm">카테고리:</span>
                  <span class="font-semibold">{{ analysisResult.category }}</span>
                </div>
                <div class="flex items-center justify-between">
                  <span class="text-gray-400 text-sm">신뢰도:</span>
                  <span class="font-semibold">{{ (analysisResult.confidence * 100).toFixed(0) }}%</span>
                </div>
                <div class="border-t border-gray-600 pt-2">
                  <div class="text-gray-400 text-sm mb-1">요약:</div>
                  <div class="text-sm">{{ analysisResult.summary }}</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </main>
    
    <!-- 아이스버그 알림 토스트 -->
    <IcebergAlertToast :alerts="icebergAlerts" />
    
    <!-- 알림 설정 모달 -->
    <div v-if="showNotificationSettings" class="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div class="bg-gray-800 rounded-xl p-6 border border-gray-700 shadow-xl max-w-md w-full mx-4">
        <div class="flex items-center justify-between mb-6">
          <h3 class="text-lg font-semibold">알림 설정</h3>
          <button
            @click="showNotificationSettings = false"
            class="text-gray-400 hover:text-white"
          >
            ✕
          </button>
        </div>
        
        <div class="space-y-6">
          <!-- OBI 기준값 -->
          <div>
            <div class="flex items-center justify-between mb-2">
              <label class="text-sm text-gray-400">OBI 기준값 (%)</label>
              <span class="text-sm font-semibold">{{ signalConfig.obiThreshold }}%</span>
            </div>
            <input
              type="range"
              v-model.number="signalConfig.obiThreshold"
              min="5"
              max="50"
              step="5"
              class="w-full"
            />
          </div>
          
          <!-- RSI 기준값 -->
          <div>
            <div class="flex items-center justify-between mb-2">
              <label class="text-sm text-gray-400">RSI 기준값</label>
              <span class="text-sm font-semibold">{{ signalConfig.rsiThreshold }}</span>
            </div>
            <input
              type="range"
              v-model.number="signalConfig.rsiThreshold"
              min="10"
              max="50"
              step="5"
              class="w-full"
            />
          </div>
          
          <!-- 센티먼트 기준값 -->
          <div>
            <div class="flex items-center justify-between mb-2">
              <label class="text-sm text-gray-400">센티먼트 기준값</label>
              <span class="text-sm font-semibold">{{ signalConfig.sentimentThreshold }}</span>
            </div>
            <input
              type="range"
              v-model.number="signalConfig.sentimentThreshold"
              min="-30"
              max="10"
              step="5"
              class="w-full"
            />
          </div>
        </div>
        
        <div class="mt-6 flex justify-end gap-3">
          <button
            @click="clearAlphaSignals"
            class="px-4 py-2 bg-gray-700 hover:bg-gray-600 rounded-lg text-sm transition-colors"
          >
            시그널 초기화
          </button>
          <button
            @click="showNotificationSettings = false"
            class="px-4 py-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-sm font-semibold transition-colors"
          >
            닫기
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
// 명시적 임포트
import { ref, onMounted, onUnmounted, watch, computed } from 'vue'
import { useKoreaInvestmentWebSocket } from '~/composables/useKoreaInvestmentWebSocket'
import { useSignalEngine } from '~/composables/useSignalEngine'
import StockChart from '~/components/StockChart.vue'

// API 기본 URL (하드코딩)
const apiBase = 'http://127.0.0.1:8002'

// 테마주 리스트 (상수)
const THEME_STOCKS = [
  { code: '086520', name: '에코프로' },
  { code: '068976', name: '제주반도체' },
  { code: '042700', name: '한미반도체' },
  { code: '096530', name: '신성델타테크' },
  { code: '035720', name: '카카오' },
  { code: '035420', name: 'NAVER' },
  { code: '005930', name: '삼성전자' },
  { code: '000660', name: 'SK하이닉스' },
  { code: '068270', name: '셀트리온' },
  { code: '051910', name: 'LG화학' }
]

// 한국투자증권 웹소켓 컴포저블
const { 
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
} = useKoreaInvestmentWebSocket()

// 종목 선택 상태
const selectedStock = ref('')
const selectedStockData = ref<any>(null)

// 종목 검색 상태
const stockSearchQuery = ref('')
const allStocks = ref<any[]>([])
const filteredStocks = ref<any[]>([])
const showStockDropdown = ref(false)
const selectedStockIndex = ref(0)

// 로딩 상태
const isLoading = ref(false)

// 채용 공고 데이터
const recruitmentStats = ref<any>(null)

// 센티먼트 데이터
const sentimentSummary = ref<any>(null)

// RSI 값 (시그널 엔진용)
const rsiValue = ref(50)

// 시그널 엔진 초기화
const { 
  signals: alphaSignals, 
  latestSignal, 
  config: signalConfig, 
  updateConfig: updateSignalConfig,
  clearSignals: clearAlphaSignals 
} = useSignalEngine(obiRatio, rsiValue, computed(() => sentimentSummary.value?.average_score || 0), selectedStock)

// 알림 설정 모달 상태
const showNotificationSettings = ref(false)

// 브라우저 네이티브 알림 권한 요청 및 시그널 알림
const requestNotificationPermission = async () => {
  if ('Notification' in window && Notification.permission === 'default') {
    await Notification.requestPermission()
  }
}

// 시그널 발생 시 네이티브 알림 표시
watch(latestSignal, (signal) => {
  if (signal && 'Notification' in window && Notification.permission === 'granted') {
    new Notification('알파 시그널', {
      body: signal.message,
      icon: '/favicon.ico',
      tag: `signal-${signal.symbol}-${signal.type}`
    })
  }
})

// AI 텍스트 분석
const analysisText = ref('')
const analyzing = ref(false)
const analysisResult = ref<any>(null)

// 종목 선택 핸들러
const handleStockChange = async () => {
  if (!selectedStock.value) return
  
  const selectedStockData = THEME_STOCKS.find(s => s.code === selectedStock.value)
  if (!selectedStockData) return
  
  isLoading.value = true
  
  try {
    connect(selectedStock.value, '', '')
    
    // 채용 공고 통계 조회
    await fetchRecruitmentStats(selectedStockData.name)
    
    // 센티먼트 요약 조회
    await fetchSentimentSummary(selectedStockData.name)
    
  } catch (error) {
    console.error('종목 변경 실패:', error)
  } finally {
    // 0.5초 후 로딩 상태 해제
    setTimeout(() => {
      isLoading.value = false
    }, 500)
  }
}

// 채용 공고 통계 조회
const fetchRecruitmentStats = async (companyName: string) => {
  if (!companyName) return
  
  try {
    const response = await fetch(`${apiBase}/api/recruitment/stats/${companyName}`)
    const data = await response.json()
    recruitmentStats.value = data
  } catch (error) {
    console.error('채용 공고 통계 조회 실패:', error)
  }
}

// 센티먼트 요약 조회
const fetchSentimentSummary = async (symbol: string) => {
  if (!symbol) return
  
  try {
    const response = await fetch(`${apiBase}/api/sentiment/summary/${symbol}`)
    const data = await response.json()
    sentimentSummary.value = data
  } catch (error) {
    console.error('센티먼트 요약 조회 실패:', error)
  }
}

// KIS 상태 조회 (서킷 브레이커 상태)
const kisStatus = ref({
  is_blocked: false,
  message: ''
})

const fetchKISStatus = async () => {
  try {
    const response = await fetch(`${apiBase}/api/kis/status`)
    const data = await response.json()
    kisStatus.value = {
      is_blocked: data.is_blocked,
      message: data.message || ''
    }
  } catch (error) {
    console.error('KIS 상태 조회 실패:', error)
  }
}

// Mock 데이터 모드 토글
const toggleMockData = () => {
  const newValue = !isMockMode.value
  setMockMode(newValue)
  console.log('Mock Data 모드:', newValue ? 'ON' : 'OFF')
  
  if (selectedStock.value) {
    connect(selectedStock.value, '', '')
  }
}

// 텍스트 분석
const analyzeText = async () => {
  if (!analysisText.value) return
  
  analyzing.value = true
  
  try {
    const response = await fetch(`${apiBase}/api/ai/analyze`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        text: analysisText.value,
        symbol: selectedStock.value || undefined
      })
    })
    const data = await response.json()
    analysisResult.value = data
  } catch (error) {
    console.error('텍스트 분석 실패:', error)
  } finally {
    analyzing.value = false
  }
}

// 종목 검색 함수들
const handleStockSearch = async () => {
  if (!stockSearchQuery.value) {
    filteredStocks.value = allStocks.value.slice(0, 50)
    return
  }
  
  const query = stockSearchQuery.value.toLowerCase()
  filteredStocks.value = allStocks.value.filter(stock => 
    stock.name.toLowerCase().includes(query) || 
    stock.code.toLowerCase().includes(query)
  ).slice(0, 50)
  
  selectedStockIndex.value = 0
}

const hideStockDropdown = () => {
  setTimeout(() => {
    showStockDropdown.value = false
  }, 200)
}

const moveStockSelection = (direction: number) => {
  if (!showStockDropdown.value || filteredStocks.value.length === 0) return
  
  selectedStockIndex.value += direction
  
  if (selectedStockIndex.value < 0) {
    selectedStockIndex.value = filteredStocks.value.length - 1
  } else if (selectedStockIndex.value >= filteredStocks.value.length) {
    selectedStockIndex.value = 0
  }
}

const selectStock = () => {
  if (!showStockDropdown.value || filteredStocks.value.length === 0) return
  
  const selectedStock = filteredStocks.value[selectedStockIndex.value]
  selectStockItem(selectedStock)
}

const selectStockItem = (stock: any) => {
  selectedStock.value = stock.code
  selectedStockData.value = stock
  stockSearchQuery.value = stock.name
  showStockDropdown.value = false
  handleStockChange()
}


// 포맷팅 함수들
const formatPrice = (price: number): string => {
  return price.toLocaleString('ko-KR')
}

const formatVolume = (volume: number): string => {
  if (volume >= 10000) {
    return (volume / 10000).toFixed(1) + '만'
  }
  return volume.toLocaleString('ko-KR')
}

const formatTime = (timestamp: number): string => {
  const date = new Date(timestamp)
  return date.toLocaleTimeString('ko-KR', { 
    hour: '2-digit', 
    minute: '2-digit', 
    second: '2-digit' 
  })
}

const getSentimentColor = (score: number): string => {
  if (score >= 50) return 'text-green-400'
  if (score >= 20) return 'text-green-300'
  if (score > -20) return 'text-gray-400'
  if (score > -50) return 'text-red-300'
  return 'text-red-400'
}

const getSentimentLabel = (score: number): string => {
  if (score >= 50) return '매우 긍정적'
  if (score >= 20) return '긍정적'
  if (score > -20) return '중립'
  if (score > -50) return '부정적'
  return '매우 부정적'
}

// 컴포넌트 마운트 시 Notification 권한 요청 및 종목 목록 로드
onMounted(() => {
  // 브라우저 네이티브 알림 권한 요청
  requestNotificationPermission()
  
  // 테마주 리스트 직접 할당 (백엔드 API 호출 없이)
  allStocks.value = THEME_STOCKS.map(stock => ({
    code: stock.code,
    name: stock.name,
    market: 'KOSPI'
  }))
  filteredStocks.value = allStocks.value
  
  // 기본 종목 선택 후 Mock 데이터로 즉시 연결
  const defaultStock = THEME_STOCKS[0]
  selectedStock.value = defaultStock.code
  selectedStockData.value = { ...defaultStock, market: 'KOSPI' }
  stockSearchQuery.value = defaultStock.name
  setMockMode(true)
  connect(defaultStock.code, '', '')

  // KIS 상태 폴링 (60초마다)
  fetchKISStatus()
  setInterval(fetchKISStatus, 60000)
})

// 컴포넌트 언마운트 시 웹소켓 연결 해제
onUnmounted(() => {
  disconnect()
})
</script>
