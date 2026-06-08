/**
 * 인증 미들웨어 - 유료 구독자 전용 접근 제어
 * 
 * 기능:
 * - 로컬 스토리지에서 is_paid 상태 확인
 * - 비구독자는 pricing 페이지로 리다이렉트
 * - 토스트 알림으로 접근 제한 안내
 */

export default defineNuxtRouteMiddleware((to, from) => {
  // 메인 대시보드 접근 제어
  if (to.path === '/') {
    // 로컬 스토리지에서 결제 상태 확인
    const isPaid = localStorage.getItem('is_paid')
    
    // 결제하지 않은 유저인 경우
    if (!isPaid || isPaid !== 'true') {
      // 토스트 알림 표시 (브라우저 알림 사용)
      if (typeof window !== 'undefined') {
        alert('유료 구독자 전용 프리미엄 데이터입니다.')
      }
      
      // pricing 페이지로 리다이렉트
      return navigateTo('/pricing')
    }
  }
})
