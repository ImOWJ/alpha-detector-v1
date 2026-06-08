// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: '2024-04-03',
  devtools: { enabled: true },
  
  modules: ['@nuxtjs/tailwindcss'],
  
  telemetry: false,
  
  runtimeConfig: {
    public: {
      apiBase: process.env.BACKEND_API_URL || 'http://127.0.0.1:8002'
    }
  },
  
  typescript: {
    strict: true,
    typeCheck: false
  }
})
