<!--
  대량 체결(아이스버그 주문) 탐지 시 표시되는 토스트 팝업 컴포넌트
  
  기능:
  1. 실시간 대량 체결 알림 표시
  2. 자동 사라짐 (5초 후)
  3. 수동 닫기 기능
  4. 여러 알림 스택 표시
-->

<template>
  <div class="fixed top-4 right-4 z-50 flex flex-col gap-2">
    <TransitionGroup name="toast">
      <div
        v-for="alert in visibleAlerts"
        :key="alert.timestamp"
        class="toast-item bg-gradient-to-r from-red-500 to-orange-500 text-white p-4 rounded-lg shadow-lg min-w-[300px] cursor-pointer"
        @click="dismissAlert(alert.timestamp)"
      >
        <div class="flex items-center justify-between mb-2">
          <div class="flex items-center gap-2">
            <span class="text-2xl">🚨</span>
            <span class="font-bold text-lg">{{ alert.symbol }}</span>
          </div>
          <button
            @click.stop="dismissAlert(alert.timestamp)"
            class="text-white/80 hover:text-white"
          >
            ✕
          </button>
        </div>
        
        <div class="space-y-1 text-sm">
          <div class="flex justify-between">
            <span class="text-white/80">체결가:</span>
            <span class="font-semibold">{{ formatPrice(alert.price) }}원</span>
          </div>
          <div class="flex justify-between">
            <span class="text-white/80">체결량:</span>
            <span class="font-semibold">{{ formatVolume(alert.volume) }}주</span>
          </div>
          <div class="flex justify-between">
            <span class="text-white/80">평균 대비:</span>
            <span class="font-semibold text-yellow-200">{{ alert.ratio }}배</span>
          </div>
          <div class="flex justify-between">
            <span class="text-white/80">평균 체결량:</span>
            <span class="font-semibold">{{ formatVolume(alert.avgVolume) }}주</span>
          </div>
        </div>
        
        <div class="mt-2 text-xs text-white/70">
          {{ formatTime(alert.timestamp) }}
        </div>
      </div>
    </TransitionGroup>
  </div>
</template>

<script setup lang="ts">
interface IcebergAlert {
  symbol: string
  volume: number
  avgVolume: number
  ratio: number
  price: number
  buySell?: 'buy' | 'sell'
  timestamp: number
}

const props = defineProps<{
  alerts: IcebergAlert[]
}>()

const visibleAlerts = ref<IcebergAlert[]>([])

// props.alerts 변경 감지
watch(() => props.alerts, (newAlerts) => {
  // 새로운 알림만 추가
  const newItems = newAlerts.filter(
    alert => !visibleAlerts.value.some(v => v.timestamp === alert.timestamp)
  )
  
  visibleAlerts.value = [...newItems, ...visibleAlerts.value]
  
  // 각 알림에 대해 자동 제거 타이머 설정
  newItems.forEach(alert => {
    setTimeout(() => {
      dismissAlert(alert.timestamp)
    }, 5000)  // 5초 후 자동 제거
  })
}, { deep: true })

// 알림 제거
const dismissAlert = (timestamp: number) => {
  visibleAlerts.value = visibleAlerts.value.filter(
    alert => alert.timestamp !== timestamp
  )
}

// 가격 포맷팅 (천 단위 콤마)
const formatPrice = (price: number): string => {
  return price.toLocaleString('ko-KR')
}

// 체결량 포맷팅 (만 단위 변환)
const formatVolume = (volume: number): string => {
  if (volume >= 10000) {
    return (volume / 10000).toFixed(1) + '만'
  }
  return volume.toLocaleString('ko-KR')
}

// 시간 포맷팅
const formatTime = (timestamp: number): string => {
  const date = new Date(timestamp)
  return date.toLocaleTimeString('ko-KR', { 
    hour: '2-digit', 
    minute: '2-digit', 
    second: '2-digit' 
  })
}
</script>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition: all 0.3s ease;
}

.toast-enter-from {
  opacity: 0;
  transform: translateX(100%);
}

.toast-leave-to {
  opacity: 0;
  transform: translateX(100%);
}

.toast-item {
  animation: slideIn 0.3s ease;
}

@keyframes slideIn {
  from {
    opacity: 0;
    transform: translateX(100%);
  }
  to {
    opacity: 1;
    transform: translateX(0);
  }
}
</style>
