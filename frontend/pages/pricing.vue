<template>
  <div class="min-h-screen bg-gray-900 text-white">
    <!-- 헤더 -->
    <header class="p-6 border-b border-gray-800">
      <h1 class="text-3xl font-bold mb-2">알파 디텍터 V1</h1>
      <p class="text-xl text-gray-400">프리미엄 구독 요금제</p>
    </header>
    
    <!-- 메인 컨텐츠 -->
    <main class="p-6">
      <div class="max-w-4xl mx-auto">
        <!-- 요금제 안내 -->
        <div class="text-center mb-12">
          <h2 class="text-2xl font-bold mb-4">프리미엄 데이터에 접근하세요</h2>
          <p class="text-gray-400">
            실시간 호가 데이터, AI 센티먼트 분석, 채용 공고 트렌드 등<br>
            프리미엄 기능을 활용하여 투자 결정을 내리세요.
          </p>
        </div>
        
        <!-- 요금제 카드 -->
        <div class="grid grid-cols-1 md:grid-cols-3 gap-6">
          <!-- 무료 플랜 -->
          <div class="bg-gray-800 rounded-lg p-6 border border-gray-700">
            <h3 class="text-xl font-bold mb-2">무료</h3>
            <div class="text-3xl font-bold mb-4">₩0</div>
            <ul class="space-y-2 text-sm text-gray-400 mb-6">
              <li>• 기본 데이터 조회</li>
              <li>• 제한된 기능</li>
              <li>• 광고 포함</li>
            </ul>
            <button class="w-full bg-gray-700 hover:bg-gray-600 px-4 py-2 rounded font-semibold">
              현재 플랜
            </button>
          </div>
          
          <!-- 프리미엄 플랜 -->
          <div class="bg-purple-900 rounded-lg p-6 border-2 border-purple-500 relative">
            <div class="absolute -top-3 left-1/2 transform -translate-x-1/2 bg-purple-500 px-3 py-1 rounded text-sm font-bold">
              인기
            </div>
            <h3 class="text-xl font-bold mb-2">프리미엄</h3>
            <div class="text-3xl font-bold mb-4">₩9,900<span class="text-sm text-gray-400">/월</span></div>
            <ul class="space-y-2 text-sm text-gray-300 mb-6">
              <li>• 실시간 호가 데이터</li>
              <li>• AI 센티먼트 분석</li>
              <li>• 채용 공고 트렌드</li>
              <li>• 아이스버그 주문 감지</li>
              <li>• 광고 없음</li>
            </ul>
            <button
              @click="subscribePremium"
              class="w-full bg-purple-600 hover:bg-purple-700 px-4 py-2 rounded font-semibold"
            >
              구독하기
            </button>
          </div>
          
          <!-- 엔터프라이즈 플랜 -->
          <div class="bg-gray-800 rounded-lg p-6 border border-gray-700">
            <h3 class="text-xl font-bold mb-2">엔터프라이즈</h3>
            <div class="text-3xl font-bold mb-4">문의</div>
            <ul class="space-y-2 text-sm text-gray-400 mb-6">
              <li>• 모든 프리미엄 기능</li>
              <li>• API 액세스</li>
              <li>• 전용 지원</li>
              <li>• 커스터마이징</li>
            </ul>
            <button class="w-full bg-gray-700 hover:bg-gray-600 px-4 py-2 rounded font-semibold">
              문의하기
            </button>
          </div>
        </div>
        
        <!-- 테스트용 버튼 -->
        <div class="mt-12 text-center">
          <button
            @click="testAccess"
            class="bg-green-600 hover:bg-green-700 px-6 py-3 rounded font-semibold"
          >
            테스트: 프리미엄 접근 권한 부여
          </button>
          <p class="text-gray-500 text-sm mt-2">
            (개발 테스트용 - 실제 서비스에서는 제거)
          </p>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
// 프리미엄 구독
const subscribePremium = () => {
  // 실제 결제 로직 (Stripe 등)
  alert('결제 페이지로 이동합니다 (개발 중)')
}

// 테스트용: 프리미엄 접근 권한 부여
const testAccess = () => {
  localStorage.setItem('is_paid', 'true')
  alert('프리미엄 접근 권한이 부여되었습니다. 메인 대시보드로 이동합니다.')
  navigateTo('/')
}
</script>
