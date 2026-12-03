export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: false },
  css: ['~/assets/css/main.css'],
  runtimeConfig: {
    apiInternalBase: 'http://127.0.0.1:8401',
    public: {
      apiBase: '/api',
    },
  },
  app: {
    head: {
      title: 'Twenty Questions — Field Club',
      meta: [
        { name: 'description', content: 'A little curiosity goes a long way. Play Twenty Questions.' },
        { name: 'theme-color', content: '#f3f1e9' },
      ],
    },
  },
})
