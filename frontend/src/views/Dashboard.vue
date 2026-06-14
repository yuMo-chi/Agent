<template>
  <div class="dashboard-page">
    <div class="page-header">
      <div class="page-title">
        <span>智能数据看板</span>
        <span class="mode-badge" :style="{ background: modeColor + '22', color: modeColor }">
          {{ modeLabel }}
        </span>
      </div>
      <button class="btn" @click="loadAll" :disabled="loading">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:14px;height:14px;margin-right:4px" :class="{ spinning: loading }">
          <path d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
        </svg>
        刷新数据
      </button>
    </div>

    <!-- L2 告警横幅 -->
    <div v-if="alerts.length > 0" class="alert-banner">
      <div class="alert-banner-header">
        <span class="alert-icon">⚠️</span>
        <strong>检测到 {{ alerts.length }} 条学习异常</strong>
        <button class="alert-read-btn" @click="markAllRead">全部已读</button>
      </div>
      <div class="alert-list">
        <div v-for="a in alerts" :key="a.id" class="alert-item" :class="a.severity">
          <div class="alert-item-title">{{ a.title }}</div>
          <div class="alert-item-detail" v-html="renderMd(a.detail)"></div>
          <div class="alert-item-suggest">💡 {{ a.suggestion }}</div>
          <div class="alert-meta">
            <span class="alert-value">实测值：{{ a.value }}{{ a.alert_type === 'high_wrong_rate' ? '%' : '' }}</span>
            <span class="alert-threshold">阈值：{{ a.threshold }}{{ a.alert_type === 'high_wrong_rate' ? '%' : '' }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- L3 学习模式卡片 -->
    <div class="profile-section">
      <div class="profile-card" :style="{ borderLeft: '4px solid ' + modeColor }">
        <div class="profile-header">
          <div>
            <div class="profile-mode">{{ modeLabel }}</div>
            <div class="profile-desc">{{ modeDesc }}</div>
          </div>
          <div class="profile-stats">
            <div class="ps-item">
              <div class="ps-val">{{ profile.streak_days || 0 }}</div>
              <div class="ps-label">连续打卡</div>
            </div>
            <div class="ps-item">
              <div class="ps-val">{{ profile.notes_7d || 0 }}</div>
              <div class="ps-label">近7日笔记</div>
            </div>
            <div class="ps-item">
              <div class="ps-val">{{ wrongRatePct }}</div>
              <div class="ps-label">错题率</div>
            </div>
            <div class="ps-item" :style="{ color: trendColor }">
              <div class="ps-val">{{ trendIcon }}</div>
              <div class="ps-label">学习趋势</div>
            </div>
          </div>
        </div>
        <div class="profile-tags">
          <span class="tag tag-strong" v-for="c in (profile.strong_categories || []).slice(0,3)" :key="c">💪 {{ c }}</span>
          <span class="tag tag-weak" v-for="c in (profile.weak_categories || []).slice(0,3)" :key="c">📌 {{ c }}</span>
        </div>
        <!-- L3 规则说明 -->
        <div class="rule-desc" v-if="profile.mode !== 'normal'">
          <div class="rule-title">🤖 当前 AI 行为联动规则</div>
          <div v-if="profile.mode === 'boost_weak'" class="rule-text">
            检测到错题率 {{ wrongRatePct }} > 60%，已激活 <strong>规则1：补弱模式</strong>——AI 回答薄弱分类时自动增加例题与步骤拆解
          </div>
          <div v-else-if="profile.mode === 'encourage'" class="rule-text">
            检测到近7日笔记数仅 {{ profile.notes_7d }} 条，已激活 <strong>规则2：鼓励模式</strong>——AI 切换积极语气，推荐小目标
          </div>
          <div v-else-if="profile.mode === 'challenge'" class="rule-text">
            连续打卡 {{ profile.streak_days }} 天且错题率 {{ wrongRatePct }}，已激活 <strong>规则3：挑战模式</strong>——AI 自动推荐进阶内容
          </div>
        </div>
      </div>
    </div>

    <!-- 学习数据看板（新增） -->
    <div class="learn-stats-section">
      <div class="learn-stats-header">
        <h3>📊 学习数据看板</h3>
        <button class="btn btn-sm" @click="seedLearnStats" :disabled="seeding">
          {{ seeding ? '注入中...' : '注入测试数据' }}
        </button>
      </div>

      <!-- 今日数据卡片 -->
      <div class="learn-cards">
        <div class="learn-card">
          <div class="lc-value">{{ learnToday.note_count ?? '-' }}</div>
          <div class="lc-label">今日笔记数</div>
          <div class="lc-icon">📝</div>
        </div>
        <div class="learn-card">
          <div class="lc-value">{{ learnToday.study_duration ?? '-' }}<span class="lc-unit"> 分钟</span></div>
          <div class="lc-label">今日学习时长</div>
          <div class="lc-icon">⏱️</div>
        </div>
        <div class="learn-card">
          <div class="lc-value">{{ learnToday.review_count ?? '-' }}<span class="lc-unit"> 次</span></div>
          <div class="lc-label">今日复习次数</div>
          <div class="lc-icon">🔄</div>
        </div>
      </div>

      <!-- 过去7日逐日卡片 -->
      <div class="day-cards-section" v-if="learnTrend.length > 0">
        <div class="day-cards-title">📅 过去 7 日逐日数据</div>
        <div class="day-cards-grid">
          <div v-for="d in learnTrend" :key="d.date" class="day-card" :class="dayCardClass(d)">
            <div class="dc-header">
              <span class="dc-date">{{ fmtDayDate(d.date) }}</span>
              <span class="dc-weekday">{{ fmtWeekday(d.date) }}</span>
            </div>
            <div class="dc-stats">
              <div class="dc-stat">
                <span class="dc-val">{{ d.note_count ?? 0 }}</span>
                <span class="dc-lbl">笔记</span>
              </div>
              <div class="dc-stat">
                <span class="dc-val">{{ d.review_count ?? 0 }}</span>
                <span class="dc-lbl">复习</span>
              </div>
              <div class="dc-stat">
                <span class="dc-val">{{ d.study_duration ?? 0 }}<span class="dc-unit-sm">分</span></span>
                <span class="dc-lbl">时长</span>
              </div>
            </div>
            <div class="dc-bar-wrap">
              <div class="dc-bar" :style="{ width: dayBarPct(d) + '%', background: dayBarColor(d) }"></div>
            </div>
            <div class="dc-tag" :class="dayTagClass(d)">{{ dayTagLabel(d) }}</div>
          </div>
        </div>
        <!-- 底部汇总条 -->
        <div class="day-cards-summary">
          <span>📊 7日累计：<strong>{{ weekSummary.totalNotes }}</strong> 条笔记 · <strong>{{ weekSummary.totalDuration }}</strong> 分钟 · <strong>{{ weekSummary.totalReviews }}</strong> 次复习</span>
          <span class="dcs-avg">日均 {{ weekSummary.avgNotes }} 条 / {{ weekSummary.avgDuration }} 分</span>
        </div>
      </div>

      <!-- L2 学习异常检测 -->
      <div v-if="learnAlerts.length > 0" class="learn-alert-banner">
        <div class="la-header">
          <span>⚠️ 检测到 {{ learnAlerts.length }} 条学习异常</span>
        </div>
        <div v-for="a in learnAlerts" :key="a.alert_type" class="la-item">
          <div class="la-title">{{ a.title }}</div>
          <div class="la-detail">{{ a.suggestion }}</div>
        </div>
      </div>

      <!-- L3 数据驱动建议 -->
      <div v-if="learnSuggestions.mode && learnSuggestions.mode !== 'normal'" class="learn-suggest-section">
        <div class="ls-header">🤖 数据驱动智能建议</div>
        <div v-for="(sug, idx) in (learnSuggestions.suggestions || [])" :key="idx" class="ls-item" :class="'ls-' + sug.type">
          <div class="ls-title">{{ sug.title }}</div>
          <div class="ls-detail">{{ sug.detail }}</div>
          <div class="ls-action">💡 {{ sug.action }}</div>
        </div>
      </div>

      <!-- 历史趋势图 -->
      <div class="learn-trend-section" v-if="learnTrend.length > 0">
        <div class="card-title">学习数据历史趋势</div>
        <div class="learn-trend-chart">
          <svg :viewBox="`0 0 ${learnChartW} ${learnChartH}`" class="chart-svg">
            <!-- 网格线 -->
            <line v-for="i in 5" :key="'lg'+i"
              :x1="learnChartPad" :y1="learnChartPad + (learnChartH-2*learnChartPad)/4*(i-1)"
              :x2="learnChartW-learnChartPad" :y2="learnChartPad + (learnChartH-2*learnChartPad)/4*(i-1)"
              stroke="var(--border)" stroke-width="0.5" stroke-dasharray="4"/>
            <!-- 笔记数折线（实线） -->
            <polyline :points="learnNotePts" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linecap="round"/>
            <!-- 复习数折线（虚线） -->
            <polyline :points="learnReviewPts" fill="none" stroke="#10b981" stroke-width="2" stroke-dasharray="5 3" stroke-linecap="round"/>
            <!-- 学习时长柱状（浅色区域） -->
            <rect v-for="(d, i) in learnTrend" :key="'lr'+i"
              :x="learnChartPad + i * learnDayStep - learnBarW/2"
              :y="learnChartH - learnChartPad - (d.study_duration || 0) * learnDurScale"
              :width="learnBarW" :height="(d.study_duration || 0) * learnDurScale"
              fill="rgba(124, 58, 237, 0.15)" rx="1"/>
            <!-- 数据点 -->
            <circle v-for="(pt, i) in learnNoteDots" :key="'lnd'+i" :cx="pt.x" :cy="pt.y" r="3" fill="var(--accent)"/>
            <circle v-for="(pt, i) in learnReviewDots" :key="'lrd'+i" :cx="pt.x" :cy="pt.y" r="3" fill="#10b981"/>
            <!-- X轴标签 -->
            <text v-for="(d, i) in learnTrend" :key="'lxl'+i"
              :x="learnChartPad + i * learnDayStep"
              :y="learnChartH - 4"
              font-size="9" text-anchor="middle" fill="var(--text-tertiary)">
              {{ d.date ? d.date.slice(5) : '' }}
            </text>
          </svg>
          <div class="chart-legend" style="flex-wrap:wrap;gap:6px 12px">
            <span class="legend-dot" style="background:var(--accent)"></span> 笔记数
            <span class="legend-dot" style="background:#10b981"></span> 复习数
            <span class="legend-dot" style="background:rgba(124,58,237,0.4)"></span> 学习时长（分钟）
          </div>
        </div>
      </div>

      <!-- 5条测试数据表格 -->
      <div class="learn-test-table-section" v-if="learnTrend.length > 0">
        <div class="card-title">测试数据明细</div>
        <table class="test-data-table">
          <thead>
            <tr>
              <th>日期</th>
              <th>笔记数</th>
              <th>复习数</th>
              <th>学习时长(分钟)</th>
              <th>标注</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="d in learnTrend" :key="d.date" :class="rowClass(d)">
              <td>{{ d.date }}</td>
              <td>{{ d.note_count }}</td>
              <td>{{ d.review_count }}</td>
              <td>{{ d.study_duration }}</td>
              <td>
                <span class="test-tag" :class="tagClass(d)">{{ tagLabel(d) }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- L1 外部数据 -->
    <div class="ext-section">
      <div class="ext-card quote-card">
        <div class="ext-label">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:16px;height:16px"><path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 00-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0020 4.77 5.07 5.07 0 0019.91 1S18.73.65 16 2.48a13.38 13.38 0 00-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 005 4.77a5.44 5.44 0 00-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 009 18.13V22"/></svg>
          每日学习金句
          <span class="ext-source">· hitokoto.cn</span>
        </div>
        <div v-if="loadingExt" class="ext-loading">拉取中...</div>
        <div v-else>
          <blockquote class="quote-text">{{ externalData.quote?.hitokoto || '今天也要努力学习！' }}</blockquote>
          <div class="quote-from">—— {{ externalData.quote?.from || '' }} {{ externalData.quote?.from_who || '' }}</div>
          <div class="ext-fetch-info">{{ fetchedAt }}</div>
        </div>
      </div>

      <div class="ext-card weather-card">
        <div class="ext-label">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:16px;height:16px"><path d="M3 15a4 4 0 004 4h9a5 5 0 10-.1-9.999 5.002 5.002 0 10-9.78 2.096A4.001 4.001 0 003 15z"/></svg>
          今日天气
          <span class="ext-source">· wttr.in</span>
        </div>
        <div v-if="loadingExt" class="ext-loading">获取中...</div>
        <div v-else-if="weather.temp_c && weather.temp_c !== '--'" class="weather-info">
          <div class="weather-temp">{{ weather.temp_c }}°C</div>
          <div class="weather-desc">{{ weather.desc }}</div>
          <div class="weather-meta">
            体感 {{ weather.feels_like }}°C &nbsp;|&nbsp; 湿度 {{ weather.humidity }}% &nbsp;|&nbsp; 风速 {{ weather.wind_kmph }}km/h
          </div>
          <div class="weather-study-tip" v-if="weather.desc">{{ weatherStudyTip }}</div>
        </div>
        <div v-else class="ext-empty">🌐 网络请求超时，使用缓存数据</div>
      </div>

      <div class="ext-card tip-card">
        <div class="ext-label">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:16px;height:16px"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>
          知识拓展
          <span class="ext-source">· Wikipedia</span>
        </div>
        <div v-if="loadingExt" class="ext-loading">加载中...</div>
        <div v-else>
          <div class="tip-title">{{ externalData.study_tip?.title || '知识小百科' }}</div>
          <div class="tip-text">{{ externalData.study_tip?.extract || '坚持学习，每天进步一点点！' }}</div>
          <a v-if="externalData.study_tip?.url" :href="externalData.study_tip.url" target="_blank" class="tip-link">阅读更多 →</a>
        </div>
      </div>
    </div>

    <!-- 趋势图 + 历史外部数据 -->
    <div class="two-col">
      <!-- 趋势折线图 -->
      <div class="card">
        <div class="card-title">近14天学习趋势</div>
        <div v-if="trendData.daily?.length" class="trend-chart">
          <svg :viewBox="`0 0 ${chartW} ${chartH}`" class="chart-svg" style="overflow:visible">
            <!-- 网格线 -->
            <line v-for="i in 5" :key="'g'+i"
              :x1="chartPad" :y1="chartPad + (chartH - 2*chartPad) / 4 * (i-1)"
              :x2="chartW - chartPad" :y2="chartPad + (chartH - 2*chartPad) / 4 * (i-1)"
              stroke="var(--border)" stroke-width="0.5" stroke-dasharray="4"/>
            <!-- 笔记折线 -->
            <polyline :points="notesPoints" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
            <!-- 复习折线 -->
            <polyline :points="reviewPoints" fill="none" stroke="#10b981" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="5 3"/>
            <!-- 数据点 -->
            <circle v-for="(pt, i) in notesDots" :key="'nd'+i" :cx="pt.x" :cy="pt.y" r="3" fill="var(--accent)" />
            <circle v-for="(pt, i) in reviewDots" :key="'rd'+i" :cx="pt.x" :cy="pt.y" r="3" fill="#10b981" />
            <!-- X 轴标签（每2天一个） -->
            <text v-for="(d, i) in trendData.daily" :key="'xl'+i"
              v-if="i % 2 === 0"
              :x="chartPad + i * dayStep"
              :y="chartH - 4"
              font-size="9" text-anchor="middle" fill="var(--text-tertiary)">
              {{ d.date.slice(5) }}
            </text>
          </svg>
          <div class="chart-legend">
            <span class="legend-dot" style="background:var(--accent)"></span> 笔记
            <span class="legend-dot" style="background:#10b981;margin-left:12px"></span> 复习
            <span class="trend-badge" :style="{ color: trendColor }">{{ trendIcon }} {{ trendLabel }}</span>
          </div>
        </div>
        <div v-else class="empty-state"><p>暂无趋势数据</p></div>
      </div>

      <!-- 外部数据历史 -->
      <div class="card">
        <div class="card-title">外部数据记录
          <span class="card-sub">（持久化存储验证）</span>
        </div>
        <div class="ext-history-tabs">
          <button :class="['tab-btn', extHistTab === 'hitokoto' ? 'active' : '']" @click="switchExtTab('hitokoto')">每日一言</button>
          <button :class="['tab-btn', extHistTab === 'weather' ? 'active' : '']" @click="switchExtTab('weather')">天气记录</button>
        </div>
        <div class="ext-history-list">
          <div v-if="!extHistory.length" class="empty-state" style="padding:20px"><p>暂无历史记录</p></div>
          <div v-for="item in extHistory" :key="item.id" class="ext-hist-item">
            <div class="ext-hist-date">{{ item.date }}</div>
            <div class="ext-hist-content">
              <template v-if="extHistTab === 'hitokoto'">
                <span class="ext-hist-quote">「{{ parseContent(item.content, 'hitokoto') }}」</span>
                <span class="ext-hist-from"> — {{ parseContent(item.content, 'from') }}</span>
              </template>
              <template v-else>
                <span class="ext-hist-weather">{{ parseContent(item.content, 'desc') }} {{ parseContent(item.content, 'temp_c') }}°C</span>
              </template>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 所有告警历史 -->
    <div class="card" style="margin-top:16px">
      <div class="card-title">告警历史记录
        <span class="card-sub">（L2 异常检测）</span>
      </div>
      <div class="alert-history-list">
        <div v-if="!alertHistory.length" class="empty-state" style="padding:20px"><p>暂无告警记录</p></div>
        <div v-for="a in alertHistory" :key="a.id" class="ah-item" :class="[a.severity, a.is_read ? 'read' : '']">
          <div class="ah-header">
            <span class="ah-title">{{ a.title }}</span>
            <span class="ah-time">{{ a.created_at.slice(0,16) }}</span>
            <span class="ah-badge" :class="a.severity">{{ a.severity === 'critical' ? '紧急' : '警告' }}</span>
          </div>
          <div class="ah-rule">
            规则：{{ ruleLabel(a.alert_type) }} | 实测值：{{ a.value }}{{ a.alert_type === 'high_wrong_rate' ? '%' : '' }} / 阈值：{{ a.threshold }}{{ a.alert_type === 'high_wrong_rate' ? '%' : '' }}
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { marked } from 'marked'

const API = 'http://localhost:5000/api'
const loading = ref(false)
const loadingExt = ref(false)

const profile = ref({ mode: 'normal', weak_categories: [], strong_categories: [], streak_days: 0, wrong_rate: 0, notes_7d: 0, notes_trend: 'stable' })
const alerts = ref([])
const alertHistory = ref([])
const externalData = ref({ quote: null, weather: null, study_tip: null })
const trendData = ref({ daily: [], trend_direction: '稳定' })
const extHistory = ref([])
const extHistTab = ref('hitokoto')
const fetchedAt = ref('')

// 学习数据看板
const learnToday = ref({ note_count: 0, study_duration: 0, review_count: 0 })
const learnAlerts = ref([])
const learnSuggestions = ref({ mode: 'normal', suggestions: [] })
const learnTrend = ref([])
const seeding = ref(false)

// 近7日汇总计算
const weekSummary = computed(() => {
  const data = learnTrend.value
  if (!data.length) return { totalNotes: 0, totalDuration: 0, totalReviews: 0, avgNotes: '0', avgDuration: '0', activeDays: 0 }
  const totalNotes = data.reduce((s, d) => s + (d.note_count || 0), 0)
  const totalDuration = data.reduce((s, d) => s + (d.study_duration || 0), 0)
  const totalReviews = data.reduce((s, d) => s + (d.review_count || 0), 0)
  const activeDays = data.filter(d => (d.note_count || 0) + (d.review_count || 0) + (d.study_duration || 0) > 0).length
  return {
    totalNotes,
    totalDuration,
    totalReviews,
    avgNotes: (totalNotes / data.length).toFixed(1),
    avgDuration: (totalDuration / data.length).toFixed(0),
    activeDays
  }
})

// 模式展示
const modeMap = {
  boost_weak: { label: '补弱强化模式', color: '#f59e0b', desc: 'AI 已激活例题增强模式，对薄弱分类自动加例题' },
  encourage: { label: '鼓励引导模式', color: '#6366f1', desc: 'AI 切换为积极鼓励语气，推荐每日小目标' },
  challenge: { label: '挑战进阶模式', color: '#10b981', desc: 'AI 自动推荐进阶内容，认可你的优秀表现！' },
  normal: { label: '正常学习模式', color: '#94a3b8', desc: 'AI 保持标准回答风格' },
}
const modeLabel = computed(() => modeMap[profile.value.mode]?.label || '正常学习模式')
const modeColor = computed(() => modeMap[profile.value.mode]?.color || '#94a3b8')
const modeDesc = computed(() => modeMap[profile.value.mode]?.desc || '')
const wrongRatePct = computed(() => `${((profile.value.wrong_rate || 0) * 100).toFixed(0)}%`)
const trendIcon = computed(() => {
  const t = profile.value.notes_trend || trendData.value.trend_direction
  if (t === 'rising' || t === '上升') return '📈'
  if (t === 'falling' || t === '下降') return '📉'
  return '→'
})
const trendColor = computed(() => {
  const t = profile.value.notes_trend || trendData.value.trend_direction
  if (t === 'rising' || t === '上升') return '#10b981'
  if (t === 'falling' || t === '下降') return '#ef4444'
  return 'var(--text-secondary)'
})
const trendLabel = computed(() => {
  const t = trendData.value.trend_direction || '稳定'
  return t
})

// 天气学习建议
const weather = computed(() => externalData.value.weather || {})
const weatherStudyTip = computed(() => {
  const desc = (weather.value.desc || '').toLowerCase()
  if (desc.includes('rain') || desc.includes('snow')) return '☔ 雨天适合窝在家里深度学习，专注度更高！'
  if (desc.includes('sunny') || desc.includes('clear')) return '☀️ 天气晴朗，学习后记得休息一下，散步放松大脑！'
  if (desc.includes('cloud')) return '☁️ 阴天温度适宜，是高效学习的好时机！'
  return '📚 保持学习状态，今天也要努力！'
})

// 趋势图尺寸计算
const chartW = 480
const chartH = 140
const chartPad = 28
const dayStep = computed(() => {
  const n = trendData.value.daily?.length || 14
  return (chartW - 2 * chartPad) / Math.max(n - 1, 1)
})
const maxVal = computed(() => {
  const vals = (trendData.value.daily || []).flatMap(d => [d.notes, d.reviews])
  return Math.max(...vals, 1)
})
const yScale = computed(() => (chartH - 2 * chartPad) / maxVal.value)

function toXY(i, val) {
  return {
    x: chartPad + i * dayStep.value,
    y: chartH - chartPad - val * yScale.value
  }
}
const notesDots = computed(() => (trendData.value.daily || []).map((d, i) => toXY(i, d.notes)))
const reviewDots = computed(() => (trendData.value.daily || []).map((d, i) => toXY(i, d.reviews)))
const notesPoints = computed(() => notesDots.value.map(p => `${p.x},${p.y}`).join(' '))
const reviewPoints = computed(() => reviewDots.value.map(p => `${p.x},${p.y}`).join(' '))

// ── 学习数据看板图表 ──
const learnChartW = 480
const learnChartH = 160
const learnChartPad = 30
const learnDayStep = computed(() => {
  const n = learnTrend.value.length || 5
  return (learnChartW - 2 * learnChartPad) / Math.max(n - 1, 1)
})
const learnBarW = computed(() => Math.max(learnDayStep.value * 0.35, 4))
const maxDur = computed(() => Math.max(...learnTrend.value.map(d => d.study_duration || 0), 1))
const maxCount = computed(() => Math.max(...learnTrend.value.flatMap(d => [d.note_count, d.review_count]), 1))
const learnDurScale = computed(() => (learnChartH - 2 * learnChartPad) / maxDur.value)
const learnCountScale = computed(() => (learnChartH - 2 * learnChartPad) / maxCount.value)

const learnNoteDots = computed(() => learnTrend.value.map((d, i) => ({
  x: learnChartPad + i * learnDayStep.value,
  y: learnChartH - learnChartPad - (d.note_count || 0) * learnCountScale.value
})))
const learnReviewDots = computed(() => learnTrend.value.map((d, i) => ({
  x: learnChartPad + i * learnDayStep.value,
  y: learnChartH - learnChartPad - (d.review_count || 0) * learnCountScale.value
})))
const learnNotePts = computed(() => learnNoteDots.value.map(p => `${p.x},${p.y}`).join(' '))
const learnReviewPts = computed(() => learnReviewDots.value.map(p => `${p.x},${p.y}`).join(' '))

// Markdown 渲染（用于告警详情）
function renderMd(text) {
  try { return marked.parse(text || '') } catch { return text || '' }
}

function ruleLabel(type) {
  const m = { study_break: '规则1-断学检测', high_wrong_rate: '规则2-错题率告警', review_backlog: '规则3-复习积压' }
  return m[type] || type
}

// ── 测试数据表格标注 ──
function tagLabel(d) {
  if (d.note_count === 0 && d.study_duration === 0) return '⚠️ 未学习'
  if (d.note_count >= 8 && d.study_duration <= 15) return '⚡ 效率异常'
  if (d.study_duration >= 120) return '📌 长时间'
  if (d.review_count >= 4) return '🔄 高频复习'
  return '✅ 正常'
}
function tagClass(d) {
  if (d.note_count === 0 && d.study_duration === 0) return 'tag-danger'
  if (d.note_count >= 8 && d.study_duration <= 15) return 'tag-warn'
  return 'tag-ok'
}
function rowClass(d) {
  if (d.note_count === 0 && d.study_duration === 0) return 'row-danger'
  if (d.note_count >= 8 && d.study_duration <= 15) return 'row-warn'
  return ''
}

// ── 逐日卡片辅助 ──
const weekNames = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
function fmtDayDate(dateStr) {
  if (!dateStr) return ''
  return dateStr.slice(5) // "05-25"
}
function fmtWeekday(dateStr) {
  if (!dateStr) return ''
  try {
    const d = new Date(dateStr)
    return weekNames[d.getDay()] || ''
  } catch { return '' }
}
const maxDayDur = computed(() => Math.max(...learnTrend.value.map(d => d.study_duration || 0), 1))
function dayBarPct(d) {
  return Math.round(((d.study_duration || 0) / maxDayDur.value) * 100)
}
function dayBarColor(d) {
  const dur = d.study_duration || 0
  if (dur >= 80) return '#10b981'
  if (dur >= 40) return '#6366f1'
  if (dur >= 15) return '#f59e0b'
  return '#ef4444'
}
function dayTagLabel(d) {
  const dur = d.study_duration || 0
  const notes = d.note_count || 0
  if (notes === 0 && dur === 0) return '未学习'
  if (dur >= 80) return '🔥 高效'
  if (dur >= 40) return '👍 正常'
  if (notes >= 5 && dur < 20) return '⚡ 偏快'
  return '💤 低量'
}
function dayTagClass(d) {
  const dur = d.study_duration || 0
  const notes = d.note_count || 0
  if (notes === 0 && dur === 0) return 'dct-danger'
  if (dur >= 80) return 'dct-good'
  if (dur >= 40) return 'dct-ok'
  return 'dct-low'
}
function dayCardClass(d) {
  const dur = d.study_duration || 0
  const notes = d.note_count || 0
  if (notes === 0 && dur === 0) return 'dc-dim'
  if (dur >= 80) return 'dc-highlight'
  return ''
}

function parseContent(raw, key) {
  try {
    const obj = typeof raw === 'string' ? JSON.parse(raw) : raw
    return obj[key] || ''
  } catch { return '' }
}

// ── 数据加载 ──
async function loadProfile() {
  try {
    const res = await fetch(`${API}/learning-profile`)
    const data = await res.json()
    profile.value = data
  } catch {}
}

async function loadAlerts() {
  try {
    const res = await fetch(`${API}/alerts`)
    const data = await res.json()
    alerts.value = data.unread || []
    alertHistory.value = data.all || []
  } catch {}
}

async function loadExternal() {
  loadingExt.value = true
  try {
    const res = await fetch(`${API}/external/daily`)
    const data = await res.json()
    externalData.value = data
    fetchedAt.value = data.fetched_at ? `获取于 ${data.fetched_at}` : ''
  } catch {} finally {
    loadingExt.value = false
  }
}

async function loadTrend() {
  try {
    const res = await fetch(`${API}/trend?days=14`)
    trendData.value = await res.json()
  } catch {}
}

async function loadExtHistory() {
  try {
    const res = await fetch(`${API}/external/history?type=${extHistTab.value}&limit=8`)
    const data = await res.json()
    extHistory.value = data.data || []
  } catch {}
}

async function markAllRead() {
  try {
    await fetch(`${API}/alerts/read`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) })
    alerts.value = []
  } catch {}
}

async function switchExtTab(tab) {
  extHistTab.value = tab
  await loadExtHistory()
}

// ── 学习数据看板加载 ──
async function loadLearnStats() {
  try {
    const [todayRes, trendRes, alertsRes, suggestRes] = await Promise.all([
      fetch(`${API}/learning-stats/today`),
      fetch(`${API}/learning-stats/trend`),
      fetch(`${API}/learning-stats/anomaly`),
      fetch(`${API}/learning-stats/suggestions`)
    ])
    if (todayRes.ok) learnToday.value = await todayRes.json()
    if (trendRes.ok) {
      const td = await trendRes.json()
      learnTrend.value = td.daily || []
    }
    if (alertsRes.ok) {
      const ad = await alertsRes.json()
      learnAlerts.value = ad.alerts || []
    }
    if (suggestRes.ok) learnSuggestions.value = await suggestRes.json()
  } catch (e) {
    console.error('加载学习统计失败:', e)
  }
}

async function seedLearnStats() {
  seeding.value = true
  try {
    await fetch(`${API}/learning-stats/seed`, { method: 'POST' })
    await loadLearnStats()
  } catch (e) {
    console.error('注入测试数据失败:', e)
  } finally {
    seeding.value = false
  }
}

async function loadAll() {
  loading.value = true
  await Promise.all([loadProfile(), loadAlerts(), loadExternal(), loadTrend(), loadExtHistory(), loadLearnStats()])
  loading.value = false
}

onMounted(loadAll)
</script>

<style scoped>
.dashboard-page {
  padding: 24px;
  width: 100%;
  min-height: 100%;
  box-sizing: border-box;
}
@media (min-width: 1600px) { .dashboard-page { padding: 32px 48px; } }
@media (max-width: 768px) { .dashboard-page { padding: 14px; } }
@media (max-width: 480px) { .dashboard-page { padding: 10px 8px; } }

.page-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; flex-wrap: wrap; gap: 10px; }
.page-title { display: flex; align-items: center; gap: 10px; font-size: 18px; font-weight: 700; color: var(--text); flex-wrap: wrap; }
.mode-badge { font-size: 11px; font-weight: 600; padding: 3px 10px; border-radius: 20px; white-space: nowrap; }

/* ── L2 告警横幅 ── */
.alert-banner { background: #fff7ed; border: 1px solid #fed7aa; border-radius: 12px; padding: 16px; margin-bottom: 16px; }
.dark .alert-banner { background: #451a031a; border-color: #92400e66; }
.alert-banner-header { display: flex; align-items: center; gap: 8px; margin-bottom: 10px; font-size: 14px; font-weight: 600; color: #92400e; }
.dark .alert-banner-header { color: #fcd34d; }
.alert-icon { font-size: 16px; }
.alert-read-btn { margin-left: auto; font-size: 12px; padding: 2px 10px; border: 1px solid #f97316; border-radius: 6px; background: none; color: #f97316; cursor: pointer; }
.alert-list { display: flex; flex-direction: column; gap: 10px; }
.alert-item { background: var(--bg); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; }
.alert-item.critical { border-left: 3px solid #ef4444; }
.alert-item.warning { border-left: 3px solid #f59e0b; }
.alert-item-title { font-size: 13px; font-weight: 600; color: var(--text); margin-bottom: 4px; }
.alert-item-detail { font-size: 12px; color: var(--text-secondary); line-height: 1.6; }
.alert-item-detail :deep(strong) { color: var(--accent); }
.alert-item-suggest { font-size: 12px; color: var(--text-tertiary); margin-top: 4px; }
.alert-meta { display: flex; gap: 12px; margin-top: 6px; flex-wrap: wrap; }
.alert-value, .alert-threshold { font-size: 11px; background: var(--accent-light); color: var(--accent); padding: 1px 8px; border-radius: 4px; white-space: nowrap; }

/* ── L3 学习画像 ── */
.profile-section { margin-bottom: 16px; }
.profile-card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 16px 20px; box-sizing: border-box; width: 100%; }
.profile-header { display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 12px; }
.profile-mode { font-size: 15px; font-weight: 700; color: var(--text); margin-bottom: 4px; }
.profile-desc { font-size: 12px; color: var(--text-secondary); max-width: 300px; }
.profile-stats { display: flex; gap: 16px; flex-wrap: wrap; }
@media (max-width: 480px) { .profile-stats { gap: 12px; } .ps-val { font-size: 16px; } }
.ps-item { text-align: center; }
.ps-val { font-size: 20px; font-weight: 700; color: var(--text); line-height: 1.2; }
.ps-label { font-size: 11px; color: var(--text-tertiary); }
.profile-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.tag { font-size: 12px; padding: 3px 10px; border-radius: 20px; }
.tag-strong { background: #d1fae5; color: #065f46; }
.dark .tag-strong { background: #0652401a; color: #6ee7b7; }
.tag-weak { background: #fee2e2; color: #991b1b; }
.dark .tag-weak { background: #7f1d1d1a; color: #fca5a5; }
.rule-desc { margin-top: 12px; background: var(--accent-light); border-radius: 8px; padding: 10px 14px; }
.rule-title { font-size: 12px; font-weight: 600; color: var(--accent); margin-bottom: 4px; }
.rule-text { font-size: 12px; color: var(--text-secondary); line-height: 1.6; }
.rule-text strong { color: var(--accent); }

/* ── L1 外部数据 ── */
.ext-section { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 16px; }
@media (max-width: 860px) { .ext-section { grid-template-columns: 1fr 1fr; } }
@media (max-width: 520px) { .ext-section { grid-template-columns: 1fr; } }
.ext-card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; min-height: 120px; box-sizing: border-box; width: 100%; }
.ext-label { display: flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 600; color: var(--text-secondary); margin-bottom: 10px; }
.ext-source { font-weight: 400; color: var(--text-tertiary); font-size: 11px; }
.ext-loading { font-size: 12px; color: var(--text-tertiary); }
.ext-empty { font-size: 12px; color: var(--text-tertiary); padding: 10px 0; }
.quote-text { font-size: 14px; line-height: 1.7; color: var(--text); margin: 0 0 6px; font-style: italic; border-left: 3px solid var(--accent); padding-left: 10px; }
.quote-from { font-size: 12px; color: var(--text-tertiary); text-align: right; }
.ext-fetch-info { font-size: 10px; color: var(--text-tertiary); margin-top: 8px; }
.weather-temp { font-size: 28px; font-weight: 700; color: var(--text); line-height: 1; }
.weather-desc { font-size: 13px; color: var(--text-secondary); margin: 3px 0; }
.weather-meta { font-size: 11px; color: var(--text-tertiary); word-break: break-word; }
.weather-study-tip { font-size: 12px; color: var(--accent); margin-top: 8px; background: var(--accent-light); padding: 5px 10px; border-radius: 6px; }
.tip-title { font-size: 13px; font-weight: 600; color: var(--text); margin-bottom: 6px; }
.tip-text { font-size: 12px; color: var(--text-secondary); line-height: 1.65; max-height: 72px; overflow: hidden; }
.tip-link { font-size: 12px; color: var(--accent); display: inline-block; margin-top: 6px; }

/* ── 两列布局 ── */
.two-col { display: grid; grid-template-columns: 1.3fr 1fr; gap: 16px; }
@media (max-width: 860px) { .two-col { grid-template-columns: 1fr; } }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 16px; box-sizing: border-box; width: 100%; min-width: 0; }
.card-title { font-size: 14px; font-weight: 600; color: var(--text); margin-bottom: 12px; }
.card-sub { font-size: 11px; color: var(--text-tertiary); font-weight: 400; margin-left: 6px; }

/* ── 趋势图 ── */
.trend-chart { width: 100%; overflow: hidden; }
.chart-svg { width: 100%; height: auto; min-height: 100px; max-height: 180px; display: block; }
.chart-legend { display: flex; align-items: center; font-size: 12px; color: var(--text-secondary); margin-top: 8px; gap: 4px; }
.legend-dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
.trend-badge { margin-left: auto; font-size: 12px; font-weight: 600; }

/* ── 外部数据历史 ── */
.ext-history-tabs { display: flex; gap: 6px; margin-bottom: 10px; }
.tab-btn { font-size: 12px; padding: 3px 12px; border: 1px solid var(--border); border-radius: 6px; background: none; color: var(--text-secondary); cursor: pointer; }
.tab-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
.ext-history-list { max-height: 220px; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; }
.ext-hist-item { padding: 8px 10px; background: var(--bg); border-radius: 7px; border: 1px solid var(--border); }
.ext-hist-date { font-size: 10px; color: var(--text-tertiary); margin-bottom: 2px; }
.ext-hist-quote { font-size: 12px; color: var(--text); font-style: italic; }
.ext-hist-from { font-size: 11px; color: var(--text-tertiary); }
.ext-hist-weather { font-size: 12px; color: var(--text); }

/* ── 告警历史 ── */
.alert-history-list { display: flex; flex-direction: column; gap: 6px; max-height: 260px; overflow-y: auto; }
.ah-item { padding: 8px 12px; border-radius: 8px; border: 1px solid var(--border); background: var(--bg); }
.ah-item.read { opacity: .6; }
.ah-item.critical { border-left: 3px solid #ef4444; }
.ah-item.warning { border-left: 3px solid #f59e0b; }
.ah-header { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.ah-title { font-size: 13px; font-weight: 600; color: var(--text); flex: 1; }
.ah-time { font-size: 11px; color: var(--text-tertiary); }
.ah-badge { font-size: 10px; padding: 1px 7px; border-radius: 4px; }
.ah-badge.critical { background: #fee2e2; color: #dc2626; }
.ah-badge.warning { background: #fff7ed; color: #d97706; }
.ah-rule { font-size: 11px; color: var(--text-tertiary); margin-top: 3px; }

/* 旋转动画 */
@keyframes spin { from { transform: rotate(0deg) } to { transform: rotate(360deg) } }
.spinning { animation: spin 0.8s linear infinite; }

.empty-state { text-align: center; color: var(--text-tertiary); font-size: 13px; padding: 16px; }

/* ── 学习数据看板 ── */
.learn-stats-section {
  margin-bottom: 16px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px 20px;
  box-sizing: border-box;
  width: 100%;
}
.learn-stats-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
  flex-wrap: wrap;
  gap: 8px;
}
.learn-stats-header h3 {
  font-size: 15px;
  font-weight: 700;
  color: var(--text);
  margin: 0;
}
.btn-sm {
  font-size: 11px;
  padding: 4px 14px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--bg);
  color: var(--text-secondary);
  cursor: pointer;
  white-space: nowrap;
  transition: all .15s;
}
.btn-sm:hover { border-color: var(--accent); color: var(--accent); }
.btn-sm:disabled { opacity: 0.5; cursor: not-allowed; }

/* 今日数据卡片 */
.learn-cards {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin-bottom: 16px;
}
@media (max-width: 480px) { .learn-cards { grid-template-columns: 1fr 1fr; } }
.learn-card {
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 16px;
  text-align: center;
  position: relative;
  overflow: hidden;
}
.lc-value {
  font-size: 28px;
  font-weight: 800;
  color: var(--text);
  line-height: 1.1;
}
.lc-unit { font-size: 12px; font-weight: 500; color: var(--text-tertiary); }
.lc-label { font-size: 12px; color: var(--text-secondary); margin-top: 4px; }
.lc-icon { font-size: 20px; position: absolute; top: 8px; right: 10px; opacity: .25; }
.learn-card-accent { border-color: var(--accent); border-style: dashed; background: var(--accent-light); }
.lc-sub { font-size: 11px; color: var(--text-tertiary); margin-top: 2px; }

/* ── 逐日卡片 ── */
.day-cards-section { margin-bottom: 16px; }
.day-cards-title { font-size: 13px; font-weight: 600; color: var(--text); margin-bottom: 10px; }
.day-cards-grid {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 10px;
}
@media (max-width: 1100px) { .day-cards-grid { grid-template-columns: repeat(4, 1fr); } }
@media (max-width: 600px) { .day-cards-grid { grid-template-columns: repeat(2, 1fr); } }
.day-card {
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px 10px;
  text-align: center;
  transition: border-color .15s, box-shadow .15s;
}
.day-card:hover { border-color: var(--accent); box-shadow: 0 2px 10px rgba(0,0,0,.06); }
.day-card.dc-dim { opacity: .55; }
.day-card.dc-highlight { border-color: #10b981; background: #f0fdf4; }
.dark .day-card.dc-highlight { background: #052e161a; border-color: #22c55e66; }

.dc-header { display: flex; flex-direction: column; align-items: center; margin-bottom: 8px; }
.dc-date { font-size: 15px; font-weight: 700; color: var(--text); line-height: 1.1; }
.dc-weekday { font-size: 10px; color: var(--text-tertiary); margin-top: 1px; }

.dc-stats { display: flex; justify-content: center; gap: 8px; margin-bottom: 8px; flex-wrap: wrap; }
.dc-stat { text-align: center; min-width: 34px; }
.dc-val { font-size: 15px; font-weight: 700; color: var(--text); line-height: 1.1; display: block; }
.dc-unit-sm { font-size: 10px; font-weight: 500; color: var(--text-tertiary); }
.dc-lbl { font-size: 10px; color: var(--text-tertiary); margin-top: 1px; display: block; }

.dc-bar-wrap { height: 5px; background: var(--border); border-radius: 3px; margin-bottom: 8px; overflow: hidden; }
.dc-bar { height: 100%; border-radius: 3px; transition: width .3s; min-width: 2px; }

.dc-tag { font-size: 10px; font-weight: 600; padding: 2px 8px; border-radius: 4px; display: inline-block; }
.dct-good { background: #d1fae5; color: #065f46; }
.dark .dct-good { background: #052e161a; color: #6ee7b7; }
.dct-ok { background: #e0e7ff; color: #3730a3; }
.dark .dct-ok { background: #1e1b4b1a; color: #818cf8; }
.dct-low { background: #fff7ed; color: #c2410c; }
.dark .dct-low { background: #451a031a; color: #fdba74; }
.dct-danger { background: #fee2e2; color: #dc2626; }
.dark .dct-danger { background: #7f1d1d1a; color: #fca5a5; }

.day-cards-summary {
  display: flex; align-items: center; justify-content: space-between;
  margin-top: 12px; padding: 10px 14px;
  background: var(--bg); border: 1px dashed var(--border); border-radius: 8px;
  font-size: 12px; color: var(--text-secondary); flex-wrap: wrap; gap: 4px;
}
.day-cards-summary strong { color: var(--text); }
.dcs-avg { font-size: 11px; color: var(--text-tertiary); }

/* L2 学习异常横幅 */
.learn-alert-banner {
  background: #fff7ed;
  border: 1px solid #fed7aa;
  border-radius: 10px;
  padding: 14px 16px;
  margin-bottom: 14px;
}
.dark .learn-alert-banner { background: #451a031a; border-color: #92400e66; }
.la-header {
  font-size: 13px;
  font-weight: 600;
  color: #92400e;
  margin-bottom: 8px;
}
.dark .la-header { color: #fcd34d; }
.la-item {
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 14px;
  margin-top: 8px;
}
.la-title { font-size: 13px; font-weight: 600; color: var(--text); margin-bottom: 3px; }
.la-detail { font-size: 12px; color: var(--text-secondary); line-height: 1.6; }

/* L3 数据驱动建议 */
.learn-suggest-section {
  background: var(--accent-light);
  border: 1px solid var(--accent);
  border-radius: 10px;
  padding: 14px 16px;
  margin-bottom: 14px;
}
.ls-header {
  font-size: 13px;
  font-weight: 600;
  color: var(--accent);
  margin-bottom: 10px;
}
.ls-item {
  padding: 10px 14px;
  border-radius: 8px;
  margin-top: 8px;
  border: 1px solid;
}
.ls-info { background: #eff6ff; border-color: #93c5fd; }
.dark .ls-info { background: #1e3a5f1a; border-color: #3b82f666; }
.ls-warn { background: #fff7ed; border-color: #fdba74; }
.dark .ls-warn { background: #451a031a; border-color: #ea580c66; }
.ls-encourage { background: #f0fdf4; border-color: #86efac; }
.dark .ls-encourage { background: #052e161a; border-color: #22c55e66; }
.ls-title { font-size: 13px; font-weight: 600; color: var(--text); margin-bottom: 3px; }
.ls-detail { font-size: 12px; color: var(--text-secondary); line-height: 1.6; }
.ls-action { font-size: 12px; color: var(--accent); margin-top: 6px; font-weight: 500; }

/* 学习趋势图 */
.learn-trend-section {
  margin-bottom: 14px;
}
.learn-trend-chart {
  width: 100%;
  overflow: hidden;
}

/* 测试数据表格 */
.learn-test-table-section {
  margin-top: 14px;
}
.test-data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
  margin-top: 8px;
}
.test-data-table th {
  text-align: left;
  padding: 8px 10px;
  color: var(--text-secondary);
  font-weight: 600;
  border-bottom: 2px solid var(--border);
  font-size: 11px;
  white-space: nowrap;
}
.test-data-table td {
  padding: 8px 10px;
  border-bottom: 1px solid var(--border);
  color: var(--text);
}
.test-data-table tbody tr:hover { background: var(--bg); }
.row-danger { background: #fef2f2; }
.dark .row-danger { background: #450a0a1a; }
.row-warn { background: #fffbeb; }
.dark .row-warn { background: #451a031a; }
.test-tag {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 4px;
  white-space: nowrap;
}
.tag-danger { background: #fee2e2; color: #dc2626; }
.dark .tag-danger { background: #7f1d1d1a; color: #fca5a5; }
.tag-warn { background: #fff7ed; color: #d97706; }
.dark .tag-warn { background: #451a031a; color: #fcd34d; }
.tag-ok { background: #d1fae5; color: #065f46; }
.dark .tag-ok { background: #052e161a; color: #6ee7b7; }
</style>
