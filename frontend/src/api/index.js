import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 30000
})

api.interceptors.response.use(
  res => res.data,
  err => {
    const msg = err.response?.data?.error || err.message || '请求失败'
    return Promise.reject(new Error(msg))
  }
)

export default api

// ── 具体接口 ────────────────────────────────────────────────
export const chatApi = {
  send: (message, context = null, fileId = null) => {
    const body = { message }
    if (context) body.context = context
    if (fileId) body.file_id = fileId
    return api.post('/chat', body)
  },
  upload: (file) => api.post('/chat/upload', file, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 60000
  }),
  removeFile: (fileId) => api.delete(`/chat/files/${fileId}`)
}

export const notesApi = {
  list: (params) => api.get('/notes', { params }),
  get: (id) => api.get(`/notes/${id}`),
  create: (data) => api.post('/notes', data),
  update: (id, data) => api.put(`/notes/${id}`, data),
  remove: (id) => api.delete(`/notes/${id}`),
  importFile: (formData) => api.post('/notes/import', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 60000
  }),
  importUrl: (url) => api.post('/notes/import', { url }, { timeout: 60000 }),
  exportNote: (id, format) => api.get(`/notes/${id}/export/${format}`, {
    responseType: 'blob',
    timeout: 30000
  })
}

export const remindersApi = {
  list: () => api.get('/reminders'),
  create: (data) => api.post('/reminders', data),
  remove: (id) => api.delete(`/reminders/${id}`)
}

export const statsApi = {
  get: () => api.get('/stats')
}

export const ragApi = {
  query: (query) => api.post('/rag', { query }),
  reindex: () => api.post('/rag/reindex')
}

export const quizApi = {
  generate: (noteIds, num = 5, opts = {}) => api.post('/quiz/generate', {
    note_ids: noteIds, num,
    teach_mode: opts.teach_mode || 'source_plus',
    question_type: opts.question_type || 'choice'
  }),
  redo: (params = {}) => api.post('/quiz/redo', params),  // {ids, category, num, shuffle}
  extend: (questionId, userAnswer, isCorrect, depth = 1) => api.post('/quiz/extend', {
    question_id: questionId, user_answer: userAnswer, is_correct: isCorrect, depth
  }),
  report: (answers, totalTime = 0) => api.post('/quiz/report', { answers, total_time: totalTime })
}

export const wrongBookApi = {
  list: () => api.get('/wrong-questions'),
  add: (data) => api.post('/wrong-questions', data),
  addBatch: (questions) => api.post('/wrong-questions/batch', { questions }),
  remove: (id) => api.delete(`/wrong-questions/${id}`),
  clear: () => api.delete('/wrong-questions')
}

export const reviewApi = {
  getDue: (category = '') => api.get('/review/due', { params: category ? { category } : {} }),
  submit: (id, correct) => api.post(`/review/${id}`, { correct })
}

export const checkinApi = {
  status: () => api.get('/checkin'),
  checkin: (data = {}) => api.post('/checkin', data)
}
