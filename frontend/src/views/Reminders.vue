<template>
  <div class="reminders-page">
    <div class="toolbar">
      <div class="page-header" style="margin:0">
        <div class="page-title">复习提醒 <span>共 {{ reminders.length }} 条</span></div>
        <button class="btn btn-primary" @click="showModal = true">新建提醒</button>
      </div>
    </div>

    <div v-if="loading" class="loading-wrap"><div class="spinner"></div><p>加载中...</p></div>
    <div v-else-if="reminders.length === 0" class="empty-state"><p>还没有提醒，点击「新建提醒」添加吧</p></div>
    <div v-else class="reminder-list">
      <div v-for="r in reminders" :key="r.id" class="reminder-card">
        <div class="reminder-info">
          <div class="reminder-title">{{ r.title }}</div>
          <div class="reminder-meta">
            <span class="reminder-time">{{ r.remind_at }}</span>
            <span class="badge" :class="repeatBadgeClass(r.repeat)">{{ repeatLabel(r.repeat) }}</span>
          </div>
          <div class="reminder-created">创建于 {{ formatDate(r.created_at) }}</div>
        </div>
        <button class="btn btn-sm btn-danger" @click="confirmDelete(r)">删除</button>
      </div>
    </div>

    <!-- Create Modal -->
    <div v-if="showModal" class="modal-overlay" @click.self="closeModal">
      <div class="modal">
        <div class="modal-header">
          <h3>新建复习提醒</h3>
          <button class="modal-close" @click="closeModal">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="close-svg"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>
        <div class="modal-body">
          <div class="form-group">
            <label>提醒内容 <span class="required">*</span></label>
            <input v-model="form.title" class="input" placeholder="如：复习高数第三章" />
          </div>
          <div class="form-group">
            <label>提醒时间 <span class="required">*</span></label>
            <input v-model="form.remind_at" class="input" placeholder="如：每天 21:00 / 每周日 20:00" />
          </div>
          <div class="form-group">
            <label>重复方式</label>
            <select v-model="form.repeat" class="select">
              <option value="once">仅一次</option>
              <option value="daily">每天</option>
              <option value="weekly">每周</option>
              <option value="monthly">每月</option>
            </select>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn" @click="closeModal">取消</button>
          <button class="btn btn-primary" :disabled="saving" @click="createReminder">{{ saving ? '保存中...' : '保存' }}</button>
        </div>
      </div>
    </div>

    <!-- Delete confirm -->
    <div v-if="deletingItem" class="modal-overlay" @click.self="deletingItem = null">
      <div class="modal modal--sm">
        <div class="modal-header"><h3>确认删除</h3></div>
        <div class="modal-body"><p>确定要删除提醒「<strong>{{ deletingItem.title }}</strong>」吗？</p></div>
        <div class="modal-footer">
          <button class="btn" @click="deletingItem = null">取消</button>
          <button class="btn btn-danger" :disabled="deleting" @click="deleteReminder">{{ deleting ? '删除中...' : '确认删除' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onActivated } from 'vue'
import { remindersApi } from '@/api'

const reminders = ref([])
const loading = ref(false)
const showModal = ref(false)
const saving = ref(false)
const form = ref({ title: '', remind_at: '', repeat: 'daily' })
const deletingItem = ref(null)
const deleting = ref(false)

async function fetchReminders() { loading.value = true; try { reminders.value = await remindersApi.list() } finally { loading.value = false } }
function closeModal() { showModal.value = false; form.value = { title: '', remind_at: '', repeat: 'daily' } }
async function createReminder() { if (!form.value.title.trim() || !form.value.remind_at.trim()) return; saving.value = true; try { await remindersApi.create(form.value); closeModal(); fetchReminders() } finally { saving.value = false } }
function confirmDelete(r) { deletingItem.value = r }
async function deleteReminder() { deleting.value = true; try { await remindersApi.remove(deletingItem.value.id); deletingItem.value = null; fetchReminders() } finally { deleting.value = false } }

const repeatLabels = { once: '仅一次', daily: '每天', weekly: '每周', monthly: '每月' }
const repeatColors = { once: 'badge-once', daily: 'badge-daily', weekly: 'badge-weekly', monthly: 'badge-monthly' }
function repeatLabel(r) { return repeatLabels[r] || r }
function repeatBadgeClass(r) { return repeatColors[r] || 'badge-primary' }
function formatDate(d) { if (!d) return ''; const dt = new Date(d); return `${dt.getFullYear()}/${dt.getMonth()+1}/${dt.getDate()}` }

onMounted(fetchReminders)
onActivated(fetchReminders)
</script>

<style scoped>
.reminders-page { padding: 24px; min-height: 100vh; }
.toolbar { background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 18px 20px; margin-bottom: 16px; }

.reminder-list { display: flex; flex-direction: column; gap: 10px; }
.reminder-card { background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 16px 18px; display: flex; align-items: center; gap: 14px; }
.reminder-info { flex: 1; }
.reminder-title { font-size: 14px; font-weight: 600; margin-bottom: 4px; }
.reminder-meta { display: flex; align-items: center; gap: 8px; margin-bottom: 2px; }
.reminder-time { font-size: 13px; color: var(--text); font-weight: 500; }
.reminder-created { font-size: 11px; color: var(--text-tertiary); }

.badge-once { background: var(--accent-light); color: var(--accent); }
.badge-daily { background: var(--success-bg); color: var(--success); }
.badge-weekly { background: var(--info-bg); color: #2563eb; }
.badge-monthly { background: var(--warning-bg); color: var(--warning); }

/* Modal */
.modal-overlay { position: fixed; inset: 0; background: rgba(0,0,0,.3); display: flex; align-items: center; justify-content: center; z-index: 1000; padding: 20px; }
.modal { background: var(--surface); border-radius: 16px; width: 100%; max-width: 460px; box-shadow: var(--shadow-lg); border: 1px solid var(--border); }
.modal--sm { max-width: 360px; }
.modal-header { display: flex; align-items: center; justify-content: space-between; padding: 16px 20px; border-bottom: 1px solid var(--border); }
.modal-header h3 { font-size: 15px; font-weight: 600; }
.modal-close { background: none; border: none; cursor: pointer; color: var(--text-tertiary); padding: 4px; border-radius: 4px; display: flex; transition: all .1s; }
.modal-close:hover { background: var(--accent-light); color: var(--text); }
.close-svg { width: 16px; height: 16px; }
.modal-body { padding: 20px; }
.modal-footer { padding: 14px 20px; border-top: 1px solid var(--border); display: flex; justify-content: flex-end; gap: 8px; }
.form-group { display: flex; flex-direction: column; gap: 5px; margin-bottom: 12px; }
.form-group label { font-size: 12px; font-weight: 600; color: var(--text-secondary); }
.required { color: var(--danger); }
</style>
