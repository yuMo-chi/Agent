<template>
  <div class="wrongbook-page">
    <!-- Action bar -->
    <div class="action-bar" v-if="mode === 'view'">
      <div class="action-cards">
        <div class="action-card" @click="startReview">
          <div class="ac-body">
            <div class="ac-title">间隔复习</div>
            <div class="ac-desc">今日待复习 <strong>{{ reviewDueCount }}</strong> 道</div>
          </div>
          <span class="ac-arrow">→</span>
        </div>
        <div class="action-card" @click="startRedo" v-if="wrongs.length > 0">
          <div class="ac-body">
            <div class="ac-title">重做全部</div>
            <div class="ac-desc">共 <strong>{{ wrongs.length }}</strong> 道错题</div>
          </div>
          <span class="ac-arrow">→</span>
        </div>
      </div>
    </div>

    <!-- Quiz / Review interface -->
    <div v-if="mode === 'redo' || mode === 'review'" class="quiz-section">
      <div class="quiz-header">
        <button class="btn btn-sm" @click="exitQuiz">← 返回</button>
        <div class="quiz-progress">
          {{ mode === 'review' ? '间隔复习' : '错题重做' }}
          <span v-if="quizResult === null"> — 第 {{ currentIdx + 1 }} / {{ quizQuestions.length }} 题</span>
        </div>
      </div>

      <!-- Answering -->
      <div v-if="quizResult === null && quizQuestions.length > 0" class="quiz-card">
        <div class="qc-header">
          <span class="qc-num">第 {{ currentIdx + 1 }} 题</span>
          <span v-if="quizQuestions[currentIdx].category" class="qc-cat">{{ quizQuestions[currentIdx].category }}</span>
          <span class="qc-stage" v-if="quizQuestions[currentIdx].review_stage !== undefined">复习 {{ quizQuestions[currentIdx].review_stage + 1 }} 次</span>
        </div>
        <div class="qc-question">{{ quizQuestions[currentIdx].question }}</div>
        <div class="qc-options">
          <div v-for="(opt, oi) in quizQuestions[currentIdx].options" :key="oi" :class="['qc-option', { selected: selectedAnswer === oi }]" @click="selectedAnswer = oi">
            <span class="qc-letter">{{ ['A','B','C','D'][oi] }}</span>
            <span>{{ opt }}</span>
          </div>
        </div>
        <div class="qc-actions">
          <button v-if="currentIdx > 0" class="btn" @click="currentIdx--; selectedAnswer = null">上一题</button>
          <button class="btn btn-primary" :disabled="selectedAnswer === null" @click="currentIdx < quizQuestions.length - 1 ? nextQuestion() : submitQuiz()">
            {{ currentIdx < quizQuestions.length - 1 ? '下一题 →' : '提交答卷' }}
          </button>
        </div>
        <div class="qc-pager">
          <span v-for="(_, i) in quizQuestions" :key="i" :class="['page-dot', { done: userAnswers[i] !== null && userAnswers[i] !== undefined, current: i === currentIdx }]" @click="currentIdx = i">{{ i + 1 }}</span>
        </div>
      </div>

      <!-- Result -->
      <div v-if="quizResult !== null" class="quiz-result">
        <div class="result-summary">
          <div class="result-score">
            <span class="score-num">{{ quizResult.correct }}</span>
            <span class="score-div">/</span>
            <span class="score-total">{{ quizResult.total }}</span>
          </div>
          <div class="result-msg">{{ quizResult.correct === quizResult.total ? '全部正确' : quizResult.correct >= quizResult.total * 0.7 ? '表现不错' : '继续加油' }}</div>
        </div>
        <div class="result-detail" v-for="(q, qi) in quizQuestions" :key="qi">
          <div class="rd-question">
            <span :class="['rd-badge', q.correct_index === userAnswers[qi] ? 'badge-ok' : 'badge-err']">{{ q.correct_index === userAnswers[qi] ? '✓' : '✗' }}</span>
            {{ q.question }}
          </div>
          <div class="rd-options">
            <div v-for="(opt, oi) in q.options" :key="oi" :class="['rd-opt', { 'rd-correct': oi === q.correct_index, 'rd-wrong': oi === userAnswers[qi] && oi !== q.correct_index }]">
              {{ ['A','B','C','D'][oi] }}. {{ opt }}
            </div>
          </div>
          <div class="rd-explanation" v-if="q.explanation">解析：{{ q.explanation }}</div>
        </div>
        <div class="result-actions">
          <button class="btn btn-primary" @click="exitQuiz">返回错题本</button>
        </div>
      </div>
    </div>

    <!-- Wrong question list -->
    <template v-if="mode === 'view'">
      <div class="toolbar">
        <div class="page-header" style="margin:0">
          <div class="page-title">错题本 <span>共 {{ wrongs.length }} 道错题</span></div>
          <div class="toolbar-actions">
            <button v-if="wrongs.length > 0" class="btn btn-primary btn-sm" @click="startRedo">重做全部</button>
            <button v-if="reviewDueCount > 0" class="btn btn-warning btn-sm" @click="startReview">今日复习 ({{ reviewDueCount }})</button>
            <button v-if="wrongs.length > 0" class="btn btn-sm btn-danger" @click="showClearConfirm = true">清空全部</button>
          </div>
        </div>
      </div>

      <div v-if="loading" class="loading-wrap"><div class="spinner"></div><p>加载中...</p></div>
      <div v-else-if="wrongs.length === 0" class="empty-state">
        <p>还没有错题，去做一套题目吧</p>
        <button class="btn btn-primary" style="margin-top:14px" @click="$router.push('/quiz')">去出题</button>
      </div>
      <div v-else class="wrongs-list">
        <div v-for="(w, wi) in wrongs" :key="w.id" class="wrong-card">
          <div class="wrong-header">
            <span class="wrong-idx">#{{ wrongs.length - wi }}</span>
            <span class="wrong-date">{{ formatDate(w.created_at) }}</span>
            <span v-if="w.note_title" class="wrong-source">{{ w.note_title }}</span>
            <span v-if="w.next_review_at" class="wrong-review" :class="{ due: isDue(w.next_review_at) }">
              {{ isDue(w.next_review_at) ? '待复习' : '下次复习 ' + formatReviewDate(w.next_review_at) }}
            </span>
            <button class="btn-text" @click="confirmDelete(w)" title="删除">删除</button>
          </div>
          <div class="wrong-question">{{ w.question }}</div>
          <div class="wrong-options">
            <div v-for="(opt, oi) in parsedOptions(w.options)" :key="oi" :class="['wrong-option', { correct: oi === w.correct_index, user: oi === w.user_index && oi !== w.correct_index, dim: oi !== w.correct_index && oi !== w.user_index }]">
              <span class="opt-letter">{{ ['A','B','C','D'][oi] }}</span>
              <span>{{ opt }}</span>
              <span v-if="oi === w.correct_index" class="opt-tag correct-tag">✓</span>
              <span v-if="oi === w.user_index && oi !== w.correct_index" class="opt-tag wrong-tag">✗</span>
            </div>
          </div>
          <div v-if="w.explanation" class="wrong-explanation">解析：{{ w.explanation }}</div>
        </div>
      </div>
    </template>

    <!-- Delete confirm -->
    <div v-if="deletingItem" class="modal-overlay" @click.self="deletingItem = null">
      <div class="modal modal--sm">
        <div class="modal-header"><h3>确认删除</h3></div>
        <div class="modal-body"><p>确定要删除这道错题吗？</p></div>
        <div class="modal-footer">
          <button class="btn" @click="deletingItem = null">取消</button>
          <button class="btn btn-danger" :disabled="deleting" @click="deleteWrong">{{ deleting ? '删除中...' : '确认删除' }}</button>
        </div>
      </div>
    </div>

    <!-- Clear confirm -->
    <div v-if="showClearConfirm" class="modal-overlay" @click.self="showClearConfirm = false">
      <div class="modal modal--sm">
        <div class="modal-header"><h3>确认清空</h3></div>
        <div class="modal-body"><p>确定要清空所有 <strong>{{ wrongs.length }}</strong> 道错题吗？此操作不可恢复。</p></div>
        <div class="modal-footer">
          <button class="btn" @click="showClearConfirm = false">取消</button>
          <button class="btn btn-danger" :disabled="clearing" @click="clearAll">{{ clearing ? '清空中...' : '确认清空' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onActivated } from 'vue'
import { wrongBookApi, quizApi, reviewApi } from '@/api'

const emit = defineEmits(['notes-changed'])

const mode = ref('view'); const wrongs = ref([]); const loading = ref(false)
const deletingItem = ref(null); const deleting = ref(false)
const showClearConfirm = ref(false); const clearing = ref(false); const reviewDueCount = ref(0)

const quizQuestions = ref([]); const currentIdx = ref(0); const selectedAnswer = ref(null)
const userAnswers = ref({}); const quizResult = ref(null)

function parsedOptions(o) { if (Array.isArray(o)) return o; if (typeof o === 'string') { try { return JSON.parse(o) } catch { return [] } }; return [] }
function formatDate(d) { if (!d) return ''; const dt = new Date(d); return `${dt.getMonth() + 1}/${dt.getDate()} ${String(dt.getHours()).padStart(2,'0')}:${String(dt.getMinutes()).padStart(2,'0')}` }
function formatReviewDate(d) { if (!d) return ''; const dt = new Date(d); const diffH = Math.round((dt - new Date()) / 3600000); if (diffH <= 0) return '今天'; if (diffH < 24) return `${diffH}小时后`; return `${Math.round(diffH / 24)}天后` }
function isDue(d) { if (!d) return false; const dt = new Date(d); dt.setHours(23, 59, 59, 999); return dt <= new Date() }

async function fetchWrongs() { loading.value = true; try { wrongs.value = await wrongBookApi.list(); try { const due = await reviewApi.getDue(); reviewDueCount.value = due.total } catch { reviewDueCount.value = 0 } } finally { loading.value = false } }
function confirmDelete(w) { deletingItem.value = w }
async function deleteWrong() { deleting.value = true; try { await wrongBookApi.remove(deletingItem.value.id); deletingItem.value = null; await fetchWrongs(); emit('notes-changed') } finally { deleting.value = false } }
async function clearAll() { clearing.value = true; try { await wrongBookApi.clear(); showClearConfirm.value = false; await fetchWrongs(); emit('notes-changed') } finally { clearing.value = false } }

async function startRedo() { loading.value = true; try { const data = await quizApi.redo({ shuffle: true }); if (!data.questions || data.questions.length === 0) return; initQuiz(data.questions, 'redo') } catch (e) { alert('加载失败：' + (e.message || '请稍后再试')) } finally { loading.value = false } }
async function startReview() { loading.value = true; try { const data = await reviewApi.getDue(); if (!data.questions || data.questions.length === 0) { alert('没有待复习的题目'); return }; initQuiz(data.questions, 'review') } catch (e) { alert('加载失败：' + (e.message || '请稍后再试')) } finally { loading.value = false } }

function initQuiz(questions, m) { quizQuestions.value = questions; currentIdx.value = 0; selectedAnswer.value = null; userAnswers.value = {}; quizResult.value = null; mode.value = m }
function nextQuestion() { userAnswers.value[currentIdx.value] = selectedAnswer.value; currentIdx.value++; selectedAnswer.value = null }

async function submitQuiz() {
  userAnswers.value[currentIdx.value] = selectedAnswer.value
  let correct = 0
  for (let i = 0; i < quizQuestions.value.length; i++) { if (userAnswers.value[i] === quizQuestions.value[i].correct_index) correct++ }
  quizResult.value = { correct, total: quizQuestions.value.length }

  if (mode.value === 'review') {
    for (let i = 0; i < quizQuestions.value.length; i++) { const q = quizQuestions.value[i]; const isCorrect = userAnswers.value[i] === q.correct_index; try { await reviewApi.submit(q.id, isCorrect) } catch { } }
  } else {
    for (let i = 0; i < quizQuestions.value.length; i++) { const q = quizQuestions.value[i]; const isCorrect = userAnswers.value[i] === q.correct_index; try { await reviewApi.submit(q.id, isCorrect) } catch { } }
  }
}

function exitQuiz() { mode.value = 'view'; quizQuestions.value = []; quizResult.value = null; userAnswers.value = {}; fetchWrongs(); emit('notes-changed') }

onMounted(fetchWrongs); onActivated(fetchWrongs)
</script>

<style scoped>
.wrongbook-page { padding: 24px; min-height: 100vh; }
.toolbar { background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 18px 20px; margin-bottom: 16px; }
.toolbar-actions { display: flex; gap: 6px; flex-wrap: wrap; }

/* Action cards */
.action-bar { margin-bottom: 16px; }
.action-cards { display: flex; gap: 10px; flex-wrap: wrap; }
.action-card { flex: 1; min-width: 200px; display: flex; align-items: center; gap: 12px; background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 16px 18px; cursor: pointer; transition: all .1s; }
.action-card:hover { border-color: var(--accent-soft); box-shadow: var(--shadow-md); background: var(--accent-light); }
.ac-body { flex: 1; }
.ac-title { font-size: 14px; font-weight: 600; }
.ac-desc { font-size: 12px; color: var(--text-tertiary); margin-top: 2px; }
.ac-desc strong { color: var(--text); }
.ac-arrow { font-size: 18px; color: var(--text-tertiary); }

/* Quiz */
.quiz-section { max-width: 680px; margin: 0 auto; }
.quiz-header { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 12px 16px; }
.quiz-progress { flex: 1; font-weight: 500; font-size: 13px; }

.quiz-card { background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 24px; }
.qc-header { display: flex; align-items: center; gap: 8px; margin-bottom: 18px; }
.qc-num { font-size: 12px; font-weight: 600; color: var(--text); background: var(--accent-light); padding: 2px 9px; border-radius: 12px; }
.qc-cat { font-size: 11px; color: var(--text-tertiary); }
.qc-stage { font-size: 10px; color: var(--warning); border: 1px solid var(--border); padding: 1px 7px; border-radius: 8px; }
.qc-question { font-size: 15px; font-weight: 600; line-height: 1.7; margin-bottom: 18px; }

.qc-options { display: flex; flex-direction: column; gap: 8px; }
.qc-option { display: flex; align-items: center; gap: 8px; padding: 10px 14px; border-radius: 8px; border: 1px solid var(--border); cursor: pointer; transition: all .1s; font-size: 14px; }
.qc-option:hover { border-color: var(--accent-soft); background: var(--accent-light); }
.qc-option.selected { border-color: var(--accent); background: var(--accent-light); }
.qc-letter { width: 28px; height: 28px; border-radius: 50%; background: var(--accent-light); display: flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 600; flex-shrink: 0; color: var(--text-secondary); }
.selected .qc-letter { background: var(--accent); color: var(--text-inverse); }

.qc-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 20px; }
.qc-pager { display: flex; gap: 5px; margin-top: 16px; flex-wrap: wrap; }
.page-dot { width: 26px; height: 26px; border-radius: 50%; background: var(--accent-light); display: flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 500; cursor: pointer; transition: all .1s; color: var(--text-tertiary); }
.page-dot.done { background: var(--border); color: var(--text); }
.page-dot.current { background: var(--accent); color: var(--text-inverse); }

/* Result */
.quiz-result { max-width: 680px; margin: 0 auto; }
.result-summary { background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 24px; text-align: center; margin-bottom: 16px; }
.result-score { font-size: 42px; font-weight: 700; line-height: 1; }
.score-num { color: var(--success); }
.score-div { color: var(--text-tertiary); }
.score-total { color: var(--text); }
.result-msg { margin-top: 8px; font-size: 16px; font-weight: 500; }
.result-detail { background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 18px; margin-bottom: 10px; }
.rd-question { font-size: 14px; font-weight: 600; display: flex; align-items: flex-start; gap: 8px; margin-bottom: 10px; }
.rd-badge { font-size: 14px; flex-shrink: 0; margin-top: 1px; }
.badge-ok { color: var(--success); }
.badge-err { color: var(--danger); }
.rd-options { display: flex; flex-direction: column; gap: 3px; margin-bottom: 8px; }
.rd-opt { font-size: 12px; padding: 5px 8px; border-radius: 5px; }
.rd-correct { background: var(--success-bg); color: var(--success); font-weight: 500; }
.rd-wrong { background: var(--danger-bg); color: var(--danger); }
.rd-explanation { font-size: 12px; color: var(--text-secondary); background: var(--bg); padding: 8px 10px; border-radius: 6px; }
.result-actions { text-align: center; margin-top: 20px; }

/* Wrong list */
.wrongs-list { display: flex; flex-direction: column; gap: 12px; }
.wrong-card { background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 18px; }
.wrong-header { display: flex; align-items: center; gap: 8px; margin-bottom: 10px; font-size: 11px; color: var(--text-tertiary); flex-wrap: wrap; }
.wrong-idx { font-weight: 600; color: var(--danger); }
.wrong-date { margin-right: auto; }
.wrong-source { color: var(--text-secondary); font-weight: 500; }
.wrong-review { font-size: 10px; padding: 1px 7px; border-radius: 8px; background: var(--accent-light); color: var(--text-tertiary); }
.wrong-review.due { background: var(--warning-bg); color: var(--warning); font-weight: 500; }
.btn-text { background: none; border: none; cursor: pointer; color: var(--text-tertiary); font-size: 12px; }
.btn-text:hover { color: var(--danger); }

.wrong-question { font-size: 14px; font-weight: 600; line-height: 1.6; margin-bottom: 10px; color: var(--text); }
.wrong-options { display: flex; flex-direction: column; gap: 4px; }
.wrong-option { display: flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: 6px; font-size: 12px; border: 1px solid var(--border); }
.wrong-option.correct { border-color: #bbf7d0; background: var(--success-bg); }
.wrong-option.user { border-color: #fecaca; background: var(--danger-bg); }
.wrong-option.dim { opacity: .4; }
.opt-letter { width: 22px; height: 22px; border-radius: 50%; background: var(--accent-light); display: flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 600; flex-shrink: 0; color: var(--text-tertiary); }
.correct .opt-letter { background: var(--success); color: #fff; }
.user .opt-letter { background: var(--danger); color: #fff; }
.opt-tag { font-size: 10px; font-weight: 500; margin-left: auto; flex-shrink: 0; }
.correct-tag { color: var(--success); }
.wrong-tag { color: var(--danger); }
.wrong-explanation { margin-top: 10px; padding: 8px 12px; background: var(--bg); border: 1px solid var(--border); border-radius: 6px; font-size: 12px; line-height: 1.6; }

/* Modal */
.modal-overlay { position: fixed; inset: 0; background: rgba(0,0,0,.3); display: flex; align-items: center; justify-content: center; z-index: 1000; padding: 20px; }
.modal { background: var(--surface); border-radius: 16px; width: 100%; max-width: 380px; box-shadow: var(--shadow-lg); border: 1px solid var(--border); }
.modal--sm { max-width: 340px; }
.modal-header { display: flex; align-items: center; justify-content: space-between; padding: 16px 20px; border-bottom: 1px solid var(--border); }
.modal-header h3 { font-size: 15px; font-weight: 600; }
.modal-body { padding: 20px; font-size: 14px; }
.modal-footer { padding: 14px 20px; border-top: 1px solid var(--border); display: flex; justify-content: flex-end; gap: 8px; }

.btn-warning { background: var(--warning-bg); color: var(--warning); border-color: var(--warning-bg); }
.btn-warning:hover { background: #fef3c7; }
</style>
