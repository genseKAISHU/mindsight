import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', name: 'portfolios', component: () => import('../views/PortfolioView.vue') },
  { path: '/materials', name: 'materials', component: () => import('../views/MaterialsView.vue') },
  { path: '/today', name: 'today', component: () => import('../views/TodayView.vue') },
  { path: '/timeline', name: 'timeline', component: () => import('../views/TimelineView.vue') },
  { path: '/search', name: 'search', component: () => import('../views/SearchView.vue') },
  { path: '/chat', name: 'chat', component: () => import('../views/ChatView.vue') },
  { path: '/stroll', name: 'stroll', component: () => import('../views/StrollView.vue') },
  { path: '/insights', name: 'insights', component: () => import('../views/InsightsView.vue') },
  { path: '/settings', name: 'settings', component: () => import('../views/SettingsView.vue') }
]

export default createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior(to, from, saved) {
    return saved || { top: 0 }
  }
})
