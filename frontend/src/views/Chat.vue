<template>
  <div class="chat-page">
    <div class="messages-wrap" ref="messagesEl">
      <!-- Welcome -->
      <div v-if="messages.length === 0" class="welcome">
        <h2 class="welcome-title">你好，我是你的学习笔记助手</h2>
        <p class="welcome-desc">你可以直接用自然语言告诉我你想做什么</p>
        <div class="tips-grid">
          <div
            v-for="tip in tips"
            :key="tip.text"
            class="tip-card"
            @click="sendQuickMsg(tip.text)"
          >
            <span class="tip-text">{{ tip.text }}</span>
          </div>
        </div>
      </div>

      <!-- Messages -->
      <div
        v-for="(msg, i) in messages"
        :key="i"
        class="msg-row"
        :class="[msg.role, { 'msg-proactive': msg.proactive }]"
      >
        <div class="msg-bubble" :class="{ 'proactive-bubble': msg.proactive }">
          <!-- 智能体主动提醒头部 -->
          <div v-if="msg.proactive" class="proactive-header">
            <span class="proactive-icon">🤖</span>
            <span class="proactive-label">智能助手主动提醒</span>
          </div>
          <div v-if="msg.role === 'assistant'" class="msg-content" v-html="renderMd(msg.content)"></div>
          <div v-else class="msg-content">{{ msg.content }}</div>
          <!-- ═══ 指令引导提示 ═══ -->
          <div v-if="msg.guidance" class="chat-guidance-card">{{ msg.guidance }}</div>

          <!-- ═══ 出题卡片（聊天联动） ═══ -->
          <div v-if="msg.quiz && quizSessions[i]" class="chat-quiz-card">
            <div class="cqc-header">
              <span class="cqc-badge">📝 {{ msg.quiz.total }} 道{{ {'choice':'选择题','fill':'填空题','judge':'判断题','mixed':'混合题型'}[msg.quiz.teach_mode === 'deep' ? 'mixed' : qType(msg.quiz.questions[0])] || '题目' }}</span>
              <span v-if="msg.quiz_keywords" class="cqc-kw">知识点：{{ msg.quiz_keywords }}</span>
              <span v-if="quizSessions[i].submitted" class="cqc-done-badge">✅ 已完成</span>
            </div>

            <!-- 进度条 -->
            <div class="cqc-progress">
              <div class="cqc-progress-bar">
                <div class="cqc-progress-fill" :style="{ width: ((quizSessions[i].currentIndex + 1) / quizSessions[i].totalQ * 100) + '%' }"></div>
              </div>
              <span class="cqc-progress-text">{{ quizSessions[i].currentIndex + 1 }} / {{ quizSessions[i].totalQ }}</span>
            </div>

            <!-- 当前题目 -->
            <template v-if="!quizSessions[i].submitted">
              <div class="cqc-question">
                <span class="cqc-qnum">{{ quizSessions[i].currentIndex + 1 }}.</span>
                <span class="cqc-qtext">{{ getQuizQuestion(i, quizSessions[i].currentIndex)?.question || '' }}</span>
                <span class="cqc-type-tag">{{ {'choice':'单选','fill':'填空','judge':'判断'}[qType(getQuizQuestion(i, quizSessions[i].currentIndex))] }}</span>
              </div>

              <!-- 选择题选项 -->
              <div v-if="qType(getQuizQuestion(i, quizSessions[i].currentIndex)) === 'choice'" class="cqc-options">
                <button
                  v-for="(opt, oi) in (getQuizQuestion(i, quizSessions[i].currentIndex)?.options || [])"
                  :key="oi"
                  class="cqc-option-btn"
                  :class="{
                    'cqc-selected': quizSessions[i].answers[quizSessions[i].currentIndex] === oi,
                    'cqc-correct': quizSessions[i].feedback[quizSessions[i].currentIndex] === 'correct' && quizSessions[i].answers[quizSessions[i].currentIndex] === oi,
                    'cqc-wrong': quizSessions[i].feedback[quizSessions[i].currentIndex] === 'wrong' && quizSessions[i].answers[quizSessions[i].currentIndex] === oi
                  }"
                  :disabled="quizSessions[i].feedback[quizSessions[i].currentIndex] !== undefined"
                  @click="submitQuizAnswer(i, quizSessions[i].currentIndex, oi)"
                >
                  <span class="cqc-opt-letter">{{ 'ABCD'[oi] }}</span>
                  <span class="cqc-opt-text">{{ opt }}</span>
                  <span v-if="quizSessions[i].feedback[quizSessions[i].currentIndex] === 'correct' && quizSessions[i].answers[quizSessions[i].currentIndex] === oi" class="cqc-opt-icon">✓</span>
                  <span v-if="quizSessions[i].feedback[quizSessions[i].currentIndex] === 'wrong' && quizSessions[i].answers[quizSessions[i].currentIndex] === oi" class="cqc-opt-icon cqc-icon-x">✗</span>
                </button>
              </div>

              <!-- 判断题选项 -->
              <div v-if="qType(getQuizQuestion(i, quizSessions[i].currentIndex)) === 'judge'" class="cqc-judge-options">
                <button
                  class="cqc-judge-btn cqc-judge-true"
                  :class="{ 'cqc-selected': quizSessions[i].answers[quizSessions[i].currentIndex] === 0 }"
                  :disabled="quizSessions[i].feedback[quizSessions[i].currentIndex] !== undefined"
                  @click="submitQuizAnswer(i, quizSessions[i].currentIndex, 0)"
                >
                  <span class="cqc-judge-icon">✓</span> 对
                </button>
                <button
                  class="cqc-judge-btn cqc-judge-false"
                  :class="{ 'cqc-selected': quizSessions[i].answers[quizSessions[i].currentIndex] === 1 }"
                  :disabled="quizSessions[i].feedback[quizSessions[i].currentIndex] !== undefined"
                  @click="submitQuizAnswer(i, quizSessions[i].currentIndex, 1)"
                >
                  <span class="cqc-judge-icon">✗</span> 错
                </button>
              </div>

              <!-- 填空题输入 -->
              <div v-if="qType(getQuizQuestion(i, quizSessions[i].currentIndex)) === 'fill'" class="cqc-fill-area">
                <input
                  v-model="quizSessions[i].fillInputs[quizSessions[i].currentIndex]"
                  class="cqc-fill-input"
                  placeholder="输入你的答案..."
                  @keydown.enter.prevent="submitQuizAnswer(i, quizSessions[i].currentIndex, quizSessions[i].fillInputs[quizSessions[i].currentIndex])"
                  :disabled="quizSessions[i].feedback[quizSessions[i].currentIndex] !== undefined"
                />
                <button
                  class="cqc-fill-submit"
                  :disabled="!quizSessions[i].fillInputs[quizSessions[i].currentIndex] || quizSessions[i].feedback[quizSessions[i].currentIndex] !== undefined"
                  @click="submitQuizAnswer(i, quizSessions[i].currentIndex, quizSessions[i].fillInputs[quizSessions[i].currentIndex])"
                >确认</button>
              </div>

              <!-- 答题反馈 -->
              <div v-if="quizSessions[i].feedback[quizSessions[i].currentIndex]" class="cqc-feedback" :class="'cqc-fb-' + quizSessions[i].feedback[quizSessions[i].currentIndex]">
                <span v-if="quizSessions[i].feedback[quizSessions[i].currentIndex] === 'correct'">✅ 回答正确！</span>
                <span v-else>❌ 回答错误。正确答案：
                  <template v-if="qType(getQuizQuestion(i, quizSessions[i].currentIndex)) === 'choice'">{{ 'ABCD'[getQuizQuestion(i, quizSessions[i].currentIndex)?.correct_index || 0] }}. {{ (getQuizQuestion(i, quizSessions[i].currentIndex)?.options || [])[getQuizQuestion(i, quizSessions[i].currentIndex)?.correct_index] || '' }}</template>
                  <template v-else-if="qType(getQuizQuestion(i, quizSessions[i].currentIndex)) === 'judge'">{{ getQuizQuestion(i, quizSessions[i].currentIndex)?.correct_index === 0 ? '对' : '错' }}</template>
                  <template v-else>{{ getQuizQuestion(i, quizSessions[i].currentIndex)?.correct_index }}</template>
                </span>
                <button
                  v-if="quizSessions[i].feedback[quizSessions[i].currentIndex] === 'wrong' && !quizSessions[i]._wrongBookAdded?.[quizSessions[i].currentIndex]"
                  class="cqc-add-wrong-btn"
                  @click="quizAddToWrongBook(i, quizSessions[i].currentIndex)"
                >📋 加入错题本</button>
                <span v-else-if="quizSessions[i].feedback[quizSessions[i].currentIndex] === 'wrong'" class="cqc-added-tag">已加入错题本 ✓</span>
              </div>

              <!-- 导航按钮 -->
              <div class="cqc-nav">
                <button :disabled="quizSessions[i].currentIndex === 0" @click="quizPrevQuestion(i)" class="cqc-nav-btn">← 上一题</button>
                <button
                  v-if="quizSessions[i].currentIndex < quizSessions[i].totalQ - 1"
                  :disabled="!quizSessions[i].feedback[quizSessions[i].currentIndex]"
                  @click="quizNextQuestion(i)"
                  class="cqc-nav-btn cqc-nav-next"
                >下一题 →</button>
                <button
                  v-else
                  :disabled="!quizSessions[i].feedback[quizSessions[i].currentIndex]"
                  @click="submitAllQuiz(i)"
                  class="cqc-nav-btn cqc-nav-done"
                >查看结果</button>
              </div>
            </template>

            <!-- 结果汇总 -->
            <template v-if="quizSessions[i].submitted">
              <div class="cqc-result">
                <div class="cqc-result-header">
                  <span class="cqc-result-title">📊 答题结果</span>
                  <span class="cqc-result-score">
                    正确率：{{ (() => { let total=0, correct=0; for(let qi=0; qi<quizSessions[i].totalQ; qi++) { total++; if(isQuizCorrect(i,qi)) correct++; } return total>0 ? Math.round(correct/total*100) : 0; })() }}%
                  </span>
                </div>

                <!-- 逐题结果 -->
                <div class="cqc-result-list">
                  <div v-for="qi in quizSessions[i].totalQ" :key="qi" class="cqc-result-item" :class="isQuizCorrect(i, qi-1) ? 'cqc-ri-correct' : 'cqc-ri-wrong'">
                    <div class="cqc-ri-header">
                      <span class="cqc-ri-idx">{{ qi }}.</span>
                      <span :class="isQuizCorrect(i, qi-1) ? 'cqc-ri-icon-ok' : 'cqc-ri-icon-err'">{{ isQuizCorrect(i, qi-1) ? '✅' : '❌' }}</span>
                      <span class="cqc-ri-qtext">{{ getQuizQuestion(i, qi-1)?.question }}</span>
                    </div>
                    <div class="cqc-ri-detail">
                      <span class="cqc-ri-your">你的答案：{{ qType(getQuizQuestion(i, qi-1)) === 'choice' ? ('ABCD'[quizSessions[i].answers[qi-1]] + '. ' + ((getQuizQuestion(i, qi-1)?.options||[])[quizSessions[i].answers[qi-1]] || '')) : qType(getQuizQuestion(i, qi-1)) === 'judge' ? (quizSessions[i].answers[qi-1]===0?'对':'错') : quizSessions[i].answers[qi-1] }}</span>
                      <span v-if="!isQuizCorrect(i, qi-1)" class="cqc-ri-correct-ans">
                        正确答案：{{ qType(getQuizQuestion(i, qi-1)) === 'choice' ? ('ABCD'[(getQuizQuestion(i, qi-1)?.correct_index||0)] + '. ' + ((getQuizQuestion(i, qi-1)?.options||[])[(getQuizQuestion(i, qi-1)?.correct_index||0)] || '')) : qType(getQuizQuestion(i, qi-1)) === 'judge' ? ((getQuizQuestion(i, qi-1)?.correct_index||0)===0?'对':'错') : getQuizQuestion(i, qi-1)?.correct_index }}
                      </span>
                    </div>
                    <!-- 解析 -->
                    <div v-if="getQuizQuestion(i, qi-1)?.explanation && typeof getQuizQuestion(i, qi-1).explanation === 'object'" class="cqc-ri-explanation">
                      <div v-if="getQuizQuestion(i, qi-1).explanation.answer" class="cqc-ri-exp-line"><strong>解析：</strong>{{ getQuizQuestion(i, qi-1).explanation.answer }}</div>
                      <div v-if="getQuizQuestion(i, qi-1).explanation.key_point" class="cqc-ri-exp-line"><strong>考点：</strong>{{ getQuizQuestion(i, qi-1).explanation.key_point }}</div>
                      <div v-if="getQuizQuestion(i, qi-1).explanation.source_ref" class="cqc-ri-exp-line"><strong>原文：</strong>{{ getQuizQuestion(i, qi-1).explanation.source_ref }}</div>
                    </div>
                    <button
                      v-if="!isQuizCorrect(i, qi-1) && !quizSessions[i]._wrongBookAdded?.[qi-1]"
                      class="cqc-ri-add-wrong"
                      @click="quizAddToWrongBook(i, qi-1)"
                    >📋 加入错题本</button>
                  </div>
                </div>

                <!-- 全局操作 -->
                <div class="cqc-result-actions">
                  <button class="cqc-ra-btn" @click="quizAddAllWrongToBook(i)">📋 全部错题加入错题本</button>
                </div>
              </div>
            </template>
          </div>

          <!-- ═══ 题目讲解卡片 ═══ -->
          <div v-if="msg.explain_question" class="chat-explain-card">
            <div class="cec-header">
              <span class="cec-badge">📖 题目讲解</span>
              <span class="cec-type-tag">{{ {'choice':'选择题','fill':'填空题','judge':'判断题'}[msg.explain_question.question_type] || '题目' }}</span>
            </div>
            <div class="cec-question">{{ msg.explain_question.question }}</div>
            <div v-if="msg.explain_question.explanation?.answer" class="cec-section">
              <div class="cec-label">✅ 答案解析</div>
              <div class="cec-text">{{ msg.explain_question.explanation.answer }}</div>
            </div>
            <div v-if="msg.explain_question.explanation?.key_point" class="cec-section">
              <div class="cec-label">🎯 核心考点</div>
              <div class="cec-text">{{ msg.explain_question.explanation.key_point }}</div>
            </div>
            <div v-if="msg.explain_question.explanation?.source_ref" class="cec-section">
              <div class="cec-label">📍 笔记溯源</div>
              <div class="cec-text">{{ msg.explain_question.explanation.source_ref }}</div>
            </div>
            <div v-if="msg.explain_question.explanation?.plain_explain" class="cec-section">
              <div class="cec-label">💬 通俗讲解</div>
              <div class="cec-text">{{ msg.explain_question.explanation.plain_explain }}</div>
            </div>
          </div>

          <!-- ═══ 错题确认卡片 ═══ -->
          <div v-if="msg.wrong_book_added !== undefined" class="chat-wrong-card" :class="msg.wrong_book_added > 0 ? 'cwc-ok' : 'cwc-empty'">
            <span v-if="msg.wrong_book_added > 0">✅ 已将 {{ msg.wrong_book_added }} 道题目加入错题本，记得复习！</span>
            <span v-else>📋 这些题目已经都在错题本里了</span>
          </div>

          <!-- ═══ 学习报告卡片 ═══ -->
          <div v-if="msg.quiz_report" class="chat-report-card">
            <div class="crc-header">📊 学习报告</div>
            <div class="crc-stats">
              <div class="crc-stat">
                <div class="crc-stat-num" :class="msg.quiz_report.overview.accuracy >= 80 ? 'crc-num-good' : msg.quiz_report.overview.accuracy >= 60 ? 'crc-num-ok' : 'crc-num-bad'">{{ msg.quiz_report.overview.accuracy }}%</div>
                <div class="crc-stat-label">正确率</div>
              </div>
              <div class="crc-stat">
                <div class="crc-stat-num">{{ msg.quiz_report.overview.total_questions }}</div>
                <div class="crc-stat-label">总题数</div>
              </div>
              <div class="crc-stat">
                <div class="crc-stat-num crc-num-good">{{ msg.quiz_report.overview.correct }}</div>
                <div class="crc-stat-label">正确</div>
              </div>
              <div class="crc-stat">
                <div class="crc-stat-num crc-num-bad">{{ msg.quiz_report.overview.wrong }}</div>
                <div class="crc-stat-label">错误</div>
              </div>
            </div>
            <!-- 建议列表 -->
            <div v-if="msg.quiz_report.suggestions?.length" class="crc-suggestions">
              <div v-for="sug in msg.quiz_report.suggestions" :key="sug.type" class="crc-sug-item" :class="'crc-sug-' + sug.type">
                <div class="crc-sug-title">{{ sug.title }}</div>
                <div class="crc-sug-detail">{{ sug.detail }}</div>
                <div class="crc-sug-action">💡 {{ sug.action }}</div>
              </div>
            </div>
          </div>

          <!-- ═══ 学习数据看板卡片（聊天联动） ═══ -->
          <div v-if="msg.learning_stats" class="chat-learn-card">
            <div class="clc-header">📊 学习数据看板</div>
            <div class="clc-stats" v-if="msg.learning_stats.today">
              <div class="clc-stat">
                <div class="clc-stat-num">{{ msg.learning_stats.today.note_count ?? '-' }}</div>
                <div class="clc-stat-label">今日笔记</div>
              </div>
              <div class="clc-stat">
                <div class="clc-stat-num">{{ msg.learning_stats.today.study_duration ?? '-' }}<span class="clc-unit">min</span></div>
                <div class="clc-stat-label">学习时长</div>
              </div>
              <div class="clc-stat">
                <div class="clc-stat-num">{{ msg.learning_stats.today.review_count ?? '-' }}</div>
                <div class="clc-stat-label">复习次数</div>
              </div>
            </div>
            <div v-else class="clc-empty">今日暂无学习数据</div>
            <!-- 7日 mini 汇总 -->
            <div v-if="msg.learning_stats.trend?.length" class="clc-week-summary">
              <div class="clc-ws-title">📈 近 {{ msg.learning_stats.trend.length }} 天学习趋势</div>
              <div class="clc-ws-bars">
                <div v-for="(d, i) in msg.learning_stats.trend" :key="'ws'+i" class="clc-ws-day">
                  <div class="clc-ws-bar" :style="{ height: barHeight(d.study_duration) + 'px' }" :title="d.date + '：' + d.study_duration + '分钟'"></div>
                  <div class="clc-ws-date">{{ d.date ? d.date.slice(5) : '' }}</div>
                </div>
              </div>
              <div class="clc-ws-stats">
                <span>📝 {{ trendTotal(msg.learning_stats).notes }}条笔记</span>
                <span>⏱️ {{ trendTotal(msg.learning_stats).dur }}分钟</span>
                <span>🔄 {{ trendTotal(msg.learning_stats).reviews }}次复习</span>
              </div>
            </div>
            <div v-if="msg.learning_stats.trend?.length" class="clc-trend">📊 详情请查看「数据看板」页面</div>
          </div>

          <!-- ═══ 学习异常卡片（聊天联动） ═══ -->
          <div v-if="msg.learning_alerts && msg.learning_alerts.alerts?.length" class="chat-alert-card">
            <div class="cac-header">⚠️ 检测到 {{ msg.learning_alerts.count }} 条学习异常</div>
            <div v-for="a in msg.learning_alerts.alerts" :key="a.alert_type" class="cac-item">
              <div class="cac-title">{{ a.title }}</div>
              <div class="cac-detail">{{ a.detail }}</div>
              <div class="cac-suggest">💡 {{ a.suggestion }}</div>
            </div>
          </div>

          <!-- ═══ 学习建议卡片（聊天联动） ═══ -->
          <div v-if="msg.learning_suggestions && msg.learning_suggestions.suggestions?.length" class="chat-suggest-card">
            <div class="csc-header">🤖 数据驱动智能建议</div>
            <div v-for="sug in msg.learning_suggestions.suggestions" :key="sug.type" class="csc-item" :class="'csc-' + sug.type">
              <div class="csc-title">{{ sug.title }}</div>
              <div class="csc-detail">{{ sug.detail }}</div>
              <div class="csc-action">💡 {{ sug.action }}</div>
            </div>
          </div>

          <!-- ═══ 导入结果卡片 ═══ -->
          <div v-if="msg.import_result" class="chat-import-card">
            <div class="cimc-header">📥 导入成功</div>
            <div class="cimc-body">
              <div class="cimc-title">{{ msg.import_result.title }}</div>
              <div class="cimc-meta">
                <span class="badge badge-category">{{ msg.import_result.category }}</span>
                <span v-if="msg.import_result.source_label" class="cimc-source-label">{{ msg.import_result.source_label }}</span>
                <span v-if="msg.import_result.source" class="cimc-source" :title="msg.import_result.source">{{ msg.import_result.source }}</span>
              </div>
            </div>
          </div>

          <!-- ═══ 导出结果卡片 ═══ -->
          <div v-if="msg.export_info" class="chat-export-card">
            <div class="cexc-header">📥 导出完成</div>
            <div class="cexc-body">
              <div class="cexc-title">{{ msg.export_info.note_title }}</div>
              <div class="cexc-fmt">{{ {'md':'Markdown','docx':'Word','html':'HTML'}[msg.export_info.format] }} 格式</div>
              <a :href="msg.export_info.download_url" :download="msg.export_info.file_name" class="cexc-dl-btn">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:14px;height:14px;"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
                下载文件
              </a>
            </div>
          </div>

          <!-- ═══ 打卡结果卡片 ═══ -->
          <div v-if="msg.checkin_result" class="chat-checkin-card" :class="msg.checkin_result.already_checked ? 'ccic-repeat' : 'ccic-ok'">
            <div class="ccic-streak">
              <span class="ccic-fire">🔥</span>
              <span class="ccic-num">{{ msg.checkin_result.streak }}</span>
              <span class="ccic-label">连续打卡</span>
            </div>
            <div class="ccic-total">累计打卡 {{ msg.checkin_result.total }} 天</div>
            <div v-if="msg.checkin_result.already_checked" class="ccic-hint">今日已打卡，无需重复</div>
          </div>

          <div v-if="msg.file" class="file-ref">
            基于文件回答：{{ msg.file.original_name }}
          </div>

          <div v-if="msg.note" class="note-mini" @click="openChatDetail({ note_id: msg.note.id, title: msg.note.title, category: msg.note.category })">
            <div class="note-mini-title">{{ msg.note.title }}</div>
            <div class="note-mini-meta">
              <span class="badge badge-category">{{ msg.note.category }}</span>
              <span v-if="msg.note.keywords" class="note-kw">{{ msg.note.keywords }}</span>
            </div>
          </div>

          <div v-if="msg.sources && msg.sources.length > 0" class="sources-box">
            <div class="sources-title">参考笔记</div>
            <div
              v-for="(src, si) in msg.sources"
              :key="si"
              class="source-item"
              @click="openChatDetail(src)"
            >
              <span class="badge badge-category">{{ src.category }}</span>
              <span class="source-title">{{ src.title }}</span>
              <span class="source-sim">{{ Math.round(src.similarity * 100) }}%</span>
            </div>
          </div>

          <div v-if="msg.rag_mode === 'general'" class="fallback-hint">
            通用知识回答（笔记库中无相关内容）
          </div>

          <!-- 今日学习汇总卡片 -->
          <div v-if="msg.daily_summary" class="summary-card">
            <div class="summary-header">
              <span class="summary-date">{{ msg.daily_summary.date }}</span>
              <span v-if="msg.daily_summary.streak" class="summary-streak">🔥 连续 {{ msg.daily_summary.streak }} 天</span>
            </div>
            <div class="summary-stats">
              <div class="summary-stat">
                <span class="stat-num">{{ msg.daily_summary.today_notes_count }}</span>
                <span class="stat-label">今日笔记</span>
              </div>
              <div class="summary-stat">
                <span class="stat-num">{{ msg.daily_summary.today_reviews_count }}</span>
                <span class="stat-label">今日复习</span>
              </div>
              <div class="summary-stat">
                <span class="stat-num">{{ msg.daily_summary.total_notes }}</span>
                <span class="stat-label">笔记总数</span>
              </div>
            </div>
            <div class="summary-tags-row" v-if="msg.daily_summary.good_categories?.length || msg.daily_summary.weak_categories?.length">
              <div v-if="msg.daily_summary.good_categories?.length" class="summary-tag-group">
                <span class="stg-label good">✅ 擅长</span>
                <span v-for="c in msg.daily_summary.good_categories.slice(0,4)" :key="c" class="stg-item good-item">{{ c }}</span>
              </div>
              <div v-if="msg.daily_summary.weak_categories?.length" class="summary-tag-group">
                <span class="stg-label weak">⚠️ 薄弱</span>
                <span v-for="c in msg.daily_summary.weak_categories.slice(0,4)" :key="c" class="stg-item weak-item">{{ c }}</span>
              </div>
            </div>
            <div class="summary-today-notes" v-if="msg.daily_summary.today_notes?.length">
              <div class="stn-title">今日新增笔记</div>
              <div v-for="n in msg.daily_summary.today_notes.slice(0,5)" :key="n.id" class="stn-item"
                   @click="openChatDetail({ note_id: n.id, title: n.title, category: n.category })">
                <span class="badge badge-category">{{ n.category }}</span>
                <span class="stn-name">{{ n.title }}</span>
              </div>
            </div>
            <button class="summary-email-btn" @click="startSendEmail">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:14px;height:14px;"><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/><polyline points="22,6 12,13 2,6"/></svg>
              发送到邮箱
            </button>
          </div>

          <!-- 邮件发送表单 -->
          <div v-if="msg.email_form" class="email-form-card">
            <div class="ef-title">📧 发送学习报告</div>
            <div class="ef-desc">输入你的QQ邮箱地址，将今日学习报告发送到你的邮箱</div>
            <div class="ef-row">
              <input v-model="emailInput" class="ef-input" type="email" placeholder="例如：123456@qq.com" @keydown.enter="submitSendEmail" />
              <button class="ef-btn" :disabled="emailSending || !emailInput.trim()" @click="submitSendEmail">
                {{ emailSending ? '发送中...' : '发送' }}
              </button>
            </div>
            <div v-if="emailResult" :class="['ef-result', emailResult.ok ? 'ef-ok' : 'ef-err']">
              {{ emailResult.msg }}
            </div>
            <div class="ef-note">* 需要先在后端设置 EMAIL_SENDER（发件QQ邮箱）和 EMAIL_PASSWORD（授权码），<a href="https://service.mail.qq.com/detail/0/75" target="_blank" style="color:var(--accent)">如何获取授权码？</a></div>
          </div>

          <div v-if="msg.notes && msg.notes.length > 0" class="notes-list">
            <div v-for="note in msg.notes.slice(0,5)" :key="note.id" class="notes-item" @click="openChatDetail({ note_id: note.id, title: note.title, category: note.category })">
              <span class="badge badge-category">{{ note.category }}</span>
              {{ note.title }}
            </div>
            <div v-if="msg.notes.length > 5" class="notes-more">...共 {{ msg.notes.length }} 条</div>
          </div>
        </div>
      </div>

      <!-- Typing -->
      <div v-if="loading" class="msg-row assistant">
        <div class="msg-bubble typing-bubble">
          <span class="typing-dot"></span>
          <span class="typing-dot"></span>
          <span class="typing-dot"></span>
        </div>
      </div>
    </div>

    <!-- Input -->
    <div class="input-area">
      <div v-if="attachedFile" class="file-chips">
        <div class="file-chip">
          <span class="file-chip-name">{{ attachedFile.original_name }}</span>
          <button class="file-chip-remove" @click="removeFile">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="chip-x"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>
      </div>
      <div class="input-row">
        <button class="attach-btn" @click="openFilePicker" :disabled="loading" title="上传文件">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="attach-svg">
            <path d="M21.44 11.05l-9.19 9.19a6 6 0 01-8.49-8.49l9.19-9.19a4 4 0 015.66 5.66l-9.2 9.19a2 2 0 01-2.83-2.83l8.49-8.48"/>
          </svg>
        </button>
        <input
          type="file"
          ref="fileInput"
          multiple
          accept=".txt,.md,.pdf,.docx,.doc,.pptx,.png,.jpg,.jpeg,.gif,.webp,.bmp,.py,.js,.ts,.html,.css,.json,.xml,.yaml,.yml,.c,.cpp,.h,.java,.go,.rs"
          @change="handleFileSelect"
          style="display:none"
        />
        <textarea
          v-model="inputText"
          class="chat-input"
          placeholder="输入消息..."
          @keydown.enter.exact.prevent="sendMessage"
          @keydown.enter.shift.exact="inputText += '\n'"
          rows="1"
          ref="inputEl"
        ></textarea>
        <button class="send-btn" @click="sendMessage" :disabled="loading || !inputText.trim()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="send-svg">
            <line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/>
          </svg>
        </button>
      </div>
    </div>

    <!-- 笔记详情弹窗 -->
    <div v-if="chatDetailNote" class="modal-overlay" @click.self="chatDetailNote = null">
      <div class="modal modal--detail">
        <div class="modal-header">
          <h3>{{ chatDetailNote.title }}</h3>
          <button class="modal-close" @click="chatDetailNote = null">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="close-svg"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>
        <div class="modal-body">
          <div class="detail-meta">
            <span class="badge badge-category">{{ chatDetailNote.category }}</span>
            <span v-if="chatDetailNote.source_type && chatDetailNote.source_type !== 'manual'" class="source-tag">{{ chatDetailNote.source_type }}</span>
            <span class="note-date">{{ formatDate(chatDetailNote.updated_at) }}</span>
          </div>
          <div class="detail-content" v-html="renderMd(chatDetailNote.content)"></div>
          <div v-if="chatDetailNote.keywords" class="detail-keywords">
            <span v-for="kw in splitKeywords(chatDetailNote.keywords)" :key="kw" class="kw-tag">{{ kw }}</span>
          </div>
          <div v-if="chatDetailStructure" class="detail-structure">
            <div v-if="chatDetailStructure.chapters?.length" class="struct-section">
              <h4>章节结构</h4>
              <ul>
                <li v-for="(ch, i) in chatDetailStructure.chapters.slice(0, 15)" :key="i" :style="{ marginLeft: (ch.level - 1) * 16 + 'px' }">
                  {{ '#'.repeat(ch.level) }} {{ ch.title }}
                </li>
              </ul>
            </div>
            <div v-if="chatDetailStructure.formulas?.length" class="struct-section">
              <h4>公式索引</h4>
              <ul>
                <li v-for="(f, i) in chatDetailStructure.formulas.slice(0, 10)" :key="i">
                  <code>{{ f.latex }}</code> — {{ f.context }}
                </li>
              </ul>
            </div>
            <div v-if="chatDetailStructure.tables?.length" class="struct-section">
              <h4>表格</h4>
              <ul>
                <li v-for="(t, i) in chatDetailStructure.tables.slice(0, 10)" :key="i">
                  {{ t.caption || '表格 ' + (i+1) }}（{{ t.rows }}行 × {{ t.cols }}列）
                </li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, nextTick, onMounted } from 'vue'
import { chatApi, notesApi, quizApi, wrongBookApi } from '@/api'
import { marked } from 'marked'
import axios from 'axios'

// 配置 marked
marked.setOptions({ breaks: true, gfm: true })

const emit = defineEmits(['notes-changed'])

const messages = ref([])
const inputText = ref('')
const loading = ref(false)
const messagesEl = ref(null)
const inputEl = ref(null)
const fileInput = ref(null)
const attachedFile = ref(null)

// 聊天内笔记详情
const chatDetailNote = ref(null)
const chatDetailStructure = ref(null)
const fetchingDetail = ref(false)

const tips = [
  { text: '查看今日学习数据' },
  { text: '帮我出 5 道选择题测试一下' },
  { text: '给我学习建议' },
  { text: '查看今日学习报告' },
  { text: '帮我打卡' },
  { text: '导出最近的笔记' },
  { text: '帮我划一下笔记重点' },
  { text: '记一下错题' },
  { text: '每日一言' },
]

// 邮件发送状态
const emailInput = ref('')
const emailSending = ref(false)
const emailResult = ref(null)
const pendingSummaryMsgIndex = ref(-1)

// ── 聊天内答题状态 ────────────────────────────────────────────
// key: 消息索引, value: { currentIndex, answers:{qi:answer}, feedback:{qi:'correct'|'wrong'}, fillInputs:{qi:text}, submitted }
const quizSessions = reactive({})

function initQuizSession(msgIdx, totalQ) {
  quizSessions[msgIdx] = {
    currentIndex: 0,
    answers: {},
    feedback: {},
    fillInputs: {},
    submitted: false,
    totalQ
  }
}

function qType(q) { return q?.question_type || 'choice' }

function isQuizCorrect(msgIdx, qi) {
  const session = quizSessions[msgIdx]
  if (!session) return false
  const q = getQuizQuestion(msgIdx, qi)
  if (!q) return false
  const userAns = session.answers[qi]
  if (userAns === undefined || userAns === null) return false
  if (qType(q) === 'fill') {
    return String(userAns).trim().toLowerCase() === String(q.correct_index).trim().toLowerCase()
  }
  return Number(userAns) === Number(q.correct_index)
}

function getQuizQuestion(msgIdx, qi) {
  const msg = messages.value[msgIdx]
  return msg?.quiz?.questions?.[qi] || null
}

function submitQuizAnswer(msgIdx, qi, answer) {
  const session = quizSessions[msgIdx]
  if (!session) return
  session.answers[qi] = answer
  session.feedback[qi] = isQuizCorrect(msgIdx, qi) ? 'correct' : 'wrong'
  // 自动跳下一题
  if (qi < session.totalQ - 1) {
    session.currentIndex = qi + 1
  }
  scrollToBottom()
}

function quizPrevQuestion(msgIdx) {
  const session = quizSessions[msgIdx]
  if (session && session.currentIndex > 0) {
    session.currentIndex--
  }
}

function quizNextQuestion(msgIdx) {
  const session = quizSessions[msgIdx]
  if (session && session.currentIndex < session.totalQ - 1) {
    session.currentIndex++
  }
}

function submitAllQuiz(msgIdx) {
  const session = quizSessions[msgIdx]
  if (!session) return
  session.submitted = true
  session.currentIndex = 0 // 回到第一题看结果
  scrollToBottom()
}

async function quizAddToWrongBook(msgIdx, qi) {
  const q = getQuizQuestion(msgIdx, qi)
  if (!q) return
  try {
    await wrongBookApi.add({
      question: q.question,
      options: q.options || [],
      correct_index: q.correct_index,
      user_index: quizSessions[msgIdx]?.answers[qi] ?? '',
      question_type: qType(q),
      explanation: typeof q.explanation === 'object' ? JSON.stringify(q.explanation) : (q.explanation || ''),
      category: '聊天出题'
    })
    // 标记已添加
    const session = quizSessions[msgIdx]
    if (!session._wrongBookAdded) session._wrongBookAdded = {}
    session._wrongBookAdded[qi] = true
  } catch (e) {
    alert('加入错题本失败：' + e.message)
  }
}

async function quizAddAllWrongToBook(msgIdx) {
  const session = quizSessions[msgIdx]
  const msg = messages.value[msgIdx]
  if (!session || !msg?.quiz) return
  const questions = msg.quiz.questions
  let count = 0
  for (let qi = 0; qi < questions.length; qi++) {
    if (isQuizCorrect(msgIdx, qi)) continue
    if (session._wrongBookAdded?.[qi]) continue // 已添加过
    const q = questions[qi]
    try {
      await wrongBookApi.add({
        question: q.question,
        options: q.options || [],
        correct_index: q.correct_index,
        user_index: session.answers[qi] ?? '',
        question_type: qType(q),
        explanation: typeof q.explanation === 'object' ? JSON.stringify(q.explanation) : (q.explanation || ''),
        category: '聊天出题'
      })
      if (!session._wrongBookAdded) session._wrongBookAdded = {}
      session._wrongBookAdded[qi] = true
      count++
    } catch (e) { /* ignore */ }
  }
  if (count > 0) alert(`已将 ${count} 道错题加入错题本`)
  else alert('没有新的错题需要添加')
}

function renderMd(text) {
  if (!text) return ''
  // 先用 marked 渲染
  let html = marked.parse(text)
  // 给 table 加 wrapper 以便移动端滚动
  html = html.replace(/<table>/g, '<div class="md-table-wrap"><table>')
  html = html.replace(/<\/table>/g, '</table></div>')
  return html
}

function splitKeywords(kw) {
  return kw ? kw.split(',').map(k => k.trim()).filter(Boolean) : []
}

function formatDate(d) {
  if (!d) return ''
  const dt = new Date(d)
  return `${dt.getMonth() + 1}/${dt.getDate()} ${String(dt.getHours()).padStart(2, '0')}:${String(dt.getMinutes()).padStart(2, '0')}`
}

// 学习看板卡片 — 迷你柱状图高度（最大 40px）
function barHeight(duration) {
  const maxH = 40, minH = 4
  const v = Number(duration) || 0
  if (v <= 0) return minH
  return Math.max(minH, Math.min(maxH, (v / 120) * maxH))
}

// 学习看板卡片 — 7日汇总（从 trend 数组计算）
function trendTotal(ls) {
  const arr = ls?.trend || []
  return {
    notes: arr.reduce((s, d) => s + (d.note_count || 0), 0),
    dur: arr.reduce((s, d) => s + (d.study_duration || 0), 0),
    reviews: arr.reduce((s, d) => s + (d.review_count || 0), 0)
  }
}

function scrollToBottom() {
  nextTick(() => {
    if (messagesEl.value) {
      messagesEl.value.scrollTop = messagesEl.value.scrollHeight
    }
  })
}

function sendQuickMsg(text) {
  inputText.value = text
  sendMessage()
}

async function openChatDetail(src) {
  // src: { note_id, title, category } — 来自 sources 或 notes 列表
  fetchingDetail.value = true
  try {
    const note = await notesApi.get(src.note_id)
    chatDetailNote.value = note
    try { chatDetailStructure.value = JSON.parse(note.structure || '{}') } catch { chatDetailStructure.value = {} }
  } catch (err) {
    alert('获取笔记详情失败：' + err.message)
  } finally {
    fetchingDetail.value = false
  }
}

function openFilePicker() {
  fileInput.value?.click()
}

async function handleFileSelect(e) {
  const files = e.target.files
  if (!files || files.length === 0) return
  const file = files[0]
  const formData = new FormData()
  formData.append('file', file)
  attachedFile.value = { original_name: file.name, uploading: true }
  try {
    const data = await chatApi.upload(formData)
    attachedFile.value = {
      file_id: data.file_id,
      original_name: data.original_name,
      preview: data.preview,
      uploading: false
    }
  } catch (err) {
    attachedFile.value = null
    alert('文件上传失败：' + err.message)
  } finally {
    e.target.value = ''
  }
}

async function removeFile() {
  if (!attachedFile.value?.file_id) return
  const fileId = attachedFile.value.file_id
  attachedFile.value = null
  try { await chatApi.removeFile(fileId) } catch { /* ignore */ }
}

async function sendMessage() {
  const text = inputText.value.trim()
  if (!text || loading.value) return

  const fileId = attachedFile.value?.file_id || null
  const fileName = attachedFile.value?.original_name || null
  let displayText = text
  if (fileName) displayText = `[文件: ${fileName}]\n${text}`

  messages.value.push({ role: 'user', content: displayText })
  inputText.value = ''
  loading.value = true
  scrollToBottom()

  const lastAssistant = [...messages.value].reverse().find(m => m.role === 'assistant')

  try {
    const data = await chatApi.send(text, lastAssistant?.content || null, fileId)
    const msg = { role: 'assistant', content: data.reply }
    if (data.note) msg.note = data.note
    if (data.notes) msg.notes = data.notes
    if (data.sources) msg.sources = data.sources
    if (data.rag_mode) msg.rag_mode = data.rag_mode
    if (data.file) msg.file = data.file
    if (data.daily_summary) msg.daily_summary = data.daily_summary
    if (data.quiz) { msg.quiz = data.quiz; msg.quiz_keywords = data.quiz_keywords }
    if (data.explain_question) msg.explain_question = data.explain_question
    if (data.wrong_book_added !== undefined) msg.wrong_book_added = data.wrong_book_added
    if (data.quiz_report) msg.quiz_report = data.quiz_report
    if (data.learning_stats) msg.learning_stats = data.learning_stats
    if (data.learning_alerts) msg.learning_alerts = data.learning_alerts
    if (data.learning_suggestions) msg.learning_suggestions = data.learning_suggestions
    if (data.import_result) msg.import_result = data.import_result
    if (data.export_info) msg.export_info = data.export_info
    if (data.guidance) msg.guidance = data.guidance
    if (data.checkin_result) msg.checkin_result = data.checkin_result
    const msgIdx = messages.value.length
    messages.value.push(msg)

    // 出题消息 → 自动初始化答题会话
    if (data.quiz && data.quiz.questions?.length > 0) {
      initQuizSession(msgIdx, data.quiz.questions.length)
    }

    if (['add_note', 'search_note', 'list_notes', 'import_file'].includes(data.intent)) {
      emit('notes-changed')
    }

    // 操作后增量检测异常（笔记/打卡/出题等会改变学习数据）
    if (['add_note', 'update_note', 'delete_note', 'do_checkin', 'import_file', 'generate_quiz'].includes(data.intent)) {
      setTimeout(() => checkAnomalies(), 500)
    }
  } catch (err) {
    messages.value.push({ role: 'assistant', content: `请求失败：${err.message}` })
  } finally {
    loading.value = false
    attachedFile.value = null
    scrollToBottom()
  }
}

function startSendEmail() {
  // 在消息列表末尾插入一个邮件表单消息
  emailInput.value = ''
  emailResult.value = null
  pendingSummaryMsgIndex.value = messages.value.length
  messages.value.push({ role: 'assistant', content: '', email_form: true })
  scrollToBottom()
}

async function submitSendEmail() {
  const email = emailInput.value.trim()
  if (!email || emailSending.value) return
  emailSending.value = true
  emailResult.value = null
  try {
    const res = await axios.post('/api/summary/send_email', { email })
    emailResult.value = { ok: true, msg: `✅ 学习报告已成功发送到 ${email}！请查收邮件。` }
  } catch (err) {
    const errMsg = err.response?.data?.error || err.message
    emailResult.value = { ok: false, msg: `❌ 发送失败：${errMsg}` }
  } finally {
    emailSending.value = false
  }
}

// ── 自动异常检测 + 智能体主动提醒 ──────────────────────────
let lastAutoCheckTime = 0
const AUTO_CHECK_DEBOUNCE = 30000 // 30秒内不重复检测

async function checkAnomalies() {
  const now = Date.now()
  if (now - lastAutoCheckTime < AUTO_CHECK_DEBOUNCE) return
  lastAutoCheckTime = now

  try {
    const res = await fetch('http://localhost:5000/api/anomalies/auto-check?silent=false')
    const data = await res.json()
    if (data.alerts && data.alerts.length > 0) {
      // 已有消息中没有同样的 proactive 告警才插入
      const existingProactive = messages.value.some(m => m.proactive && m._alertCount === data.count)
      if (!existingProactive) {
        const msg = {
          role: 'assistant',
          content: '',
          proactive: true,
          _alertCount: data.count,
          learning_alerts: { alerts: data.alerts, count: data.count }
        }
        if (data.suggestions && data.suggestions.length > 0) {
          msg.learning_suggestions = { suggestions: data.suggestions }
        }
        messages.value.push(msg)
        scrollToBottom()
      }
    }
  } catch { /* ignore */ }
}

onMounted(async () => {
  inputEl.value?.focus()
  // 自动检测异常 + 智能建议
  await checkAnomalies()
})
</script>

<style scoped>
.chat-page {
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--bg);
}

/* ── Messages ────────────────────────────────────────────── */
.messages-wrap {
  flex: 1;
  overflow-y: auto;
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

/* ── Welcome ─────────────────────────────────────────────── */
.welcome {
  text-align: center;
  padding: 60px 20px;
  max-width: 560px;
  margin: auto;
}
.welcome-title {
  font-size: 20px;
  font-weight: 600;
  margin-bottom: 6px;
  color: var(--text);
  letter-spacing: -.01em;
}
.welcome-title::after {
  content: '';
  display: block;
  width: 32px;
  height: 3px;
  background: var(--accent);
  border-radius: 2px;
  margin: 10px auto 0;
}
.welcome-desc {
  color: var(--text-tertiary);
  margin-bottom: 24px;
  font-size: 14px;
}
.tips-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
  max-width: 480px;
  margin: 0 auto;
}
.tip-card {
  padding: 10px 14px;
  background: var(--surface);
  border-radius: 8px;
  border: 1px solid var(--border);
  cursor: pointer;
  font-size: 13px;
  transition: all .15s;
  text-align: left;
  color: var(--text-secondary);
}
.tip-card:hover {
  border-color: var(--accent-soft);
  background: var(--accent-light);
  color: var(--accent);
}
.tip-text {
  line-height: 1.5;
}

/* ── Messages ────────────────────────────────────────────── */
.msg-row {
  display: flex;
  max-width: 720px;
}
.msg-row.user {
  margin-left: auto;
}
.msg-row.assistant {
  margin-right: auto;
}

.msg-bubble {
  max-width: 100%;
  padding: 10px 14px;
  border-radius: 10px;
  font-size: 14px;
  line-height: 1.6;
  word-break: break-word;
}
.msg-row.user .msg-bubble {
  background: var(--accent-light);
  color: var(--text);
}
.msg-row.assistant .msg-bubble {
  background: var(--surface);
  color: var(--text);
  border: 1px solid var(--border);
}

/* ── 消息内 Markdown 渲染样式 ──────────────────────────────── */
.msg-content :deep(h1),
.msg-content :deep(h2),
.msg-content :deep(h3),
.msg-content :deep(h4),
.msg-content :deep(h5),
.msg-content :deep(h6) {
  margin: 1em 0 .4em;
  font-weight: 600;
  line-height: 1.3;
  color: var(--text);
}
.msg-content :deep(h1) { font-size: 1.3em; }
.msg-content :deep(h2) { font-size: 1.15em; }
.msg-content :deep(h3) { font-size: 1.05em; }
.msg-content :deep(h4) { font-size: 1em; }
.msg-content :deep(h5),
.msg-content :deep(h6) { font-size: .92em; color: var(--text-secondary); }

.msg-content :deep(p) { margin: .4em 0; }
.msg-content :deep(p:first-child) { margin-top: 0; }
.msg-content :deep(p:last-child) { margin-bottom: 0; }

.msg-content :deep(ul),
.msg-content :deep(ol) {
  margin: .4em 0;
  padding-left: 1.4em;
}
.msg-content :deep(li) { margin: .15em 0; }

.msg-content :deep(strong) { font-weight: 600; color: var(--text); }
.msg-content :deep(em) { font-style: italic; }

.msg-content :deep(code) {
  background: var(--accent-light);
  padding: 1px 5px;
  border-radius: 4px;
  font-size: .88em;
  font-family: 'SF Mono', 'Fira Code', 'Consolas', monospace;
  color: var(--accent);
}
.msg-content :deep(pre) {
  background: #1e293b;
  color: #e2e8f0;
  padding: 12px 14px;
  border-radius: 8px;
  overflow-x: auto;
  margin: .6em 0;
  font-size: .85em;
  line-height: 1.55;
}
.msg-content :deep(pre code) {
  background: none;
  padding: 0;
  color: inherit;
  font-size: inherit;
}

.msg-content :deep(blockquote) {
  border-left: 3px solid var(--accent-soft);
  margin: .5em 0;
  padding: .3em .8em;
  color: var(--text-secondary);
  background: var(--bg);
  border-radius: 0 6px 6px 0;
}

.msg-content :deep(a) {
  color: var(--accent);
  text-decoration: underline;
}

.msg-content :deep(hr) {
  border: none;
  border-top: 1px solid var(--border);
  margin: .8em 0;
}

.msg-content :deep(.md-table-wrap) {
  overflow-x: auto;
  margin: .6em 0;
}
.msg-content :deep(table) {
  border-collapse: collapse;
  width: 100%;
  font-size: .85em;
}
.msg-content :deep(th),
.msg-content :deep(td) {
  border: 1px solid var(--border);
  padding: 5px 10px;
  text-align: left;
}
.msg-content :deep(th) {
  background: var(--accent-light);
  font-weight: 600;
}

/* Typing */
.typing-bubble {
  display: flex;
  gap: 4px;
  align-items: center;
  padding: 14px 18px;
}
.typing-dot {
  width: 7px;
  height: 7px;
  background: var(--accent);
  border-radius: 50%;
  opacity: .4;
  animation: bounce .8s infinite;
}
.typing-dot:nth-child(2) { animation-delay: .15s; }
.typing-dot:nth-child(3) { animation-delay: .3s; }
@keyframes bounce {
  0%, 60%, 100% { transform: translateY(0); }
  30% { transform: translateY(-5px); }
}

/* ── Sub-elements ────────────────────────────────────────── */
.file-ref {
  margin-top: 6px;
  padding: 5px 10px;
  font-size: 11px;
  color: var(--text-secondary);
  background: var(--accent-light);
  border-radius: 6px;
  display: inline-flex;
  align-items: center;
}

.note-mini {
  margin-top: 8px;
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 14px;
  font-size: 13px;
  cursor: pointer;
  transition: border-color .15s, background .15s;
}
.note-mini:hover {
  border-color: var(--accent-soft);
  background: var(--accent-light);
}
.note-mini-title { font-weight: 600; margin-bottom: 4px; }
.note-mini-meta { display: flex; align-items: center; gap: 8px; }
.note-kw { color: var(--text-tertiary); font-size: 12px; }

.sources-box {
  margin-top: 8px;
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
}
.sources-title {
  padding: 6px 12px;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary);
  border-bottom: 1px solid var(--border);
  background: var(--surface);
}
.source-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 12px;
  font-size: 12px;
  cursor: pointer;
  transition: background .08s;
  border-bottom: 1px solid var(--border-light);
}
.source-item:last-child { border-bottom: none; }
.source-item:hover { background: var(--surface); }
.source-title { flex: 1; font-weight: 500; color: var(--text); }
.source-sim {
  font-size: 10px;
  color: var(--text-tertiary);
  background: var(--accent-light);
  padding: 1px 5px;
  border-radius: 4px;
}

.fallback-hint {
  margin-top: 8px;
  padding: 6px 12px;
  font-size: 11px;
  color: var(--text-tertiary);
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 6px;
  text-align: center;
}

/* ── 今日学习汇总卡片 ─────────────────────────────────────── */
.summary-card {
  margin-top: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
  font-size: 13px;
}
.summary-header {
  background: linear-gradient(135deg, var(--accent), var(--accent-violet, #7c3aed));
  padding: 12px 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.summary-date { color: rgba(255,255,255,.85); font-size: 12px; }
.summary-streak { color: #fff; font-size: 13px; font-weight: 600; }
.summary-stats {
  display: flex;
  border-bottom: 1px solid var(--border);
}
.summary-stat {
  flex: 1;
  text-align: center;
  padding: 14px 0;
  border-right: 1px solid var(--border);
}
.summary-stat:last-child { border-right: none; }
.stat-num { display: block; font-size: 22px; font-weight: 700; color: var(--accent); line-height: 1; }
.stat-label { display: block; font-size: 11px; color: var(--text-tertiary); margin-top: 4px; }
.summary-tags-row {
  padding: 10px 14px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  border-bottom: 1px solid var(--border);
}
.summary-tag-group { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.stg-label { font-size: 11px; font-weight: 600; white-space: nowrap; }
.stg-label.good { color: #059669; }
.stg-label.weak { color: #e11d48; }
.stg-item { font-size: 12px; padding: 2px 8px; border-radius: 20px; }
.good-item { background: #dcfce7; color: #059669; }
.weak-item { background: #ffe4e6; color: #e11d48; }
.summary-today-notes {
  padding: 10px 14px;
  border-bottom: 1px solid var(--border);
}
.stn-title { font-size: 11px; color: var(--text-tertiary); margin-bottom: 6px; }
.stn-item {
  display: flex; align-items: center; gap: 8px; padding: 4px 0;
  cursor: pointer; border-radius: 6px; transition: background .15s;
}
.stn-item:hover { background: var(--accent-light); padding: 4px 6px; margin: 0 -6px; }
.stn-name { font-size: 13px; color: var(--text); flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.summary-email-btn {
  display: flex; align-items: center; gap: 6px;
  margin: 10px 14px 12px;
  padding: 7px 14px;
  background: var(--accent-light);
  border: 1px solid var(--accent-soft);
  border-radius: 8px;
  color: var(--accent);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background .15s;
}
.summary-email-btn:hover { background: var(--accent-soft); }

/* ── 邮件表单卡片 ─────────────────────────────────────────── */
.email-form-card {
  margin-top: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px;
  font-size: 13px;
}
.ef-title { font-size: 14px; font-weight: 600; margin-bottom: 6px; }
.ef-desc { color: var(--text-secondary); font-size: 12px; margin-bottom: 10px; line-height: 1.6; }
.ef-row { display: flex; gap: 8px; }
.ef-input {
  flex: 1;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 13px;
  background: var(--bg);
  color: var(--text);
  outline: none;
  transition: border-color .15s;
}
.ef-input:focus { border-color: var(--accent); }
.ef-btn {
  padding: 8px 16px;
  background: var(--accent);
  color: #fff;
  border: none;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: opacity .15s;
}
.ef-btn:disabled { opacity: .5; cursor: not-allowed; }
.ef-result { margin-top: 8px; font-size: 12px; padding: 6px 10px; border-radius: 6px; }
.ef-ok { background: #dcfce7; color: #059669; }
.ef-err { background: #ffe4e6; color: #e11d48; }
.ef-note { margin-top: 8px; font-size: 11px; color: var(--text-tertiary); line-height: 1.6; }

.notes-list {
  margin-top: 8px;
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
}
.notes-item {
  padding: 7px 12px;
  font-size: 13px;
  border-bottom: 1px solid var(--border-light);
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  transition: background .08s;
}
.notes-item:hover { background: var(--surface); }
.notes-item:last-child { border-bottom: none; }
.notes-more { padding: 5px 12px; color: var(--text-tertiary); font-size: 11px; }

/* ── Input ───────────────────────────────────────────────── */
.input-area {
  padding: 12px 20px;
  background: var(--surface);
  border-top: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.file-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.file-chip {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  background: var(--accent-light);
  border: 1px solid var(--border);
  border-radius: 6px;
  font-size: 12px;
  animation: chipIn .15s ease;
}
.file-chip-name {
  color: var(--text-secondary);
  font-weight: 500;
  max-width: 180px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.file-chip-remove {
  background: none;
  border: none;
  cursor: pointer;
  color: var(--text-tertiary);
  padding: 0;
  display: flex;
  transition: color .1s;
}
.file-chip-remove:hover { color: var(--danger); }
.chip-x { width: 12px; height: 12px; }
@keyframes chipIn {
  from { opacity: 0; transform: scale(.9); }
  to { opacity: 1; transform: scale(1); }
}

.input-row {
  display: flex;
  gap: 8px;
  align-items: flex-end;
}

.attach-btn {
  width: 36px;
  height: 36px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all .1s;
  flex-shrink: 0;
  color: var(--text-tertiary);
}
.attach-btn:hover {
  border-color: var(--accent-soft);
  background: var(--accent-light);
  color: var(--accent);
}
.attach-btn:disabled { opacity: .4; cursor: not-allowed; }
.attach-svg { width: 18px; height: 18px; }

.chat-input {
  flex: 1;
  padding: 9px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 14px;
  font-family: inherit;
  resize: none;
  outline: none;
  transition: border-color .12s;
  max-height: 120px;
  overflow-y: auto;
  background: var(--surface);
  color: var(--text);
}
.chat-input:focus {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(79, 70, 229, .08);
}
.chat-input::placeholder {
  color: var(--text-tertiary);
}

.send-btn {
  width: 36px;
  height: 36px;
  border-radius: 8px;
  border: 1px solid var(--accent);
  background: var(--accent);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all .1s;
  flex-shrink: 0;
  color: var(--text-inverse);
}
.send-btn:hover:not(:disabled) {
  background: var(--accent-hover);
  border-color: var(--accent-hover);
}
.send-btn:disabled {
  opacity: .4;
  cursor: not-allowed;
}
.send-svg { width: 16px; height: 16px; }

/* ── 详情弹窗 ────────────────────────────────────────────── */
.modal-overlay {
  position: fixed; inset: 0; background: rgba(0,0,0,.3);
  display: flex; align-items: center; justify-content: center;
  z-index: 1000; padding: 20px;
}
.modal {
  background: var(--surface); border-radius: 16px;
  width: 100%; max-width: 520px;
  box-shadow: var(--shadow-lg); border: 1px solid var(--border);
  overflow: hidden;
}
.modal--detail { max-width: 680px; }
.modal-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 16px 20px; border-bottom: 1px solid var(--border);
}
.modal-header h3 { font-size: 15px; font-weight: 600; }
.modal-close {
  background: none; border: none; cursor: pointer;
  color: var(--text-tertiary); padding: 4px; border-radius: 4px;
  display: flex; transition: all .1s;
}
.modal-close:hover { background: var(--accent-light); color: var(--text); }
.close-svg { width: 16px; height: 16px; }
.modal-body { padding: 20px; }

.detail-meta {
  display: flex; align-items: center; gap: 8px;
  margin-bottom: 12px; flex-wrap: wrap;
}
.detail-content {
  font-size: 14px; line-height: 1.8;
  word-break: break-word; background: var(--bg);
  border-radius: 8px; padding: 14px; max-height: 360px; overflow-y: auto;
}
/* 详情弹窗内也支持 Markdown */
.detail-content :deep(h1) { font-size: 1.3em; margin: .8em 0 .3em; font-weight: 700; }
.detail-content :deep(h2) { font-size: 1.15em; margin: .7em 0 .3em; font-weight: 600; }
.detail-content :deep(h3) { font-size: 1.05em; margin: .6em 0 .25em; font-weight: 600; }
.detail-content :deep(h4),
.detail-content :deep(h5),
.detail-content :deep(h6) { font-size: .95em; margin: .5em 0 .2em; font-weight: 600; color: var(--text-secondary); }
.detail-content :deep(p) { margin: .3em 0; }
.detail-content :deep(ul),
.detail-content :deep(ol) { margin: .3em 0; padding-left: 1.4em; }
.detail-content :deep(li) { margin: .1em 0; }
.detail-content :deep(strong) { font-weight: 600; }
.detail-content :deep(code) { background: var(--accent-light); padding: 1px 5px; border-radius: 3px; font-size: .88em; color: var(--accent); }
.detail-content :deep(pre) { background: #1e293b; color: #e2e8f0; padding: 10px 12px; border-radius: 8px; overflow-x: auto; margin: .5em 0; font-size: .85em; line-height: 1.5; }
.detail-content :deep(pre code) { background: none; padding: 0; color: inherit; }
.detail-content :deep(blockquote) { border-left: 3px solid var(--accent-soft); margin: .4em 0; padding: .2em .7em; color: var(--text-secondary); }
.detail-content :deep(table) { border-collapse: collapse; width: 100%; font-size: .85em; margin: .5em 0; }
.detail-content :deep(th),
.detail-content :deep(td) { border: 1px solid var(--border); padding: 4px 8px; text-align: left; }
.detail-content :deep(th) { background: var(--accent-light); font-weight: 600; }
.detail-content :deep(hr) { border: none; border-top: 1px solid var(--border); margin: .6em 0; }
.detail-keywords {
  display: flex; flex-wrap: wrap; gap: 4px; margin-top: 10px;
}
.kw-tag {
  font-size: 11px; background: var(--accent-light);
  color: var(--accent); padding: 1px 6px; border-radius: 3px; font-weight: 500;
}
.source-tag {
  font-size: 11px; background: var(--accent-soft);
  color: var(--accent); padding: 0 5px; border-radius: 3px; font-weight: 500;
}
.note-date { font-size: 11px; color: var(--text-tertiary); white-space: nowrap; }
.detail-structure { margin-top: 14px; }
.struct-section {
  background: var(--bg); border: 1px solid var(--border);
  border-radius: 8px; padding: 10px 14px; margin-bottom: 8px;
}
.struct-section h4 { font-size: 12px; margin-bottom: 6px; color: var(--text-secondary); }
.struct-section ul {
  margin: 0; padding-left: 18px; font-size: 13px; line-height: 1.6;
}
.struct-section code {
  background: var(--accent-light); padding: 1px 5px;
  border-radius: 3px; font-size: 11px;
}

/* ═══════════════════════════════════════════════════════════ */
/*  聊天内答题卡片 (chat-quiz-card)                          */
/* ═══════════════════════════════════════════════════════════ */
.chat-quiz-card {
  margin-top: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
  font-size: 13px;
}
.cqc-header {
  background: linear-gradient(135deg, #4f46e5, #7c3aed);
  padding: 10px 14px;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.cqc-badge { color: #fff; font-weight: 600; font-size: 13px; }
.cqc-kw { color: rgba(255,255,255,.75); font-size: 11px; }
.cqc-done-badge { color: #fff; font-size: 11px; background: rgba(255,255,255,.2); padding: 2px 8px; border-radius: 20px; margin-left: auto; }

.cqc-progress {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--border);
}
.cqc-progress-bar {
  flex: 1;
  height: 4px;
  background: var(--border);
  border-radius: 2px;
  overflow: hidden;
}
.cqc-progress-fill {
  height: 100%;
  background: var(--accent);
  border-radius: 2px;
  transition: width .3s;
}
.cqc-progress-text { font-size: 11px; color: var(--text-tertiary); white-space: nowrap; }

.cqc-question {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  padding: 12px 14px 8px;
}
.cqc-qnum { font-weight: 700; color: var(--accent); font-size: 15px; flex-shrink: 0; }
.cqc-qtext { flex: 1; line-height: 1.6; color: var(--text); }
.cqc-type-tag {
  font-size: 10px;
  background: var(--accent-light);
  color: var(--accent);
  padding: 1px 6px;
  border-radius: 4px;
  white-space: nowrap;
  flex-shrink: 0;
}

/* 选择题 */
.cqc-options {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 0 14px 10px;
}
.cqc-option-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg);
  cursor: pointer;
  font-size: 13px;
  color: var(--text);
  transition: all .12s;
  text-align: left;
}
.cqc-option-btn:hover:not(:disabled) {
  border-color: var(--accent-soft);
  background: var(--accent-light);
}
.cqc-option-btn:disabled { cursor: default; }
.cqc-selected { border-color: var(--accent); background: var(--accent-light); }
.cqc-correct { border-color: #059669; background: #dcfce7; }
.cqc-wrong { border-color: #e11d48; background: #ffe4e6; }
.cqc-opt-letter {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--border);
  color: var(--text-secondary);
  font-weight: 600;
  font-size: 12px;
  flex-shrink: 0;
}
.cqc-selected .cqc-opt-letter { background: var(--accent); color: #fff; }
.cqc-correct .cqc-opt-letter { background: #059669; color: #fff; }
.cqc-wrong .cqc-opt-letter { background: #e11d48; color: #fff; }
.cqc-opt-text { flex: 1; line-height: 1.5; }
.cqc-opt-icon { color: #059669; font-weight: 700; }
.cqc-icon-x { color: #e11d48; }

/* 判断题 */
.cqc-judge-options {
  display: flex;
  gap: 10px;
  padding: 0 14px 10px;
}
.cqc-judge-btn {
  flex: 1;
  padding: 14px;
  border: 2px solid var(--border);
  border-radius: 10px;
  cursor: pointer;
  font-size: 15px;
  font-weight: 600;
  transition: all .12s;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}
.cqc-judge-btn:hover:not(:disabled) { border-color: var(--accent-soft); background: var(--accent-light); }
.cqc-judge-btn:disabled { cursor: default; opacity: .7; }
.cqc-judge-true.cqc-selected { border-color: #059669; background: #dcfce7; color: #059669; }
.cqc-judge-false.cqc-selected { border-color: #e11d48; background: #ffe4e6; color: #e11d48; }
.cqc-judge-icon { font-size: 18px; }

/* 填空题 */
.cqc-fill-area {
  display: flex;
  gap: 8px;
  padding: 0 14px 10px;
}
.cqc-fill-input {
  flex: 1;
  padding: 9px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 14px;
  background: var(--bg);
  color: var(--text);
  outline: none;
  transition: border-color .12s;
}
.cqc-fill-input:focus { border-color: var(--accent); }
.cqc-fill-submit {
  padding: 9px 16px;
  background: var(--accent);
  color: #fff;
  border: none;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.cqc-fill-submit:disabled { opacity: .4; cursor: not-allowed; }

/* 反馈 */
.cqc-feedback {
  margin: 0 14px 8px;
  padding: 8px 12px;
  border-radius: 8px;
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.cqc-fb-correct { background: #dcfce7; color: #059669; }
.cqc-fb-wrong { background: #ffe4e6; color: #e11d48; }
.cqc-add-wrong-btn {
  margin-left: auto;
  padding: 4px 10px;
  border: 1px solid #e11d48;
  border-radius: 6px;
  background: #fff;
  color: #e11d48;
  font-size: 12px;
  cursor: pointer;
  white-space: nowrap;
}
.cqc-add-wrong-btn:hover { background: #ffe4e6; }
.cqc-added-tag { font-size: 11px; opacity: .7; margin-left: auto; }

/* 导航 */
.cqc-nav {
  display: flex;
  gap: 8px;
  padding: 0 14px 12px;
}
.cqc-nav-btn {
  padding: 7px 14px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg);
  color: var(--text);
  font-size: 12px;
  cursor: pointer;
  transition: all .12s;
}
.cqc-nav-btn:disabled { opacity: .4; cursor: not-allowed; }
.cqc-nav-btn:hover:not(:disabled) { border-color: var(--accent-soft); background: var(--accent-light); }
.cqc-nav-next { margin-left: auto; }
.cqc-nav-done {
  margin-left: auto;
  background: var(--accent);
  color: #fff;
  border-color: var(--accent);
}
.cqc-nav-done:hover:not(:disabled) { background: var(--accent-hover); }

/* 结果汇总 */
.cqc-result { padding: 12px 14px; }
.cqc-result-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.cqc-result-title { font-weight: 600; font-size: 14px; }
.cqc-result-score {
  font-size: 14px;
  font-weight: 700;
  color: var(--accent);
}
.cqc-result-list { display: flex; flex-direction: column; gap: 8px; margin-bottom: 10px; }
.cqc-result-item {
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--bg);
  border: 1px solid var(--border);
}
.cqc-ri-correct { border-left: 3px solid #059669; }
.cqc-ri-wrong { border-left: 3px solid #e11d48; }
.cqc-ri-header { display: flex; align-items: flex-start; gap: 6px; margin-bottom: 4px; }
.cqc-ri-idx { font-weight: 600; color: var(--text-secondary); font-size: 12px; flex-shrink: 0; }
.cqc-ri-qtext { flex: 1; font-size: 13px; line-height: 1.5; }
.cqc-ri-icon-ok, .cqc-ri-icon-err { flex-shrink: 0; font-size: 14px; }
.cqc-ri-detail { font-size: 12px; color: var(--text-secondary); margin-bottom: 4px; display: flex; gap: 12px; flex-wrap: wrap; }
.cqc-ri-correct-ans { color: #059669; font-weight: 500; }
.cqc-ri-explanation { font-size: 12px; color: var(--text-secondary); padding: 6px 8px; background: var(--surface); border-radius: 6px; margin-top: 4px; }
.cqc-ri-exp-line { margin-bottom: 2px; }
.cqc-ri-add-wrong {
  margin-top: 4px;
  padding: 3px 10px;
  border: 1px solid #e11d48;
  border-radius: 6px;
  background: #fff;
  color: #e11d48;
  font-size: 11px;
  cursor: pointer;
}
.cqc-ri-add-wrong:hover { background: #ffe4e6; }

.cqc-result-actions {
  display: flex;
  gap: 8px;
  padding-top: 4px;
}
.cqc-ra-btn {
  padding: 8px 16px;
  background: var(--accent-light);
  border: 1px solid var(--accent-soft);
  border-radius: 8px;
  color: var(--accent);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: background .12s;
}
.cqc-ra-btn:hover { background: var(--accent-soft); }

/* ═══ 题目讲解卡片 ═══ */
.chat-explain-card {
  margin-top: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
  font-size: 13px;
}
.cec-header {
  background: linear-gradient(135deg, #4f46e5, #7c3aed);
  padding: 8px 14px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.cec-badge { color: #fff; font-weight: 600; font-size: 13px; }
.cec-type-tag { color: rgba(255,255,255,.75); font-size: 11px; }
.cec-question {
  padding: 10px 14px;
  font-weight: 500;
  color: var(--text);
  border-bottom: 1px solid var(--border);
  line-height: 1.6;
}
.cec-section {
  padding: 10px 14px;
  border-bottom: 1px solid var(--border-light);
}
.cec-section:last-child { border-bottom: none; }
.cec-label { font-size: 11px; font-weight: 600; color: var(--accent); margin-bottom: 4px; }
.cec-text { color: var(--text); line-height: 1.7; }

/* ═══ 错题确认卡片 ═══ */
.chat-wrong-card {
  margin-top: 8px;
  padding: 10px 14px;
  border-radius: 10px;
  font-size: 13px;
  font-weight: 500;
}
.cwc-ok { background: #dcfce7; color: #059669; }
.cwc-empty { background: var(--accent-light); color: var(--text-secondary); }

/* ═══ 学习报告卡片 ═══ */
.chat-report-card {
  margin-top: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
  font-size: 13px;
}
.crc-header {
  padding: 10px 14px;
  font-weight: 600;
  font-size: 14px;
  border-bottom: 1px solid var(--border);
  background: linear-gradient(135deg, #4f46e5, #7c3aed);
  color: #fff;
}
.crc-stats {
  display: flex;
  border-bottom: 1px solid var(--border);
}
.crc-stat {
  flex: 1;
  text-align: center;
  padding: 12px 0;
  border-right: 1px solid var(--border);
}
.crc-stat:last-child { border-right: none; }
.crc-stat-num { font-size: 20px; font-weight: 700; color: var(--accent); line-height: 1; }
.crc-num-good { color: #059669; }
.crc-num-ok { color: var(--accent); }
.crc-num-bad { color: #e11d48; }
.crc-stat-label { font-size: 10px; color: var(--text-tertiary); margin-top: 4px; }

.crc-suggestions { padding: 10px 14px; display: flex; flex-direction: column; gap: 8px; }
.crc-sug-item {
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--bg);
  border: 1px solid var(--border);
}
.crc-sug-encourage { border-left: 3px solid #059669; }
.crc-sug-focus { border-left: 3px solid var(--accent); }
.crc-sug-warning { border-left: 3px solid #f59e0b; }
.crc-sug-weakness { border-left: 3px solid #e11d48; }
.crc-sug-extend { border-left: 3px solid #7c3aed; }
.crc-sug-redo { border-left: 3px solid #f59e0b; }
.crc-sug-more { border-left: 3px solid var(--text-tertiary); }
.crc-sug-title { font-size: 12px; font-weight: 600; color: var(--text); margin-bottom: 3px; }
.crc-sug-detail { font-size: 12px; color: var(--text-secondary); margin-bottom: 2px; }
.crc-sug-action { font-size: 11px; color: var(--accent); }

/* ═══ 学习数据看板卡片（聊天联动） ═══ */
.chat-learn-card {
  margin-top: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
  font-size: 13px;
}
.clc-header {
  padding: 10px 14px;
  font-weight: 600;
  font-size: 14px;
  border-bottom: 1px solid var(--border);
  background: linear-gradient(135deg, var(--accent), #7c3aed);
  color: #fff;
}
.clc-stats {
  display: flex;
  border-bottom: 1px solid var(--border);
}
.clc-stat {
  flex: 1;
  text-align: center;
  padding: 14px 0;
  border-right: 1px solid var(--border);
}
.clc-stat:last-child { border-right: none; }
.clc-stat-num { font-size: 22px; font-weight: 700; color: var(--accent); line-height: 1; }
.clc-unit { font-size: 11px; font-weight: 400; color: var(--text-tertiary); margin-left: 2px; }
.clc-stat-label { font-size: 11px; color: var(--text-tertiary); margin-top: 4px; }
.clc-empty { padding: 14px; color: var(--text-tertiary); text-align: center; }
.clc-trend { padding: 8px 14px; font-size: 12px; color: var(--text-secondary); border-bottom: 1px solid var(--border); }

/* 7日迷你趋势柱状图 */
.clc-week-summary {
  padding: 10px 14px;
  border-bottom: 1px solid var(--border);
}
.clc-ws-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 8px;
}
.clc-ws-bars {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 4px;
  height: 50px;
  padding: 4px 0;
}
.clc-ws-day {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  height: 100%;
}
.clc-ws-bar {
  width: 100%;
  max-width: 24px;
  background: linear-gradient(180deg, var(--accent), #7c3aed);
  border-radius: 3px 3px 0 0;
  min-width: 12px;
  transition: height .3s;
}
.clc-ws-date {
  font-size: 9px;
  color: var(--text-tertiary);
  margin-top: 3px;
  white-space: nowrap;
}
.clc-ws-stats {
  display: flex;
  gap: 10px;
  margin-top: 8px;
  font-size: 11px;
  color: var(--text-secondary);
  flex-wrap: wrap;
}

/* ═══ 学习异常卡片（聊天联动） ═══ */
.chat-alert-card {
  margin-top: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
  font-size: 13px;
}
.cac-header {
  padding: 10px 14px;
  font-weight: 600;
  font-size: 13px;
  border-bottom: 1px solid var(--border);
  background: #fff7ed;
  color: #92400e;
}
.dark .cac-header { background: #451a031a; color: #fcd34d; }
.cac-item {
  padding: 10px 14px;
  border-bottom: 1px solid var(--border-light);
}
.cac-item:last-child { border-bottom: none; }
.cac-title { font-size: 13px; font-weight: 600; color: var(--text); margin-bottom: 3px; }
.cac-detail { font-size: 12px; color: var(--text-secondary); line-height: 1.6; }
.cac-suggest { font-size: 12px; color: var(--accent); margin-top: 4px; }

/* ═══ 学习建议卡片（聊天联动） ═══ */
.chat-suggest-card {
  margin-top: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
  font-size: 13px;
}
.csc-header {
  padding: 10px 14px;
  font-weight: 600;
  font-size: 14px;
  border-bottom: 1px solid var(--border);
  background: linear-gradient(135deg, var(--accent), #7c3aed);
  color: #fff;
}
.csc-item {
  padding: 10px 14px;
  border-bottom: 1px solid var(--border-light);
}
.csc-item:last-child { border-bottom: none; }
.csc-challenge { border-left: 3px solid #f59e0b; }
.csc-basic { border-left: 3px solid #3b82f6; }
.csc-extend { border-left: 3px solid #8b5cf6; }
.csc-shorten { border-left: 3px solid #ef4444; }
.csc-no_data { border-left: 3px solid var(--text-tertiary); }
.csc-title { font-size: 13px; font-weight: 600; color: var(--text); margin-bottom: 3px; }
.csc-detail { font-size: 12px; color: var(--text-secondary); line-height: 1.6; }
.csc-action { font-size: 12px; color: var(--accent); margin-top: 4px; font-weight: 500; }

/* ═══ 导入结果卡片 ═══ */
.chat-import-card {
  margin-top: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
  font-size: 13px;
}
.cimc-header {
  padding: 10px 14px;
  font-weight: 600;
  font-size: 14px;
  background: linear-gradient(135deg, #059669, #10b981);
  color: #fff;
}
.cimc-body {
  padding: 12px 14px;
}
.cimc-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
  margin-bottom: 6px;
}
.cimc-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.cimc-source {
  font-size: 11px;
  color: var(--text-tertiary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 200px;
}
.cimc-source-label {
  font-size: 11px;
  background: var(--accent-light);
  color: var(--accent);
  padding: 1px 6px;
  border-radius: 4px;
  font-weight: 500;
  white-space: nowrap;
}

/* ═══ 导出结果卡片 ═══ */
.chat-export-card {
  margin-top: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
  font-size: 13px;
}
.cexc-header {
  padding: 10px 14px;
  font-weight: 600;
  font-size: 14px;
  background: linear-gradient(135deg, #7c3aed, #a78bfa);
  color: #fff;
}
.cexc-body {
  padding: 12px 14px;
}
.cexc-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
  margin-bottom: 4px;
}
.cexc-fmt {
  font-size: 11px;
  color: var(--text-tertiary);
  margin-bottom: 8px;
}
.cexc-dl-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: var(--accent);
  color: #fff;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
  cursor: pointer;
  transition: background .15s;
}
.cexc-dl-btn:hover {
  background: var(--accent-hover);
}

/* ═══ 打卡结果卡片 ═══ */
.chat-checkin-card {
  margin-top: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: hidden;
  text-align: center;
  padding: 20px 14px;
}
.ccic-ok {
  border-color: #f59e0b;
  background: linear-gradient(135deg, #fffbeb, #fef3c7);
}
.ccic-repeat {
  background: var(--bg);
}
.dark .ccic-ok { background: linear-gradient(135deg, #451a0320, #78350f15); }
.ccic-streak {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  margin-bottom: 6px;
}
.ccic-fire { font-size: 28px; }
.ccic-num {
  font-size: 36px;
  font-weight: 800;
  color: #f59e0b;
  line-height: 1;
}
.ccic-label {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-left: 2px;
}
.ccic-total {
  font-size: 13px;
  color: var(--text-secondary);
  margin-bottom: 4px;
}
.ccic-hint {
  font-size: 11px;
  color: var(--text-tertiary);
}

/* ═══ 智能体主动提醒样式 ═══ */
.msg-proactive .proactive-bubble {
  border-color: #f59e0b !important;
  background: linear-gradient(135deg, #fffbeb, #fef3c7) !important;
  box-shadow: 0 2px 12px rgba(245, 158, 11, 0.12);
}
.dark .msg-proactive .proactive-bubble {
  background: linear-gradient(135deg, #451a0320, #78350f15) !important;
  border-color: #92400e !important;
}
.proactive-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 0 10px;
  margin-bottom: 8px;
  border-bottom: 1px dashed #f59e0b60;
}
.proactive-icon {
  font-size: 18px;
  animation: proactivePulse 2s ease-in-out infinite;
}
.proactive-label {
  font-size: 13px;
  font-weight: 600;
  color: #92400e;
}
.dark .proactive-label {
  color: #fcd34d;
}
@keyframes proactivePulse {
  0%, 100% { transform: scale(1); opacity: 1; }
  50% { transform: scale(1.15); opacity: 0.8; }
}
/* ═══ 指令引导卡片 ═══ */
.chat-guidance-card {
  margin-top: 8px;
  padding: 10px 14px;
  border-radius: 10px;
  background: var(--accent-light);
  color: var(--accent);
  font-size: 13px;
  line-height: 1.6;
  border: 1px solid var(--accent-soft);
}
</style>
