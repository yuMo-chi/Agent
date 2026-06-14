<template>
  <div class="quiz-page">
    <div class="page-header">
      <div class="page-title">智能出题</div>
      <div class="quiz-steps">
        <span :class="{ active: step === 'select' }">选择笔记</span>
        <span class="step-arrow">→</span>
        <span :class="{ active: step === 'quiz' }">答题</span>
        <span class="step-arrow">→</span>
        <span :class="{ active: step === 'review' }">查看结果</span>
        <span class="step-arrow">→</span>
        <span :class="{ active: step === 'report' }">学习报告</span>
      </div>
    </div>

    <!-- ═══════════════════════ Step 1: Select ═══════════════════════ -->
    <div v-if="step === 'select'">
      <div class="toolbar">
        <div class="toolbar-top">
          <span class="toolbar-hint">选择要出题的笔记（至少选 1 条）</span>
          <div class="toolbar-actions">
            <span class="select-count">{{ selectedIds.length }} 条已选</span>
            <select v-model="questionNum" class="select" style="width:auto;min-width:90px">
              <option :value="3">3 道题</option>
              <option :value="5">5 道题</option>
              <option :value="8">8 道题</option>
              <option :value="10">10 道题</option>
              <option :value="15">15 道题</option>
            </select>
            <select v-model="questionType" class="select" style="width:auto;min-width:100px">
              <option value="choice">选择题</option>
              <option value="judge">判断题</option>
              <option value="mixed">混合题型</option>
            </select>
            <button class="btn btn-primary" :disabled="selectedIds.length === 0 || generating" @click="generateQuiz">
              {{ generating ? '生成中...' : '生成题目' }}
            </button>
          </div>
        </div>
        <div class="toolbar-mid">
          <div class="teach-mode-group">
            <span class="teach-mode-label">讲解模式：</span>
            <label v-for="tm in teachModes" :key="tm.value" :class="['teach-radio', { active: teachMode === tm.value }]">
              <input type="radio" :value="tm.value" v-model="teachMode" />
              {{ tm.label }}
            </label>
          </div>
        </div>
        <div class="filters">
          <input v-model="keyword" class="input" style="max-width:180px" placeholder="搜索笔记" @input="onSearch" />
          <select v-model="filterCategory" class="select" style="max-width:120px" @change="fetchNotes">
            <option value="">全部分类</option>
            <option v-for="c in categories" :key="c">{{ c }}</option>
          </select>
          <button class="btn btn-sm" @click="selectAll">全选</button>
          <button class="btn btn-sm" @click="deselectAll">取消全选</button>
        </div>
      </div>

      <div v-if="loading" class="loading-wrap"><div class="spinner"></div><p>加载笔记...</p></div>
      <div v-else-if="notes.length === 0" class="empty-state"><p>还没有笔记，先去记录一些吧</p></div>
      <div v-else class="notes-select-grid">
        <div v-for="note in notes" :key="note.id" :class="['note-select-card', { selected: selectedIds.includes(note.id) }]" @click="toggleSelect(note.id)">
          <div class="select-check">{{ selectedIds.includes(note.id) ? '✓' : '○' }}</div>
          <div class="select-card-body">
            <div class="select-card-title">{{ note.title }} <span class="badge badge-category">{{ note.category }}</span></div>
            <div class="select-card-preview">{{ truncate(note.content, 80) }}</div>
          </div>
        </div>
      </div>
      <div v-if="totalPages > 1" class="pagination">
        <button class="btn btn-sm" :disabled="page <= 1" @click="page--; fetchNotes()">上一页</button>
        <span>{{ page }} / {{ totalPages }}</span>
        <button class="btn btn-sm" :disabled="page >= totalPages" @click="page++; fetchNotes()">下一页</button>
      </div>
    </div>

    <!-- ═══════════════════════ Step 2: Quiz ═══════════════════════ -->
    <div v-if="step === 'quiz'">
      <div class="quiz-progress">
        <div class="quiz-progress-text">第 {{ currentQ + 1 }} / {{ questions.length }} 题</div>
        <div class="quiz-progress-bar"><div class="quiz-progress-fill" :style="{ width: ((currentQ + 1) / questions.length * 100) + '%' }"></div></div>
      </div>

      <!-- 主问题 -->
      <div class="question-card">
        <div class="question-meta">
          <span class="question-number">题目 {{ currentQ + 1 }}</span>
          <span class="question-tags">
            <span v-for="t in getQuestionTags(currentQ)" :key="t" class="tag-chip">{{ t }}</span>
            <span :class="['diff-chip', questions[currentQ].difficulty || 'basic']">{{ diffLabel(questions[currentQ].difficulty) }}</span>
          </span>
        </div>
        <div class="question-text">{{ questions[currentQ].question }}</div>

        <!-- 选择题选项 -->
        <div v-if="qType(currentQ) === 'choice'" class="options-list">
          <div v-for="(opt, oi) in questions[currentQ].options" :key="oi"
            :class="['option-item', {
              selected: userAnswers[currentQ] === oi,
              'is-correct': feedbackState[currentQ]?.shown && oi === questions[currentQ].correct_index,
              'is-wrong': feedbackState[currentQ]?.shown && userAnswers[currentQ] === oi && oi !== questions[currentQ].correct_index,
              dimmed: feedbackState[currentQ]?.shown && oi !== questions[currentQ].correct_index && oi !== userAnswers[currentQ]
            }]"
            @click="selectOption(currentQ, oi)">
            <span class="option-letter">{{ ['A','B','C','D'][oi] }}</span>
            <span class="option-text">{{ opt }}</span>
          </div>
        </div>

        <!-- 判断题选项 -->
        <div v-else-if="qType(currentQ) === 'judge'" class="judge-options">
          <button
            :class="['judge-btn', {
              selected: userAnswers[currentQ] === 0,
              'is-correct': feedbackState[currentQ]?.shown && 0 === questions[currentQ].correct_index,
              'is-wrong': feedbackState[currentQ]?.shown && userAnswers[currentQ] === 0 && 0 !== questions[currentQ].correct_index
            }]"
            @click="selectOption(currentQ, 0)" :disabled="feedbackState[currentQ]?.shown">
            <span class="judge-icon">✓</span> 对
          </button>
          <button
            :class="['judge-btn', {
              selected: userAnswers[currentQ] === 1,
              'is-correct': feedbackState[currentQ]?.shown && 1 === questions[currentQ].correct_index,
              'is-wrong': feedbackState[currentQ]?.shown && userAnswers[currentQ] === 1 && 1 !== questions[currentQ].correct_index
            }]"
            @click="selectOption(currentQ, 1)" :disabled="feedbackState[currentQ]?.shown">
            <span class="judge-icon">✗</span> 错
          </button>
        </div>

        <!-- 填空题输入 -->
        <div v-else-if="qType(currentQ) === 'fill'" class="fill-input-area">
          <input
            v-model="fillInputs[currentQ]"
            class="input fill-answer-input"
            :class="{ 'fill-correct': feedbackState[currentQ]?.shown && feedbackState[currentQ]?.correct, 'fill-wrong': feedbackState[currentQ]?.shown && !feedbackState[currentQ]?.correct }"
            :placeholder="feedbackState[currentQ]?.shown ? '' : '请输入你的答案...'"
            :disabled="feedbackState[currentQ]?.shown"
            @keyup.enter="submitFillAnswer(currentQ)" />
          <button v-if="!feedbackState[currentQ]?.shown" class="btn btn-primary btn-sm" @click="submitFillAnswer(currentQ)" :disabled="!fillInputs[currentQ]?.trim()">
            确认答案
          </button>
          <div v-if="feedbackState[currentQ]?.shown && !feedbackState[currentQ]?.correct" class="fill-correct-answer">
            正确答案：<strong>{{ questions[currentQ].correct_index }}</strong>
          </div>
        </div>

        <!-- 即时反馈 -->
        <div v-if="feedbackState[currentQ]?.shown" :class="['feedback-banner', feedbackState[currentQ].correct ? 'correct' : 'wrong']">
          <div class="feedback-icon">{{ feedbackState[currentQ].correct ? '✓' : '✗' }}</div>
          <div class="feedback-text">{{ feedbackState[currentQ].hint }}</div>
        </div>

        <!-- 溯源按钮 -->
        <div v-if="feedbackState[currentQ]?.shown && getSourceChunks(currentQ).length > 0" class="source-link">
          <button class="btn btn-sm btn-outline" @click="openSourceChunk(currentQ)">
            📖 查看笔记原文
          </button>
        </div>
      </div>

      <!-- 延伸提问 -->
      <div v-if="extendActive && extendQuestion" class="extend-card">
        <div class="extend-header">
          <span class="extend-label">💡 延伸提问</span>
          <span class="extend-relate">{{ extendQuestion.relate_to }}</span>
        </div>
        <div class="extend-question-text">{{ extendQuestion.extend_question }}</div>
        <div v-if="!extendAnswered" class="extend-actions">
          <button class="btn btn-sm btn-primary" @click="showExtendHint = true">我来回答</button>
          <button class="btn btn-sm" @click="skipExtend">跳过</button>
        </div>
        <div v-if="showExtendHint && !extendAnswered" class="extend-hint-box">
          <div class="extend-hint-label">💬 提示：</div>
          <div class="extend-hint-text">{{ extendQuestion.hint }}</div>
          <textarea v-model="extendUserAnswer" class="input" rows="3" placeholder="输入你的回答..." style="width:100%;margin-top:8px"></textarea>
          <button class="btn btn-sm btn-primary" style="margin-top:6px" @click="submitExtendAnswer" :disabled="!extendUserAnswer.trim()">提交回答</button>
        </div>
        <div v-if="extendAnswered && extendFeedback" :class="['feedback-banner', extendFeedbackCorrect ? 'correct' : 'wrong']">
          <div class="feedback-icon">{{ extendFeedbackCorrect ? '✓' : '📝' }}</div>
          <div class="feedback-text">{{ extendFeedback }}</div>
        </div>
      </div>

      <div class="quiz-actions">
        <button class="btn" :disabled="currentQ === 0" @click="prevQuestion">上一题</button>
        <span class="quiz-nav-hint">
          {{ feedbackState[currentQ]?.shown ? (feedbackState[currentQ].correct ? '✅ 已作答' : '❌ 已作答') : '未作答' }}
        </span>
        <button v-if="currentQ < questions.length - 1" class="btn btn-primary" @click="nextQuestion" :disabled="!feedbackState[currentQ]?.shown">
          下一题
        </button>
        <button v-else class="btn btn-primary" @click="finishQuiz" :disabled="!feedbackState[currentQ]?.shown">
          提交答案
        </button>
      </div>
      <div class="quiz-quick-nav">
        <button v-for="(q, qi) in questions" :key="qi"
          :class="['quick-nav-btn', {
            answered: feedbackState[qi]?.shown,
            correct: feedbackState[qi]?.correct,
            wrong: feedbackState[qi]?.shown && !feedbackState[qi].correct,
            current: qi === currentQ
          }]"
          @click="goToQuestion(qi)">
          {{ qi + 1 }}
        </button>
      </div>
    </div>

    <!-- ═══════════════════════ Step 3: Review ═══════════════════════ -->
    <div v-if="step === 'review'">
      <div class="result-summary">
        <div class="result-chip" :class="scoreRatio >= 0.8 ? 'good' : scoreRatio >= 0.5 ? 'ok' : 'bad'">
          得分：{{ correctCount }} / {{ questions.length }}（{{ Math.round(scoreRatio * 100) }}%）
        </div>
        <div class="result-timer" v-if="quizTimer">⏱ 用时 {{ formatTime(quizTimer) }}</div>
        <span v-if="teachMode === 'deep'" class="deep-badge">📖 深度讲解</span>
      </div>
      <div class="result-list">
        <div v-for="(q, qi) in questions" :key="qi" :class="['result-item', { correct: isQuestionCorrect(qi), wrong: !isQuestionCorrect(qi) }]">
          <div class="result-header">
            <span class="result-status">{{ isQuestionCorrect(qi) ? '✓ 正确' : '✗ 错误' }}</span>
            <span class="result-idx">第 {{ qi + 1 }} 题 · {{ typeLabel(q.question_type) }}</span>
            <button v-if="!isQuestionCorrect(qi)" class="btn btn-sm" @click="addToWrongBook(qi)" :disabled="wrongAdded.includes(qi)">
              {{ wrongAdded.includes(qi) ? '已加入' : '加入错题本' }}
            </button>
            <button v-if="getSourceChunks(qi).length > 0" class="btn btn-sm btn-outline" @click="openSourceChunk(qi)">
              📖 笔记原文
            </button>
          </div>
          <div class="question-text" style="font-size:14px;margin-bottom:12px">{{ q.question }}</div>

          <!-- 选择题结果 -->
          <div v-if="qType(qi) === 'choice'" class="options-review">
            <div v-for="(opt, oi) in q.options" :key="oi" :class="['option-review', { 'is-correct': oi === q.correct_index, 'is-wrong': oi === userAnswers[qi] && oi !== q.correct_index, 'is-dimmed': oi !== q.correct_index && oi !== userAnswers[qi] }]">
              <span class="option-letter">{{ ['A','B','C','D'][oi] }}</span> {{ opt }}
              <span v-if="oi === q.correct_index" class="mark-tag correct-tag">✓</span>
              <span v-if="oi === userAnswers[qi] && oi !== q.correct_index" class="mark-tag wrong-tag">你的选择</span>
            </div>
          </div>

          <!-- 判断题结果 -->
          <div v-else-if="qType(qi) === 'judge'" class="options-review judge-review">
            <div :class="['option-review', { 'is-correct': 0 === q.correct_index, 'is-wrong': userAnswers[qi] === 0 && 0 !== q.correct_index }]">
              <span class="option-letter">✓</span> 对
              <span v-if="0 === q.correct_index" class="mark-tag correct-tag">✓</span>
              <span v-if="userAnswers[qi] === 0 && 0 !== q.correct_index" class="mark-tag wrong-tag">你的选择</span>
            </div>
            <div :class="['option-review', { 'is-correct': 1 === q.correct_index, 'is-wrong': userAnswers[qi] === 1 && 1 !== q.correct_index }]">
              <span class="option-letter">✗</span> 错
              <span v-if="1 === q.correct_index" class="mark-tag correct-tag">✓</span>
              <span v-if="userAnswers[qi] === 1 && 1 !== q.correct_index" class="mark-tag wrong-tag">你的选择</span>
            </div>
          </div>

          <!-- 填空题结果 -->
          <div v-else-if="qType(qi) === 'fill'" class="fill-review">
            <div class="fill-review-row">
              <span class="fill-review-label">你的答案：</span>
              <span :class="isQuestionCorrect(qi) ? 'fill-review-correct' : 'fill-review-wrong'">{{ userAnswers[qi] || '（未作答）' }}</span>
            </div>
            <div v-if="!isQuestionCorrect(qi)" class="fill-review-row">
              <span class="fill-review-label">正确答案：</span>
              <span class="fill-review-correct-answer">{{ q.correct_index }}</span>
            </div>
          </div>

          <!-- 分层解析 -->
          <div v-if="getExplanation(q)" class="layered-explanation">
            <div class="layer-item" v-if="getExplanation(q).answer">
              <div class="layer-header" @click="toggleLayer(qi, 'answer')">
                <span class="layer-icon">{{ openLayers[`${qi}_answer`] ? '▾' : '▸' }}</span>
                <span class="layer-label">📋 答案与判分</span>
              </div>
              <div class="layer-body" v-show="openLayers[`${qi}_answer`]">{{ getExplanation(q).answer }}</div>
            </div>
            <div class="layer-item" v-if="getExplanation(q).key_point">
              <div class="layer-header" @click="toggleLayer(qi, 'key_point')">
                <span class="layer-icon">{{ openLayers[`${qi}_key_point`] ? '▾' : '▸' }}</span>
                <span class="layer-label">🎯 考点定位</span>
              </div>
              <div class="layer-body" v-show="openLayers[`${qi}_key_point`]">{{ getExplanation(q).key_point }}</div>
            </div>
            <div class="layer-item" v-if="getExplanation(q).source_ref">
              <div class="layer-header" @click="toggleLayer(qi, 'source_ref')">
                <span class="layer-icon">{{ openLayers[`${qi}_source_ref`] ? '▾' : '▸' }}</span>
                <span class="layer-label">📖 笔记原文对照</span>
              </div>
              <div class="layer-body" v-show="openLayers[`${qi}_source_ref`]">
                <div class="source-ref-box" v-html="highlightedSource(getExplanation(q).source_ref)"></div>
              </div>
            </div>
            <div class="layer-item" v-if="getExplanation(q).plain_explain">
              <div class="layer-header" @click="toggleLayer(qi, 'plain_explain')">
                <span class="layer-icon">{{ openLayers[`${qi}_plain_explain`] ? '▾' : '▸' }}</span>
                <span class="layer-label">💬 通俗讲解</span>
              </div>
              <div class="layer-body" v-show="openLayers[`${qi}_plain_explain`]">{{ getExplanation(q).plain_explain }}</div>
            </div>
            <div class="layer-item" v-if="getExplanation(q).pitfall">
              <div class="layer-header" @click="toggleLayer(qi, 'pitfall')">
                <span class="layer-icon">{{ openLayers[`${qi}_pitfall`] ? '▾' : '▸' }}</span>
                <span class="layer-label">⚠️ 避坑提醒</span>
              </div>
              <div class="layer-body" v-show="openLayers[`${qi}_pitfall`]">{{ getExplanation(q).pitfall }}</div>
            </div>
            <div class="layer-item deep-extend-layer" v-if="getExplanation(q).extend_question">
              <div class="layer-header" @click="toggleLayer(qi, 'extend_question')">
                <span class="layer-icon">{{ openLayers[`${qi}_extend_question`] ? '▾' : '▸' }}</span>
                <span class="layer-label">🧠 延伸思考</span>
                <span class="deep-only-tag">深度讲解</span>
              </div>
              <div class="layer-body" v-show="openLayers[`${qi}_extend_question`]">
                <div class="extend-q-box">{{ getExplanation(q).extend_question }}</div>
              </div>
            </div>
          </div>

          <!-- 兜底：旧版 explanation 字符串 -->
          <div v-else-if="q.explanation && typeof q.explanation === 'string'" class="explanation-box"><strong>解析：</strong>{{ q.explanation }}</div>
        </div>
      </div>
      <div class="result-actions">
        <button class="btn" @click="resetQuiz">重新出题</button>
        <button class="btn" @click="addAllWrongToBook" :disabled="allWrongAdded">{{ allWrongAdded ? '已全部加入' : '加入所有错题' }}</button>
        <button class="btn btn-primary" @click="generateReport" :disabled="reportLoading">
          {{ reportLoading ? '生成中...' : '📊 生成学习报告' }}
        </button>
      </div>
    </div>

    <!-- ═══════════════════════ Step 4: Report ═══════════════════════ -->
    <div v-if="step === 'report' && reportData">
      <!-- 整体概览 -->
      <div class="report-section">
        <h3 class="report-section-title">📊 整体表现概览</h3>
        <div class="report-overview">
          <div class="overview-stat">
            <div class="overview-num" :class="reportData.overview.accuracy >= 80 ? 'good' : reportData.overview.accuracy >= 50 ? 'ok' : 'bad'">
              {{ Math.round(reportData.overview.accuracy) }}%
            </div>
            <div class="overview-label">正确率</div>
          </div>
          <div class="overview-stat">
            <div class="overview-num">{{ reportData.overview.total_questions }}</div>
            <div class="overview-label">总题数</div>
          </div>
          <div class="overview-stat">
            <div class="overview-num">{{ formatTime(reportData.overview.total_time_seconds) }}</div>
            <div class="overview-label">总耗时</div>
          </div>
        </div>
        <div v-if="reportData.overview.by_type && Object.keys(reportData.overview.by_type).length" class="report-by-type">
          <span v-for="(stats, type) in reportData.overview.by_type" :key="type" class="type-stat">
            {{ typeLabel(type) }}：{{ stats.correct }}/{{ stats.total }}
          </span>
        </div>
      </div>

      <!-- 雷达图 -->
      <div class="report-section" v-if="reportData.radar && reportData.radar.length > 0">
        <h3 class="report-section-title">🎯 知识点掌握度</h3>
        <div class="radar-wrap">
          <svg :viewBox="`0 0 ${radarSize} ${radarSize}`" class="radar-svg">
            <!-- 同心圆网格 -->
            <circle v-for="r in 5" :key="r" :cx="radarSize/2" :cy="radarSize/2" :r="radarRadius * r / 5"
              fill="none" stroke="var(--border)" stroke-width="0.5" />
            <line v-for="r in 5" :key="'l'+r" :x1="radarSize/2" :y1="radarSize/2-radarRadius*r/5"
              :x2="radarSize/2" :y2="radarSize/2+radarRadius*r/5" stroke="var(--border)" stroke-width="0.3" />
            <!-- 轴 -->
            <line v-for="(d, di) in reportData.radar" :key="'a'+di"
              :x1="radarSize/2" :y1="radarSize/2"
              :x2="radarSize/2 + radarRadius * Math.cos(radarAngle(di) - Math.PI/2)"
              :y2="radarSize/2 + radarRadius * Math.sin(radarAngle(di) - Math.PI/2)"
              stroke="var(--border)" stroke-width="0.8" />
            <!-- 数据多边形 -->
            <polygon :points="radarPoints" fill="var(--accent)" fill-opacity="0.15"
              stroke="var(--accent)" stroke-width="1.5" />
            <!-- 数据点 + 标签 -->
            <g v-for="(d, di) in reportData.radar" :key="'dp'+di">
              <circle :cx="radarSize/2 + radarRadius * d.mastery / 100 * Math.cos(radarAngle(di) - Math.PI/2)"
                :cy="radarSize/2 + radarRadius * d.mastery / 100 * Math.sin(radarAngle(di) - Math.PI/2)"
                r="4" fill="var(--accent)" stroke="#fff" stroke-width="1" />
              <text :x="radarSize/2 + (radarRadius + 30) * Math.cos(radarAngle(di) - Math.PI/2)"
                :y="radarSize/2 + (radarRadius + 30) * Math.sin(radarAngle(di) - Math.PI/2) + 5"
                text-anchor="middle" font-size="11" fill="var(--text-secondary)">{{ d.tag }}</text>
            </g>
          </svg>
        </div>
      </div>

      <!-- 错题汇总 -->
      <div class="report-section" v-if="reportData.wrong_detail && reportData.wrong_detail.length > 0">
        <h3 class="report-section-title">❌ 错题与薄弱点汇总</h3>
        <div class="wrong-summary-list">
          <div v-for="w in reportData.wrong_detail" :key="w.question" class="wrong-summary-item">
            <span class="wrong-q-text">{{ truncate(w.question, 60) }}</span>
            <span class="wrong-tags">
              <span v-for="t in w.tags" :key="t" class="tag-chip">{{ t }}</span>
              <span class="err-reason">{{ w.error_reason }}</span>
            </span>
          </div>
        </div>
      </div>

      <!-- 学习建议 -->
      <div class="report-section" v-if="reportData.suggestions">
        <h3 class="report-section-title">💡 个性化学习建议</h3>
        <div v-for="(sug, si) in reportData.suggestions" :key="si" class="suggestion-card">
          <div class="sug-type-label">{{ sugLabel(sug.type) }}</div>
          <div class="sug-title">{{ sug.title }}</div>
          <div class="sug-detail">{{ sug.detail }}</div>
          <div v-if="sug.action" class="sug-action">💡 {{ sug.action }}</div>
        </div>
      </div>

      <!-- 底部操作 -->
      <div class="result-actions">
        <button class="btn" @click="resetQuiz">重新出题</button>
        <button class="btn btn-primary" @click="generateStrengthenQuiz" :disabled="strengthenLoading">
          {{ strengthenLoading ? '生成中...' : '🎯 一键生成强化题' }}
        </button>
      </div>
    </div>

    <!-- ═══════════════════════ 溯源弹窗 ═══════════════════════ -->
    <div v-if="sourceModal.show" class="modal-overlay" @click.self="sourceModal.show = false">
      <div class="modal-card source-modal">
        <div class="modal-header">
          <span>📖 笔记原文溯源</span>
          <button class="btn-close" @click="sourceModal.show = false">✕</button>
        </div>
        <div class="modal-body">
          <div v-for="(chunk, ci) in sourceModal.chunks" :key="ci" class="source-chunk-block">
            <div class="source-chunk-header">📄 笔记 #{{ chunk.note_id }} — 段落 {{ chunk.chunk_index + 1 }}</div>
            <div class="source-chunk-text">{{ chunk.chunk_text }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onActivated } from 'vue'
import { notesApi, quizApi, wrongBookApi } from '@/api'

const emit = defineEmits(['notes-changed'])
const categories = ['数学', '英语', '物理', '化学', '生物', '历史', '地理', '政治', '语文', 'Python', '计算机', '其他']

const step = ref('select')
const notes = ref([]); const total = ref(0); const page = ref(1); const perPage = 50; const loading = ref(false)
const keyword = ref(''); const filterCategory = ref('')
const totalPages = computed(() => Math.ceil(total.value / perPage))
const selectedIds = ref([]); const questionNum = ref(5); const generating = ref(false)
const teachMode = ref('source_plus'); const questionType = ref('choice')
const teachModes = [
  { value: 'brief', label: '仅答案' },
  { value: 'source_plus', label: '溯源+解析' },
  { value: 'deep', label: '深度讲解' }
]

const questions = ref([]); const userAnswers = ref([]); const fillInputs = ref([]); const currentQ = ref(0); const correctCount = ref(0)
const scoreRatio = computed(() => questions.value.length ? correctCount.value / questions.value.length : 0)
const wrongAdded = ref([]); const allWrongAdded = ref(false)
const feedbackState = ref([])
const openLayers = ref({})
const quizStart = ref(0); const quizTimer = computed(() => quizStart.value ? Math.floor((Date.now() - quizStart.value) / 1000) : 0)

// 延伸提问
const extendActive = ref(false); const extendQuestion = ref(null)
const extendUserAnswer = ref(''); const showExtendHint = ref(false)
const extendAnswered = ref(false); const extendFeedback = ref(''); const extendFeedbackCorrect = ref(false)

// 溯源弹窗
const sourceModal = ref({ show: false, chunks: [] })

// 学习报告
const reportData = ref(null); const reportLoading = ref(false); const strengthenLoading = ref(false)

let searchTimer = null

// ── 帮助函数 ──────────────────────────────────
function truncate(text, len) { return text?.length > len ? text.slice(0, len) + '...' : (text || '') }
function diffLabel(d) { return { basic: '基础', advanced: '进阶', challenge: '拔高' }[d] || d }
function typeLabel(t) { return { choice: '选择题', fill: '填空题', judge: '判断题', short_answer: '简答题' }[t] || t }
function formatTime(s) { const m = Math.floor(s / 60); const sec = s % 60; return m > 0 ? `${m}分${sec}秒` : `${sec}秒` }
function qType(qi) { return questions.value[qi]?.question_type || 'choice' }
function isQuestionCorrect(qi) {
  const q = questions.value[qi]; const ua = userAnswers.value[qi]
  if (qType(qi) === 'fill') {
    const correct = String(q.correct_index || '').trim().toLowerCase()
    const answer = String(ua || '').trim().toLowerCase()
    return correct && answer && correct === answer
  }
  return ua === q.correct_index
}
function sugLabel(t) {
  return {
    encourage: '🌟 表现优秀', focus: '📝 总体不错', warning: '⚠️ 需要加强',
    weakness: '🎯 薄弱环节', extend: '🚀 强项延伸', redo: '🔄 错题重做', more: '📌 温馨提示',
    overall: '📝 整体评价', weak: '⚠️ 薄弱环节', strong: '🌟 强项延伸', tips: '📌 温馨提示'
  }[t] || t
}

function getExplanation(q) {
  if (!q.explanation) return null
  if (typeof q.explanation === 'object') return q.explanation
  try { return JSON.parse(q.explanation) } catch { return null }
}
function getQuestionTags(qi) {
  const q = questions.value[qi]
  return (q.tags || []).filter(t => !['基础', '进阶', '拔高'].includes(t))
}
function getSourceChunks(qi) {
  const q = questions.value[qi]
  return q.source_chunks || []
}

const radarSize = 280
const radarRadius = 100
function radarAngle(i) {
  const n = reportData.value?.radar?.length || 1
  return (2 * Math.PI / n) * i
}
const radarPoints = computed(() => {
  if (!reportData.value?.radar?.length) return ''
  return reportData.value.radar.map((d, i) => {
    const a = radarAngle(i)
    const r = radarRadius * d.mastery / 100
    const x = radarSize / 2 + r * Math.cos(a - Math.PI / 2)
    const y = radarSize / 2 + r * Math.sin(a - Math.PI / 2)
    return `${x},${y}`
  }).join(' ')
})

function highlightedSource(text) {
  if (!text) return ''
  return text
    .replace(/\*\*(.*?)\*\*/g, '<mark>$1</mark>')
    .replace(/【(.*?)】/g, '<mark>$1</mark>')
    .replace(/\n/g, '<br>')
}

// ── 笔记操作 ──────────────────────────────────
function onSearch() { clearTimeout(searchTimer); searchTimer = setTimeout(() => { page.value = 1; fetchNotes() }, 400) }
async function fetchNotes() {
  loading.value = true
  try { const data = await notesApi.list({ page: page.value, per_page: perPage, keyword: keyword.value, category: filterCategory.value }); notes.value = data.notes; total.value = data.total } finally { loading.value = false }
}
function toggleSelect(id) { const idx = selectedIds.value.indexOf(id); if (idx >= 0) selectedIds.value.splice(idx, 1); else selectedIds.value.push(id) }
function selectAll() { selectedIds.value = notes.value.map(n => n.id) }
function deselectAll() { selectedIds.value = [] }

// ── 生成题目 ──────────────────────────────────
async function generateQuiz() {
  if (selectedIds.value.length === 0) return
  generating.value = true
  try {
    const data = await quizApi.generate(selectedIds.value, questionNum.value, {
      teach_mode: teachMode.value,
      question_type: questionType.value
    })
    questions.value = data.questions
    userAnswers.value = new Array(data.questions.length).fill(undefined)
    fillInputs.value = new Array(data.questions.length).fill('')
    feedbackState.value = new Array(data.questions.length).fill({ shown: false, correct: false, hint: '' })
    currentQ.value = 0
    extendActive.value = false
    extendQuestion.value = null
    showExtendHint.value = false
    extendAnswered.value = false
    extendFeedback.value = ''
    quizStart.value = Date.now()
    step.value = 'quiz'
  } catch (err) { alert('生成失败：' + err.message) }
  finally { generating.value = false }
}

// ── 答题交互 ──────────────────────────────────
function selectOption(qi, oi) {
  if (feedbackState.value[qi]?.shown) return // 已反馈则不可改
  userAnswers.value[qi] = oi
  const q = questions.value[qi]
  const correct = oi === q.correct_index
  const hint = correct
    ? '✅ 回答正确！' + (getExplanation(q)?.key_point ? ' 核心考点：' + truncate(getExplanation(q).key_point, 40) : '')
    : '❌ 答错了。' + (getExplanation(q)?.key_point
      ? '这道题的核心是「' + truncate(getExplanation(q).key_point, 50) + '」，再想想？'
      : '再看看题目，换个思路试试？')
  feedbackState.value[qi] = { shown: true, correct, hint }

  // 答对则触发延伸
  if (correct) {
    setTimeout(() => fetchExtend(qi), 600)
  }
}

function submitFillAnswer(qi) {
  if (feedbackState.value[qi]?.shown) return
  const answer = fillInputs.value[qi]?.trim()
  if (!answer) return
  userAnswers.value[qi] = answer
  const q = questions.value[qi]
  const correct = isQuestionCorrect(qi)
  const hint = correct
    ? '✅ 回答正确！' + (getExplanation(q)?.key_point ? ' 核心考点：' + truncate(getExplanation(q).key_point, 40) : '')
    : '❌ 答错了。正确答案是「' + (q.correct_index || '') + '」' + (getExplanation(q)?.key_point
      ? '，核心考点：' + truncate(getExplanation(q).key_point, 50)
      : '')
  feedbackState.value[qi] = { shown: true, correct, hint }

  if (correct) {
    setTimeout(() => fetchExtend(qi), 600)
  }
}

function goToQuestion(qi) {
  if (currentQ.value === qi) return
  // 只有当前题已回答或未作答才能切换
  currentQ.value = qi
  extendActive.value = false
  extendQuestion.value = null
  showExtendHint.value = false
  extendAnswered.value = false
  extendFeedback.value = ''
}

function prevQuestion() {
  if (currentQ.value > 0) {
    currentQ.value--
    extendActive.value = false
    extendQuestion.value = null
    showExtendHint.value = false
    extendAnswered.value = false
    extendFeedback.value = ''
  }
}

function nextQuestion() {
  if (!feedbackState.value[currentQ.value]?.shown) return
  if (currentQ.value < questions.value.length - 1) {
    currentQ.value++
    extendActive.value = false
    extendQuestion.value = null
    showExtendHint.value = false
    extendAnswered.value = false
    extendFeedback.value = ''
  }
}

function finishQuiz() {
  correctCount.value = 0
  for (let i = 0; i < questions.value.length; i++) {
    if (isQuestionCorrect(i)) correctCount.value++
  }
  wrongAdded.value = []
  allWrongAdded.value = false
  openLayers.value = {}
  // 深度讲解模式自动展开所有层级
  if (teachMode.value === 'deep') {
    const layers = ['answer', 'key_point', 'source_ref', 'plain_explain', 'pitfall', 'extend_question']
    for (let i = 0; i < questions.value.length; i++) {
      const exp = getExplanation(questions.value[i])
      if (exp) {
        for (const l of layers) {
          if (exp[l]) openLayers.value[`${i}_${l}`] = true
        }
      }
    }
  }
  extendActive.value = false
  step.value = 'review'
}

// ── 延伸提问 ──────────────────────────────────
async function fetchExtend(qi) {
  const q = questions.value[qi]
  // 需要 question id (persisted) 才能请求延伸
  if (!q.id) return
  try {
    const data = await quizApi.extend(q.id, userAnswers.value[qi]?.toString() || '', true, 1)
    if (data.question) {
      extendQuestion.value = data.question
      extendActive.value = true
      extendAnswered.value = false
      extendFeedback.value = ''
      showExtendHint.value = false
      extendUserAnswer.value = ''
    }
  } catch { /* 延伸失败不阻塞主流程 */ }
}

function skipExtend() {
  extendActive.value = false
  extendQuestion.value = null
}

async function submitExtendAnswer() {
  if (!extendUserAnswer.value.trim()) return
  const expected = extendQuestion.value.answer_brief || ''
  const correct = extendUserAnswer.value.trim().length > 5 &&
    (extendUserAnswer.value.includes(expected.slice(0, 3)) || extendUserAnswer.value.length > 10)
  extendFeedbackCorrect.value = correct
  extendFeedback.value = correct
    ? '✅ 回答得不错！' + (extendQuestion.value.explanation?.plain_explain ? '\n' + extendQuestion.value.explanation.plain_explain : '')
    : '📝 感谢你的思考！参考答案：' + (extendQuestion.value.explanation?.answer || expected)
  extendAnswered.value = true
}

// ── 分层解析折叠 ──────────────────────────────
function toggleLayer(qi, layer) {
  const key = `${qi}_${layer}`
  openLayers.value[key] = !openLayers.value[key]
}

// ── 溯源笔记 ──────────────────────────────────
function openSourceChunk(qi) {
  const chunks = getSourceChunks(qi)
  sourceModal.value = { show: true, chunks }
}

// ── 学习报告 ──────────────────────────────────
async function generateReport() {
  reportLoading.value = true
  try {
    const answers = questions.value.map((q, i) => ({
      question_id: q.id || 0,
      is_correct: isQuestionCorrect(i),
      question_type: q.question_type || 'choice',
      tags: q.tags || []
    }))
    reportData.value = await quizApi.report(answers, quizTimer.value)
    step.value = 'report'
  } catch (err) { alert('生成报告失败：' + err.message) }
  finally { reportLoading.value = false }
}

async function generateStrengthenQuiz() {
  strengthenLoading.value = true
  try {
    // 从薄弱知识点重新生成题目
    const weakTags = (reportData.value?.radar || [])
      .filter(d => d.mastery < 60)
      .map(d => d.tag)
    const weakNoteIds = (reportData.value?.wrong_detail || [])
      .flatMap(w => w.source_chunks?.map(c => c.note_id) || [])
    const noteIds = [...new Set([...weakNoteIds, ...selectedIds.value])].slice(0, 5)
    if (noteIds.length === 0) { alert('没有找到薄弱知识点，请先选择笔记'); return }

    const data = await quizApi.generate(noteIds, 5, {
      teach_mode: teachMode.value,
      question_type: questionType.value
    })
    questions.value = data.questions
    userAnswers.value = new Array(data.questions.length).fill(undefined)
    fillInputs.value = new Array(data.questions.length).fill('')
    feedbackState.value = new Array(data.questions.length).fill({ shown: false, correct: false, hint: '' })
    currentQ.value = 0
    extendActive.value = false
    extendQuestion.value = null
    quizStart.value = Date.now()
    reportData.value = null
    step.value = 'quiz'
  } catch (err) { alert('生成强化题失败：' + err.message) }
  finally { strengthenLoading.value = false }
}

// ── 错题本操作 ────────────────────────────────
async function addToWrongBook(qi) {
  const q = questions.value[qi]
  try {
    await wrongBookApi.add({
      question: q.question, options: q.options, correct_index: q.correct_index,
      user_index: userAnswers.value[qi], question_type: qType(qi),
      explanation: typeof q.explanation === 'string' ? q.explanation : JSON.stringify(q.explanation || {}),
      category: (q.tags?.[0]) || '', note_title: ''
    })
    wrongAdded.value.push(qi)
  } catch (err) { alert('添加失败：' + err.message) }
}

async function addAllWrongToBook() {
  const wrongs = []
  for (let i = 0; i < questions.value.length; i++) {
    if (!isQuestionCorrect(i) && !wrongAdded.value.includes(i)) {
      wrongs.push({
        question: questions.value[i].question,
        options: questions.value[i].options,
        correct_index: questions.value[i].correct_index,
        user_index: userAnswers.value[i],
        question_type: qType(i),
        explanation: typeof questions.value[i].explanation === 'string' ? questions.value[i].explanation : JSON.stringify(questions.value[i].explanation || {}),
        category: (questions.value[i].tags?.[0]) || '', note_title: ''
      })
    }
  }
  if (wrongs.length === 0) { alert('没有需要添加的错题'); return }
  try {
    await wrongBookApi.addBatch(wrongs)
    allWrongAdded.value = true
    wrongAdded.value = [...wrongAdded.value, ...Array.from({ length: questions.value.length }, (_, i) => i).filter(i => userAnswers.value[i] !== questions.value[i].correct_index)]
    emit('notes-changed')
  } catch (err) { alert('添加失败：' + err.message) }
}

function resetQuiz() {
  step.value = 'select'; questions.value = []; userAnswers.value = []
  feedbackState.value = []; reportData.value = null; quizStart.value = 0
  extendActive.value = false; extendQuestion.value = null
}

onMounted(fetchNotes)
onActivated(fetchNotes)
</script>

<style scoped>
.quiz-page { padding: 24px; min-height: 100vh; width: 100%; box-sizing: border-box; }
.quiz-steps { display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--text-tertiary); }
.quiz-steps span.active { color: var(--text); font-weight: 500; }
.step-arrow { color: var(--border); }

.toolbar { background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 14px 18px; margin-bottom: 14px; }
.toolbar-top { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; }
.toolbar-hint { font-size: 13px; color: var(--text-secondary); }
.toolbar-actions { display: flex; align-items: center; gap: 8px; }
.select-count { font-size: 12px; color: var(--text); font-weight: 500; }
.toolbar-mid { margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--border); }
.teach-mode-group { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.teach-mode-label { font-size: 12px; color: var(--text-secondary); margin-right: 4px; }
.teach-radio { font-size: 12px; padding: 4px 12px; border-radius: 14px; border: 1px solid var(--border); cursor: pointer; display: flex; align-items: center; gap: 4px; transition: all .15s; color: var(--text-secondary); }
.teach-radio input { display: none; }
.teach-radio.active { border-color: var(--accent); background: var(--accent-light); color: var(--text); font-weight: 500; }
.filters { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; margin-top: 8px; }

.notes-select-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 10px; }
.note-select-card { display: flex; gap: 10px; padding: 12px 14px; background: var(--surface); border: 1px solid var(--border); border-radius: 8px; cursor: pointer; transition: all .1s; }
.note-select-card:hover { border-color: var(--accent-soft); }
.note-select-card.selected { border-color: var(--accent); background: var(--accent-light); }
.select-check { font-size: 16px; flex-shrink: 0; padding-top: 1px; color: var(--text-tertiary); }
.selected .select-check { color: var(--text); }
.select-card-body { flex: 1; min-width: 0; }
.select-card-title { font-size: 13px; font-weight: 600; margin-bottom: 3px; display: flex; align-items: center; gap: 6px; }
.select-card-preview { font-size: 12px; color: var(--text-tertiary); line-height: 1.5; }
.pagination { display: flex; align-items: center; justify-content: center; gap: 10px; margin-top: 14px; }

/* Quiz */
.quiz-progress { margin-bottom: 16px; }
.quiz-progress-text { font-size: 13px; font-weight: 500; color: var(--text); margin-bottom: 6px; }
.quiz-progress-bar { height: 4px; background: var(--border); border-radius: 2px; overflow: hidden; }
.quiz-progress-fill { height: 100%; background: var(--accent); border-radius: 2px; transition: width .3s; }

.question-card { background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 24px; margin-bottom: 16px; }
.question-meta { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; flex-wrap: wrap; gap: 6px; }
.question-number { font-size: 11px; color: var(--text-tertiary); }
.question-tags { display: flex; gap: 4px; flex-wrap: wrap; }
.tag-chip { font-size: 10px; padding: 2px 7px; border-radius: 10px; background: var(--accent-light); color: var(--text-secondary); }
.diff-chip { font-size: 10px; padding: 2px 7px; border-radius: 10px; }
.diff-chip.basic { background: #dbeafe; color: #1d4ed8; }
.diff-chip.advanced { background: #fef3c7; color: #b45309; }
.diff-chip.challenge { background: #fce7f3; color: #be185d; }
.question-text { font-size: 15px; font-weight: 600; line-height: 1.7; margin-bottom: 20px; }

.options-list { display: flex; flex-direction: column; gap: 8px; }
.option-item { display: flex; align-items: flex-start; gap: 10px; padding: 12px 14px; border: 1px solid var(--border); border-radius: 8px; cursor: pointer; transition: all .1s; }
.option-item:hover { border-color: var(--accent-soft); background: var(--accent-light); }
.option-item.selected { border-color: var(--accent); background: var(--accent-light); }
.option-item.is-correct { border-color: #22c55e; background: #f0fdf4; }
.option-item.is-wrong { border-color: #ef4444; background: #fef2f2; }
.option-item.dimmed { opacity: .4; pointer-events: none; }
.option-letter { width: 26px; height: 26px; border-radius: 50%; background: var(--accent-light); display: flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 600; flex-shrink: 0; color: var(--text-secondary); }
.option-item.selected .option-letter { background: var(--accent); color: var(--text-inverse); }
.is-correct .option-letter { background: #22c55e; color: #fff; }
.is-wrong .option-letter { background: #ef4444; color: #fff; }
.option-text { font-size: 14px; line-height: 1.6; padding-top: 2px; }

/* 判断题 */
.judge-options { display: flex; gap: 12px; }
.judge-btn { flex: 1; display: flex; align-items: center; justify-content: center; gap: 8px; padding: 16px; border: 1px solid var(--border); border-radius: 10px; font-size: 16px; font-weight: 600; cursor: pointer; transition: all .15s; background: var(--surface); color: var(--text); }
.judge-btn:hover:not(:disabled) { border-color: var(--accent-soft); background: var(--accent-light); }
.judge-btn.selected { border-color: var(--accent); background: var(--accent-light); }
.judge-btn.is-correct { border-color: #22c55e; background: #f0fdf4; }
.judge-btn.is-wrong { border-color: #ef4444; background: #fef2f2; }
.judge-btn:disabled { opacity: .6; cursor: not-allowed; }
.judge-icon { font-size: 20px; }

/* 填空题 */
.fill-input-area { display: flex; flex-direction: column; gap: 10px; }
.fill-answer-input { font-size: 15px; padding: 12px 14px; border-radius: 8px; width: 100%; box-sizing: border-box; transition: border-color .15s; }
.fill-answer-input:disabled { background: #f9fafb; cursor: not-allowed; }
.fill-answer-input.fill-correct { border-color: #22c55e !important; background: #f0fdf4 !important; }
.fill-answer-input.fill-wrong { border-color: #ef4444 !important; background: #fef2f2 !important; }
.fill-correct-answer { font-size: 13px; color: #16a34a; padding: 6px 12px; background: #f0fdf4; border-radius: 6px; }

/* 结果页判断题 & 填空题 */
.judge-review .option-review { padding: 8px 14px; }
.fill-review { padding: 10px 14px; background: var(--surface); border-radius: 8px; border: 1px solid var(--border); }
.fill-review-row { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; font-size: 14px; }
.fill-review-label { color: var(--text-secondary); font-size: 13px; }
.fill-review-correct { color: #16a34a; font-weight: 600; }
.fill-review-wrong { color: #dc2626; font-weight: 600; text-decoration: line-through; }
.fill-review-correct-answer { color: #16a34a; font-weight: 600; }

/* 即时反馈 */
.feedback-banner { display: flex; align-items: flex-start; gap: 10px; margin-top: 14px; padding: 12px 16px; border-radius: 8px; font-size: 13px; line-height: 1.6; }
.feedback-banner.correct { background: #f0fdf4; border: 1px solid #bbf7d0; }
.feedback-banner.wrong { background: #fef2f2; border: 1px solid #fecaca; }
.feedback-icon { font-size: 18px; font-weight: 700; flex-shrink: 0; }
.feedback-banner.correct .feedback-icon { color: #16a34a; }
.feedback-banner.wrong .feedback-icon { color: #dc2626; }
.feedback-text { flex: 1; }

.source-link { margin-top: 8px; }
.btn-outline { border: 1px solid var(--accent); background: transparent; color: var(--accent); }

/* 延伸提问 */
.extend-card { background: #fefce8; border: 1px solid #fde047; border-radius: 10px; padding: 16px; margin-bottom: 16px; }
.extend-header { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.extend-label { font-weight: 600; font-size: 13px; }
.extend-relate { font-size: 12px; color: var(--text-tertiary); }
.extend-question-text { font-size: 14px; line-height: 1.6; margin-bottom: 10px; color: var(--text); }
.extend-actions { display: flex; gap: 8px; }
.extend-hint-box { margin-top: 8px; padding: 10px; background: #fff; border-radius: 6px; border: 1px solid var(--border); }
.extend-hint-label { font-size: 12px; color: var(--text-secondary); font-weight: 500; margin-bottom: 4px; }
.extend-hint-text { font-size: 13px; color: var(--text); line-height: 1.5; }

/* 导航 */
.quiz-actions { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 14px; }
.quiz-nav-hint { font-size: 12px; color: var(--text-tertiary); }
.quiz-quick-nav { display: flex; gap: 5px; flex-wrap: wrap; }
.quick-nav-btn { width: 34px; height: 34px; border: 1px solid var(--border); border-radius: 6px; background: var(--surface); font-size: 12px; font-weight: 500; cursor: pointer; transition: all .1s; color: var(--text-tertiary); }
.quick-nav-btn:hover { border-color: #9ca3af; }
.quick-nav-btn.answered { background: var(--accent-light); color: var(--text); border-color: #d1d5db; }
.quick-nav-btn.answered.correct { background: #dcfce7; border-color: #86efac; color: #166534; }
.quick-nav-btn.answered.wrong { background: #fee2e2; border-color: #fca5a5; color: #991b1b; }
.quick-nav-btn.current { background: var(--accent); color: var(--text-inverse); border-color: var(--accent); font-weight: 700; }

/* Result */
.result-summary { text-align: center; margin-bottom: 20px; }
.result-chip { display: inline-block; padding: 10px 24px; border-radius: 12px; font-size: 16px; font-weight: 600; }
.result-chip.good { background: var(--success-bg); color: var(--success); }
.result-chip.ok { background: var(--warning-bg); color: var(--warning); }
.result-chip.bad { background: var(--danger-bg); color: var(--danger); }
.result-timer { font-size: 12px; color: var(--text-tertiary); margin-top: 6px; }
.deep-badge { display: inline-block; margin-top: 6px; padding: 3px 10px; background: linear-gradient(135deg, #ede9fe, #ddd6fe); color: #5b21b6; border-radius: 10px; font-size: 12px; font-weight: 600; }

.result-list { display: flex; flex-direction: column; gap: 12px; }
.result-item { background: var(--surface); border-radius: var(--radius-lg); border: 1px solid var(--border); padding: 18px; }
.result-item.correct { border-left: 3px solid var(--success); }
.result-item.wrong { border-left: 3px solid var(--danger); }
.result-header { display: flex; align-items: center; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }
.result-status { font-size: 13px; font-weight: 600; }
.result-idx { font-size: 11px; color: var(--text-tertiary); margin-right: auto; }

.options-review { display: flex; flex-direction: column; gap: 4px; }
.option-review { display: flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: 6px; font-size: 13px; border: 1px solid var(--border); }
.option-review.is-correct { border-color: #bbf7d0; background: var(--success-bg); }
.option-review.is-wrong { border-color: #fecaca; background: var(--danger-bg); }
.option-review.is-dimmed { opacity: .45; }
.mark-tag { font-size: 11px; font-weight: 500; margin-left: auto; flex-shrink: 0; }
.correct-tag { color: var(--success); }
.wrong-tag { color: var(--danger); }

/* 分层解析 */
.layered-explanation { margin-top: 12px; border-top: 1px solid var(--border); padding-top: 8px; }
.layer-item { margin-bottom: 2px; }
.layer-header { display: flex; align-items: center; gap: 6px; padding: 8px 10px; cursor: pointer; border-radius: 6px; font-size: 13px; transition: background .1s; }
.layer-header:hover { background: var(--bg); }
.layer-icon { font-size: 10px; color: var(--text-tertiary); width: 14px; text-align: center; }
.layer-label { font-weight: 500; }
.layer-body { padding: 8px 10px 8px 30px; font-size: 13px; line-height: 1.7; color: var(--text-secondary); }
.source-ref-box { background: #fefce8; border: 1px solid #fde047; border-radius: 6px; padding: 10px; line-height: 1.8; font-size: 13px; }
.source-ref-box :deep(mark) { background: #fef08a; padding: 1px 3px; border-radius: 2px; }
.extend-q-box { background: linear-gradient(135deg, #f3e8ff, #e9d5ff); border: 1px solid #c084fc; border-radius: 8px; padding: 12px 14px; font-size: 14px; line-height: 1.7; color: #581c87; }
.deep-extend-layer .layer-header { background: #faf5ff; }
.deep-only-tag { font-size: 10px; background: #c084fc; color: #fff; border-radius: 6px; padding: 1px 7px; margin-left: 6px; font-weight: 600; }
.explanation-box { margin-top: 10px; padding: 10px 14px; background: var(--bg); border: 1px solid var(--border); border-radius: 6px; font-size: 13px; line-height: 1.6; }
.result-actions { display: flex; gap: 8px; margin-top: 20px; justify-content: center; flex-wrap: wrap; }

/* Report */
.report-section { margin-bottom: 28px; }
.report-section-title { font-size: 15px; font-weight: 600; margin-bottom: 14px; }
.report-overview { display: flex; gap: 16px; justify-content: center; flex-wrap: wrap; }
.overview-stat { text-align: center; padding: 16px 28px; background: var(--surface); border-radius: 12px; border: 1px solid var(--border); }
.overview-num { font-size: 28px; font-weight: 700; }
.overview-num.good { color: #16a34a; }
.overview-num.ok { color: #d97706; }
.overview-num.bad { color: #dc2626; }
.overview-label { font-size: 12px; color: var(--text-tertiary); margin-top: 4px; }
.report-by-type { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; justify-content: center; }
.type-stat { font-size: 12px; padding: 4px 10px; background: var(--bg); border-radius: 6px; color: var(--text-secondary); }

.radar-wrap { display: flex; justify-content: center; }
.radar-svg { max-width: 300px; width: 100%; }

.wrong-summary-list { display: flex; flex-direction: column; gap: 8px; }
.wrong-summary-item { display: flex; align-items: flex-start; gap: 10px; padding: 10px 14px; background: var(--surface); border: 1px solid var(--border); border-radius: 8px; border-left: 3px solid var(--danger); flex-wrap: wrap; }
.wrong-q-text { font-size: 13px; font-weight: 500; }
.wrong-tags { display: flex; gap: 4px; flex-wrap: wrap; margin-left: auto; }
.err-reason { font-size: 11px; color: var(--danger); font-weight: 500; }

.suggestion-card { padding: 12px 16px; background: var(--surface); border: 1px solid var(--border); border-radius: 8px; margin-bottom: 8px; }
.sug-type-label { font-size: 12px; font-weight: 600; margin-bottom: 4px; }
.sug-title { font-size: 13px; font-weight: 500; margin-bottom: 2px; }
.sug-detail { font-size: 13px; line-height: 1.6; color: var(--text-secondary); }
.sug-action { font-size: 12px; color: var(--accent); margin-top: 6px; line-height: 1.5; }

/* Modal */
.modal-overlay { position: fixed; inset: 0; background: rgba(0,0,0,.35); z-index: 100; display: flex; align-items: center; justify-content: center; }
.modal-card { background: var(--surface); border-radius: 12px; width: 90%; max-width: 580px; max-height: 80vh; overflow-y: auto; box-shadow: 0 10px 40px rgba(0,0,0,.15); }
.modal-header { display: flex; align-items: center; justify-content: space-between; padding: 14px 18px; border-bottom: 1px solid var(--border); font-weight: 600; font-size: 14px; }
.btn-close { background: none; border: none; font-size: 16px; cursor: pointer; color: var(--text-tertiary); padding: 4px 8px; }
.modal-body { padding: 16px 18px; }
.source-chunk-block { margin-bottom: 14px; }
.source-chunk-header { font-size: 11px; color: var(--text-tertiary); margin-bottom: 6px; }
.source-chunk-text { font-size: 13px; line-height: 1.7; background: var(--bg); padding: 10px; border-radius: 6px; white-space: pre-wrap; }

@media (max-width: 768px) {
  .quiz-page { padding: 14px; }
  .notes-select-grid { grid-template-columns: 1fr; }
  .toolbar { padding: 10px 12px; }
  .question-card { padding: 16px; }
  .overview-stat { padding: 12px 18px; }
}
@media (max-width: 480px) {
  .quiz-page { padding: 10px 8px; }
  .quiz-progress-text { font-size: 12px; }
  .question-text { font-size: 14px; }
}
</style>
