<template>
  <div class="stats-page">
    <div class="page-header">
      <div class="page-title">数据统计</div>
      <button class="btn" @click="fetchStats">刷新</button>
    </div>

    <div v-if="loading" class="loading-wrap"><div class="spinner"></div><p>加载中...</p></div>
    <template v-else>
      <div class="overview-grid">
        <div class="overview-card">
          <div class="ov-value">{{ stats.total_notes }}</div>
          <div class="ov-label">笔记总数</div>
        </div>
        <div class="overview-card">
          <div class="ov-value">{{ stats.total_reminders }}</div>
          <div class="ov-label">复习提醒</div>
        </div>
        <div class="overview-card">
          <div class="ov-value">{{ stats.by_category?.length || 0 }}</div>
          <div class="ov-label">已用分类</div>
        </div>
      </div>

      <div class="two-col">
        <div class="card">
          <div class="card-title">分类分布</div>
          <div v-if="!stats.by_category?.length" class="empty-state" style="padding:30px"><p>暂无数据</p></div>
          <div v-else class="pie-wrap">
            <svg class="pie-chart" viewBox="0 0 200 200">
              <defs>
                <filter id="pop-shadow" x="-20%" y="-20%" width="140%" height="140%">
                  <feDropShadow dx="0" dy="2" stdDeviation="4" flood-color="#000000" flood-opacity="0.25"/>
                </filter>
              </defs>
              <circle
                v-for="(slice, i) in pieSlices"
                :key="slice.category"
                cx="100" cy="100" r="80"
                fill="none"
                :stroke="slice.color"
                :stroke-width="hoveredIdx === i ? 44 : 36"
                :stroke-dasharray="slice.dashArray"
                :stroke-dashoffset="slice.dashOffset"
                :style="{ transform: `rotate(${slice.rotate}deg)`, transformOrigin: '100px 100px' }"
                :class="{ 'pie-slice': true, 'pie-slice-hovered': hoveredIdx === i, 'pie-slice-dimmed': hoveredIdx !== null && hoveredIdx !== i }"
                :filter="hoveredIdx === i ? 'url(#pop-shadow)' : 'none'"
                @mouseenter="hoveredIdx = i"
                @mouseleave="hoveredIdx = null"
              />
              <!-- center text -->
              <text x="100" y="96" text-anchor="middle" class="pie-center-num">{{ hoveredIdx !== null ? pieSlices[hoveredIdx]?.count : totalCategoryCount }}</text>
              <text x="100" y="113" text-anchor="middle" class="pie-center-label">{{ hoveredIdx !== null ? pieSlices[hoveredIdx]?.category : '总计' }}</text>
            </svg>
            <div class="pie-legend">
              <div
                v-for="(slice, i) in pieSlices"
                :key="'l'+slice.category"
                class="legend-item"
                :class="{ 'legend-active': hoveredIdx === i, 'legend-dimmed': hoveredIdx !== null && hoveredIdx !== i }"
                @mouseenter="hoveredIdx = i"
                @mouseleave="hoveredIdx = null"
              >
                <span class="legend-dot" :style="{ background: slice.color }"></span>
                <span class="legend-name">{{ slice.category }}</span>
                <span class="legend-count">{{ slice.count }}</span>
              </div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-title">最近记录</div>
          <div v-if="!stats.recent_notes?.length" class="empty-state" style="padding:30px"><p>暂无数据</p></div>
          <div v-else class="recent-list">
            <div v-for="note in stats.recent_notes" :key="note.id" class="recent-item">
              <span class="badge badge-category" style="flex-shrink:0">{{ note.category }}</span>
              <span class="recent-title">{{ note.title }}</span>
              <span class="recent-date">{{ formatDate(note.created_at) }}</span>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onActivated } from 'vue'
import { statsApi } from '@/api'

const stats = ref({ total_notes: 0, total_reminders: 0, by_category: [], recent_notes: [] })
const loading = ref(false)
const hoveredIdx = ref(null)

// 饼图配色
const PIE_COLORS = ['#4f46e5', '#0d9488', '#7c3aed', '#d97706', '#059669', '#e11d48', '#0891b2', '#ca8a04', '#2563eb', '#9333ea']

const totalCategoryCount = computed(() => {
  const cats = stats.value.by_category || []
  return cats.reduce((sum, c) => sum + c.count, 0)
})

const pieSlices = computed(() => {
  const cats = stats.value.by_category || []
  if (!cats.length) return []
  const total = totalCategoryCount.value || 1
  const circumference = 2 * Math.PI * 80 // r=80
  let cumulativeAngle = 0

  return cats.map((item, i) => {
    const pct = item.count / total
    const dashLength = pct * circumference
    const rotate = -90 + (cumulativeAngle / circumference) * 360
    cumulativeAngle += dashLength

    return {
      category: item.category,
      count: item.count,
      pct: Math.round(pct * 100),
      color: PIE_COLORS[i % PIE_COLORS.length],
      dashArray: `${dashLength} ${circumference - dashLength}`,
      dashOffset: 0,
      rotate: rotate
    }
  })
})

function formatDate(d) { if (!d) return ''; const dt = new Date(d); return `${dt.getMonth()+1}/${dt.getDate()}` }

async function fetchStats() { loading.value = true; try { stats.value = await statsApi.get() } finally { loading.value = false } }
onMounted(fetchStats); onActivated(fetchStats)
</script>

<style scoped>
.stats-page { padding: 24px; }

.overview-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 16px; }
.overview-card {
  background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border);
  padding: 22px; display: flex; flex-direction: column; align-items: center; gap: 4px;
  transition: all .15s;
  position: relative;
  overflow: hidden;
}
.overview-card::before {
  content: '';
  position: absolute;
  top: 0; left: 0; right: 0;
  height: 3px;
  border-radius: 3px 3px 0 0;
}
.overview-card:nth-child(1)::before { background: var(--accent); }
.overview-card:nth-child(2)::before { background: var(--accent-teal); }
.overview-card:nth-child(3)::before { background: var(--accent-violet); }
.overview-card:hover {
  border-color: var(--accent-soft);
  box-shadow: var(--shadow-md);
}
.ov-value {
  font-size: 32px; font-weight: 700; line-height: 1; letter-spacing: -.01em;
  background: linear-gradient(135deg, var(--accent), var(--accent-violet));
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}
.ov-label { font-size: 12px; color: var(--text-tertiary); margin-top: 2px; }

.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.card-title { font-size: 14px; font-weight: 600; margin-bottom: 14px; }

/* 饼图 */
.pie-wrap { display: flex; flex-direction: column; align-items: center; gap: 16px; }
.pie-chart { width: 180px; height: 180px; }
.pie-center-num { font-size: 22px; font-weight: 700; fill: var(--text); transition: all .25s; }
.pie-center-label { font-size: 11px; fill: var(--text-tertiary); transition: all .25s; }

.pie-slice {
  transition: stroke-width .25s ease, opacity .25s ease;
  cursor: pointer;
}
.pie-slice-hovered {
  opacity: 1;
}
.pie-slice-dimmed {
  opacity: .45;
}

.pie-legend { width: 100%; display: flex; flex-direction: column; gap: 6px; }
.legend-item { display: flex; align-items: center; gap: 8px; font-size: 12px; padding: 3px 6px; border-radius: 6px; transition: background .2s, opacity .2s; cursor: pointer; }
.legend-item:hover { background: var(--accent-light); }
.legend-active { background: var(--accent-light) !important; }
.legend-dimmed { opacity: .4; }
.legend-dot { width: 10px; height: 10px; border-radius: 3px; flex-shrink: 0; }
.legend-name { flex: 1; color: var(--text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.legend-count { color: var(--text); font-weight: 600; flex-shrink: 0; }

.recent-list { display: flex; flex-direction: column; gap: 8px; }
.recent-item { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.recent-title { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.recent-date { color: var(--text-tertiary); font-size: 11px; white-space: nowrap; }

@media (max-width: 680px) {
  .two-col { grid-template-columns: 1fr; }
  .overview-grid { grid-template-columns: 1fr; }
}
</style>
