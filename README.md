# 智能聊天式学习笔记助手

> 前后端分离版 · Vue 3 + Flask + DeepSeek

## 项目结构

```
smart-note-app/
├── backend/                 ← Flask REST API 后端
│   ├── app.py               ← 主程序（路由 + DeepSeek + SQLite）
│   ├── notes.db             ← SQLite 数据库（自动创建）
│   └── requirements.txt     ← Python 依赖
│
├── frontend/                ← Vue 3 + Vite 前端
│   ├── src/
│   │   ├── views/
│   │   │   ├── Chat.vue     ← 智能对话页面
│   │   │   ├── Notes.vue    ← 笔记管理页面
│   │   │   ├── Reminders.vue ← 复习提醒页面
│   │   │   └── Stats.vue    ← 数据统计页面
│   │   ├── api/index.js     ← Axios 封装
│   │   ├── router/index.js  ← Vue Router
│   │   ├── App.vue          ← 侧边栏布局
│   │   └── main.js
│   ├── vite.config.js       ← Vite（含 /api 代理配置）
│   └── package.json
│
└── README.md
```

## 启动方式

### 1. 启动后端（Flask，端口 5000）

```bash
cd backend
pip install -r requirements.txt
python app.py
```

### 2. 启动前端（Vite，端口 3000）

```bash
cd frontend
npm install
npm run dev
```

### 3. 访问

浏览器打开：**http://localhost:3000**

> 前端的 `/api` 请求会由 Vite 自动代理到 `http://127.0.0.1:5000`

## 技术栈

| 层 | 技术 |
|--|--|
| 前端框架 | Vue 3 + Composition API |
| 前端构建 | Vite 5 |
| 前端路由 | Vue Router 4 |
| HTTP 客户端 | Axios |
| 后端框架 | Flask 3 |
| 跨域处理 | Flask-CORS |
| 大模型 | DeepSeek V3（阿里百炼平台） |
| 数据库 | SQLite |

## API 接口

| 方法 | 路径 | 说明 |
|-----|------|------|
| POST | /api/chat | 智能对话（意图识别） |
| GET | /api/notes | 获取笔记列表（支持分页/搜索/分类筛选） |
| POST | /api/notes | 创建笔记 |
| PUT | /api/notes/:id | 更新笔记 |
| DELETE | /api/notes/:id | 删除笔记 |
| GET | /api/reminders | 获取提醒列表 |
| POST | /api/reminders | 创建提醒 |
| DELETE | /api/reminders/:id | 删除提醒 |
| GET | /api/stats | 数据统计 |
| GET | /api/health | 健康检查 |
