import { createRouter, createWebHistory } from 'vue-router'
import Chat from '@/views/Chat.vue'
import Notes from '@/views/Notes.vue'
import Reminders from '@/views/Reminders.vue'
import Stats from '@/views/Stats.vue'
import Quiz from '@/views/Quiz.vue'
import WrongBook from '@/views/WrongBook.vue'
import Dashboard from '@/views/Dashboard.vue'

const routes = [
  { path: '/', redirect: '/chat' },
  { path: '/chat', name: 'Chat', component: Chat, meta: { title: '智能对话', icon: '💬' } },
  { path: '/dashboard', name: 'Dashboard', component: Dashboard, meta: { title: '数据看板', icon: '🔍' } },
  { path: '/notes', name: 'Notes', component: Notes, meta: { title: '笔记管理', icon: '📖' } },
  { path: '/quiz', name: 'Quiz', component: Quiz, meta: { title: '智能出题', icon: '🎯' } },
  { path: '/wrong-book', name: 'WrongBook', component: WrongBook, meta: { title: '错题本', icon: '📕' } },
  { path: '/reminders', name: 'Reminders', component: Reminders, meta: { title: '复习提醒', icon: '⏰' } },
  { path: '/stats', name: 'Stats', component: Stats, meta: { title: '数据统计', icon: '📊' } }
]

export default createRouter({
  history: createWebHistory(),
  routes
})

