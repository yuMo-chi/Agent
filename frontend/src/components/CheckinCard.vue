<template>
  <Teleport to="body">
    <div v-if="visible" class="overlay" @click.self="$emit('close')">
      <div class="card" :class="{ bounce: justChecked }">
        <button class="close-btn" @click="$emit('close')">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="close-svg">
            <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
          </svg>
        </button>

        <div class="header">
          <span class="title">{{ checkedIn ? '今日已打卡' : '每日打卡' }}</span>
        </div>

        <!-- Week heatmap -->
        <div class="week-row">
          <div
            v-for="day in weekDays"
            :key="day.label"
            class="day-cell"
            :class="{
              checked: day.checked,
              today: day.isToday,
              future: day.isFuture
            }"
            :title="day.dateStr"
          >
            <div class="dot"></div>
            <span class="day-label">{{ day.label }}</span>
          </div>
        </div>

        <!-- Streak -->
        <div class="streak-block">
          <span class="streak-num">{{ streak }}</span>
          <span class="streak-desc">{{ streakMessage }}</span>
        </div>

        <!-- Stats row -->
        <div class="stats-row" v-if="checkedIn && todayStats">
          <div class="stat">
            <span class="stat-val">{{ todayStats.notes_added || 0 }}</span>
            <span class="stat-label">笔记</span>
          </div>
          <div class="stat">
            <span class="stat-val">{{ todayStats.quiz_done || 0 }}</span>
            <span class="stat-label">做题</span>
          </div>
          <div class="stat">
            <span class="stat-val">{{ todayStats.review_done || 0 }}</span>
            <span class="stat-label">复习</span>
          </div>
        </div>

        <!-- Checkin button -->
        <button
          class="checkin-btn"
          :class="{ done: checkedIn }"
          :disabled="checkedIn || loading"
          @click="doCheckin"
        >
          <span v-if="loading" class="btn-spinner"></span>
          <span v-else>{{ checkedIn ? '已完成打卡' : '打卡' }}</span>
        </button>

        <div class="total-hint">累计 {{ totalCheckins }} 次</div>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { ref, computed } from 'vue'
import { checkinApi } from '@/api'

const props = defineProps({
  visible: { type: Boolean, default: false },
  streak: { type: Number, default: 0 },
  checkedIn: { type: Boolean, default: false },
  weekDates: { type: Array, default: () => [] },
  totalCheckins: { type: Number, default: 0 },
  todayStats: { type: Object, default: null }
})

const emit = defineEmits(['close', 'checkin-done'])

const loading = ref(false)
const justChecked = ref(false)

const weekDays = computed(() => {
  const today = new Date()
  const dayOfWeek = today.getDay()
  const monday = new Date(today)
  monday.setDate(today.getDate() - (dayOfWeek === 0 ? 6 : dayOfWeek - 1))
  monday.setHours(0, 0, 0, 0)

  const labels = ['一', '二', '三', '四', '五', '六', '日']
  const checkedSet = new Set(props.weekDates || [])
  const todayStr = today.toISOString().slice(0, 10)

  return labels.map((label, i) => {
    const d = new Date(monday)
    d.setDate(monday.getDate() + i)
    const dateStr = d.toISOString().slice(0, 10)
    return {
      label,
      dateStr,
      isToday: dateStr === todayStr,
      isFuture: d > today,
      checked: checkedSet.has(dateStr)
    }
  })
})

const streakMessage = computed(() => {
  if (!props.checkedIn && props.streak === 0) return '今天开始吧'
  if (!props.checkedIn && props.streak > 0) return '别忘了打卡'
  const s = props.streak
  if (s === 1) return '好的开始'
  if (s <= 3) return '坚持就是胜利'
  if (s <= 7) return '越来越强'
  if (s <= 14) return '学习已成习惯'
  if (s <= 30) return '自律即自由'
  return '传说级自律'
})

async function doCheckin() {
  if (props.checkedIn || loading.value) return
  loading.value = true
  try {
    const res = await checkinApi.checkin()
    justChecked.value = true
    setTimeout(() => { justChecked.value = false }, 500)
    emit('checkin-done', {
      streak: res.streak,
      checked_in: true,
      today: res.today,
      total_checkins: res.total_checkins
    })
  } catch (e) {
    console.error('打卡失败', e)
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.overlay {
  position: fixed;
  inset: 0;
  z-index: 10000;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, .3);
  backdrop-filter: blur(2px);
  animation: fadeIn .15s ease;
}
@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

.card {
  position: relative;
  width: 340px;
  max-width: 92vw;
  background: var(--surface);
  border-radius: 16px;
  padding: 28px 24px 24px;
  box-shadow: var(--shadow-lg);
  border: 1px solid var(--border);
  animation: slideUp .25s cubic-bezier(.16,1,.3,1);
  text-align: center;
}

.card.bounce {
  animation: cardBounce .4s ease;
}

@keyframes slideUp {
  from { transform: translateY(16px); opacity: 0; }
  to { transform: translateY(0); opacity: 1; }
}
@keyframes cardBounce {
  0% { transform: scale(1); }
  40% { transform: scale(1.02); }
  100% { transform: scale(1); }
}

.close-btn {
  position: absolute;
  top: 12px;
  right: 12px;
  width: 28px;
  height: 28px;
  border: none;
  background: none;
  border-radius: 6px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-tertiary);
  transition: all .1s;
}
.close-btn:hover {
  background: var(--accent-light);
  color: var(--text);
}
.close-svg {
  width: 16px;
  height: 16px;
}

.header {
  margin-bottom: 20px;
}
.title {
  font-size: 16px;
  font-weight: 600;
  color: var(--text);
}

/* Week */
.week-row {
  display: flex;
  justify-content: center;
  gap: 10px;
  margin-bottom: 20px;
}
.day-cell {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 5px;
}
.dot {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--border-light);
  border: 2px solid transparent;
  transition: all .15s;
}
.checked .dot {
  background: var(--accent);
  border-color: var(--accent);
}
.today .dot {
  border-color: var(--accent);
  background: var(--accent-light);
}
.today.checked .dot {
  border-color: var(--accent);
  background: var(--accent);
  box-shadow: 0 0 0 3px rgba(79, 70, 229, .15);
}
.future .dot {
  opacity: .25;
}
.day-label {
  font-size: 11px;
  color: var(--text-tertiary);
  font-weight: 500;
}
.today .day-label {
  color: var(--accent);
  font-weight: 600;
}
.checked .day-label {
  color: var(--text-secondary);
}

/* Streak */
.streak-block {
  margin-bottom: 14px;
}
.streak-num {
  font-size: 48px;
  font-weight: 700;
  color: var(--accent);
  line-height: 1;
  letter-spacing: -.02em;
}
.streak-desc {
  display: block;
  font-size: 13px;
  color: var(--text-tertiary);
  margin-top: 4px;
}

/* Stats */
.stats-row {
  display: flex;
  justify-content: center;
  gap: 28px;
  margin-bottom: 14px;
  padding: 10px 16px;
  background: var(--accent-light);
  border-radius: 8px;
  border: 1px solid var(--accent-soft);
}
.stat {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1px;
}
.stat-val {
  font-size: 17px;
  font-weight: 600;
  color: var(--text);
}
.stat-label {
  font-size: 11px;
  color: var(--text-tertiary);
}

/* Button */
.checkin-btn {
  width: 100%;
  padding: 11px 0;
  border: 1px solid var(--accent);
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all .12s;
  background: var(--accent);
  color: var(--text-inverse);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}
.checkin-btn:hover:not(:disabled) {
  background: var(--accent-hover);
}
.checkin-btn:active:not(:disabled) {
  transform: scale(.98);
}
.checkin-btn.done {
  background: var(--accent-light);
  color: var(--accent);
  border-color: var(--accent-soft);
  cursor: default;
}
.btn-spinner {
  width: 16px;
  height: 16px;
  border: 2px solid rgba(255,255,255,.3);
  border-top-color: #fff;
  border-radius: 50%;
  animation: spin .5s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}

.total-hint {
  margin-top: 10px;
  font-size: 11px;
  color: var(--text-tertiary);
}
</style>
