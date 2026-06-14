<template>
  <div class="notes-page">
    <div class="toolbar">
      <div class="page-header" style="margin:0">
        <div class="page-title">笔记管理 <span>共 {{ total }} 条</span></div>
        <div class="toolbar-actions">
          <button class="btn" @click="openImportModal">导入笔记</button>
          <button class="btn btn-primary" @click="openCreate">新建笔记</button>
        </div>
      </div>
      <div class="filters">
        <input v-model="keyword" class="input" style="max-width:200px" placeholder="搜索标题/内容/关键词" @input="onSearch" />
        <select v-model="filterCategory" class="select" style="max-width:130px" @change="fetchNotes">
          <option value="">全部分类</option>
          <option v-for="c in categories" :key="c">{{ c }}</option>
        </select>
      </div>
    </div>

    <div v-if="loading" class="loading-wrap"><div class="spinner"></div><p>加载中...</p></div>
    <div v-else-if="notes.length === 0" class="empty-state">
      <div class="empty-icon">—</div>
      <p>还没有笔记，去聊天界面记录第一条，或点击导入</p>
    </div>
    <div v-else class="notes-grid">
      <div v-for="note in notes" :key="note.id" class="note-card" @click="openDetail(note)">
        <div class="note-card-header">
          <span class="badge badge-category">{{ note.category }}</span>
          <div class="note-actions">
            <div class="export-dropdown" @click.stop>
              <button class="btn btn-sm" @click="toggleExportMenu(note.id)">导出 ▾</button>
              <div v-if="exportMenuId === note.id" class="export-menu">
                <button @click="doExport(note, 'md')">Markdown</button>
                <button @click="doExport(note, 'docx')">Word (.docx)</button>
                <button @click="doExport(note, 'html')">HTML</button>
              </div>
            </div>
            <button class="btn btn-sm" @click.stop="openEdit(note)">编辑</button>
            <button class="btn btn-sm btn-danger" @click.stop="confirmDelete(note)">删除</button>
          </div>
        </div>
        <div class="note-title">
          {{ note.title }}
          <span v-if="note.source_type && note.source_type !== 'manual'" class="source-tag">{{ note.source_type }}</span>
        </div>
        <div class="note-content">{{ truncate(note.content, 120) }}</div>
        <div class="note-footer">
          <div class="note-kw-wrap">
            <span v-for="kw in splitKeywords(note.keywords)" :key="kw" class="kw-tag">{{ kw }}</span>
          </div>
          <span class="note-date">{{ formatDate(note.updated_at) }}</span>
        </div>
      </div>
    </div>

    <div v-if="totalPages > 1" class="pagination">
      <button class="btn btn-sm" :disabled="page <= 1" @click="page--; fetchNotes()">上一页</button>
      <span>{{ page }} / {{ totalPages }}</span>
      <button class="btn btn-sm" :disabled="page >= totalPages" @click="page++; fetchNotes()">下一页</button>
    </div>

    <!-- Import Modal -->
    <div v-if="showImport" class="modal-overlay" @click.self="closeImportModal">
      <div class="modal modal--import">
        <div class="modal-header">
          <h3>导入笔记</h3>
          <button class="modal-close" @click="closeImportModal">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="close-svg"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>
        <div class="modal-body">
          <div class="import-tabs">
            <button :class="['import-tab', { active: importTab === 'file' }]" @click="importTab = 'file'">上传文件</button>
            <button :class="['import-tab', { active: importTab === 'url' }]" @click="importTab = 'url'">网页剪藏</button>
          </div>
          <div v-if="importTab === 'file'" class="import-content">
            <div class="upload-zone" :class="{ dragover: isDragover }" @dragenter.prevent="isDragover = true" @dragover.prevent="isDragover = true" @dragleave.prevent="isDragover = false" @drop.prevent="onDrop" @click="fileInput?.click()">
              <p class="upload-text">拖拽文件到此处，或点击选择</p>
              <p class="upload-hint">支持：Markdown、PDF、Word、PPT、图片（最大 50MB）</p>
              <input ref="fileInput" type="file" style="display:none" accept=".md,.markdown,.txt,.pdf,.docx,.doc,.pptx,.png,.jpg,.jpeg,.gif,.webp,.bmp" @change="onFileSelected" />
            </div>
            <div v-if="importFile" class="import-file-info">
              <span class="file-name">{{ importFile.name }}</span>
              <span class="file-size">{{ formatSize(importFile.size) }}</span>
              <button class="btn-text" @click="importFile = null; isDragover = false">移除</button>
            </div>
          </div>
          <div v-if="importTab === 'url'" class="import-content">
            <div class="form-group">
              <label>网页链接</label>
              <input v-model="importUrl" class="input" placeholder="https://example.com/article" @keydown.enter="submitImport" />
            </div>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn" @click="closeImportModal">取消</button>
          <button class="btn btn-primary" :disabled="importing || (!importFile && !importUrl.trim())" @click="submitImport">
            {{ importing ? '解析中...' : '开始导入' }}
          </button>
        </div>
      </div>
    </div>

    <!-- Create/Edit Modal -->
    <div v-if="showModal" class="modal-overlay" @click.self="closeModal">
      <div class="modal">
        <div class="modal-header">
          <h3>{{ editingNote ? '编辑笔记' : '新建笔记' }}</h3>
          <button class="modal-close" @click="closeModal">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="close-svg"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>
        <div class="modal-body">
          <div class="form-group">
            <label>标题 <span class="required">*</span></label>
            <input v-model="form.title" class="input" placeholder="笔记标题" />
          </div>
          <div class="form-group">
            <label>内容 <span class="required">*</span></label>
            <textarea v-model="form.content" class="textarea" rows="6" placeholder="笔记内容..."></textarea>
          </div>
          <div class="form-row">
            <div class="form-group">
              <label>分类</label>
              <select v-model="form.category" class="select">
                <option v-for="c in categories" :key="c">{{ c }}</option>
              </select>
            </div>
            <div class="form-group">
              <label>关键词（逗号分隔）</label>
              <input v-model="form.keywords" class="input" placeholder="关键词1, 关键词2" />
            </div>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn" @click="closeModal">取消</button>
          <button class="btn btn-primary" :disabled="saving" @click="saveNote">{{ saving ? '保存中...' : '保存' }}</button>
        </div>
      </div>
    </div>

    <!-- Detail Modal -->
    <div v-if="detailNote" class="modal-overlay" @click.self="detailNote = null">
      <div class="modal modal--detail">
        <div class="modal-header">
          <h3>{{ detailNote.title }}</h3>
          <div style="display:flex;align-items:center;gap:8px">
            <div class="export-dropdown" @click.stop>
              <button class="btn btn-sm" @click="toggleExportMenu('detail')">导出</button>
              <div v-if="exportMenuId === 'detail'" class="export-menu">
                <button @click="doExport(detailNote, 'md')">Markdown</button>
                <button @click="doExport(detailNote, 'docx')">Word (.docx)</button>
                <button @click="doExport(detailNote, 'html')">HTML</button>
              </div>
            </div>
            <button class="modal-close" @click="detailNote = null">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="close-svg"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
            </button>
          </div>
        </div>
        <div class="modal-body">
          <div class="detail-meta">
            <span class="badge badge-category">{{ detailNote.category }}</span>
            <span v-if="detailNote.source_type && detailNote.source_type !== 'manual'" class="source-tag">{{ detailNote.source_type }}</span>
            <span class="note-date">{{ formatDate(detailNote.updated_at) }}</span>
          </div>
          <div class="detail-content" v-html="detailHtml"></div>
          <div v-if="detailNote.keywords" class="detail-keywords">
            <span v-for="kw in splitKeywords(detailNote.keywords)" :key="kw" class="kw-tag">{{ kw }}</span>
          </div>
          <div v-if="detailStructure" class="detail-structure">
            <div v-if="detailStructure.chapters?.length" class="struct-section">
              <h4>章节结构</h4>
              <ul>
                <li v-for="(ch, i) in detailStructure.chapters.slice(0, 15)" :key="i" :style="{ marginLeft: (ch.level - 1) * 16 + 'px' }">
                  {{ '#'.repeat(ch.level) }} {{ ch.title }}
                </li>
              </ul>
            </div>
            <div v-if="detailStructure.formulas?.length" class="struct-section">
              <h4>公式索引</h4>
              <ul>
                <li v-for="(f, i) in detailStructure.formulas.slice(0, 10)" :key="i">
                  <code>{{ f.latex }}</code> — {{ f.context }}
                </li>
              </ul>
            </div>
            <div v-if="detailStructure.tables?.length" class="struct-section">
              <h4>表格</h4>
              <ul>
                <li v-for="(t, i) in detailStructure.tables.slice(0, 10)" :key="i">
                  {{ t.caption || '表格 ' + (i+1) }}（{{ t.rows }}行 × {{ t.cols }}列）
                </li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Delete confirm -->
    <div v-if="deletingNote" class="modal-overlay" @click.self="deletingNote = null">
      <div class="modal modal--sm">
        <div class="modal-header"><h3>确认删除</h3></div>
        <div class="modal-body">
          <p>确定要删除「<strong>{{ deletingNote.title }}</strong>」吗？此操作不可恢复。</p>
        </div>
        <div class="modal-footer">
          <button class="btn" @click="deletingNote = null">取消</button>
          <button class="btn btn-danger" :disabled="deleting" @click="deleteNote">{{ deleting ? '删除中...' : '确认删除' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onActivated } from 'vue'
import { notesApi } from '@/api'
import { marked } from 'marked'

const emit = defineEmits(['notes-changed'])
const categories = ['数学', '英语', '物理', '化学', '生物', '历史', '地理', '政治', '语文', 'Python', '计算机', '其他']

const notes = ref([])
const total = ref(0)
const page = ref(1)
const perPage = 12
const loading = ref(false)
const keyword = ref('')
const filterCategory = ref('')
const totalPages = computed(() => Math.ceil(total.value / perPage))

const showModal = ref(false)
const editingNote = ref(null)
const saving = ref(false)
const form = ref({ title: '', content: '', category: '其他', keywords: '' })

const detailNote = ref(null)
const detailStructure = ref(null)
const detailHtml = computed(() => detailNote.value ? marked(detailNote.value.content || '') : '')
const deletingNote = ref(null)
const deleting = ref(false)

const showImport = ref(false)
const importTab = ref('file')
const importFile = ref(null)
const importUrl = ref('')
const isDragover = ref(false)
const importing = ref(false)
const fileInput = ref(null)

const exportMenuId = ref(null)

let searchTimer = null
function onSearch() {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; fetchNotes() }, 400)
}

async function fetchNotes() {
  loading.value = true
  try {
    const data = await notesApi.list({ page: page.value, per_page: perPage, keyword: keyword.value, category: filterCategory.value })
    notes.value = data.notes
    total.value = data.total
  } finally { loading.value = false }
}

function openCreate() { editingNote.value = null; form.value = { title: '', content: '', category: '其他', keywords: '' }; showModal.value = true }
function openEdit(note) { editingNote.value = note; form.value = { title: note.title, content: note.content, category: note.category, keywords: note.keywords }; showModal.value = true }
function openDetail(note) { detailNote.value = note; try { detailStructure.value = JSON.parse(note.structure || '{}') } catch { detailStructure.value = {} } }
function closeModal() { showModal.value = false }

async function saveNote() {
  if (!form.value.title.trim() || !form.value.content.trim()) return
  saving.value = true
  try {
    if (editingNote.value) await notesApi.update(editingNote.value.id, form.value)
    else await notesApi.create(form.value)
    closeModal(); fetchNotes(); emit('notes-changed')
  } finally { saving.value = false }
}

function confirmDelete(note) { deletingNote.value = note }
async function deleteNote() {
  deleting.value = true
  try { await notesApi.remove(deletingNote.value.id); deletingNote.value = null; fetchNotes(); emit('notes-changed') }
  finally { deleting.value = false }
}

function openImportModal() { showImport.value = true; importTab.value = 'file'; importFile.value = null; importUrl.value = ''; isDragover.value = false }
function closeImportModal() { showImport.value = false; importFile.value = null; importUrl.value = ''; isDragover.value = false }
function onFileSelected(e) { const file = e.target.files?.[0]; if (file) { importFile.value = file; importTab.value = 'file' } }
function onDrop(e) { isDragover.value = false; const file = e.dataTransfer?.files?.[0]; if (file) importFile.value = file }

async function submitImport() {
  if (importing.value) return
  importing.value = true
  try {
    let result
    if (importFile.value) { const fd = new FormData(); fd.append('file', importFile.value); result = await notesApi.importFile(fd) }
    else if (importUrl.value.trim()) result = await notesApi.importUrl(importUrl.value.trim())
    else return
    closeImportModal(); fetchNotes(); emit('notes-changed')
    if (result.note) { detailNote.value = result.note; detailStructure.value = result.structure || {} }
    alert(result.message || '导入成功')
  } catch (err) { alert('导入失败：' + err.message) }
  finally { importing.value = false }
}

function toggleExportMenu(id) { exportMenuId.value = exportMenuId.value === id ? null : id }
async function doExport(note, format) {
  exportMenuId.value = null
  try {
    const blob = await notesApi.exportNote(note.id, format)
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    const ext = format === 'docx' ? 'docx' : format === 'html' ? 'html' : 'md'
    a.href = url; a.download = `${note.title}.${ext}`
    document.body.appendChild(a); a.click(); document.body.removeChild(a)
    window.URL.revokeObjectURL(url)
  } catch (err) { alert('导出失败：' + err.message) }
}

function truncate(text, len) { return text?.length > len ? text.slice(0, len) + '...' : text }
function splitKeywords(kw) { return kw ? kw.split(',').map(k => k.trim()).filter(Boolean) : [] }
function formatDate(d) { if (!d) return ''; const dt = new Date(d); return `${dt.getMonth() + 1}/${dt.getDate()} ${String(dt.getHours()).padStart(2,'0')}:${String(dt.getMinutes()).padStart(2,'0')}` }
function formatSize(bytes) { if (bytes < 1024) return bytes + ' B'; if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'; return (bytes / (1024 * 1024)).toFixed(1) + ' MB' }

onMounted(() => { document.addEventListener('click', () => { exportMenuId.value = null }); fetchNotes() })
onActivated(fetchNotes)
</script>

<style scoped>
.notes-page { padding: 24px; min-height: 100vh; }
.toolbar { background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 18px 20px; margin-bottom: 16px; display: flex; flex-direction: column; gap: 12px; }
.toolbar-actions { display: flex; gap: 8px; }
.filters { display: flex; gap: 10px; flex-wrap: wrap; }

.notes-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; }

.note-card {
  background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border);
  padding: 16px; display: flex; flex-direction: column; gap: 8px;
  transition: border-color .1s, box-shadow .1s; cursor: pointer;
}
.note-card:hover { border-color: var(--accent-soft); box-shadow: var(--shadow-md); }
.note-card-header { display: flex; align-items: center; justify-content: space-between; }
.note-actions { display: flex; gap: 4px; opacity: 0; transition: opacity .1s; align-items: center; }
.note-card:hover .note-actions { opacity: 1; }
.note-title { font-size: 14px; font-weight: 600; color: var(--text); line-height: 1.4; display: flex; align-items: center; gap: 6px; }
.note-content { font-size: 13px; color: var(--text-secondary); line-height: 1.6; }
.note-footer { display: flex; align-items: flex-end; justify-content: space-between; margin-top: auto; }
.note-kw-wrap { display: flex; flex-wrap: wrap; gap: 4px; }
.kw-tag { font-size: 11px; background: var(--accent-light); color: var(--accent); padding: 1px 6px; border-radius: 3px; font-weight: 500; }
.note-date { font-size: 11px; color: var(--text-tertiary); white-space: nowrap; }
.source-tag { font-size: 11px; background: var(--accent-soft); color: var(--accent); padding: 0 5px; border-radius: 3px; font-weight: 500; }

.pagination { display: flex; align-items: center; justify-content: center; gap: 12px; margin-top: 20px; }

/* Modal */
.modal-overlay { position: fixed; inset: 0; background: rgba(0,0,0,.3); display: flex; align-items: center; justify-content: center; z-index: 1000; padding: 20px; }
.modal { background: var(--surface); border-radius: 16px; width: 100%; max-width: 520px; box-shadow: var(--shadow-lg); border: 1px solid var(--border); overflow: hidden; }
.modal--sm { max-width: 380px; }
.modal--detail { max-width: 680px; }
.modal--import { max-width: 500px; }
.modal-header { display: flex; align-items: center; justify-content: space-between; padding: 16px 20px; border-bottom: 1px solid var(--border); }
.modal-header h3 { font-size: 15px; font-weight: 600; }
.modal-close { background: none; border: none; cursor: pointer; color: var(--text-tertiary); padding: 4px; border-radius: 4px; display: flex; transition: all .1s; }
.modal-close:hover { background: var(--accent-light); color: var(--text); }
.close-svg { width: 16px; height: 16px; }
.modal-body { padding: 20px; }
.modal-footer { padding: 14px 20px; border-top: 1px solid var(--border); display: flex; justify-content: flex-end; gap: 8px; }
.form-group { display: flex; flex-direction: column; gap: 5px; margin-bottom: 12px; }
.form-group label { font-size: 12px; font-weight: 600; color: var(--text-secondary); }
.form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.required { color: var(--danger); }

.detail-meta { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
.detail-content { font-size: 14px; line-height: 1.8; word-break: break-word; background: var(--bg); border-radius: 8px; padding: 14px; max-height: 360px; overflow-y: auto; }
.detail-content :deep(h1), .detail-content :deep(h2), .detail-content :deep(h3),
.detail-content :deep(h4), .detail-content :deep(h5), .detail-content :deep(h6) {
  margin: 14px 0 6px;
  font-weight: 600;
  color: var(--text);
  line-height: 1.3;
}
.detail-content :deep(h3) { font-size: 15px; }
.detail-content :deep(h4) { font-size: 14px; }
.detail-content :deep(h5) { font-size: 13px; }
.detail-content :deep(p) { margin: 0 0 8px; }
.detail-content :deep(ul), .detail-content :deep(ol) { margin: 4px 0 10px; padding-left: 20px; }
.detail-content :deep(li) { margin-bottom: 3px; }
.detail-content :deep(strong) { font-weight: 600; color: var(--accent); }
.detail-content :deep(code) {
  background: var(--accent-light);
  padding: 1px 5px;
  border-radius: 4px;
  font-size: 13px;
  font-family: 'SF Mono', 'Fira Code', monospace;
}
.detail-content :deep(pre) {
  background: var(--accent-light);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 14px;
  overflow-x: auto;
  font-size: 13px;
  margin: 8px 0;
}
.detail-content :deep(pre code) {
  background: none;
  padding: 0;
}
.detail-keywords { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 10px; }
.detail-structure { margin-top: 14px; }
.struct-section { background: var(--bg); border: 1px solid var(--border); border-radius: 8px; padding: 10px 14px; margin-bottom: 8px; }
.struct-section h4 { font-size: 12px; margin-bottom: 6px; color: var(--text-secondary); }
.struct-section ul { margin: 0; padding-left: 18px; font-size: 13px; line-height: 1.6; }
.struct-section code { background: var(--accent-light); padding: 1px 5px; border-radius: 3px; font-size: 11px; }

/* Import */
.import-tabs { display: flex; gap: 0; margin-bottom: 16px; border-bottom: 2px solid var(--border); }
.import-tab { flex: 1; padding: 9px; border: none; background: none; font-size: 13px; font-weight: 500; color: var(--text-secondary); cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -2px; transition: all .1s; }
.import-tab.active { color: var(--text); border-bottom-color: var(--accent); }
.import-content { min-height: 100px; }
.upload-zone { border: 2px dashed var(--border); border-radius: 10px; padding: 28px 16px; text-align: center; cursor: pointer; transition: all .12s; }
.upload-zone:hover, .upload-zone.dragover { border-color: var(--accent); background: var(--accent-light); }
.upload-text { font-size: 14px; color: var(--text); font-weight: 500; margin-bottom: 4px; }
.upload-hint { font-size: 12px; color: var(--text-tertiary); }
.import-file-info { display: flex; align-items: center; gap: 8px; margin-top: 10px; padding: 8px 12px; background: var(--success-bg); border: 1px solid #bbf7d0; border-radius: 6px; font-size: 12px; }
.file-name { flex: 1; font-weight: 500; }
.file-size { color: var(--text-tertiary); font-size: 11px; }
.btn-text { background: none; border: none; cursor: pointer; color: var(--text-secondary); font-size: 12px; }

/* Export */
.export-dropdown { position: relative; }
.export-menu { position: absolute; top: 100%; right: 0; margin-top: 4px; background: var(--surface); border: 1px solid var(--border); border-radius: 8px; box-shadow: var(--shadow-lg); z-index: 10; min-width: 150px; overflow: hidden; }
.export-menu button { display: block; width: 100%; padding: 9px 14px; border: none; background: none; text-align: left; font-size: 13px; cursor: pointer; transition: background .08s; color: var(--text); }
.export-menu button:hover { background: var(--bg); }
</style>
