import { createRouter, createWebHistory } from 'vue-router'
import RecordView from '../views/RecordView.vue'
import TimelineView from '../views/TimelineView.vue'
import SearchView from '../views/SearchView.vue'
import ChatView from '../views/ChatView.vue'

const routes = [
  { path: '/', name: 'record', component: RecordView },
  { path: '/timeline', name: 'timeline', component: TimelineView },
  { path: '/search', name: 'search', component: SearchView },
  { path: '/chat', name: 'chat', component: ChatView }
]

export default createRouter({
  history: createWebHistory(),
  routes
})
