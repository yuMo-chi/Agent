<template>
  <div class="layout">
    <!-- Sidebar -->
    <aside class="sidebar">
      <div class="sidebar-header">
        <svg class="logo-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/>
        </svg>
        <div class="logo-text">
          <div class="logo-title">笔记助手</div>
          <div class="logo-sub">AI Powered</div>
        </div>
      </div>

      <nav class="sidebar-nav">
        <router-link
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          active-class="nav-item--active"
        >
          <svg class="nav-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" v-html="item.svg"></svg>
          <span class="nav-label">{{ item.label }}</span>
          <span v-if="item.badge != null" class="nav-badge">{{ item.badge }}</span>
          <span v-if="item.alertBadge != null" class="nav-alert-dot" :title="`${item.alertBadge} 条告警`">{{ item.alertBadge }}</span>
        </router-link>
      </nav>

      <!-- Check-in shortcut -->
      <div class="sidebar-section">
        <div class="checkin-entry" @click="showCheckinCard = true">
          <div class="checkin-streak">
            <span class="streak-num">{{ checkinStreak }}</span>
            <span class="streak-label">天连续打卡</span>
          </div>
          <div class="checkin-status" :class="{ done: checkedIn }">
            {{ checkedIn ? '今日已打卡' : '点击打卡' }}
          </div>
        </div>
      </div>

      <div class="sidebar-footer">
        <div class="status-dot" :class="{ online: isOnline }"></div>
        <span>{{ isOnline ? 'DeepSeek 已连接' : '后端未连接' }}</span>
      </div>
    </aside>

    <!-- Main -->
    <main class="main-content">
      <router-view v-slot="{ Component }">
        <keep-alive>
          <component :is="Component" @notes-changed="refreshNoteCount" />
        </keep-alive>
      </router-view>
    </main>

    <!-- FAB 悬浮球 (可拖动) -->
    <button
      class="fab-checkin"
      :class="{ dragging: fabDragging }"
      :style="{ left: fabX + 'px', top: fabY + 'px' }"
      @mousedown.prevent="onFabMouseDown"
      @touchstart.prevent="onFabTouchStart"
      :title="checkedIn ? '已打卡' : '每日打卡'"
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="fab-svg">
        <path d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
      </svg>
    </button>

    <!-- Check-in card -->
    <CheckinCard
      :visible="showCheckinCard"
      :streak="checkinStreak"
      :checked-in="checkedIn"
      :week-dates="weekDates"
      :total-checkins="totalCheckins"
      :today-stats="todayCheckin"
      @close="showCheckinCard = false"
      @checkin-done="onCheckinDone"
    />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { statsApi, wrongBookApi, checkinApi, reviewApi } from '@/api'
import CheckinCard from '@/components/CheckinCard.vue'

const isOnline = ref(false)
const noteCount = ref(0)
const wrongCount = ref(0)
const checkinStreak = ref(0)
const checkedIn = ref(false)
const reviewDueCount = ref(0)

const showCheckinCard = ref(false)
const weekDates = ref([])
const totalCheckins = ref(0)
const todayCheckin = ref(null)

// ── FAB 拖拽 ──
const fabX = ref(window.innerWidth - 68)
const fabY = ref(window.innerHeight - 68)
const fabDragging = ref(false)
let fabDragStartX = 0
let fabDragStartY = 0
let fabOrigX = 0
let fabOrigY = 0
let fabMoved = false
const FAB_SIZE = 44
const DRAG_THRESHOLD = 4

function clampFab(val, max) {
  return Math.max(0, Math.min(val, max - FAB_SIZE))
}

function onFabMouseDown(e) {
  e.preventDefault()
  fabDragStartX = e.clientX
  fabDragStartY = e.clientY
  fabOrigX = fabX.value
  fabOrigY = fabY.value
  fabMoved = false
  document.addEventListener('mousemove', onFabMouseMove)
  document.addEventListener('mouseup', onFabMouseUp)
}

function onFabMouseMove(e) {
  const dx = e.clientX - fabDragStartX
  const dy = e.clientY - fabDragStartY
  if (Math.abs(dx) > DRAG_THRESHOLD || Math.abs(dy) > DRAG_THRESHOLD) {
    fabMoved = true
    fabDragging.value = true
  }
  if (fabMoved) {
    fabX.value = clampFab(fabOrigX + dx, window.innerWidth)
    fabY.value = clampFab(fabOrigY + dy, window.innerHeight)
  }
}

function onFabMouseUp() {
  document.removeEventListener('mousemove', onFabMouseMove)
  document.removeEventListener('mouseup', onFabMouseUp)
  fabDragging.value = false
  // 没有拖动 → 视为点击
  if (!fabMoved) {
    showCheckinCard.value = true
  }
  // 吸附到左右边
  const midX = window.innerWidth / 2
  fabX.value = fabX.value < midX ? 0 : window.innerWidth - FAB_SIZE
}

function onFabTouchStart(e) {
  e.preventDefault()
  const touch = e.touches[0]
  fabDragStartX = touch.clientX
  fabDragStartY = touch.clientY
  fabOrigX = fabX.value
  fabOrigY = fabY.value
  fabMoved = false
  document.addEventListener('touchmove', onFabTouchMove, { passive: false })
  document.addEventListener('touchend', onFabTouchEnd)
}

function onFabTouchMove(e) {
  e.preventDefault()
  const touch = e.touches[0]
  const dx = touch.clientX - fabDragStartX
  const dy = touch.clientY - fabDragStartY
  if (Math.abs(dx) > DRAG_THRESHOLD || Math.abs(dy) > DRAG_THRESHOLD) {
    fabMoved = true
    fabDragging.value = true
  }
  if (fabMoved) {
    fabX.value = clampFab(fabOrigX + dx, window.innerWidth)
    fabY.value = clampFab(fabOrigY + dy, window.innerHeight)
  }
}

function onFabTouchEnd() {
  document.removeEventListener('touchmove', onFabTouchMove)
  document.removeEventListener('touchend', onFabTouchEnd)
  fabDragging.value = false
  if (!fabMoved) {
    showCheckinCard.value = true
  }
  const midX = window.innerWidth / 2
  fabX.value = fabX.value < midX ? 0 : window.innerWidth - FAB_SIZE
}

const navItems = ref([
  {
    path: '/chat',
    label: '智能对话',
    svg: '<path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/>',
    badge: null
  },
  {
    path: '/dashboard',
    label: '数据看板',
    svg: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h7v7H14z" stroke-dasharray="2 2"/><circle cx="17.5" cy="17.5" r="3.5"/>',
    badge: null,
    alertBadge: null
  },
  {
    path: '/notes',
    label: '笔记管理',
    svg: '<path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/>',
    badge: null
  },
  {
    path: '/quiz',
    label: '智能出题',
    svg: '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 015.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    badge: null
  },
  {
    path: '/wrong-book',
    label: '错题本',
    svg: '<path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="9" y1="15" x2="15" y2="15"/>',
    badge: null
  },
  {
    path: '/reminders',
    label: '复习提醒',
    svg: '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    badge: null
  },
  {
    path: '/stats',
    label: '数据统计',
    svg: '<line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/>',
    badge: null
  }
])

async function fetchStats() {
  try {
    const data = await statsApi.get()
    isOnline.value = true
    noteCount.value = data.total_notes
    navItems.value[2].badge = data.total_notes > 0 ? data.total_notes : null

    try {
      const wrongs = await wrongBookApi.list()
      wrongCount.value = wrongs.length
      navItems.value[4].badge = wrongCount.value > 0 ? wrongCount.value : null
    } catch {
      navItems.value[4].badge = null
    }

    try {
      const checkin = await checkinApi.status()
      checkinStreak.value = checkin.streak
      checkedIn.value = checkin.checked_in
      weekDates.value = checkin.week_dates || []
      totalCheckins.value = checkin.total_checkins || 0
      todayCheckin.value = checkin.today || null
    } catch { /* ignore */ }

    try {
      const due = await reviewApi.getDue()
      reviewDueCount.value = due.total
      if (reviewDueCount.value > 0) {
        navItems.value[4].badge = reviewDueCount.value
      }
    } catch { /* ignore */ }

    // 拉取未读告警数量，显示在数据看板导航角标
    try {
      const alertRes = await fetch('http://localhost:5000/api/alerts?bg=true')
      const alertData = await alertRes.json()
      const unreadCount = alertData.unread_count || 0
      navItems.value[1].alertBadge = unreadCount > 0 ? unreadCount : null
    } catch { /* ignore */ }
  } catch {
    isOnline.value = false
  }
}

function onCheckinDone(result) {
  checkedIn.value = result.checked_in
  checkinStreak.value = result.streak
  totalCheckins.value = result.total_checkins
  todayCheckin.value = result.today
  checkinApi.status().then(c => {
    weekDates.value = c.week_dates || []
  }).catch(() => {})
}

function refreshNoteCount() {
  fetchStats()
}

onMounted(() => {
  fetchStats()
})
</script>

<style scoped>
.layout {
  display: flex;
  height: 100vh;
  overflow: hidden;
}

/* ── Sidebar ─────────────────────────────────────────────── */
.sidebar {
  width: 220px;
  flex-shrink: 0;
  background: var(--sidebar-bg);
  display: flex;
  flex-direction: column;
  border-right: 1px solid var(--border);
}

.sidebar-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 18px 16px;
}

.logo-icon {
  width: 24px;
  height: 24px;
  color: var(--accent);
  flex-shrink: 0;
}

.logo-title {
  color: var(--text);
  font-size: 14px;
  font-weight: 600;
  letter-spacing: -.01em;
}

.logo-sub {
  color: var(--accent);
  font-size: 11px;
  font-weight: 500;
}

.sidebar-nav {
  flex: 1;
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 6px;
  color: var(--text-secondary);
  text-decoration: none;
  font-size: 13px;
  font-weight: 450;
  transition: all .1s;
}

.nav-item:hover {
  background: var(--sidebar-hover);
  color: var(--text);
}

.nav-item--active {
  background: var(--sidebar-active);
  color: var(--accent);
  font-weight: 550;
}

.nav-svg {
  width: 18px;
  height: 18px;
  flex-shrink: 0;
  opacity: .55;
}

.nav-item--active .nav-svg {
  opacity: 1;
  color: var(--accent);
}

.nav-label {
  flex: 1;
}

.nav-badge {
  background: var(--accent);
  color: var(--text-inverse);
  font-size: 10px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 10px;
  min-width: 18px;
  text-align: center;
  line-height: 1.5;
}

.nav-alert-dot {
  background: #ef4444;
  color: #fff;
  font-size: 10px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 10px;
  min-width: 18px;
  text-align: center;
  line-height: 1.5;
  animation: pulse-red 1.5s ease-in-out infinite;
}

@keyframes pulse-red {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.6; }
}


/* ── Sidebar Section ─────────────────────────────────────── */
.sidebar-section {
  padding: 8px;
  border-top: 1px solid var(--border);
}

.checkin-entry {
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  transition: background .1s;
  display: flex;
  flex-direction: column;
  gap: 6px;
  border: 1px solid var(--border);
  background: var(--surface);
}

.checkin-entry:hover {
  background: var(--accent-light);
  border-color: var(--accent-soft);
}

.checkin-streak {
  display: flex;
  align-items: baseline;
  gap: 4px;
}

.streak-num {
  font-size: 20px;
  font-weight: 700;
  color: var(--text);
  line-height: 1;
}

.streak-label {
  font-size: 12px;
  color: var(--text-tertiary);
}

.checkin-status {
  font-size: 12px;
  color: var(--accent);
  background: var(--accent-light);
  padding: 4px 0;
  border-radius: 4px;
  text-align: center;
  font-weight: 500;
}

.checkin-status.done {
  color: var(--success);
  background: var(--success-bg);
}

/* ── Sidebar Footer ──────────────────────────────────────── */
.sidebar-footer {
  padding: 12px 16px;
  border-top: 1px solid var(--border);
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--text-tertiary);
  font-size: 11px;
}

.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #cbd5e1;
  flex-shrink: 0;
}

.status-dot.online {
  background: var(--accent);
}

/* ── Main ────────────────────────────────────────────────── */
.main-content {
  flex: 1;
  overflow-y: auto;
  min-width: 0;
  background: var(--bg);
}

/* ── FAB ─────────────────────────────────────────────────── */
.fab-checkin {
  position: fixed;
  z-index: 9990;
  width: 44px;
  height: 44px;
  border: 1px solid var(--border);
  border-radius: 50%;
  background: var(--accent);
  box-shadow: 0 4px 14px rgba(79, 70, 229, .25);
  cursor: grab;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: box-shadow .15s, transform .15s;
  user-select: none;
  -webkit-user-select: none;
}

.fab-checkin.dragging {
  cursor: grabbing;
  box-shadow: 0 8px 24px rgba(79, 70, 229, .40);
  transform: scale(1.1);
  transition: none;
}

.fab-checkin:hover:not(.dragging) {
  transform: scale(1.06);
  box-shadow: 0 6px 20px rgba(79, 70, 229, .35);
}

.fab-checkin:active:not(.dragging) {
  transform: scale(.96);
}

.fab-svg {
  width: 20px;
  height: 20px;
  color: #fff;
}


</style>
