# -*- coding: utf-8 -*-
"""
智能聊天式学习笔记助手 - Flask 后端 REST API
前后端分离版本 + RAG 检索增强生成（DashScope 云端 Embedding）
"""

from dotenv import load_dotenv
load_dotenv()  # 自动加载 backend/.env 文件中的环境变量

import os
import json
import math
import sqlite3
import re
import base64
import mimetypes
import smtplib
import threading
import urllib.request
import urllib.error
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, date, timedelta
from urllib.parse import quote
from flask import Flask, request, jsonify, Response, send_file, make_response
from flask_cors import CORS
from openai import OpenAI

app = Flask(__name__)
CORS(app)

# ══════════════════════════════════════════════════════════════════════════════
# 配置
# ══════════════════════════════════════════════════════════════════════════════

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "sk-0e45c36facab40deaf92269d05fca3b8")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-v3")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-v3")

# 邮件配置（QQ邮箱 SMTP，用户可在聊天中设置或通过环境变量配置）
EMAIL_SMTP = "smtp.qq.com"
EMAIL_PORT = 587
EMAIL_SENDER = os.getenv("EMAIL_SENDER", "")       # 发件人QQ邮箱
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD", "")    # QQ邮箱授权码

client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)

DATABASE = os.path.join(os.path.dirname(__file__), "notes.db")
UPLOADS_DIR = os.path.join(os.path.dirname(__file__), "uploads")

# 确保 uploads 目录存在
os.makedirs(UPLOADS_DIR, exist_ok=True)

CATEGORIES = ["数学", "英语", "物理", "化学", "生物", "历史", "地理", "政治",
              "语文", "Python", "计算机", "其他"]

# RAG 配置
RAG_TOP_K = 5
CHUNK_MIN_SIZE = 30

# ══════════════════════════════════════════════════════════════════════════════
# Embedding — 通过 DashScope 云端 API
# ══════════════════════════════════════════════════════════════════════════════

def embed_text(text: str) -> list:
    """调用 DashScope Embedding API 将文本转为向量"""
    resp = client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=text,
    )
    return resp.data[0].embedding

def embed_batch(texts: list) -> list:
    """批量 embedding（DashScope 单次最多 10 条，超过则分批）"""
    all_embeddings = []
    batch_size = 10
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        resp = client.embeddings.create(
            model=EMBEDDING_MODEL,
            input=batch,
        )
        all_embeddings.extend([d.embedding for d in resp.data])
    return all_embeddings

# ══════════════════════════════════════════════════════════════════════════════
# 数据库
# ══════════════════════════════════════════════════════════════════════════════

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS notes (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                title     TEXT NOT NULL,
                content   TEXT NOT NULL,
                category  TEXT DEFAULT '其他',
                keywords  TEXT DEFAULT '',
                source_type TEXT DEFAULT 'manual',
                source_file TEXT DEFAULT '',
                structure  TEXT DEFAULT '{}',
                created_at TEXT DEFAULT (datetime('now','localtime')),
                updated_at TEXT DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS reminders (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                title      TEXT NOT NULL,
                remind_at  TEXT NOT NULL,
                repeat     TEXT DEFAULT 'once',
                created_at TEXT DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS note_embeddings (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                note_id     INTEGER NOT NULL,
                chunk_index INTEGER DEFAULT 0,
                chunk_text  TEXT NOT NULL,
                embedding   TEXT NOT NULL,
                FOREIGN KEY (note_id) REFERENCES notes(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_embeddings_note ON note_embeddings(note_id);
            CREATE TABLE IF NOT EXISTS uploaded_files (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                original_name TEXT NOT NULL,
                file_type   TEXT NOT NULL,
                file_size   INTEGER DEFAULT 0,
                content     TEXT NOT NULL,
                preview     TEXT DEFAULT '',
                created_at  TEXT DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS wrong_questions (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                question        TEXT NOT NULL,
                options         TEXT DEFAULT '[]',
                correct_index   INTEGER DEFAULT 0,
                user_index      INTEGER DEFAULT -1,
                note_id         INTEGER,
                note_title      TEXT DEFAULT '',
                explanation     TEXT DEFAULT '',
                category        TEXT DEFAULT '其他',
                review_stage    INTEGER DEFAULT 0,
                next_review_at  TEXT,
                last_reviewed_at TEXT,
                attempt_count   INTEGER DEFAULT 0,
                correct_count   INTEGER DEFAULT 0,
                created_at      TEXT DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS quiz_questions (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                note_ids        TEXT DEFAULT '[]',
                question        TEXT NOT NULL,
                question_type   TEXT DEFAULT 'choice',
                options         TEXT DEFAULT '[]',
                correct_index   INTEGER DEFAULT 0,
                explanation     TEXT DEFAULT '{}',
                source_chunks   TEXT DEFAULT '[]',
                tags            TEXT DEFAULT '[]',
                difficulty      TEXT DEFAULT 'basic',
                teach_mode      TEXT DEFAULT 'brief',
                created_at      TEXT DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS daily_checkin (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                date            TEXT UNIQUE NOT NULL,
                streak_count    INTEGER DEFAULT 1,
                notes_added     INTEGER DEFAULT 0,
                quiz_done       INTEGER DEFAULT 0,
                review_done     INTEGER DEFAULT 0,
                created_at      TEXT DEFAULT (datetime('now','localtime'))
            );
            -- L1: 外部数据缓存表（每日一言 + 天气）
            CREATE TABLE IF NOT EXISTS external_data (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                data_type   TEXT NOT NULL,
                content     TEXT NOT NULL,
                source_url  TEXT DEFAULT '',
                fetched_at  TEXT DEFAULT (datetime('now','localtime')),
                date        TEXT DEFAULT (date('now','localtime'))
            );
            CREATE INDEX IF NOT EXISTS idx_ext_type_date ON external_data(data_type, date);
            -- L1: 外部学习行为数据表（模拟番茄钟/计时器推送）
            CREATE TABLE IF NOT EXISTS external_study_records (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                source          TEXT DEFAULT 'simulator',
                session_duration INTEGER DEFAULT 0,
                focus_score     INTEGER DEFAULT 0,
                interruptions   INTEGER DEFAULT 0,
                subject         TEXT DEFAULT '',
                record_at       TEXT DEFAULT (datetime('now','localtime')),
                date            TEXT DEFAULT (date('now','localtime'))
            );
            CREATE INDEX IF NOT EXISTS idx_esr_date ON external_study_records(date);
            -- L2: 异常告警记录表
            CREATE TABLE IF NOT EXISTS anomaly_alerts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_type  TEXT NOT NULL,
                severity    TEXT DEFAULT 'warning',
                title       TEXT NOT NULL,
                detail      TEXT NOT NULL,
                value       REAL DEFAULT 0,
                threshold   REAL DEFAULT 0,
                suggestion  TEXT DEFAULT '',
                is_read     INTEGER DEFAULT 0,
                created_at  TEXT DEFAULT (datetime('now','localtime'))
            );
            -- 学习数据看板：每日学习统计（模拟数据或真实统计）
            CREATE TABLE IF NOT EXISTS learning_daily_stats (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                date            TEXT UNIQUE NOT NULL,
                note_count      INTEGER DEFAULT 0,
                review_count    INTEGER DEFAULT 0,
                study_duration  INTEGER DEFAULT 0,
                created_at      TEXT DEFAULT (datetime('now','localtime'))
            );
            -- L3: 学习行为模式表（用于数据驱动调整）
            CREATE TABLE IF NOT EXISTS learning_profile (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                date            TEXT UNIQUE NOT NULL,
                mode            TEXT DEFAULT 'normal',
                weak_categories TEXT DEFAULT '[]',
                strong_categories TEXT DEFAULT '[]',
                streak_days     INTEGER DEFAULT 0,
                wrong_rate      REAL DEFAULT 0,
                notes_7d        INTEGER DEFAULT 0,
                notes_trend     TEXT DEFAULT 'stable',
                updated_at      TEXT DEFAULT (datetime('now','localtime'))
            );
        """)
        # 迁移旧表：添加新列（如果不存在）
        try:
            conn.execute("ALTER TABLE notes ADD COLUMN source_type TEXT DEFAULT 'manual'")
        except:
            pass
        try:
            conn.execute("ALTER TABLE notes ADD COLUMN source_file TEXT DEFAULT ''")
        except:
            pass
        try:
            conn.execute("ALTER TABLE notes ADD COLUMN structure TEXT DEFAULT '{}'")
        except:
            pass
        # 迁移 wrong_questions：添加间隔复习字段
        for col, defval in [('review_stage', '0'), ('next_review_at', 'NULL'),
                            ('last_reviewed_at', 'NULL'), ('attempt_count', '0'), ('correct_count', '0')]:
            try:
                conn.execute(f"ALTER TABLE wrong_questions ADD COLUMN {col} TEXT DEFAULT '{defval}'")
            except:
                pass

def row_to_dict(row):
    return dict(row)

# ══════════════════════════════════════════════════════════════════════════════
# L1 ── 外部数据接入（四级降级：实时API → 今日缓存 → 近7日 → 内置兜底）
# ══════════════════════════════════════════════════════════════════════════════

FALLBACK_QUOTES = [
    {"hitokoto": "学而不思则罔，思而不学则殆。", "from": "《论语》"},
    {"hitokoto": "书山有路勤为径，学海无涯苦作舟。", "from": "韩愈"},
    {"hitokoto": "读书破万卷，下笔如有神。", "from": "杜甫"},
    {"hitokoto": "少壮不努力，老大徒伤悲。", "from": "《汉乐府》"},
    {"hitokoto": "温故而知新，可以为师矣。", "from": "《论语》"},
]

def _http_get(url: str, timeout: int = 5) -> dict | None:
    """简单 HTTP GET，返回解析后的 JSON；失败返回 None"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "SmartNoteApp/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None

def fetch_hitokoto() -> dict:
    """
    四级降级获取每日一言：
    1. 实时 API  https://v1.hitokoto.cn
    2. 今日数据库缓存
    3. 近7日任意缓存
    4. 内置兜底语录
    """
    today_str = date.today().isoformat()
    # 级别1：实时 API
    data = _http_get("https://v1.hitokoto.cn/?c=d&c=e&c=i&encode=json")
    if data and data.get("hitokoto"):
        record = {"hitokoto": data["hitokoto"], "from": data.get("from", ""), "from_who": data.get("from_who", "")}
        with get_db() as conn:
            conn.execute(
                "INSERT INTO external_data (data_type, content, source_url, date) VALUES (?,?,?,?)",
                ("hitokoto", json.dumps(record, ensure_ascii=False), "https://v1.hitokoto.cn", today_str)
            )
            conn.commit()
        return record
    # 级别2：今日缓存
    with get_db() as conn:
        row = conn.execute(
            "SELECT content FROM external_data WHERE data_type='hitokoto' AND date=? ORDER BY id DESC LIMIT 1",
            (today_str,)
        ).fetchone()
        if row:
            return json.loads(row["content"])
    # 级别3：近7日缓存
    with get_db() as conn:
        row = conn.execute(
            "SELECT content FROM external_data WHERE data_type='hitokoto' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row:
            return json.loads(row["content"])
    # 级别4：内置兜底
    import random
    return random.choice(FALLBACK_QUOTES)

def fetch_weather(city: str = "Beijing") -> dict:
    """
    四级降级获取天气（wttr.in，免费无需 Key）：
    1. 实时 wttr.in JSON
    2. 今日缓存
    3. 近7日缓存
    4. 内置兜底
    """
    today_str = date.today().isoformat()
    # 级别1：实时 API
    url = f"https://wttr.in/{quote(city)}?format=j1"
    data = _http_get(url, timeout=8)
    if data and data.get("current_condition"):
        cond = data["current_condition"][0]
        record = {
            "city": city,
            "temp_c": cond.get("temp_C", "--"),
            "feels_like": cond.get("FeelsLikeC", "--"),
            "humidity": cond.get("humidity", "--"),
            "desc": cond.get("weatherDesc", [{}])[0].get("value", "未知"),
            "wind_kmph": cond.get("windspeedKmph", "--"),
        }
        with get_db() as conn:
            conn.execute(
                "INSERT INTO external_data (data_type, content, source_url, date) VALUES (?,?,?,?)",
                ("weather", json.dumps(record, ensure_ascii=False), url, today_str)
            )
            conn.commit()
        return record
    # 级别2：今日缓存
    with get_db() as conn:
        row = conn.execute(
            "SELECT content FROM external_data WHERE data_type='weather' AND date=? ORDER BY id DESC LIMIT 1",
            (today_str,)
        ).fetchone()
        if row:
            return json.loads(row["content"])
    # 级别3：近7日缓存
    with get_db() as conn:
        row = conn.execute(
            "SELECT content FROM external_data WHERE data_type='weather' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row:
            return json.loads(row["content"])
    # 级别4：内置兜底
    return {"city": city, "temp_c": "--", "feels_like": "--", "humidity": "--", "desc": "暂无数据", "wind_kmph": "--"}

def fetch_study_tip(category: str = "") -> dict:
    """
    获取学科知识扩展（Wikipedia REST API）：
    根据用户最近学习的分类，拉取中文维基百科摘要作为"拓展知识"
    四级降级：维基 → 今日缓存 → 近期缓存 → 兜底提示
    """
    today_str = date.today().isoformat()
    # 学科 → 维基关键词映射
    topic_map = {
        "数学": "数学分析", "Python": "Python_(编程语言)", "计算机": "计算机科学",
        "物理": "物理学", "化学": "化学", "生物": "生物学",
        "英语": "英语语言学", "历史": "中国历史", "地理": "地理学",
        "政治": "政治学", "语文": "汉语"
    }
    topic = topic_map.get(category, "知识") if category else "学习方法"
    cache_key = f"study_tip_{topic}"
    # 级别1：维基 API
    url = f"https://zh.wikipedia.org/api/rest_v1/page/summary/{quote(topic)}"
    data = _http_get(url, timeout=8)
    if data and data.get("extract"):
        record = {
            "topic": topic,
            "title": data.get("title", topic),
            "extract": data["extract"][:300],
            "source": "Wikipedia",
            "url": data.get("content_urls", {}).get("desktop", {}).get("page", "")
        }
        with get_db() as conn:
            conn.execute(
                "INSERT INTO external_data (data_type, content, source_url, date) VALUES (?,?,?,?)",
                (cache_key, json.dumps(record, ensure_ascii=False), url, today_str)
            )
            conn.commit()
        return record
    # 级别2：今日缓存
    with get_db() as conn:
        row = conn.execute(
            "SELECT content FROM external_data WHERE data_type=? AND date=? ORDER BY id DESC LIMIT 1",
            (cache_key, today_str)
        ).fetchone()
        if row:
            return json.loads(row["content"])
    # 级别3：近期缓存
    with get_db() as conn:
        row = conn.execute(
            "SELECT content FROM external_data WHERE data_type=? ORDER BY id DESC LIMIT 1",
            (cache_key,)
        ).fetchone()
        if row:
            return json.loads(row["content"])
    # 级别4：兜底
    return {"topic": topic, "title": topic, "extract": f"💡 {topic} 是一个重要的学习领域，坚持每天学习，积累就是进步！", "source": "内置", "url": ""}


# ══════════════════════════════════════════════════════════════════════════════
# L2 ── 异常检测引擎（3 条规则：断学 / 错题率飙升 / 复习积压）
# ══════════════════════════════════════════════════════════════════════════════

def run_anomaly_detection() -> list:
    """
    执行所有异常检测规则，返回触发的告警列表，并持久化到 anomaly_alerts 表。
    规则1：连续断学检测 — 近3天无任何笔记/复习 → 学习中断告警
    规则2：错题率飙升 — 某分类错题率 > 60% 且总题数 >= 3 → 薄弱点告警
    规则3：复习积压 — 今日待复习数量 > 5 且今日复习完成 = 0 → 积压告警
    """
    today_str = date.today().isoformat()
    alerts = []

    with get_db() as conn:
        # ── 规则1：断学检测 ────────────────────────────────────────
        # 检查最近3天内是否有笔记新增或复习记录
        three_days_ago = (date.today() - timedelta(days=3)).isoformat()
        recent_notes = conn.execute(
            "SELECT COUNT(*) as c FROM notes WHERE date(created_at) >= ?", (three_days_ago,)
        ).fetchone()["c"]
        recent_reviews = conn.execute(
            "SELECT COUNT(*) as c FROM wrong_questions WHERE date(last_reviewed_at) >= ?", (three_days_ago,)
        ).fetchone()["c"]
        last_note_row = conn.execute(
            "SELECT date(created_at) as d FROM notes ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        last_note_date = last_note_row["d"] if last_note_row else None

        if recent_notes == 0 and recent_reviews == 0 and last_note_date:
            gap_days = (date.today() - date.fromisoformat(last_note_date)).days
            if gap_days >= 3:
                alert = {
                    "alert_type": "study_break",
                    "severity": "warning" if gap_days < 7 else "critical",
                    "title": f"⚠️ 已连续 {gap_days} 天未学习",
                    "detail": f"距上次添加笔记已过去 **{gap_days} 天**（上次：{last_note_date}），近3天内无任何笔记或复习记录。",
                    "value": float(gap_days),
                    "threshold": 3.0,
                    "suggestion": "建议今天至少新增 1 条笔记或完成 3 道复习题，保持学习节奏！"
                }
                # 避免同日重复写入
                exists = conn.execute(
                    "SELECT id FROM anomaly_alerts WHERE alert_type='study_break' AND date(created_at)=?", (today_str,)
                ).fetchone()
                if not exists:
                    conn.execute(
                        "INSERT INTO anomaly_alerts (alert_type,severity,title,detail,value,threshold,suggestion) VALUES (?,?,?,?,?,?,?)",
                        (alert["alert_type"], alert["severity"], alert["title"], alert["detail"],
                         alert["value"], alert["threshold"], alert["suggestion"])
                    )
                    conn.commit()
                alerts.append(alert)

        # ── 规则2：错题率飙升 ─────────────────────────────────────
        cat_stats = conn.execute("""
            SELECT category,
                   COUNT(*) as total,
                   SUM(CASE WHEN review_stage < 6 THEN 1 ELSE 0 END) as wrong_count
            FROM wrong_questions
            GROUP BY category
            HAVING total >= 3
        """).fetchall()

        for row in cat_stats:
            wrong_rate = row["wrong_count"] / row["total"] if row["total"] > 0 else 0
            if wrong_rate >= 0.6:
                alert = {
                    "alert_type": "high_wrong_rate",
                    "severity": "critical" if wrong_rate >= 0.8 else "warning",
                    "title": f"📉 {row['category']} 错题率过高 ({wrong_rate:.0%})",
                    "detail": f"**{row['category']}** 分类共 {row['total']} 题，其中 {row['wrong_count']} 题仍未掌握，错题率 **{wrong_rate:.0%}**（阈值：60%）。",
                    "value": round(wrong_rate * 100, 1),
                    "threshold": 60.0,
                    "suggestion": f"建议专项复习 {row['category']}，每天至少完成 3 题复习，逐步降低错题率。"
                }
                exists = conn.execute(
                    "SELECT id FROM anomaly_alerts WHERE alert_type='high_wrong_rate' AND detail LIKE ? AND date(created_at)=?",
                    (f"%{row['category']}%", today_str)
                ).fetchone()
                if not exists:
                    conn.execute(
                        "INSERT INTO anomaly_alerts (alert_type,severity,title,detail,value,threshold,suggestion) VALUES (?,?,?,?,?,?,?)",
                        (alert["alert_type"], alert["severity"], alert["title"], alert["detail"],
                         alert["value"], alert["threshold"], alert["suggestion"])
                    )
                    conn.commit()
                alerts.append(alert)

        # ── 规则3：复习积压 ───────────────────────────────────────
        due_count = conn.execute("""
            SELECT COUNT(*) as c FROM wrong_questions
            WHERE review_stage < 6
            AND (next_review_at IS NULL OR date(next_review_at) <= ?)
        """, (today_str,)).fetchone()["c"]
        today_reviewed = conn.execute(
            "SELECT COUNT(*) as c FROM wrong_questions WHERE date(last_reviewed_at)=?", (today_str,)
        ).fetchone()["c"]

        if due_count >= 5 and today_reviewed == 0:
            alert = {
                "alert_type": "review_backlog",
                "severity": "warning",
                "title": f"📚 有 {due_count} 道题待复习，今日尚未开始",
                "detail": f"当前有 **{due_count} 道**题目到达复习时间，但今日（{today_str}）还没有完成任何复习。积压越多，遗忘越快！",
                "value": float(due_count),
                "threshold": 5.0,
                "suggestion": "建议现在去「错题本」完成今日复习，每次 10-15 分钟即可。"
            }
            exists = conn.execute(
                "SELECT id FROM anomaly_alerts WHERE alert_type='review_backlog' AND date(created_at)=?", (today_str,)
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO anomaly_alerts (alert_type,severity,title,detail,value,threshold,suggestion) VALUES (?,?,?,?,?,?,?)",
                    (alert["alert_type"], alert["severity"], alert["title"], alert["detail"],
                     alert["value"], alert["threshold"], alert["suggestion"])
                )
                conn.commit()
            alerts.append(alert)

    return alerts


def get_unread_alerts() -> list:
    """获取未读异常告警"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM anomaly_alerts WHERE is_read=0 ORDER BY created_at DESC LIMIT 10"
        ).fetchall()
    return [row_to_dict(r) for r in rows]


def mark_alerts_read(alert_ids: list = None):
    """标记告警已读"""
    with get_db() as conn:
        if alert_ids:
            placeholders = ",".join("?" * len(alert_ids))
            conn.execute(f"UPDATE anomaly_alerts SET is_read=1 WHERE id IN ({placeholders})", alert_ids)
        else:
            conn.execute("UPDATE anomaly_alerts SET is_read=1")
        conn.commit()


# ══════════════════════════════════════════════════════════════════════════════
# L3 ── 数据驱动行为联动（计算学习模式 → 调整 AI system prompt）
# ══════════════════════════════════════════════════════════════════════════════

def compute_learning_profile() -> dict:
    """
    分析学习数据，输出当前学习模式：
    - mode: normal / boost_weak（补弱模式）/ encourage（鼓励模式）/ challenge（挑战模式）
    - weak_categories: 薄弱分类列表
    - strong_categories: 擅长分类列表
    - streak_days: 连续打卡天数
    - wrong_rate: 总体错题率
    - notes_7d: 近7日笔记数
    - notes_trend: 上升/下降/稳定
    """
    today_str = date.today().isoformat()
    seven_days_ago = (date.today() - timedelta(days=7)).isoformat()
    fourteen_days_ago = (date.today() - timedelta(days=14)).isoformat()

    with get_db() as conn:
        # 连续打卡
        streak_row = conn.execute(
            "SELECT streak_count FROM daily_checkin WHERE date=? LIMIT 1", (today_str,)
        ).fetchone()
        streak = streak_row["streak_count"] if streak_row else 0

        # 错题率
        total_q = conn.execute("SELECT COUNT(*) as c FROM wrong_questions").fetchone()["c"]
        wrong_q = conn.execute(
            "SELECT COUNT(*) as c FROM wrong_questions WHERE review_stage < 6"
        ).fetchone()["c"]
        wrong_rate = (wrong_q / total_q) if total_q > 0 else 0

        # 近7日笔记数
        notes_7d = conn.execute(
            "SELECT COUNT(*) as c FROM notes WHERE date(created_at) >= ?", (seven_days_ago,)
        ).fetchone()["c"]
        # 前7日笔记数（用于趋势对比）
        notes_14d_prev = conn.execute(
            "SELECT COUNT(*) as c FROM notes WHERE date(created_at) >= ? AND date(created_at) < ?",
            (fourteen_days_ago, seven_days_ago)
        ).fetchone()["c"]

        # 趋势判断
        if notes_14d_prev == 0:
            notes_trend = "stable"
        elif notes_7d > notes_14d_prev * 1.2:
            notes_trend = "rising"
        elif notes_7d < notes_14d_prev * 0.6:
            notes_trend = "falling"
        else:
            notes_trend = "stable"

        # 擅长/薄弱分类
        cat_rows = conn.execute(
            "SELECT category, COUNT(*) as cnt FROM notes GROUP BY category"
        ).fetchall()
        wrong_cat_rows = conn.execute(
            "SELECT category, COUNT(*) as cnt FROM wrong_questions WHERE review_stage < 6 GROUP BY category"
        ).fetchall()
        wrong_cat_map = {r["category"]: r["cnt"] for r in wrong_cat_rows}

        strong = []
        weak = []
        for r in cat_rows:
            if r["cnt"] >= 2 and wrong_cat_map.get(r["category"], 0) == 0:
                strong.append(r["category"])
            elif wrong_cat_map.get(r["category"], 0) >= 2:
                weak.append(r["category"])

    # ── 联动规则1：补弱模式 ──────────────────────────────────────────────
    # 条件：错题率 > 50% 且有薄弱分类
    # 行为：AI 回答弱科问题时自动增加更多例题 + 解析
    # ── 联动规则2：鼓励模式 ──────────────────────────────────────────────
    # 条件：近7日笔记数 < 3（学习活跃度低落）
    # 行为：AI 切换鼓励语气，主动推送每日一言，降低内容复杂度
    # ── 联动规则3：挑战模式 ──────────────────────────────────────────────
    # 条件：连续打卡 >= 7天 且错题率 < 30%
    # 行为：AI 推荐更深层知识、难题，并在汇总中标注"挑战达人"

    if wrong_rate > 0.5 and len(weak) > 0:
        mode = "boost_weak"
    elif notes_7d < 3:
        mode = "encourage"
    elif streak >= 7 and wrong_rate < 0.3:
        mode = "challenge"
    else:
        mode = "normal"

    profile = {
        "date": today_str,
        "mode": mode,
        "weak_categories": weak,
        "strong_categories": strong,
        "streak_days": streak,
        "wrong_rate": round(wrong_rate, 3),
        "notes_7d": notes_7d,
        "notes_trend": notes_trend,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    # 持久化
    with get_db() as conn:
        conn.execute("""
            INSERT INTO learning_profile (date, mode, weak_categories, strong_categories,
                streak_days, wrong_rate, notes_7d, notes_trend, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(date) DO UPDATE SET
                mode=excluded.mode, weak_categories=excluded.weak_categories,
                strong_categories=excluded.strong_categories, streak_days=excluded.streak_days,
                wrong_rate=excluded.wrong_rate, notes_7d=excluded.notes_7d,
                notes_trend=excluded.notes_trend, updated_at=excluded.updated_at
        """, (
            profile["date"], mode,
            json.dumps(weak, ensure_ascii=False),
            json.dumps(strong, ensure_ascii=False),
            streak, profile["wrong_rate"], notes_7d, notes_trend, profile["updated_at"]
        ))
        conn.commit()

    return profile


def get_adaptive_system_prompt(profile: dict, base_prompt: str = "") -> str:
    """
    根据学习模式，动态生成 AI 的 system prompt 扩展内容（L3 联动规则核心）
    """
    mode = profile.get("mode", "normal")
    weak = profile.get("weak_categories", [])
    strong = profile.get("strong_categories", [])
    streak = profile.get("streak_days", 0)
    wrong_rate = profile.get("wrong_rate", 0)
    trend = profile.get("notes_trend", "stable")

    base = base_prompt or "你是一个友好的学习助手，帮助用户管理学习笔记、解答学习问题。"

    if mode == "boost_weak":
        # 联动规则1：补弱模式 — AI自动增加例题和详细解析
        weak_str = "、".join(weak[:3]) if weak else "多个分类"
        addon = f"""

【当前学习模式：补弱强化模式】
用户在 {weak_str} 等分类中错题率较高（{wrong_rate:.0%}），需要重点巩固。
请按以下方式调整回答策略：
1. 对涉及薄弱分类（{weak_str}）的问题，**自动多给 1-2 个例题或类比**帮助理解
2. 解释概念时使用更细致的步骤拆解，不跳步骤
3. 回答结尾提示用户"建议把这道题记入错题本，加强复习"
4. 遇到已掌握分类（{', '.join(strong[:2]) if strong else '暂无'}）的问题可适当简洁"""

    elif mode == "encourage":
        # 联动规则2：鼓励模式 — 近期学习活跃度低，切换积极鼓励语气
        addon = f"""

【当前学习模式：鼓励引导模式】
用户近7天学习活跃度较低（仅记录了 {profile.get('notes_7d', 0)} 条笔记），需要重新激活学习动力。
请按以下方式调整回答策略：
1. 语气更加积极温暖，使用鼓励性词语，如"你能做到的！""很好的问题！"
2. 降低回答复杂度，不要一次给太多信息，循序渐进
3. 每次回答后推荐用户"今天再记 1 条笔记"或"做 1 题练习"等小目标
4. 适当引用今日学习金句（一言）鼓励坚持"""

    elif mode == "challenge":
        # 联动规则3：挑战模式 — 连续打卡且错题率低，推荐难题和深层内容
        addon = f"""

【当前学习模式：挑战进阶模式】
用户已连续打卡 {streak} 天，错题率仅 {wrong_rate:.0%}，学习状态极佳！
请按以下方式调整回答策略：
1. 在解释基础概念后，**主动补充进阶内容或延伸知识**
2. 推荐难度较高的练习或思考题
3. 可适当使用专业术语，相信用户的理解能力
4. 在汇总中标注用户为"学习达人"，给予充分认可"""

    else:
        # 普通模式
        addon = ""
        if trend == "falling":
            addon = "\n\n【提示】用户学习频率有下降趋势，请在回答中适当给予鼓励。"

    return base + addon


# ══════════════════════════════════════════════════════════════════════════════
# 趋势分析（加分项）
# ══════════════════════════════════════════════════════════════════════════════

def compute_trend_data(days: int = 14) -> dict:
    """
    计算近N天的学习趋势：笔记数/复习数/错题率变化
    """
    result = []
    with get_db() as conn:
        for i in range(days - 1, -1, -1):
            d = (date.today() - timedelta(days=i)).isoformat()
            notes_c = conn.execute(
                "SELECT COUNT(*) as c FROM notes WHERE date(created_at)=?", (d,)
            ).fetchone()["c"]
            reviews_c = conn.execute(
                "SELECT COUNT(*) as c FROM wrong_questions WHERE date(last_reviewed_at)=?", (d,)
            ).fetchone()["c"]
            result.append({"date": d, "notes": notes_c, "reviews": reviews_c})
    # 计算笔记数7日均值
    if len(result) >= 7:
        last7 = sum(r["notes"] for r in result[-7:]) / 7
        prev7 = sum(r["notes"] for r in result[-14:-7]) / 7 if len(result) >= 14 else last7
        trend_direction = "上升" if last7 > prev7 * 1.2 else ("下降" if last7 < prev7 * 0.6 else "稳定")
    else:
        trend_direction = "数据不足"

    return {"daily": result, "trend_direction": trend_direction}


# ══════════════════════════════════════════════════════════════════════════════
# 文本分块
# ══════════════════════════════════════════════════════════════════════════════

def chunk_text(content: str, max_chunk_size: int = 500) -> list:
    if not content or len(content.strip()) < CHUNK_MIN_SIZE:
        return []
    paragraphs = [p.strip() for p in content.split('\n\n') if p.strip()]
    chunks = []
    for para in paragraphs:
        if len(para) <= max_chunk_size:
            chunks.append(para)
        else:
            sentences = re.split(r'(?<=[。！？\n])', para)
            current = ""
            for sent in sentences:
                if len(current) + len(sent) <= max_chunk_size:
                    current += sent
                else:
                    if current.strip():
                        chunks.append(current.strip())
                    current = sent
            if current.strip():
                chunks.append(current.strip())
    return [c for c in chunks if len(c) >= CHUNK_MIN_SIZE]

# ══════════════════════════════════════════════════════════════════════════════
# RAG 索引管理
# ══════════════════════════════════════════════════════════════════════════════

def index_note(note_id: int, content: str):
    """为单条笔记建立向量索引"""
    with get_db() as conn:
        conn.execute("DELETE FROM note_embeddings WHERE note_id=?", (note_id,))
        conn.commit()

    chunks = chunk_text(content)
    if not chunks:
        return 0

    embeddings = embed_batch(chunks)

    with get_db() as conn:
        for i, (chunk, emb) in enumerate(zip(chunks, embeddings)):
            conn.execute(
                "INSERT INTO note_embeddings (note_id, chunk_index, chunk_text, embedding) VALUES (?,?,?,?)",
                (note_id, i, chunk, json.dumps(emb))
            )
        conn.commit()

    return len(chunks)

def rebuild_all_indexes():
    """全量重建所有笔记的向量索引"""
    with get_db() as conn:
        conn.execute("DELETE FROM note_embeddings")
        conn.commit()
        rows = conn.execute("SELECT id, content FROM notes").fetchall()

    total_chunks = 0
    for row in rows:
        total_chunks += index_note(row["id"], row["content"])

    return total_chunks

# ══════════════════════════════════════════════════════════════════════════════
# RAG 检索与问答
# ══════════════════════════════════════════════════════════════════════════════

def cosine_similarity(vec_a: list, vec_b: list) -> float:
    """余弦相似度"""
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)

def search_rag(query: str, top_k: int = RAG_TOP_K) -> list:
    """语义检索"""
    query_vec = embed_text(query)

    with get_db() as conn:
        rows = conn.execute("""
            SELECT
                ne.id, ne.note_id, ne.chunk_text, ne.embedding,
                n.title, n.category
            FROM note_embeddings ne
            JOIN notes n ON n.id = ne.note_id
        """).fetchall()

    if not rows:
        return []

    scored = []
    for row in rows:
        emb = json.loads(row["embedding"])
        sim = cosine_similarity(query_vec, emb)
        scored.append({
            "note_id": row["note_id"],
            "title": row["title"],
            "chunk_text": row["chunk_text"],
            "category": row["category"],
            "similarity": round(sim, 4)
        })

    scored.sort(key=lambda x: x["similarity"], reverse=True)

    seen_notes = set()
    results = []
    for item in scored:
        if item["note_id"] not in seen_notes:
            seen_notes.add(item["note_id"])
            results.append(item)
        if len(results) >= top_k:
            break

    return results

def rag_answer(query: str) -> dict:
    """RAG 核心：检索→DeepSeek 回答"""
    sources = search_rag(query, top_k=RAG_TOP_K)

    if not sources:
        return {
            "answer": "📭 你的笔记库里还没有与之相关的内容。先记录一些笔记吧！",
            "sources": [],
            "found": False
        }

    context_parts = []
    for i, s in enumerate(sources, 1):
        context_parts.append(f"[{i}] 标题：{s['title']}（分类：{s['category']}）\n内容：{s['chunk_text']}")
    context = "\n\n".join(context_parts)

    system_prompt = """你是一个智能学习助手。你需要**仅根据以下用户笔记中的内容**来回答用户的问题。

规则：
1. 严格基于提供的笔记内容回答，不要编造
2. 如果笔记中没有直接答案，诚实告知并给出相关建议
3. 回答要简洁、结构化，方便学生学习
4. 标注参考了哪几条笔记（引用编号 [1] [2] 等）

格式要求（使用 Markdown）：
- 使用 ### 和 #### 作为段落标题
- 重点概念用 **粗体** 强调
- 列表项用 - 开头，步骤用 1. 2. 3.
- 代码或公式用 ` 包裹"""

    result = call_deepseek([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"我的笔记内容：\n{context}\n\n用户问题：{query}"}
    ])

    if not result:
        return {
            "answer": "⚠️ AI 服务暂时不可用，请稍后再试。",
            "sources": sources,
            "found": True
        }

    return {
        "answer": result,
        "sources": sources,
        "found": True
    }

# ══════════════════════════════════════════════════════════════════════════════
# DeepSeek 调用
# ══════════════════════════════════════════════════════════════════════════════

def call_deepseek(messages, temperature=0.7):
    try:
        resp = client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            messages=messages,
            temperature=temperature,
        )
        return resp.choices[0].message.content
    except Exception as e:
        print(f"[ERROR] DeepSeek API: {e}")
        return None

def analyze_intent(user_msg: str):
    system = """你是一个智能学习笔记助手的意图识别器。
分析用户消息并返回 JSON（只返回 JSON，不要任何其他文字）：
{
  "intent": "add_note|update_note|delete_note|search_note|list_notes|extract_key|set_reminder|show_stats|rag_query|daily_summary|send_email|show_alerts|show_external|weekly_report|generate_quiz|explain_question|record_wrong|quiz_report|show_learning_stats|show_learning_alerts|show_learning_suggestions|import_file|export_note|do_checkin|chat",
  "title": "笔记标题（仅 add_note 时填写）",
  "content": "笔记内容（仅 add_note 时填写）",
  "category": "分类",
  "keywords": ["关键词1"],
  "query": "搜索关键词（search_note / rag_query 时填写）",
  "reminder_title": "提醒内容（仅 set_reminder 时填写）",
  "remind_time": "提醒时间描述（仅 set_reminder 时填写）",
  "repeat": "once|daily|weekly|monthly（仅 set_reminder 时填写）",
  "email": "邮箱地址（仅 send_email 时填写，如果用户提供了）",
  "quiz_num": 5,
  "quiz_type": "choice|fill|judge|mixed（仅 generate_quiz 时填写）",
  "quiz_keywords": "出题知识点关键词（仅 generate_quiz 时填写，用于搜索相关笔记）",
  "export_format": "导出格式 md|docx|html（仅 export_note 时填写，默认md）",
  "export_note_title": "要导出的笔记标题关键词（仅 export_note 时填写）",
  "import_url": "要导入的网页URL（仅 import_file 时填写，如果用户提供了URL）",
  "import_file_path": "本地文件路径（仅 import_file 时填写，如果用户说明了文件位置如桌面/下载/D盘/某个文件夹，保留用户原话即可，后端会自行解析）",
  "note_ref": "要操作的笔记标题/关键词（update_note / delete_note / export_note 时填写，用于定位目标笔记）",
  "new_title": "新标题（仅 update_note 时填写）",
  "new_content": "新内容（仅 update_note 时填写）"
}

意图判定规则：
- daily_summary: 用户想查看今日学习报告、今天学了什么、学习统计、今天笔记数量、擅长什么、薄弱点、学习情况汇总等
- weekly_report: 用户想看本周/近7天/周报/周总结、这周学了什么
- send_email: 用户想把学习报告/汇总发送到邮箱，关键词包括"发送""邮件""邮箱""发到"
- show_alerts: 用户想查看异常提醒、有没有告警、预警信息、学习异常、有没有问题
- show_external: 用户想看每日一言、今日名言、今日天气、今天天气、推荐、每日推荐
- rag_query: 用户明确想从自己的笔记中找答案，关键词包括"我之前""帮我回忆""我记过""我的笔记""我学过""回顾一下""复习一下"
- search_note: 用户想搜索/查找笔记（如"找Python相关的笔记""搜索笔记"）
- add_note: 用户想把内容记录为笔记。特别注意：如果消息中包含"【上一轮 AI 回复】"，说明用户在引用上下文，若用户说"把这段记下来""保存为笔记""帮我记下""加入笔记""存笔记"等，意图即为 add_note。此时 title 从内容中提取关键词，content 留空即可（后端会用上一轮回复填充），category 根据内容自动判断。
- update_note: 用户想修改/更新/编辑已有笔记，关键词包括"修改""更新""编辑""改一下""把xxx笔记改成""补充一下"等。note_ref 填要修改的笔记标题关键词，new_title 和 new_content 填新的标题/内容（只改其中一部分就只填对应的字段）
- delete_note: 用户想删除笔记，关键词包括"删除""删掉""移除"等。note_ref 填要删除的笔记标题关键词
- list_notes: 用户想列出/查看全部笔记，关键词包括"列出笔记""查看笔记""所有笔记""我的笔记""笔记列表""看看笔记"等
- generate_quiz: 用户想做题、出题、生成题目、来几道题测试我、出几道选择题/填空题/判断题、帮我出题、做题目、来点题等。quiz_num 填数字（默认5），quiz_type 根据用户指定填 (choice/fill/judge/mixed，默认choice)，quiz_keywords 填用户指定的知识点关键词
- explain_question: 用户想听讲解、解释题目、这道题为什么、帮我讲一下、刚才的题再讲一遍、详细解释、讲一下这道题等（通常指上一轮 AI 出的题目）
- record_wrong: 用户想记录错题、加入错题本、这道题我错了帮我记、记一下这道错题、错题记录等
- quiz_report: 用户想查看答题报告、做题报告、成绩单、看看我的学习报告、出题报告、我的正确率等
- show_learning_stats: 用户想查看学习数据看板、今日笔记数、学习时长、复习次数、学习数据、看板数据、数据面板、今天学了多久、今日学习数据等
- show_learning_alerts: 用户想查看学习异常告警、有没有异常、学习检测、检测学习、学习警告等
- show_learning_suggestions: 用户想获取学习建议、学习推荐、有什么建议、怎么改进、学习指导、智能建议等
- import_file: 用户想导入文件到笔记，关键词包括"导入""引入""把这个文件导入""导入笔记""导入到笔记""上传并导入""导入这个文件"等。特别注意：如果用户描述了文件所在位置（如"桌面上的xxx.md""在D盘某文件夹""下载目录里的xxx""C:/xxx/xxx"），意图为 import_file 且 import_file_path 填用户描述的位置
- export_note: 用户想导出笔记，关键词包括"导出""下载""导出为""导出笔记""导出成 Markdown/Word/HTML""下载笔记"等。export_format 填 md/docx/html（默认md），export_note_title 填要导出的笔记标题关键词
- do_checkin: 用户想打卡、签到、每日打卡、今天打卡、帮我打卡、签个到、完成打卡等
- chat: 普通闲聊、新知识提问、一般学习问题，不以笔记检索为目的的问题"""
    result = call_deepseek([
        {"role": "system", "content": system},
        {"role": "user", "content": user_msg}
    ], temperature=0.1)
    if not result:
        return {"intent": "chat"}
    try:
        cleaned = re.sub(r"```json|```", "", result).strip()
        return json.loads(cleaned)
    except Exception:
        return {"intent": "chat"}

# ══════════════════════════════════════════════════════════════════════════════
# 多格式导入解析器
# ══════════════════════════════════════════════════════════════════════════════

ALLOWED_EXTENSIONS = {
    '.md', '.markdown', '.txt',
    '.pdf',
    '.docx', '.doc',
    '.pptx',
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp',
}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB

def allowed_file(filename: str) -> bool:
    ext = os.path.splitext(filename)[1].lower()
    return ext in ALLOWED_EXTENSIONS

def get_source_type(filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    mapping = {
        '.md': 'markdown', '.markdown': 'markdown', '.txt': 'markdown',
        '.pdf': 'pdf',
        '.docx': 'docx', '.doc': 'docx',
        '.pptx': 'pptx',
        '.png': 'image', '.jpg': 'image', '.jpeg': 'image',
        '.gif': 'image', '.webp': 'image', '.bmp': 'image',
    }
    return mapping.get(ext, 'unknown')

# ── Markdown / 纯文本 ──────────────────────────────────────────────────────

def parse_markdown(filepath: str) -> str:
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        return f.read()

# ── PDF ────────────────────────────────────────────────────────────────────

def parse_pdf(filepath: str) -> str:
    try:
        import pdfplumber
        parts = []
        with pdfplumber.open(filepath) as pdf:
            for page_num, page in enumerate(pdf.pages, 1):
                text = page.extract_text()
                if text:
                    parts.append(f"## 第{page_num}页\n\n{text.strip()}")
                # 提取表格
                tables = page.extract_tables()
                for ti, table in enumerate(tables):
                    if table and len(table) > 1:
                        lines = []
                        for row in table:
                            cells = [str(c or '') for c in row]
                            lines.append('| ' + ' | '.join(cells) + ' |')
                        if lines:
                            header = lines[0]
                            sep = '|' + '|'.join(['---' for _ in range(len(table[0]))]) + '|'
                            parts.append(f"\n### 表格 {ti+1}\n{header}\n{sep}\n" + '\n'.join(lines[1:]))
        return '\n\n'.join(parts) if parts else ''
    except Exception as e:
        raise RuntimeError(f"PDF 解析失败：{str(e)}")

# ── Word (.docx) ───────────────────────────────────────────────────────────

def parse_docx(filepath: str) -> str:
    try:
        from docx import Document
        doc = Document(filepath)
        parts = []
        for para in doc.paragraphs:
            if para.text.strip():
                if para.style.name.startswith('Heading'):
                    level = para.style.name.split()[-1]
                    try:
                        level = int(level)
                    except:
                        level = 1
                    prefix = '#' * min(level, 6)
                    parts.append(f"{prefix} {para.text.strip()}")
                else:
                    parts.append(para.text.strip())
        # 提取表格
        for ti, table in enumerate(doc.tables):
            lines = []
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                lines.append('| ' + ' | '.join(cells) + ' |')
            if lines:
                sep = '|' + '|'.join(['---' for _ in range(len(table.rows[0].cells))]) + '|'
                parts.append(f"\n### 表格 {ti+1}\n{lines[0]}\n{sep}\n" + '\n'.join(lines[1:]))
        return '\n\n'.join(parts)
    except Exception as e:
        raise RuntimeError(f"Word 解析失败：{str(e)}")

# ── PPT (.pptx) ────────────────────────────────────────────────────────────

def parse_pptx(filepath: str) -> str:
    try:
        from pptx import Presentation
        prs = Presentation(filepath)
        parts = []
        for slide_num, slide in enumerate(prs.slides, 1):
            slide_parts = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    text = shape.text_frame.text.strip()
                    if text:
                        slide_parts.append(text)
                if shape.has_table:
                    table = shape.table
                    lines = []
                    for row in table.rows:
                        cells = [cell.text.strip() for cell in row.cells]
                        lines.append('| ' + ' | '.join(cells) + ' |')
                    if lines:
                        sep = '|' + '|'.join(['---' for _ in range(len(table.rows[0].cells))]) + '|'
                        slide_parts.append(lines[0] + '\n' + sep + '\n' + '\n'.join(lines[1:]))
            if slide_parts:
                parts.append(f"## 幻灯片 {slide_num}\n\n" + '\n\n'.join(slide_parts))
        return '\n\n---\n\n'.join(parts)
    except Exception as e:
        raise RuntimeError(f"PPT 解析失败：{str(e)}")

# ── 网页剪藏 ──────────────────────────────────────────────────────────────

def parse_web(url: str) -> dict:
    """抓取网页，返回 {title, text}"""
    try:
        import requests as rq
        from bs4 import BeautifulSoup
        resp = rq.get(url, timeout=15, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        resp.encoding = resp.apparent_encoding or 'utf-8'
        soup = BeautifulSoup(resp.text, 'lxml')
        # 提取标题
        title = ''
        if soup.title:
            title = soup.title.get_text(strip=True)
        # 移除无用标签
        for tag in soup(['script', 'style', 'nav', 'footer', 'header', 'aside', 'noscript']):
            tag.decompose()
        # 提取正文
        body = soup.find('body')
        text = body.get_text(separator='\n', strip=True) if body else ''
        # 清理多余空行
        lines = [l.strip() for l in text.split('\n') if l.strip()]
        text = '\n\n'.join(lines)
        return {'title': title[:100], 'text': text[:50000]}
    except Exception as e:
        raise RuntimeError(f"网页抓取失败：{str(e)}")

# ── 统一导入入口 ───────────────────────────────────────────────────────────

def import_file(filepath: str, filename: str) -> dict:
    """根据文件类型选择解析器，返回 {title, raw_text, source_type}"""
    ext = os.path.splitext(filename)[1].lower()
    source_type = get_source_type(filename)
    
    parsers = {
        '.md': parse_markdown, '.markdown': parse_markdown, '.txt': parse_markdown,
        '.pdf': parse_pdf,
        '.docx': parse_docx, '.doc': parse_docx,
        '.pptx': parse_pptx,
    }
    
    if ext in parsers:
        raw_text = parsers[ext](filepath)
    elif ext in ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'):
        # 图片：用 base64 传给 DeepSeek Vision 描述
        with open(filepath, 'rb') as f:
            img_data = base64.b64encode(f.read()).decode()
        title, raw_text = analyze_image(img_data, ext)
    else:
        raise ValueError(f"不支持的文件格式：{ext}")
    
    return {
        'title': os.path.splitext(filename)[0],
        'raw_text': raw_text,
        'source_type': source_type
    }

def parse_chat_file(filepath: str, filename: str) -> dict:
    """解析用户上传到聊天的文件，返回 {content, preview, file_type}"""
    ext = os.path.splitext(filename)[1].lower()
    file_type = mimetypes.guess_type(filename)[0] or 'application/octet-stream'
    content = ""

    # 代码/文本文件直接读
    code_exts = {'.py', '.js', '.ts', '.html', '.css', '.json', '.xml', '.yaml',
                 '.yml', '.toml', '.ini', '.cfg', '.sh', '.bat', '.c', '.cpp', '.h',
                 '.java', '.go', '.rs', '.rb', '.php', '.sql', '.r', '.m', '.swift'}
    if ext in {'.txt', '.md', '.markdown'} or ext in code_exts:
        with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()
    elif ext == '.pdf':
        content = parse_pdf(filepath)
    elif ext in ('.docx', '.doc'):
        content = parse_docx(filepath)
    elif ext == '.pptx':
        content = parse_pptx(filepath)
    elif ext in ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'):
        with open(filepath, 'rb') as f:
            img_data = base64.b64encode(f.read()).decode()
        _, content = analyze_image(img_data, ext)
    else:
        raise ValueError(f"不支持的文件格式：{ext}")

    if not content or not content.strip():
        raise ValueError("未能从文件中提取到任何文字内容")

    preview = content[:200].replace('\n', ' ').strip()
    if len(content) > 200:
        preview += '...'

    return {
        'content': content,
        'preview': preview,
        'file_type': file_type
    }

def analyze_image(img_base64: str, ext: str) -> tuple:
    """用 DeepSeek Vision 描述图片内容"""
    prompt = """你是一个图片内容提取器。请仔细阅读这张图片，提取其中所有可见的文字内容，包括：
- 标题、章节标题
- 正文段落
- 表格数据（转为 Markdown 表格格式）
- 数学公式（用 LaTeX $...$ 或 $$...$$ 包裹）
- 图片中的图表说明

只输出提取的文字内容，不要添加任何额外说明。"""
    try:
        result = call_deepseek([
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/{ext.lstrip('.')};base64,{img_base64}"}}
                ]
            }
        ])
        title = (result or '图片笔记')[:50]
        return title, result or ''
    except Exception as e:
        return '图片笔记', f"[图片内容提取失败：{str(e)}]"

# ── 本地文件路径解析 ────────────────────────────────────────────────────────

def resolve_local_file_path(user_description: str) -> str:
    """根据用户描述的文件位置，尝试解析为绝对路径并返回存在的文件路径。
    支持：绝对路径、桌面/下载/文档等 Windows 常见位置、带有文件名的描述。
    返回找到的文件绝对路径，未找到则返回 None。
    """
    import glob as glob_module
    
    # 常见目录映射
    home = os.path.expanduser("~")
    known_dirs = {
        "桌面": os.path.join(home, "Desktop"),
        "desktop": os.path.join(home, "Desktop"),
        "下载": os.path.join(home, "Downloads"),
        "downloads": os.path.join(home, "Downloads"),
        "文档": os.path.join(home, "Documents"),
        "documents": os.path.join(home, "Documents"),
        "用户目录": home,
        "home": home,
        "~": home,
    }
    
    desc = user_description.strip().strip('"').strip("'")
    
    # 1. 已经是绝对路径 → 直接验证
    if os.path.isabs(desc):
        if os.path.isfile(desc):
            return desc
        # 可能是带通配符的
        matches = glob_module.glob(desc)
        if matches and os.path.isfile(matches[0]):
            return matches[0]
        return None
    
    # 2. 包含盘符但可能不是以 \\ 开头 → 补齐
    if len(desc) >= 2 and desc[1] == ':':
        abs_path = desc.replace('/', '\\')
        if os.path.isfile(abs_path):
            return abs_path
        matches = glob_module.glob(abs_path)
        if matches and os.path.isfile(matches[0]):
            return matches[0]
        # 尝试在目标目录下搜索文件名
        dir_part = os.path.dirname(abs_path)
        file_part = os.path.basename(abs_path)
        if os.path.isdir(dir_part):
            for f in os.listdir(dir_part):
                if file_part.lower() in f.lower():
                    full = os.path.join(dir_part, f)
                    if os.path.isfile(full):
                        return full
        return None
    
    # 3. 包含已知目录关键词 → 拼接路径
    base_dir = None
    remaining = desc
    for kw, d in known_dirs.items():
        if desc.lower().startswith(kw) or kw in desc.lower():
            base_dir = d
            # 提取目录关键词后面的部分作为子路径/文件名
            idx = desc.lower().find(kw)
            remaining = desc[idx + len(kw):].lstrip('\\/ ').strip()
            # 去掉中文连接词：桌面"上的"xxx → 提取出 xxx
            import re as _re
            remaining = _re.sub(r'^[的上里中内下这那个有]+', '', remaining)
            break
    
    # 4. 没有已知目录 → 在当前工作目录和桌面搜索文件名
    if base_dir is None:
        # 直接在当前目录和桌面中搜索
        search_dirs = [os.getcwd(), os.path.join(home, "Desktop"), os.path.join(home, "Downloads")]
        for sd in search_dirs:
            if not os.path.isdir(sd):
                continue
            for f in os.listdir(sd):
                if desc.lower() in f.lower():
                    full = os.path.join(sd, f)
                    if os.path.isfile(full):
                        return full
        return None
    
    # 5. 有 base_dir → 拼接并搜索
    if not os.path.isdir(base_dir):
        return None
    
    # 如果 remaining 是空 → 搜索整个 base_dir 下最近修改的匹配文件
    if not remaining:
        # 尝试从 desc 中提取文件名
        return None
    
    # 直接拼接
    candidate = os.path.join(base_dir, remaining)
    if os.path.isfile(candidate):
        return candidate
    
    # remaining 可能是带模糊的文件名 → 搜索 base_dir
    for f in os.listdir(base_dir):
        if remaining.lower() in f.lower():
            full = os.path.join(base_dir, f)
            if os.path.isfile(full):
                return full
    
    # 最后尝试递归搜索（限制深度2）
    for root, dirs, files in os.walk(base_dir):
        depth = root.replace(base_dir, '').count(os.sep)
        if depth > 2:
            dirs.clear()
            continue
        for f in files:
            if remaining.lower() in f.lower():
                return os.path.join(root, f)
    
    return None


# ══════════════════════════════════════════════════════════════════════════════
# DeepSeek 结构化解析
# ══════════════════════════════════════════════════════════════════════════════

def analyze_structure(text: str, title: str, source_type: str) -> dict:
    """DeepSeek 分析文本结构：章节、公式、图片引用、表格"""
    if not text or len(text.strip()) < 30:
        return {"chapters": [], "formulas": [], "tables": [], "images": []}
    
    prompt = f"""你是一个文本结构分析器。分析以下{source_type}格式文档的内容，提取结构化信息。

请以 JSON 格式返回（只返回 JSON，不要其他文字）：

{{
  "chapters": [
    {{"level": 1, "title": "章标题"}},
    {{"level": 2, "title": "节标题"}}
  ],
  "formulas": [
    {{"latex": "E=mc^2", "context": "出现在质能方程部分"}}
  ],
  "tables": [
    {{"caption": "表格标题", "rows": 5, "cols": 3, "context": "统计了..."}}
  ],
  "images": [
    {{"description": "图片描述", "context": "关于XX的示意图"}}
  ]
}}

规则：
- chapters: 识别文档中的章节标题层级（level 1-6）
- formulas: 识别数学/物理/化学公式，输出 LaTeX 格式
- tables: 识别表格，描述其标题和行列数
- images: 如果有图片引用/描述（如 ![alt](src) 或 "如图X所示"），记录下来
- 如果某类内容为空，返回空数组 []
- 每个类型的条目不超过 20 个

文档标题：{title}

文档内容：
{text[:8000]}"""
    
    result = call_deepseek([
        {"role": "system", "content": "你是一个精确的 JSON 输出器，只输出 JSON。"},
        {"role": "user", "content": prompt}
    ], temperature=0.1)
    
    if not result:
        return {"chapters": [], "formulas": [], "tables": [], "images": []}
    
    try:
        cleaned = re.sub(r"```json|```", "", result).strip()
        structure = json.loads(cleaned)
        return structure
    except:
        return {"chapters": [], "formulas": [], "tables": [], "images": []}

def auto_generate_metadata(raw_text: str, title: str, source_type: str) -> dict:
    """DeepSeek 自动生成标题、分类、关键词"""
    prompt = f"""分析以下文档内容，生成元数据。

以 JSON 格式返回：
{{
  "title": "优化后的标题（不超过30字）",
  "category": "分类",
  "keywords": ["关键词1", "关键词2", "关键词3", "关键词4", "关键词5"]
}}

分类可选：{', '.join(CATEGORIES)}

文档原标题：{title}
文档内容（前3000字）：
{raw_text[:3000]}"""
    
    result = call_deepseek([
        {"role": "system", "content": "你是一个精确的 JSON 输出器。"},
        {"role": "user", "content": prompt}
    ], temperature=0.3)
    
    if not result:
        return {"title": title, "category": "其他", "keywords": []}
    
    try:
        cleaned = re.sub(r"```json|```", "", result).strip()
        return json.loads(cleaned)
    except:
        return {"title": title, "category": "其他", "keywords": []}

# ══════════════════════════════════════════════════════════════════════════════
# 导出功能
# ══════════════════════════════════════════════════════════════════════════════

def export_markdown(note: dict) -> str:
    """导出为 Markdown 格式"""
    lines = [
        f"# {note['title']}",
        '',
        f"> 分类：{note.get('category', '其他')} | 来源：{note.get('source_type', 'manual')}",
        f"> 更新：{note.get('updated_at', '')}",
        '',
        '---',
        '',
        note['content'],
        '',
    ]
    if note.get('keywords'):
        lines.append(f"\n**关键词**：{note['keywords']}")
    
    structure = note.get('structure', '{}')
    try:
        struct = json.loads(structure) if isinstance(structure, str) else structure
    except:
        struct = {}
    
    if struct.get('chapters'):
        lines.append('\n## 📑 章节结构\n')
        for ch in struct['chapters'][:15]:
            indent = '  ' * (ch.get('level', 1) - 1)
            lines.append(f"{indent}- {ch.get('title', '')}")
    
    if struct.get('formulas'):
        lines.append('\n## 📐 公式索引\n')
        for f in struct['formulas'][:10]:
            lines.append(f"- ${f.get('latex', '')}$ — {f.get('context', '')}")
    
    return '\n'.join(lines)

def export_docx_content(note: dict, filepath: str):
    """导出为 Word (.docx) 格式"""
    try:
        from docx import Document
        from docx.shared import Pt, Inches
        doc = Document()
        
        # 标题
        h = doc.add_heading(note['title'], level=1)
        
        # 元数据
        meta = doc.add_paragraph()
        meta.add_run(f"分类：{note.get('category', '其他')}").italic = True
        meta.add_run(f"  来源：{note.get('source_type', 'manual')}").italic = True
        
        doc.add_paragraph('─' * 40)
        
        # 正文
        for line in note['content'].split('\n'):
            if line.startswith('#'):
                level = min(len(line.split()[0]), 9)
                title_text = line.lstrip('#').strip()
                doc.add_heading(title_text, level=level)
            else:
                doc.add_paragraph(line)
        
        doc.save(filepath)
        return True
    except Exception as e:
        raise RuntimeError(f"Word 导出失败：{str(e)}")

def export_html_content(note: dict) -> str:
    """导出为 HTML 格式"""
    structure = {}
    try:
        structure = json.loads(note.get('structure', '{}')) if isinstance(note.get('structure'), str) else note.get('structure', {})
    except:
        pass
    
    # 渲染内容为 HTML
    content_html = note['content']
    content_html = re.sub(r'^### (.+)$', r'<h3>\1</h3>', content_html, flags=re.MULTILINE)
    content_html = re.sub(r'^## (.+)$', r'<h2>\1</h2>', content_html, flags=re.MULTILINE)
    content_html = re.sub(r'^# (.+)$', r'<h1>\1</h1>', content_html, flags=re.MULTILINE)
    content_html = content_html.replace('\n', '<br>\n')
    content_html = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', content_html)
    
    chapters_html = ''
    if structure.get('chapters'):
        chapters_html = '<ul>' + ''.join(
            f'<li style="margin-left:{ch.get("level",1)*20}px">📑 {ch.get("title","")}</li>'
            for ch in structure['chapters'][:20]
        ) + '</ul>'
    
    formulas_html = ''
    if structure.get('formulas'):
        formulas_html = '<ul>' + ''.join(
            f'<li>📐 ${f.get("latex","")}$ — {f.get("context","")}</li>'
            for f in structure['formulas'][:10]
        ) + '</ul>'
    
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{note['title']}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; max-width: 800px; margin: 0 auto; padding: 40px 20px; line-height: 1.8; color: #333; }}
  h1 {{ color: #4f46e5; border-bottom: 2px solid #e5e7eb; padding-bottom: 10px; }}
  h2 {{ color: #6366f1; margin-top: 30px; }}
  .meta {{ color: #6b7280; font-size: 14px; margin-bottom: 20px; }}
  .meta span {{ margin-right: 16px; }}
  .section {{ background: #f9fafb; border-radius: 8px; padding: 16px; margin: 16px 0; }}
  table {{ border-collapse: collapse; width: 100%; margin: 10px 0; }}
  td, th {{ border: 1px solid #d1d5db; padding: 8px 12px; text-align: left; }}
  th {{ background: #eef2ff; }}
</style>
</head>
<body>
<h1>{note['title']}</h1>
<div class="meta">
  <span>📂 {note.get('category', '其他')}</span>
  <span>📄 {note.get('source_type', 'manual')}</span>
  <span>🕐 {note.get('updated_at', '')}</span>
</div>
<hr>
<div>{content_html}</div>
{f'<div class="section"><h3>📑 章节结构</h3>{chapters_html}</div>' if chapters_html else ''}
{f'<div class="section"><h3>📐 公式索引</h3>{formulas_html}</div>' if formulas_html else ''}
<br><hr>
<p style="color:#9ca3af;font-size:12px;">由智能学习笔记助手生成</p>
</body>
</html>"""

# ══════════════════════════════════════════════════════════════════════════════
# API 路由
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "model": DEEPSEEK_MODEL, "embedding_model": EMBEDDING_MODEL})

# ── RAG 智能问答 ──────────────────────────────────────────────────────────────

@app.route("/api/rag", methods=["POST"])
def rag_query():
    data = request.get_json()
    query = (data or {}).get("query", "").strip()
    if not query:
        return jsonify({"error": "问题不能为空"}), 400

    try:
        result = rag_answer(query)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": f"RAG 查询失败：{str(e)}"}), 500

@app.route("/api/rag/reindex", methods=["POST"])
def rag_reindex():
    try:
        total = rebuild_all_indexes()
        return jsonify({"message": f"索引重建完成，共 {total} 个片段", "total_chunks": total})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ── 聊天接口 ──────────────────────────────────────────────────────────────────

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json()
    user_msg = (data or {}).get("message", "").strip()
    context = ((data or {}).get("context") or "").strip() or None
    file_id = (data or {}).get("file_id")

    # 如果有 file_id，先获取文件内容
    file_info = None
    if file_id:
        with get_db() as conn:
            row = conn.execute("SELECT * FROM uploaded_files WHERE id=?", (file_id,)).fetchone()
        if row:
            file_info = row_to_dict(row)

    if not user_msg and not file_info:
        return jsonify({"error": "消息不能为空"}), 400
    if not user_msg:
        user_msg = "请分析这个文件的内容"

    # 有文件时：意图识别用简短描述，不塞全文（避免意图误判）
    if file_info:
        intent_input = f"用户上传了一个文件「{file_info['original_name']}」，并说：{user_msg}"
        force_chat = True  # 文件相关提问强制走 chat
    else:
        intent_input = user_msg
        force_chat = False

    # 前置关键词匹配：上下文引用 + "保存笔记"类指令 → 直接判断为 add_note
    save_patterns = ["把这段记", "保存为笔记", "帮我记下", "加入笔记", "存笔记",
                     "把这个记", "保存这段", "记一下这段", "把这段保存"]
    force_add_note = context and any(p in user_msg for p in save_patterns) and not force_chat

    # 拼接上下文供意图识别使用
    if context and not force_chat:
        intent_msg = f"【上一轮 AI 回复】{context}\n【用户当前消息】{intent_input}"
    else:
        intent_msg = intent_input

    if force_add_note:
        intent_data = {"intent": "add_note", "title": "", "content": "", "category": "其他", "keywords": []}
    elif force_chat:
        intent_data = {"intent": "chat"}
    else:
        intent_data = analyze_intent(intent_msg)
    intent = intent_data.get("intent", "chat")
    reply = ""
    extra = {}

    # 指令识别失败时的友好引导：若意图为 chat 但消息包含功能关键词，提示用户使用标准指令
    if intent == "chat":
        _cmd_keywords = ["出题", "题目", "笔记", "复习", "错题", "打卡", "报告", "统计", "导入", "导出", "提醒", "搜索", "帮助"]
        if any(kw in user_msg for kw in _cmd_keywords):
            extra["guidance"] = "💡 看起来您可能想使用某个功能。您可以尝试：出题、记笔记、查看错题本、打卡、查看学习报告等。如需查看所有功能，请输入「帮助」。"

    # 有文件时，在 extra 中返回文件信息供前端展示
    if file_info:
        extra["file"] = {
            "file_id": file_info["id"],
            "original_name": file_info["original_name"],
            "preview": file_info["preview"]
        }

    # ── RAG 智能问答 ──────────────────────────────────────────────────────
    if intent == "rag_query":
        query = intent_data.get("query") or user_msg
        try:
            rag_result = rag_answer(query)
            if rag_result["found"]:
                # 找到笔记 → 基于笔记回答
                reply = rag_result["answer"]
                extra = {"sources": rag_result["sources"], "rag_found": True, "rag_mode": "notes"}
            else:
                # 笔记中没有 → 兜底通用知识回答
                fallback = call_deepseek([
                    {"role": "system", "content": "你是一个友好的学习助手。用户想在自己的笔记中找答案但没找到，请用你的通用知识来回答这个问题，保持简洁实用。"},
                    {"role": "user", "content": f"用户问题：{query}\n\n（用户的个人笔记中没有找到相关内容，请基于你的通用知识回答）"}
                ])
                reply = (fallback or "抱歉，我暂时无法回答这个问题。")
                reply += "\n\n---\n💡 你的笔记库中还没有相关内容，以上回答来自通用知识。建议记录到笔记中，下次就能获得个性化的回答了！"
                extra = {"sources": [], "rag_found": False, "rag_mode": "general"}
        except Exception as e:
            reply = f"⚠️ RAG 查询失败：{str(e)}"

    # ── 记笔记 ──────────────────────────────────────────────────────────
    elif intent == "add_note":
        title = intent_data.get("title") or user_msg[:30]
        content = intent_data.get("content") or user_msg
        category = intent_data.get("category") or "其他"
        keywords = ",".join(intent_data.get("keywords") or [])

        # 用户说"把这段记下来"但 content 是模糊指令 → 用上下文内容
        if context and (not intent_data.get("content") or content == user_msg or len(content) < 20):
            content = context
            if not intent_data.get("title") or title == user_msg[:30] or len(title) < 5:
                # 智能提取标题：取 content 前 30 字中去掉格式符号
                raw_title = content[:40].replace('\n', ' ').replace('**', '').strip()
                title = raw_title[:30] + ('...' if len(raw_title) > 30 else '')

        with get_db() as conn:
            cur = conn.execute(
                "INSERT INTO notes (title,content,category,keywords) VALUES (?,?,?,?)",
                (title, content, category, keywords)
            )
            note_id = cur.lastrowid
            conn.commit()
            note = row_to_dict(conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone())
        chunk_count = index_note(note_id, content)
        reply = f"✅ 笔记已保存！\n**标题**：{title}\n**分类**：{category}\n**关键词**：{keywords or '无'}"
        extra = {"note": note, "indexed_chunks": chunk_count}

    # ── 搜索笔记 ──────────────────────────────────────────────────────────
    elif intent == "search_note":
        query = intent_data.get("query") or user_msg
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM notes WHERE title LIKE ? OR content LIKE ? OR keywords LIKE ? ORDER BY updated_at DESC LIMIT 20",
                (f"%{query}%", f"%{query}%", f"%{query}%")
            ).fetchall()
        notes = [row_to_dict(r) for r in rows]
        reply = f"🔍 找到 **{len(notes)}** 条相关笔记" + ("，以下是结果：" if notes else "，换个关键词试试？")
        extra = {"notes": notes}

    # ── 列出笔记 ──────────────────────────────────────────────────────────
    elif intent == "list_notes":
        with get_db() as conn:
            rows = conn.execute("SELECT * FROM notes ORDER BY updated_at DESC LIMIT 20").fetchall()
        notes = [row_to_dict(r) for r in rows]
        reply = f"📖 共有 **{len(notes)}** 条笔记"
        extra = {"notes": notes}

    # ── 更新笔记 ──────────────────────────────────────────────────────────
    elif intent == "update_note":
        note_ref = (intent_data.get("note_ref") or "").strip()
        new_title = (intent_data.get("new_title") or "").strip()
        new_content = (intent_data.get("new_content") or "").strip()
        # 也尝试从 note_ref 无法匹配时用 title/content 直接搜
        if not note_ref:
            # 可能 LLM 把目标填到了 title/content 字段
            note_ref = (intent_data.get("title") or intent_data.get("content") or "").strip()
        # 过滤纯数字/编号引用（"1", "第1条", "编号2", "NO.3" 等）
        ordinal_pattern = re.match(r'^(?:第\s*)?(\d+)(?:\s*(?:条|个|篇|项))?$|^(?:NO\.?|编号)\s*(\d+)$', note_ref)
        if ordinal_pattern:
            reply = f"💡 「{note_ref}」是编号引用。请用笔记标题来定位，比如「修改 Python 笔记的标题为 xxx」。如果用关键词搜到多条匹配，我会列出候选清单让你选。"
        elif not note_ref:
            reply = "🤔 请告诉我要修改哪条笔记？比如「把 Python 笔记的标题改成 xxx」"
        else:
            with get_db() as conn:
                rows = conn.execute(
                    "SELECT * FROM notes WHERE title LIKE ? OR content LIKE ? ORDER BY updated_at DESC LIMIT 5",
                    (f"%{note_ref}%", f"%{note_ref}%")
                ).fetchall()
            if not rows:
                reply = f"🔍 没有找到包含「{note_ref}」的笔记，换个关键词试试？"
            elif len(rows) > 1 and not new_title and not new_content:
                notes = [row_to_dict(r) for r in rows]
                reply = f"🔍 找到 **{len(notes)}** 条匹配「{note_ref}」的笔记，请明确要改哪一条（告诉我标题关键词）：\n"
                for i, n in enumerate(notes, 1):
                    reply += f"  {i}. **{n['title']}**（{n['category']}）\n"
                reply += "\n💡 比如「修改第{i}条笔记，新标题为 xxx」"
                extra = {"notes": notes, "note_ref_amb": True}
            else:
                note = row_to_dict(rows[0])
                if len(rows) > 1:
                    # 有多个匹配但用户也说了要改什么 → 用最新匹配
                    note_title_hint = f"（匹配到多条，已选最新「{note['title']}」）"
                else:
                    note_title_hint = ""
                final_title = new_title or note["title"]
                final_content = new_content or note["content"]
                with get_db() as conn:
                    conn.execute(
                        "UPDATE notes SET title=?,content=?,updated_at=datetime('now','localtime') WHERE id=?",
                        (final_title, final_content, note["id"])
                    )
                    conn.commit()
                    updated = row_to_dict(conn.execute("SELECT * FROM notes WHERE id=?", (note["id"],)).fetchone())
                if final_content != note["content"]:
                    try: index_note(note["id"], final_content)
                    except: pass
                changed_parts = []
                if new_title: changed_parts.append(f"标题 →「{final_title}」")
                if new_content: changed_parts.append("内容已更新")
                reply = f"✅ 笔记已更新！{note_title_hint}（{'; '.join(changed_parts)}）"
                extra = {"note": updated}

    # ── 删除笔记 ──────────────────────────────────────────────────────────
    elif intent == "delete_note":
        note_ref = (intent_data.get("note_ref") or "").strip()
        if not note_ref:
            # 可能 LLM 把目标填到了 title/content 字段
            note_ref = (intent_data.get("title") or intent_data.get("content") or "").strip()
        # 过滤纯数字/编号引用
        ordinal_pattern = re.match(r'^(?:第\s*)?(\d+)(?:\s*(?:条|个|篇|项))?$|^(?:NO\.?|编号)\s*(\d+)$', note_ref)
        if ordinal_pattern:
            reply = f"💡 「{note_ref}」是编号引用。请用笔记标题来定位，比如「删除 Python 笔记」。如果用关键词搜到多条，我会列出候选让你选。"
        elif not note_ref:
            reply = "🤔 请告诉我要删除哪条笔记？比如「删除 Python 笔记」"
        else:
            with get_db() as conn:
                rows = conn.execute(
                    "SELECT * FROM notes WHERE title LIKE ? OR content LIKE ? ORDER BY updated_at DESC LIMIT 5",
                    (f"%{note_ref}%", f"%{note_ref}%")
                ).fetchall()
            if not rows:
                reply = f"🔍 没有找到包含「{note_ref}」的笔记，换个关键词试试？"
            elif len(rows) > 1:
                notes = [row_to_dict(r) for r in rows]
                reply = f"⚠️ 找到 **{len(notes)}** 条匹配「{note_ref}」的笔记，请用更精确的标题关键词指定要删除哪一条：\n"
                for i, n in enumerate(notes, 1):
                    reply += f"  {i}. **{n['title']}**（{n['category']}）\n"
                reply += "\n💡 比如「删除 [完整标题]」"
                extra = {"notes": notes, "note_ref_amb": True}
            else:
                note = row_to_dict(rows[0])
                with get_db() as conn:
                    conn.execute("DELETE FROM notes WHERE id=?", (note["id"],))
                    conn.commit()
                reply = f"🗑️ 已删除笔记「**{note['title']}**」"
                extra = {"deleted_note": {"id": note["id"], "title": note["title"]}}

    # ── 提取重点 ──────────────────────────────────────────────────────────
    elif intent == "extract_key":
        with get_db() as conn:
            rows = conn.execute("SELECT title,content FROM notes ORDER BY updated_at DESC LIMIT 10").fetchall()
        if not rows:
            reply = "还没有笔记，先记点东西吧~"
        else:
            notes_text = "\n".join([f"【{r['title']}】{r['content']}" for r in rows])
            result = call_deepseek([
                {"role": "system", "content": "你是学习助手，请提取以下笔记中的核心知识点，用简洁的条目列出，不超过10条。"},
                {"role": "user", "content": notes_text}
            ])
            reply = result or "提取失败，请稍后再试"

    # ── 设置提醒 ──────────────────────────────────────────────────────────
    elif intent == "set_reminder":
        title = intent_data.get("reminder_title") or "复习提醒"
        remind_at = intent_data.get("remind_time") or "每天 20:00"
        repeat = intent_data.get("repeat") or "daily"
        with get_db() as conn:
            cur = conn.execute(
                "INSERT INTO reminders (title,remind_at,repeat) VALUES (?,?,?)",
                (title, remind_at, repeat)
            )
            conn.commit()
            reminder = row_to_dict(conn.execute("SELECT * FROM reminders WHERE id=?", (cur.lastrowid,)).fetchone())
        reply = f"⏰ 提醒已设置！\n**内容**：{title}\n**时间**：{remind_at}\n**重复**：{repeat}"
        extra = {"reminder": reminder}

    # ── 统计 ──────────────────────────────────────────────────────────────
    elif intent == "show_stats":
        with get_db() as conn:
            total = conn.execute("SELECT COUNT(*) as c FROM notes").fetchone()["c"]
            by_cat = conn.execute("SELECT category, COUNT(*) as c FROM notes GROUP BY category").fetchall()
        stats = {"total": total, "by_category": {r["category"]: r["c"] for r in by_cat}}
        reply = f"📊 共有 **{total}** 条笔记"
        extra = {"stats": stats}

    # ── 今日学习汇总 ──────────────────────────────────────────────────────
    elif intent == "daily_summary":
        try:
            summary_data = build_today_summary()
            reply = summary_data["ai_analysis"]
            extra = {"daily_summary": summary_data}
        except Exception as e:
            reply = f"⚠️ 生成汇总失败：{str(e)}"

    # ── 周报 ──────────────────────────────────────────────────────────────
    elif intent == "weekly_report":
        try:
            trend_data = compute_trend_data(7)
            profile = compute_learning_profile()
            total_notes_7d = sum(d["notes"] for d in trend_data["daily"])
            total_reviews_7d = sum(d["reviews"] for d in trend_data["daily"])
            weak_str = "、".join(profile["weak_categories"][:3]) or "暂无"
            strong_str = "、".join(profile["strong_categories"][:3]) or "暂无"
            mode_map = {"boost_weak": "补弱强化", "encourage": "鼓励引导", "challenge": "挑战进阶", "normal": "正常"}
            current_mode = mode_map.get(profile["mode"], "正常")
            report_prompt = f"""请生成一份简洁的本周学习周报（Markdown 格式）：
数据：近7天新增笔记 {total_notes_7d} 条，完成复习 {total_reviews_7d} 次，
擅长领域：{strong_str}，薄弱点：{weak_str}，
学习趋势：{trend_data['trend_direction']}，连续打卡：{profile['streak_days']} 天，
当前学习模式：{current_mode}，错题率：{profile['wrong_rate']:.0%}。
要求：包含本周总结、亮点成就、待改进点、下周建议，语气积极鼓励。"""
            ai_report = call_deepseek([
                {"role": "system", "content": "你是一个学习分析师，请用 Markdown 生成专业但友好的周报。"},
                {"role": "user", "content": report_prompt}
            ]) or "周报生成失败，请稍后再试。"
            reply = ai_report
            extra = {"weekly_report": True, "trend": trend_data, "profile": profile}
        except Exception as e:
            reply = f"⚠️ 周报生成失败：{str(e)}"

    # ── 异常告警 ──────────────────────────────────────────────────────────
    elif intent == "show_alerts":
        # 先跑一次异常检测
        new_alerts = run_anomaly_detection()
        all_alerts = get_unread_alerts()
        if not all_alerts:
            reply = "✅ **当前无异常告警**\n\n你的学习状态良好，继续保持！"
        else:
            alert_lines = []
            for a in all_alerts:
                icon = "🔴" if a["severity"] == "critical" else "🟡"
                alert_lines.append(f"{icon} **{a['title']}**\n\n{a['detail']}\n\n💡 建议：{a['suggestion']}")
            reply = f"⚠️ **检测到 {len(all_alerts)} 条学习异常**\n\n" + "\n\n---\n\n".join(alert_lines)
        extra = {"alerts": all_alerts, "alert_count": len(all_alerts)}
        mark_alerts_read()

    # ── 外部数据展示（每日一言 + 天气） ──────────────────────────────────
    elif intent == "show_external":
        quote_data = fetch_hitokoto()
        weather_data = fetch_weather("Beijing")
        profile = compute_learning_profile()
        top_cat = profile["strong_categories"][0] if profile["strong_categories"] else ""
        tip_data = fetch_study_tip(top_cat)
        reply = f'📖 **今日学习金句**\n\n> {quote_data["hitokoto"]}\n> — {quote_data.get("from","")}'
        if weather_data.get("temp_c") != "--":
            reply += f'\n\n🌤 **今日天气（北京）**\n{weather_data["desc"]}，{weather_data["temp_c"]}°C（体感 {weather_data["feels_like"]}°C），湿度 {weather_data["humidity"]}%'
        if tip_data.get("extract"):
            reply += f'\n\n📚 **拓展知识：{tip_data["title"]}**\n\n{tip_data["extract"]}'
            if tip_data.get("url"):
                reply += f'\n\n[阅读更多 →]({tip_data["url"]})'
        extra = {"external_data": {"quote": quote_data, "weather": weather_data, "tip": tip_data}}

    # ── 发送邮件 ──────────────────────────────────────────────────────────
    elif intent == "send_email":
        email_addr = intent_data.get("email", "").strip()
        if not email_addr:
            reply = "📧 请告诉我你的QQ邮箱地址，我来帮你发送今日学习报告。\n\n例如：**发送到 123456789@qq.com**"
            extra = {"need_email": True}
        else:
            reply = f"📧 正在为你生成并发送学习报告到 **{email_addr}**...\n\n> ⚠️ 注意：需要先在后端配置发件人邮箱和QQ授权码（`EMAIL_SENDER` 和 `EMAIL_PASSWORD` 环境变量），或通过 `/api/summary/send_email` 接口传入。"
            extra = {"send_email": True, "target_email": email_addr}

    # ── 出题（聊天联动）───────────────────────────────────────────────────
    elif intent == "generate_quiz":
        quiz_num = intent_data.get("quiz_num") or 5
        quiz_type = intent_data.get("quiz_type") or "choice"
        quiz_keywords = intent_data.get("quiz_keywords") or None
        quiz_num = max(1, min(quiz_num, 10))

        # 查找相关笔记
        with get_db() as conn:
            if quiz_keywords:
                rows = conn.execute(
                    "SELECT id, title FROM notes WHERE title LIKE ? OR content LIKE ? ORDER BY updated_at DESC LIMIT 20",
                    (f"%{quiz_keywords}%", f"%{quiz_keywords}%")
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, title FROM notes ORDER BY updated_at DESC LIMIT 20"
                ).fetchall()

        if not rows:
            reply = "你还没有任何笔记，先记录一些学习内容再来做题吧！"
        else:
            note_ids = [row["id"] for row in rows]
            try:
                quiz_data = _generate_quiz_questions(note_ids[:10], quiz_num, "source_plus", quiz_type)
                type_names = {"choice": "选择题", "fill": "填空题", "judge": "判断题", "mixed": "混合题型"}
                tname = type_names.get(quiz_type, "题")
                reply = f"已为你生成 **{quiz_data['total']}** 道{tname}，请在下方作答："
                extra["quiz"] = quiz_data
                extra["quiz_keywords"] = quiz_keywords
            except Exception as e:
                reply = f"出题失败：{str(e)}"

    # ── 题目讲解（聊天联动）──────────────────────────────────────────────
    elif intent == "explain_question":
        # 尝试从上下文 + 数据库中找到最近生成的题目
        question_found = False
        with get_db() as conn:
            recent_q = conn.execute(
                "SELECT * FROM quiz_questions ORDER BY created_at DESC LIMIT 20"
            ).fetchall()

        if not recent_q:
            reply = "还没有生成过题目，先说「帮我出几道题」吧！"
        else:
            # 选最近一道作为讲解对象（如果上下文有具体指代，优先匹配）
            target_q = None
            for rq in recent_q:
                qd = row_to_dict(rq)
                if context and qd["question"][:20] in context:
                    target_q = qd
                    break
            if not target_q:
                target_q = row_to_dict(recent_q[0])

            # 反序列化
            for field in ["note_ids", "options", "explanation", "source_chunks", "tags"]:
                if field in target_q and isinstance(target_q[field], str):
                    try:
                        target_q[field] = json.loads(target_q[field])
                    except:
                        pass

            # 生成深度讲解
            explanation = target_q.get("explanation", {})
            if isinstance(explanation, str):
                try:
                    explanation = json.loads(explanation)
                except:
                    explanation = {"answer": explanation}

            explain_parts = [f"## 📖 题目讲解\n\n**题目**：{target_q['question']}\n"]

            if "answer" in explanation:
                explain_parts.append(f"### ✅ 答案解析\n{explanation['answer']}")
            if "key_point" in explanation:
                explain_parts.append(f"### 🎯 核心考点\n{explanation['key_point']}")
            if "source_ref" in explanation:
                explain_parts.append(f"### 📍 笔记溯源\n{explanation['source_ref']}")
            if "plain_explain" in explanation:
                explain_parts.append(f"### 💬 通俗讲解\n{explanation['plain_explain']}")
            if "pitfall" in explanation:
                explain_parts.append(f"### ⚠️ 避坑提醒\n{explanation['pitfall']}")
            if "extend_question" in explanation:
                explain_parts.append(f"### 🧠 延伸思考\n{explanation['extend_question']}")

            reply = "\n\n".join(explain_parts)
            extra["explain_question"] = {
                "question_id": target_q["id"],
                "question": target_q["question"],
                "question_type": target_q.get("question_type", "choice"),
                "options": target_q.get("options", []),
                "correct_index": target_q.get("correct_index", 0),
                "explanation": explanation
            }

    # ── 记录错题（聊天联动）──────────────────────────────────────────────
    elif intent == "record_wrong":
        # 从上下文和最近题目中提取错题信息
        saved_count = 0
        with get_db() as conn:
            recent_q = conn.execute(
                "SELECT * FROM quiz_questions ORDER BY created_at DESC LIMIT 20"
            ).fetchall()

        if not recent_q:
            reply = "还没有生成过题目，先做题再记错题吧！"
        else:
            for rq in recent_q:
                qd = row_to_dict(rq)
                # 检查是否已记过（去重）
                existing = None
                with get_db() as conn:
                    existing = conn.execute(
                        "SELECT id FROM wrong_questions WHERE question = ?",
                        (qd["question"],)
                    ).fetchone()
                if existing:
                    continue

                options = qd.get("options", "[]")
                if isinstance(options, str):
                    try:
                        options = json.loads(options)
                    except:
                        options = []
                qtype = qd.get("question_type", "choice")
                ci = qd.get("correct_index", 0)
                if isinstance(ci, str):
                    try:
                        ci = int(ci)
                    except:
                        pass

                with get_db() as conn:
                    conn.execute(
                        """INSERT INTO wrong_questions
                           (question, options, correct_index, user_index, note_title, explanation, category,
                            review_stage, next_review_at)
                           VALUES (?,?,?,?,?,?,?, 0, datetime('now','localtime','+1 days'))""",
                        (
                            qd["question"],
                            json.dumps(options, ensure_ascii=False),
                            str(ci) if qtype == "fill" else int(ci) if isinstance(ci, (int, float)) else 0,
                            str("") if qtype == "fill" else -1,
                            "",
                            qd.get("explanation", ""),
                            "其他"
                        )
                    )
                saved_count += 1

            if saved_count > 0:
                reply = f"✅ 已将 **{saved_count}** 道题目加入错题本，记得复习哦！"
                extra["wrong_book_added"] = saved_count
            else:
                reply = "这些题目已经都在错题本里了，没有新的错题需要记录。"
                extra["wrong_book_added"] = 0

    # ── 答题报告（聊天联动）──────────────────────────────────────────────
    elif intent == "quiz_report":
        # 收集最近的答题记录生成报告
        with get_db() as conn:
            recent_q = conn.execute(
                "SELECT * FROM quiz_questions ORDER BY created_at DESC LIMIT 20"
            ).fetchall()

        if not recent_q:
            reply = "还没有生成过题目，先做题再看报告吧！"
        else:
            # 模拟一份答题记录（用最近题目构造）
            answers = []
            for rq in recent_q:
                qd = row_to_dict(rq)
                tags = qd.get("tags", "[]")
                if isinstance(tags, str):
                    try:
                        tags = json.loads(tags)
                    except:
                        tags = []
                elif not isinstance(tags, list):
                    tags = []
                answers.append({
                    "question_id": qd["id"],
                    "is_correct": True,  # 默认标记为正确（用户可以让AI知道哪些错了）
                    "question_type": qd.get("question_type", "choice"),
                    "tags": tags
                })

            # 从错误本获取真实错题状态
            with get_db() as conn:
                wrong_rows = conn.execute(
                    "SELECT question FROM wrong_questions"
                ).fetchall()
            wrong_q_texts = {wr["question"] for wr in wrong_rows}

            for a in answers:
                qid = a["question_id"]
                with get_db() as conn:
                    q_row = conn.execute(
                        "SELECT question FROM quiz_questions WHERE id=?", (qid,)
                    ).fetchone()
                if q_row and q_row["question"] in wrong_q_texts:
                    a["is_correct"] = False

            # 使用已有的报告生成逻辑
            try:
                total_q = len(answers)
                correct_q = sum(1 for a in answers if a.get("is_correct"))
                wrong_q_count = total_q - correct_q
                accuracy_val = round(correct_q / total_q * 100, 1) if total_q > 0 else 0

                type_stats = {}
                for a in answers:
                    qt = a.get("question_type", "choice")
                    if qt not in type_stats:
                        type_stats[qt] = {"total": 0, "correct": 0}
                    type_stats[qt]["total"] += 1
                    if a.get("is_correct"):
                        type_stats[qt]["correct"] += 1

                tag_stats = {}
                for a in answers:
                    for tag in a.get("tags", []):
                        if tag not in tag_stats:
                            tag_stats[tag] = {"total": 0, "correct": 0}
                        tag_stats[tag]["total"] += 1
                        if a.get("is_correct"):
                            tag_stats[tag]["correct"] += 1

                radar_data = []
                for tag, stats in tag_stats.items():
                    if tag in ("基础", "进阶", "拔高"):
                        continue
                    mastery = round(stats["correct"] / stats["total"] * 100, 1) if stats["total"] > 0 else 0
                    radar_data.append({"tag": tag, "mastery": mastery, "total": stats["total"], "correct": stats["correct"]})
                radar_data.sort(key=lambda x: x["mastery"])

                suggestions = _generate_suggestions(radar_data, [], accuracy_val, total_q)

                report_data = {
                    "overview": {
                        "total_questions": total_q,
                        "correct": correct_q,
                        "wrong": wrong_q_count,
                        "accuracy": accuracy_val,
                        "total_time_seconds": 0,
                        "by_type": type_stats
                    },
                    "radar": radar_data,
                    "suggestions": suggestions
                }

                reply = f"## 📊 学习报告\n\n正确率 **{accuracy_val}%**（{correct_q}/{total_q}），"
                if accuracy_val >= 80:
                    reply += "表现不错！"
                elif accuracy_val >= 60:
                    reply += "还有进步空间。"
                else:
                    reply += "需要加强复习。"
                extra["quiz_report"] = report_data
            except Exception as e:
                reply = f"报告生成失败：{str(e)}"

    # ── 学习数据看板查询（聊天联动）────────────────────────────────────
    elif intent == "show_learning_stats":
        today_str = date.today().isoformat()
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM learning_daily_stats WHERE date=? ORDER BY id DESC LIMIT 1",
                (today_str,)
            ).fetchone()
            trend_rows = conn.execute(
                "SELECT * FROM learning_daily_stats ORDER BY date DESC LIMIT 7"
            ).fetchall()
        trend_data = [row_to_dict(r) for r in reversed(trend_rows)]

        if row:
            stats = row_to_dict(row)
            reply = f"📊 **今日学习数据看板**\n\n"
            reply += f"- 📝 今日笔记数：**{stats['note_count']}** 条\n"
            reply += f"- ⏱️ 学习时长：**{stats['study_duration']}** 分钟\n"
            reply += f"- 🔄 复习次数：**{stats['review_count']}** 次\n"

            # 7日汇总
            if trend_data:
                total_notes = sum(d["note_count"] for d in trend_data)
                total_reviews = sum(d["review_count"] for d in trend_data)
                total_duration = sum(d["study_duration"] for d in trend_data)
                avg_notes = round(total_notes / len(trend_data), 1)
                avg_duration = round(total_duration / len(trend_data), 1)
                reply += f"\n📈 **近 {len(trend_data)} 天汇总**\n"
                reply += f"- 📝 累计笔记：**{total_notes}** 条（日均 {avg_notes}）\n"
                reply += f"- ⏱️ 累计时长：**{total_duration}** 分钟（日均 {avg_duration}min）\n"
                reply += f"- 🔄 累计复习：**{total_reviews}** 次\n"
                # 7日迷你趋势
                bars = "".join(
                    "█" if d["study_duration"] >= 60 else "▆" if d["study_duration"] >= 40 else "▃" if d["study_duration"] >= 20 else "▁"
                    for d in trend_data
                )
                reply += f"- 📊 每日时长趋势：`{bars}`"
        else:
            reply = "📊 今日还没有学习数据，先去记几条笔记或完成几道题吧！"
        extra["learning_stats"] = {"today": row_to_dict(row) if row else None, "trend": trend_data}

    # ── 学习异常告警查询（聊天联动）────────────────────────────────────
    elif intent == "show_learning_alerts":
        alerts = run_learning_stats_anomaly_detection()
        if not alerts:
            reply = "✅ **当前无学习异常**\n\n你的学习状态良好，继续保持！"
        else:
            alert_lines = []
            for a in alerts:
                icon = "🔴" if a["severity"] == "critical" else "🟡"
                alert_lines.append(f"{icon} **{a['title']}**\n\n{a['detail']}\n\n💡 建议：{a['suggestion']}")
            reply = f"⚠️ **检测到 {len(alerts)} 条学习异常**\n\n" + "\n\n---\n\n".join(alert_lines)
        extra["learning_alerts"] = {"alerts": alerts, "count": len(alerts)}

    # ── 学习建议查询（聊天联动）──────────────────────────────────────
    elif intent == "show_learning_suggestions":
        suggestions = compute_learning_stats_suggestions()
        if not suggestions.get("suggestions"):
            reply = "📊 暂无学习建议，先去学习吧！"
        else:
            reply_parts = []
            for sug in suggestions["suggestions"]:
                icon = {"challenge": "🔥", "basic": "📖", "extend": "📈", "shorten": "⏰", "no_data": "📊"}.get(sug["type"], "💡")
                reply_parts.append(f"{icon} **{sug['title']}**\n\n{sug['detail']}\n\n💡 {sug['action']}")
            reply = f"🤖 **数据驱动智能建议**\n\n" + "\n\n---\n\n".join(reply_parts)
        extra["learning_suggestions"] = suggestions

    # ── 导入文件到笔记（聊天联动）────────────────────────────────────────
    elif intent == "import_file":
        import_url = intent_data.get("import_url", "").strip()
        import_file_path = intent_data.get("import_file_path", "").strip()
        if file_info:
            # 从聊天上传的文件导入
            content = file_info.get("content", "")
            if not content.strip():
                reply = "文件内容为空，无法导入。"
            else:
                try:
                    structure = analyze_structure(content, file_info["original_name"], file_info["file_type"])
                    metadata = auto_generate_metadata(content, file_info["original_name"], file_info["file_type"])
                except Exception:
                    structure = {"chapters": [], "formulas": [], "tables": [], "images": []}
                    metadata = {"title": file_info["original_name"], "category": "其他", "keywords": []}

                final_title = metadata.get("title", file_info["original_name"]) or file_info["original_name"][:30]
                final_category = metadata.get("category", "其他")
                final_keywords = ",".join(metadata.get("keywords", [])[:8])

                with get_db() as conn:
                    cur = conn.execute(
                        "INSERT INTO notes (title,content,category,keywords,source_type,source_file) VALUES (?,?,?,?,?,?)",
                        (final_title, content, final_category, final_keywords, file_info["file_type"], file_info["original_name"])
                    )
                    note_id = cur.lastrowid
                    conn.commit()
                    note = row_to_dict(conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone())
                chunk_count = index_note(note_id, content)
                reply = f"✅ 文件已导入为笔记！\n**标题**：{final_title}\n**分类**：{final_category}\n**关键词**：{final_keywords or '无'}\n**来源**：{file_info['original_name']}"
                extra["note"] = note
                extra["import_result"] = {"title": final_title, "category": final_category, "source": file_info['original_name'], "source_label": "📎 上传文件", "indexed_chunks": chunk_count}
        elif import_file_path:
            # 用户描述了本地文件位置 → 自动搜索并导入
            resolved = resolve_local_file_path(import_file_path)
            if not resolved:
                reply = f"❌ 没有找到文件「{import_file_path}」。\n\n💡 请确认：\n- 文件的确在你说的地方（如桌面、下载等）\n- 文件名拼写正确\n- 或者直接把文件拖到聊天输入框上传"
            else:
                try:
                    file_name = os.path.basename(resolved)
                    result = import_file(resolved, file_name)
                    raw_text = result['raw_text']
                    source_type = result['source_type']
                    if not raw_text.strip():
                        reply = f"❌ 文件「{file_name}」是空的或无法读取内容。"
                    else:
                        try:
                            structure = analyze_structure(raw_text, file_name, source_type)
                            metadata = auto_generate_metadata(raw_text, file_name, source_type)
                        except Exception:
                            structure = {"chapters": [], "formulas": [], "tables": [], "images": []}
                            metadata = {"title": file_name, "category": "其他", "keywords": []}
                        final_title = metadata.get("title", result['title']) or result['title'][:30]
                        final_category = metadata.get("category", "其他")
                        final_keywords = ",".join(metadata.get("keywords", [])[:8])
                        with get_db() as conn:
                            cur = conn.execute(
                                "INSERT INTO notes (title,content,category,keywords,source_type,source_file) VALUES (?,?,?,?,?,?)",
                                (final_title, raw_text, final_category, final_keywords, source_type, resolved)
                            )
                            note_id = cur.lastrowid
                            conn.commit()
                            note = row_to_dict(conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone())
                        chunk_count = index_note(note_id, raw_text)
                        reply = f"✅ 已从本地读取并导入！\n**文件**：{file_name}\n**标题**：{final_title}\n**分类**：{final_category}\n**关键词**：{final_keywords or '无'}\n**路径**：{resolved}"
                        extra["note"] = note
                        extra["import_result"] = {"title": final_title, "category": final_category, "source": resolved, "source_label": "📁 本地文件", "indexed_chunks": chunk_count}
                except Exception as e:
                    reply = f"❌ 导入失败：{str(e)}"
        elif import_url:
            # URL 剪藏导入
            try:
                web_data = parse_web(import_url)
                title = web_data["title"] or import_url
                raw_text = web_data["text"] or ""
                if not raw_text.strip():
                    reply = "未能从该网页提取到文字内容，请检查 URL 是否有效。"
                else:
                    try:
                        structure = analyze_structure(raw_text, title, "web")
                        metadata = auto_generate_metadata(raw_text, title, "web")
                    except Exception:
                        structure = {"chapters": [], "formulas": [], "tables": [], "images": []}
                        metadata = {"title": title, "category": "其他", "keywords": []}
                    final_title = metadata.get("title", title) or title[:30]
                    final_category = metadata.get("category", "其他")
                    final_keywords = ",".join(metadata.get("keywords", [])[:8])
                    with get_db() as conn:
                        cur = conn.execute(
                            "INSERT INTO notes (title,content,category,keywords,source_type,source_file) VALUES (?,?,?,?,?,?)",
                            (final_title, raw_text, final_category, final_keywords, "web", import_url)
                        )
                        note_id = cur.lastrowid
                        conn.commit()
                        note = row_to_dict(conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone())
                    chunk_count = index_note(note_id, raw_text)
                    reply = f"✅ 网页内容已导入为笔记！\n**标题**：{final_title}\n**分类**：{final_category}\n**来源**：{import_url}"
                    extra["note"] = note
                    extra["import_result"] = {"title": final_title, "category": final_category, "source": import_url, "source_label": "🌐 网页剪藏"}
            except Exception as e:
                reply = f"导入失败：{str(e)}"
        else:
            reply = "📎 导入笔记支持三种方式：\n\n1️⃣ **告诉我文件在哪** → 例如「帮我导入桌面上的学习笔记.md」\n2️⃣ **点击📎按钮上传** → 上传后再说「导入」\n3️⃣ **粘贴网页URL** → 例如「导入 https://example.com 这篇文章」"

    # ── 导出笔记（聊天联动）────────────────────────────────────────────
    elif intent == "export_note":
        export_fmt = intent_data.get("export_format") or "md"
        export_title_kw = intent_data.get("export_note_title") or ""
        if export_fmt not in ("md", "docx", "html"):
            export_fmt = "md"

        # 查找笔记
        target_note = None
        with get_db() as conn:
            if export_title_kw:
                rows = conn.execute(
                    "SELECT * FROM notes WHERE title LIKE ? ORDER BY updated_at DESC LIMIT 10",
                    (f"%{export_title_kw}%",)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM notes ORDER BY updated_at DESC LIMIT 1"
                ).fetchall()
        if rows:
            target_note = row_to_dict(rows[0])
        if not target_note:
            reply = "没有找到可以导出的笔记。先记一些笔记再说吧！"
        else:
            fmt_names = {"md": "Markdown", "docx": "Word", "html": "HTML"}
            fmt_name = fmt_names.get(export_fmt, "Markdown")

            if export_fmt == "md":
                content = export_markdown(target_note)
                safe_name = f"{target_note['title'][:30]}.md"
            elif export_fmt == "docx":
                safe_name = f"{target_note['title'][:30]}.docx"
                outpath = os.path.join(UPLOADS_DIR, f"chat_export_{target_note['id']}.docx")
                export_docx_content(target_note, outpath)
                content = ""  # docx is binary, handled separately
            else:  # html
                content = export_html_content(target_note)
                safe_name = f"{target_note['title'][:30]}.html"

            reply = f"📥 **笔记已导出为 {fmt_name} 格式**\n**标题**：{target_note['title']}"
            extra["export_info"] = {
                "note_id": target_note["id"],
                "note_title": target_note["title"],
                "format": export_fmt,
                "file_name": safe_name,
                "download_url": f"/api/notes/{target_note['id']}/export/{export_fmt}"
            }

    # ── 每日打卡（聊天联动）────────────────────────────────────────────
    elif intent == "do_checkin":
        today = datetime.now().strftime("%Y-%m-%d")
        with get_db() as conn:
            existing = conn.execute("SELECT * FROM daily_checkin WHERE date=?", (today,)).fetchone()
            streak = 1
            yesterday = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            yesterday = yesterday.replace(day=yesterday.day - 1)
            yesterday_str = yesterday.strftime("%Y-%m-%d")
            prev = conn.execute("SELECT streak_count FROM daily_checkin WHERE date=?", (yesterday_str,)).fetchone()
            if prev:
                streak = prev["streak_count"] + 1

            if existing:
                conn.execute(
                    "UPDATE daily_checkin SET notes_added=notes_added+0 WHERE date=?",
                    (today,)
                )
            else:
                conn.execute(
                    "INSERT INTO daily_checkin (date, streak_count, notes_added, quiz_done, review_done) VALUES (?,?,?,?,?)",
                    (today, streak, 0, 0, 0)
                )
            conn.commit()
            total_checkins = conn.execute("SELECT COUNT(*) as c FROM daily_checkin").fetchone()["c"]
        if existing:
            reply = f"📅 你今天已经打过卡了！\n🔥 连续打卡 **{streak}** 天，累计打卡 **{total_checkins}** 天，继续加油！"
        else:
            emoji = "🔥" if streak >= 7 else "💪" if streak >= 3 else "✅"
            reply = f"{emoji} **打卡成功！**\n🔥 连续打卡 **{streak}** 天\n📊 累计打卡 **{total_checkins}** 天\n\n{'太棒了，你已经坚持了一周以上！' if streak >= 7 else '继续保持，连续7天有大成就！' if streak >= 3 else '好的开始是成功的一半，明天继续！'}"
        extra["checkin_result"] = {
            "streak": streak,
            "total": total_checkins,
            "today": today,
            "already_checked": existing is not None
        }

    # ── 普通对话（优先尝试 RAG 增强 / 文件内容驱动）─────────────────────────
    else:
        # L2：每次对话异步检测异常（非阻塞）+ 邮件通知
        threading.Thread(target=run_anomaly_detection, daemon=True).start()
        threading.Thread(target=run_learning_stats_anomaly_detection, daemon=True).start()
        threading.Thread(target=auto_check_anomalies_and_notify, daemon=True).start()
        # L3：获取当前学习模式，生成自适应 system prompt
        try:
            profile = compute_learning_profile()
        except Exception:
            profile = {"mode": "normal", "weak_categories": [], "strong_categories": [], "streak_days": 0, "wrong_rate": 0, "notes_7d": 0, "notes_trend": "stable"}

        if file_info:
            # 有文件 → 基于文件内容回答
            base_file_prompt = """你是一个智能学习助手。用户上传了一个文件，你需要基于文件内容来回答用户的问题。

规则：
1. 严格基于提供的文件内容回答，不要编造
2. 如果文件中的信息不足以回答问题，诚实告知
3. 回答要简洁、结构化，便于学习
4. 当用户要求总结、提取重点、解释概念时，深入分析文件内容

格式要求（使用 Markdown）：
- 使用 ### 和 #### 作为段落标题
- 重点概念用 **粗体** 强调
- 列表项用 - 开头
- 代码或公式用 ` 包裹"""
            system_prompt = get_adaptive_system_prompt(profile, base_file_prompt)
            system_prompt += f"\n\n文件信息：\n- 文件名：{file_info['original_name']}\n- 文件类型：{file_info['file_type']}"
            result = call_deepseek([
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"文件内容：\n\n{file_info['content']}\n\n---\n用户问题：{user_msg}"}
            ])
            reply = result or "抱歉，我暂时无法分析这个文件，请稍后再试。"
        else:
            # 后台尝试 RAG 检索，如果笔记有相关内容就增强回答
            rag_sources = []
            try:
                rag_sources = search_rag(user_msg, top_k=3)
                rag_sources = [s for s in rag_sources if s["similarity"] > 0.65]
            except Exception:
                pass

            if rag_sources:
                # 有匹配的笔记 → RAG 增强对话
                context_parts = []
                for i, s in enumerate(rag_sources, 1):
                    context_parts.append(f"[{i}] 标题：{s['title']}（分类：{s['category']}）\n内容：{s['chunk_text']}")
                rag_context = "\n\n".join(context_parts)

                base_rag_prompt = """你是一个智能学习助手。请优先参考用户已有的笔记内容来回答问题，如果笔记内容不够充分，可以用你的通用知识补充。

规则：
1. 如果笔记中有相关内容，优先基于笔记回答并标注引用编号 [1] [2]
2. 笔记中没有的信息，可以用通用知识补充，但要说清楚是"延伸知识"
3. 回答要简洁、结构化"""
                system_prompt = get_adaptive_system_prompt(profile, base_rag_prompt)
                result = call_deepseek([
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"我的笔记内容：\n{rag_context}\n\n用户问题：{user_msg}"}
                ])
                reply = result or "抱歉，我暂时无法回答，请稍后再试。"
                extra["sources"] = rag_sources
                extra["rag_mode"] = "notes"
            else:
                # 没有匹配的笔记 → 纯通用对话（L3联动注入）
                base_chat_prompt = "你是一个友好的学习助手，帮助用户管理学习笔记、解答学习问题。回答简洁、实用。"
                system_prompt = get_adaptive_system_prompt(profile, base_chat_prompt)
                result = call_deepseek([
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_msg}
                ])
                reply = result or "抱歉，我暂时无法回答，请稍后再试。"
        # 附带当前学习模式信息
        extra["learning_mode"] = profile.get("mode", "normal")

    return jsonify({"intent": intent, "reply": reply, **extra})


# ── 聊天文件上传 / 删除 ────────────────────────────────────────────────────────

@app.route("/api/chat/upload", methods=["POST"])
def chat_upload():
    """上传文件到聊天对话中"""
    if 'file' not in request.files:
        return jsonify({"error": "未选择文件"}), 400

    file = request.files['file']
    if not file.filename:
        return jsonify({"error": "未选择文件"}), 400

    # 检查文件大小（聊天文件限制 20MB）
    MAX_CHAT_SIZE = 20 * 1024 * 1024
    file.seek(0, 2)
    size = file.tell()
    file.seek(0)
    if size > MAX_CHAT_SIZE:
        return jsonify({"error": "文件过大，聊天上传最大支持 20MB"}), 400

    ext = os.path.splitext(file.filename)[1].lower()
    allowed = {'.txt', '.md', '.pdf', '.docx', '.doc', '.pptx',
               '.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp',
               '.py', '.js', '.ts', '.html', '.css', '.json', '.xml',
               '.yaml', '.yml', '.c', '.cpp', '.h', '.java', '.go', '.rs'}
    if ext not in allowed:
        return jsonify({"error": f"不支持的文件格式：{ext}"}), 400

    # 保存文件
    safe_name = f"chat_{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}"
    filepath = os.path.join(UPLOADS_DIR, safe_name)
    file.save(filepath)

    try:
        result = parse_chat_file(filepath, file.filename)
    except Exception as e:
        return jsonify({"error": str(e)}), 400

    # 存入数据库
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO uploaded_files (original_name, file_type, file_size, content, preview) VALUES (?,?,?,?,?)",
            (file.filename, result['file_type'], size, result['content'], result['preview'])
        )
        file_id = cur.lastrowid
        conn.commit()

    return jsonify({
        "file_id": file_id,
        "original_name": file.filename,
        "file_type": result['file_type'],
        "file_size": size,
        "preview": result['preview'],
        "content_length": len(result['content'])
    }), 201


@app.route("/api/chat/files/<int:file_id>", methods=["DELETE"])
def chat_delete_file(file_id):
    """删除聊天中已上传的文件"""
    with get_db() as conn:
        row = conn.execute("SELECT id FROM uploaded_files WHERE id=?", (file_id,)).fetchone()
        if not row:
            return jsonify({"error": "文件不存在"}), 404
        conn.execute("DELETE FROM uploaded_files WHERE id=?", (file_id,))
        conn.commit()
    return jsonify({"message": "删除成功"})


# ── 笔记 CRUD ─────────────────────────────────────────────────────────────────

@app.route("/api/notes", methods=["GET"])
def get_notes():
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 20))
    category = request.args.get("category", "")
    keyword = request.args.get("keyword", "")
    offset = (page - 1) * per_page

    where_clauses, params = [], []
    if category:
        where_clauses.append("category=?")
        params.append(category)
    if keyword:
        where_clauses.append("(title LIKE ? OR content LIKE ? OR keywords LIKE ?)")
        params += [f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"]

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) as c FROM notes {where_sql}", params).fetchone()["c"]
        rows = conn.execute(
            f"SELECT * FROM notes {where_sql} ORDER BY updated_at DESC LIMIT ? OFFSET ?",
            params + [per_page, offset]
        ).fetchall()

    return jsonify({
        "notes": [row_to_dict(r) for r in rows],
        "total": total,
        "page": page,
        "per_page": per_page
    })

@app.route("/api/notes", methods=["POST"])
def create_note():
    data = request.get_json()
    title = (data.get("title") or "").strip()
    content = (data.get("content") or "").strip()
    if not title or not content:
        return jsonify({"error": "标题和内容不能为空"}), 400
    category = data.get("category", "其他")
    keywords = data.get("keywords", "")
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO notes (title,content,category,keywords) VALUES (?,?,?,?)",
            (title, content, category, keywords)
        )
        conn.commit()
        note = row_to_dict(conn.execute("SELECT * FROM notes WHERE id=?", (cur.lastrowid,)).fetchone())
    index_note(cur.lastrowid, content)
    return jsonify(note), 201

@app.route("/api/notes/<int:note_id>", methods=["GET"])
def get_note(note_id):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
    if not row:
        return jsonify({"error": "笔记不存在"}), 404
    return jsonify(row_to_dict(row))

@app.route("/api/notes/<int:note_id>", methods=["PUT"])
def update_note(note_id):
    data = request.get_json()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
        if not row:
            return jsonify({"error": "笔记不存在"}), 404
        note = row_to_dict(row)
        title = data.get("title", note["title"])
        content = data.get("content", note["content"])
        category = data.get("category", note["category"])
        keywords = data.get("keywords", note["keywords"])
        conn.execute(
            "UPDATE notes SET title=?,content=?,category=?,keywords=?,updated_at=datetime('now','localtime') WHERE id=?",
            (title, content, category, keywords, note_id)
        )
        conn.commit()
        updated = row_to_dict(conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone())
    index_note(note_id, content)
    return jsonify(updated)

@app.route("/api/notes/<int:note_id>", methods=["DELETE"])
def delete_note(note_id):
    with get_db() as conn:
        row = conn.execute("SELECT id FROM notes WHERE id=?", (note_id,)).fetchone()
        if not row:
            return jsonify({"error": "笔记不存在"}), 404
        conn.execute("DELETE FROM notes WHERE id=?", (note_id,))
        conn.commit()
    return jsonify({"message": "删除成功"})


# ── 提醒 CRUD ─────────────────────────────────────────────────────────────────

@app.route("/api/reminders", methods=["GET"])
def get_reminders():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM reminders ORDER BY created_at DESC").fetchall()
    return jsonify([row_to_dict(r) for r in rows])

@app.route("/api/reminders", methods=["POST"])
def create_reminder():
    data = request.get_json()
    title = (data.get("title") or "").strip()
    remind_at = (data.get("remind_at") or "").strip()
    if not title or not remind_at:
        return jsonify({"error": "提醒内容和时间不能为空"}), 400
    repeat = data.get("repeat", "once")
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO reminders (title,remind_at,repeat) VALUES (?,?,?)",
            (title, remind_at, repeat)
        )
        conn.commit()
        reminder = row_to_dict(conn.execute("SELECT * FROM reminders WHERE id=?", (cur.lastrowid,)).fetchone())
    return jsonify(reminder), 201

@app.route("/api/reminders/<int:rid>", methods=["DELETE"])
def delete_reminder(rid):
    with get_db() as conn:
        row = conn.execute("SELECT id FROM reminders WHERE id=?", (rid,)).fetchone()
        if not row:
            return jsonify({"error": "提醒不存在"}), 404
        conn.execute("DELETE FROM reminders WHERE id=?", (rid,))
        conn.commit()
    return jsonify({"message": "删除成功"})


# ── 统计接口 ──────────────────────────────────────────────────────────────────

@app.route("/api/stats", methods=["GET"])
def get_stats():
    with get_db() as conn:
        total_notes = conn.execute("SELECT COUNT(*) as c FROM notes").fetchone()["c"]
        total_reminders = conn.execute("SELECT COUNT(*) as c FROM reminders").fetchone()["c"]
        by_category = conn.execute(
            "SELECT category, COUNT(*) as c FROM notes GROUP BY category ORDER BY c DESC"
        ).fetchall()
        recent = conn.execute(
            "SELECT id,title,category,created_at FROM notes ORDER BY created_at DESC LIMIT 5"
        ).fetchall()
    return jsonify({
        "total_notes": total_notes,
        "total_reminders": total_reminders,
        "by_category": [{"category": r["category"], "count": r["c"]} for r in by_category],
        "recent_notes": [row_to_dict(r) for r in recent]
    })


# ── 导入笔记（文件上传 / URL 剪藏）──────────────────────────────────────────

@app.route("/api/notes/import", methods=["POST"])
def import_note():
    """导入笔记：支持文件上传（multipart）或 URL 剪藏（JSON）"""
    source_type = None
    source_file = ""
    raw_text = ""
    title = ""

    # 文件上传模式
    if 'file' in request.files:
        file = request.files['file']
        if not file.filename:
            return jsonify({"error": "未选择文件"}), 400

        if not allowed_file(file.filename):
            return jsonify({"error": f"不支持的文件格式，支持：{', '.join(sorted(ALLOWED_EXTENSIONS))}"}), 400

        # 检查文件大小
        file.seek(0, 2)
        size = file.tell()
        file.seek(0)
        if size > MAX_FILE_SIZE:
            return jsonify({"error": f"文件过大，最大支持 50MB"}), 400

        # 保存文件
        safe_name = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}"
        filepath = os.path.join(UPLOADS_DIR, safe_name)
        file.save(filepath)

        try:
            result = import_file(filepath, file.filename)
            title = result['title']
            raw_text = result['raw_text']
            source_type = result['source_type']
            source_file = file.filename
        except Exception as e:
            return jsonify({"error": str(e)}), 400

    # URL 剪藏模式
    else:
        data = request.get_json()
        if not data:
            return jsonify({"error": "请上传文件或提供 URL"}), 400

        url = (data.get("url") or "").strip()
        if not url:
            return jsonify({"error": "URL 不能为空"}), 400

        if not url.startswith(('http://', 'https://')):
            return jsonify({"error": "URL 必须以 http:// 或 https:// 开头"}), 400

        try:
            web_data = parse_web(url)
            title = web_data['title'] or url
            raw_text = web_data['text'] or ''
            source_type = 'web'
            source_file = url
        except Exception as e:
            return jsonify({"error": str(e)}), 400

    if not raw_text.strip():
        return jsonify({"error": "未能提取到任何文字内容"}), 400

    # DeepSeek 结构化分析
    try:
        structure = analyze_structure(raw_text, title, source_type)
        metadata = auto_generate_metadata(raw_text, title, source_type)
    except Exception:
        structure = {"chapters": [], "formulas": [], "tables": [], "images": []}
        metadata = {"title": title, "category": "其他", "keywords": []}

    final_title = metadata.get('title', title) or title[:30]
    final_category = metadata.get('category', '其他')
    final_keywords = ','.join(metadata.get('keywords', [])[:8])

    # 存入数据库
    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO notes (title, content, category, keywords, source_type, source_file, structure)
               VALUES (?,?,?,?,?,?,?)""",
            (final_title, raw_text, final_category, final_keywords,
             source_type, source_file, json.dumps(structure, ensure_ascii=False))
        )
        note_id = cur.lastrowid
        conn.commit()
        note = row_to_dict(conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone())

    # 建立 RAG 索引
    chunk_count = index_note(note_id, raw_text)

    return jsonify({
        "note": note,
        "structure": structure,
        "indexed_chunks": chunk_count,
        "message": f"✅ 导入成功！已自动解析 {len(structure.get('chapters',[]))} 个章节、{len(structure.get('formulas',[]))} 个公式、{len(structure.get('tables',[]))} 个表格"
    }), 201

# ── 导出笔记 ─────────────────────────────────────────────────────────────────

@app.route("/api/notes/<int:note_id>/export/<fmt>", methods=["GET"])
def export_note(note_id, fmt):
    """导出笔记为指定格式：md / docx / html"""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
    if not row:
        return jsonify({"error": "笔记不存在"}), 404

    note = row_to_dict(row)

    if fmt == 'md':
        content = export_markdown(note)
        safe_name = quote(note["title"]) + '.md'
        return Response(
            content,
            status=200,
            mimetype='text/markdown; charset=utf-8',
            headers={'Content-Disposition': f"attachment; filename*=UTF-8''{safe_name}"}
        )

    elif fmt == 'docx':
        outpath = os.path.join(UPLOADS_DIR, f"export_{note_id}_{note['title']}.docx")
        try:
            export_docx_content(note, outpath)
        except Exception as e:
            return jsonify({"error": str(e)}), 500

        safe_name = quote(note["title"]) + '.docx'
        return send_file(
            outpath,
            as_attachment=True,
            download_name=f"{note['title']}.docx",
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        )

    elif fmt == 'html':
        content = export_html_content(note)
        safe_name = quote(note["title"]) + '.html'
        return Response(
            content,
            status=200,
            mimetype='text/html; charset=utf-8',
            headers={'Content-Disposition': f"attachment; filename*=UTF-8''{safe_name}"}
        )

    else:
        return jsonify({"error": f"不支持的导出格式：{fmt}，支持 md/docx/html"}), 400


# ══════════════════════════════════════════════════════════════════════════════
# 题目生成 & 错题本
# ══════════════════════════════════════════════════════════════════════════════

def _generate_quiz_questions(note_ids, num=5, teach_mode="source_plus", question_type="choice"):
    """题目生成核心逻辑（供 API 路由和聊天意图共用）"""
    if not note_ids:
        raise ValueError("请选择至少一条笔记")

    num = max(1, min(num, 20))

    with get_db() as conn:
        placeholders = ",".join("?" * len(note_ids))
        rows = conn.execute(
            f"SELECT id, title, content, category FROM notes WHERE id IN ({placeholders})",
            note_ids
        ).fetchall()
        chunk_rows = conn.execute(
            f"SELECT note_id, chunk_index, chunk_text FROM note_embeddings WHERE note_id IN ({placeholders}) ORDER BY note_id, chunk_index",
            note_ids
        ).fetchall()

    if not rows:
        raise ValueError("未找到所选笔记")

    # 检查笔记内容是否足够出题（总内容少于100字则提示用户补充笔记）
    total_content_length = sum(len(row["content"]) for row in rows)
    if total_content_length < 100:
        raise ValueError("当前对应知识点笔记较少，建议补充笔记后再尝试出题")

    chunk_map = {}
    for cr in chunk_rows:
        c = row_to_dict(cr)
        chunk_map.setdefault(c["note_id"], []).append({
            "chunk_index": c["chunk_index"],
            "chunk_text": c["chunk_text"]
        })

    notes_text_parts = []
    source_map = []
    for row in rows:
        note = row_to_dict(row)
        nid = note["id"]
        chunks = chunk_map.get(nid, [])

        if chunks:
            chunk_lines = []
            for ci, ch in enumerate(chunks):
                label = f"  [笔记{nid}-段落{ch['chunk_index'] + 1}]"
                chunk_lines.append(f"{label} {ch['chunk_text'][:500]}")
                source_map.append({
                    "note_id": nid,
                    "chunk_index": ch["chunk_index"],
                    "chunk_text": ch["chunk_text"][:500]
                })
            content_with_chunks = "\n".join(chunk_lines)
        else:
            paras = [p.strip() for p in note["content"].split("\n") if p.strip()]
            chunk_lines = []
            for ci, p in enumerate(paras[:15], 1):
                label = f"  [笔记{nid}-段落{ci}]"
                chunk_lines.append(f"{label} {p[:500]}")
                source_map.append({
                    "note_id": nid,
                    "chunk_index": ci - 1,
                    "chunk_text": p[:500]
                })
            content_with_chunks = "\n".join(chunk_lines)

        notes_text_parts.append(
            f"【笔记 {nid}】标题：{note['title']}（分类：{note['category']}）\n{content_with_chunks}"
        )
    notes_text = "\n\n---\n\n".join(notes_text_parts)

    teach_mode_desc = {
        "brief": "仅答案解析（一句话简短说明）",
        "source_plus": "笔记原文溯源 + 解析（包含关联的笔记段落引用）",
        "deep": "深度讲解 + 延伸提问（含考点定位、通俗讲解、避坑提醒、延伸思考题）"
    }.get(teach_mode, "笔记原文溯源 + 解析")

    type_desc = {
        "choice": "单选题（4个选项A/B/C/D）",
        "fill": "填空题（用____标注空缺，答案填在correct_index字段）",
        "judge": "判断题（对/错，correct_index用0/1表示）",
        "mixed": "混合题型（选择题 + 填空题 + 判断题随机混搭）"
    }.get(question_type, "单选题")

    if teach_mode == "deep":
        explain_spec = """⚠️ 深度讲解模式 — 以下 explanation 的 6 个字段全部必填、缺一不可：
- "answer": 正确答案 + 判分理由（30字以上）
- "key_point": 本题核心考点（20字以内）
- "source_ref": 从笔记原文中找到答题依据的原文句（标注段落号）
- "plain_explain": 用白话重新讲这个知识点，配合生活例子，60字以上
- "pitfall": 学生学这个知识点时常犯的 1~2 个典型错误，30字以上
- "extend_question": 与本题知识点相关的一道延伸思考题"""
    elif teach_mode == "source_plus":
        explain_spec = """explanation 对象只需要3个字段：
- "answer": 正确答案 + 判分理由
- "key_point": 本题核心考点
- "source_ref": 笔记原文中与答案相关的句子
不要填 plain_explain / pitfall / extend_question"""
    else:
        explain_spec = """explanation 对象只填 "answer" 一个字段即可，其他字段不要填。"""

    prompt = f"""你是一个专业的题目生成器。请根据以下笔记内容生成 {num} 道{type_desc}。
笔记内容中已标注段落索引（如 [笔记1-段落3]），请用这些索引来溯源。

对每道题，必须提供以下字段：
- question: 题目内容
- question_type: 题型 ("choice"/"fill"/"judge")
- options: 选项数组（选择/判断选填，判断题为 ["对","错"]；填空题为空数组）
- correct_index: 选择/判断题的正确答案索引(0-3)；填空题填写正确答案字符串
- tags: 标签数组，包含1-2个题型标签（概念/公式/应用/易错点）+1个难度标签（基础/进阶/拔高）
- difficulty: "basic"/"advanced"/"challenge"
- source_chunk: 引用的笔记段落标签，如 "笔记1-段落3"
- explanation: 分层解析 JSON 对象

{explain_spec}

讲解模式：{teach_mode_desc}

以 JSON 数组格式返回（只返回 JSON，不要其他文字）：
[
  {{
    "question": "题目内容",
    "question_type": "choice",
    "options": ["选项A", "选项B", "选项C", "选项D"],
    "correct_index": 0,
    "tags": ["概念", "基础"],
    "difficulty": "basic",
    "source_chunk": "笔记1-段落3",
    "explanation": {{
      "answer": "正确答案是A，因为...",
      "key_point": "考查XX概念的理解",
      "source_ref": "原文[笔记1-段落3]中提到...",
      "plain_explain": "通俗来说就是...（配合例子）...",
      "pitfall": "注意不要混淆A和B，常见错误是...",
      "extend_question": "如果条件变成...那答案会变吗？为什么？"
    }}
  }}
]

笔记内容：
{notes_text}"""

    result = call_deepseek([
        {"role": "system", "content": "你是一个精确的 JSON 输出器，只输出 JSON 数组。笔记内容已标注段落标签 [笔记X-段落Y]，请在 source_chunk 字段中引用对应标签。"},
        {"role": "user", "content": prompt}
    ], temperature=0.5)

    if not result:
        raise RuntimeError("题目生成失败，请稍后重试")

    try:
        cleaned = re.sub(r"```json|```", "", result).strip()
        questions = json.loads(cleaned)
        if not isinstance(questions, list):
            questions = []
    except Exception:
        raise RuntimeError("题目解析失败")

    persisted_ids = []
    with get_db() as conn:
        for q in questions:
            q.setdefault("correct_index", 0)
            q.setdefault("question_type", "choice")
            q.setdefault("options", [])
            q.setdefault("question", "")
            q.setdefault("tags", [])
            q.setdefault("difficulty", "basic")
            q.setdefault("source_chunk", "")

            explanation_raw = q.get("explanation", {})
            if isinstance(explanation_raw, dict):
                explanation_str = json.dumps(explanation_raw, ensure_ascii=False)
            elif isinstance(explanation_raw, str) and explanation_raw.strip():
                try:
                    json.loads(explanation_raw)
                    explanation_str = explanation_raw
                except Exception:
                    explanation_str = json.dumps({"answer": explanation_raw}, ensure_ascii=False)
            else:
                explanation_str = "{}"

            source_chunk_ref = q.get("source_chunk", "")
            matched_source = []
            if source_chunk_ref and source_map:
                for sm in source_map:
                    ref_str = f"笔记{sm['note_id']}-段落{sm['chunk_index'] + 1}"
                    if ref_str in source_chunk_ref:
                        matched_source.append(sm)
                        break
                if not matched_source:
                    matched_source = [source_map[0]]

            cur = conn.execute(
                """INSERT INTO quiz_questions
                   (note_ids, question, question_type, options, correct_index,
                    explanation, source_chunks, tags, difficulty, teach_mode)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    json.dumps(note_ids, ensure_ascii=False),
                    q["question"],
                    q["question_type"],
                    json.dumps(q["options"], ensure_ascii=False),
                    int(q["correct_index"]) if isinstance(q["correct_index"], (int, float)) else 0,
                    explanation_str,
                    json.dumps(matched_source, ensure_ascii=False),
                    json.dumps(q["tags"], ensure_ascii=False),
                    q["difficulty"],
                    teach_mode
                )
            )
            q["id"] = cur.lastrowid
            q["source_chunks"] = matched_source
            q["explanation"] = json.loads(explanation_str) if isinstance(explanation_str, str) else explanation_str
            persisted_ids.append(cur.lastrowid)
        conn.commit()

    return {
        "questions": questions,
        "total": len(questions),
        "note_ids": note_ids,
        "source_titles": [row_to_dict(r)["title"] for r in rows],
        "teach_mode": teach_mode,
        "persisted_ids": persisted_ids
    }


@app.route("/api/quiz/generate", methods=["POST"])
def generate_quiz():
    """根据笔记内容自动生成题目（增强版：溯源+标签+分层解析）"""
    data = request.get_json() or {}
    note_ids = data.get("note_ids", [])
    num = int(data.get("num", 5))
    teach_mode = data.get("teach_mode", "brief")
    question_type = data.get("question_type", "choice")

    try:
        result = _generate_quiz_questions(note_ids, num, teach_mode, question_type)
        return jsonify(result)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 500


# ── 题目查询 API ────────────────────────────────────────────────────────

@app.route("/api/quiz/questions", methods=["GET"])
def get_quiz_questions():
    """获取已持久化的题目列表"""
    note_id = request.args.get("note_id", type=int)
    difficulty = request.args.get("difficulty", "")
    with get_db() as conn:
        if note_id:
            rows = conn.execute(
                "SELECT * FROM quiz_questions WHERE note_ids LIKE ? ORDER BY created_at DESC",
                (f'%{note_id}%',)
            ).fetchall()
        elif difficulty:
            rows = conn.execute(
                "SELECT * FROM quiz_questions WHERE difficulty = ? ORDER BY created_at DESC",
                (difficulty,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM quiz_questions ORDER BY created_at DESC LIMIT 100"
            ).fetchall()
    results = []
    for r in rows:
        d = row_to_dict(r)
        # 反序列化 JSON 字段
        for field in ["note_ids", "options", "explanation", "source_chunks", "tags"]:
            if field in d and isinstance(d[field], str):
                try:
                    d[field] = json.loads(d[field])
                except Exception:
                    pass
        results.append(d)
    return jsonify(results)


@app.route("/api/quiz/questions/<int:qid>", methods=["GET"])
def get_quiz_question(qid):
    """获取单道题目详情"""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM quiz_questions WHERE id=?", (qid,)).fetchone()
    if not row:
        return jsonify({"error": "题目不存在"}), 404
    d = row_to_dict(row)
    for field in ["note_ids", "options", "explanation", "source_chunks", "tags"]:
        if field in d and isinstance(d[field], str):
            try:
                d[field] = json.loads(d[field])
            except Exception:
                pass
    return jsonify(d)


@app.route("/api/quiz/questions/<int:qid>", methods=["DELETE"])
def delete_quiz_question(qid):
    """删除一道题目"""
    with get_db() as conn:
        row = conn.execute("SELECT id FROM quiz_questions WHERE id=?", (qid,)).fetchone()
        if not row:
            return jsonify({"error": "题目不存在"}), 404
        conn.execute("DELETE FROM quiz_questions WHERE id=?", (qid,))
        conn.commit()
    return jsonify({"message": "删除成功"})


# ══════════════════════════════════════════════════════════════════════════════
# 延伸提问 — 答对后帮用户学深一层
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/quiz/extend", methods=["POST"])
def extend_quiz():
    """根据当前题目 + 用户表现生成延伸提问，形成「主问题→延伸→再讲解」闭环"""
    data = request.get_json() or {}
    question_id = data.get("question_id")
    user_answer = data.get("user_answer", "")
    is_correct = data.get("is_correct", False)
    depth = int(data.get("depth", 1))  # 延伸深度，最多 2 层

    if not question_id:
        return jsonify({"error": "请提供 question_id"}), 400

    depth = max(1, min(depth, 2))

    # 读取当前题目
    with get_db() as conn:
        row = conn.execute("SELECT * FROM quiz_questions WHERE id=?", (question_id,)).fetchone()
    if not row:
        return jsonify({"error": "题目不存在"}), 404

    q = row_to_dict(row)
    # 反序列化 JSON 字段
    for field in ["note_ids", "options", "explanation", "source_chunks", "tags"]:
        if field in q and isinstance(q[field], str):
            try:
                q[field] = json.loads(q[field])
            except Exception:
                pass

    tags = q.get("tags", [])
    difficulty = q.get("difficulty", "basic")
    question_text = q.get("question", "")
    note_ids = q.get("note_ids", [])

    # 读取关联笔记内容
    notes_context = ""
    if note_ids:
        with get_db() as conn:
            placeholders = ",".join("?" * len(note_ids))
            note_rows = conn.execute(
                f"SELECT id, title, content, category FROM notes WHERE id IN ({placeholders})",
                note_ids
            ).fetchall()
        if note_rows:
            parts = []
            for nr in note_rows:
                nd = row_to_dict(nr)
                parts.append(f"【{nd['title']}】（{nd['category']}）\n{nd['content'][:800]}")
            notes_context = "\n\n---\n\n".join(parts)

    # 读取用户错题本中相关错题（同一知识点）
    related_wrong = []
    if tags:
        with get_db() as conn:
            tag_pattern = " OR ".join(["question LIKE ? OR explanation LIKE ?" for _ in tags])
            tag_params = [f"%{t}%" for t in tags for _ in (0, 1)]
            wrong_rows = conn.execute(
                f"SELECT question, explanation, category FROM wrong_questions"
                f" WHERE ({tag_pattern}) ORDER BY created_at DESC LIMIT 5",
                tag_params
            ).fetchall()
        related_wrong = [{"question": row_to_dict(r)["question"], "explanation": row_to_dict(r).get("explanation", "")} for r in wrong_rows]

    # 构建延伸提问 prompt
    status_text = "答对了" if is_correct else "答错了"
    tags_text = "、".join(tags) if tags else "知识点不详"
    wrong_context = ""
    if related_wrong:
        wrong_items = "\n".join([f"- 错题：{w['question']}" for w in related_wrong[:3]])
        wrong_context = f"\n该用户在此知识点上曾错过以下类似题：\n{wrong_items}"

    depth_text = f"延伸深度：第 {depth} 层（{'基础延伸' if depth == 1 else '深度延伸+跨知识点关联'}）"

    prompt = f"""你是一个智能导师，帮用户进行知识延伸学习。

当前题目：{question_text}
题目标签：{tags_text}
难度：{difficulty}
用户作答：{status_text}
{depth_text}
{wrong_context}

笔记参考内容：
{notes_context if notes_context else "（无）"}

请生成 {1 if depth == 1 else 2} 道延伸思考题，帮用户深化理解、建立知识关联。
每道延伸题必须返回 JSON：
- extend_question: 延伸题目内容
- hint: 简短的思考提示（不直接给答案，引导用户自己思考）
- relate_to: 说明这道延伸题与原始题目的关联
- tags: 延伸题标签数组
- difficulty: "basic"/"advanced"/"challenge"
- answer_brief: 简短参考答案（1-2句话）
- explanation: {{ answer, key_point, plain_explain }} 简易解析

以 JSON 数组格式返回（只返回 JSON）：
[
  {{
    "extend_question": "...",
    "hint": "...",
    "relate_to": "...",
    "tags": ["..."],
    "difficulty": "...",
    "answer_brief": "...",
    "explanation": {{ "answer": "...", "key_point": "...", "plain_explain": "..." }}
  }}
]"""

    result = call_deepseek([
        {"role": "system", "content": "你是智能导师，帮用户做知识延伸学习。只输出 JSON 数组，不要其他文字。延伸题要有深度，能真正帮用户建立知识关联。"},
        {"role": "user", "content": prompt}
    ], temperature=0.6)

    if not result:
        return jsonify({"error": "延伸题生成失败"}), 500

    try:
        cleaned = re.sub(r"```json|```", "", result).strip()
        extensions = json.loads(cleaned)
        if not isinstance(extensions, list):
            extensions = []
    except Exception:
        return jsonify({"error": "延伸题解析失败", "raw": result[:200]}), 500

    return jsonify({
        "original_question_id": question_id,
        "is_correct": is_correct,
        "depth": depth,
        "extensions": extensions,
        "total": len(extensions)
    })


# ══════════════════════════════════════════════════════════════════════════════
# 个性化复习报告 — 答题结束后生成专属学习报告
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/quiz/report", methods=["POST"])
def quiz_report():
    """根据答题记录生成个性化学习报告：整体表现 + 知识点雷达图 + 薄弱点 + 学习建议"""
    data = request.get_json() or {}
    answers = data.get("answers", [])  # [{question_id, is_correct, question_type, tags}]
    total_time = data.get("total_time", 0)  # 秒

    if not answers:
        return jsonify({"error": "请提供答题记录 answers"}), 400

    # ── 1. 整体表现概览 ──
    total_q = len(answers)
    correct_q = sum(1 for a in answers if a.get("is_correct"))
    wrong_q = total_q - correct_q
    accuracy = round(correct_q / total_q * 100, 1) if total_q > 0 else 0

    # 按题型统计
    type_stats = {}
    for a in answers:
        qt = a.get("question_type", "choice")
        if qt not in type_stats:
            type_stats[qt] = {"total": 0, "correct": 0}
        type_stats[qt]["total"] += 1
        if a.get("is_correct"):
            type_stats[qt]["correct"] += 1
    for qt in type_stats:
        t = type_stats[qt]["total"]
        c = type_stats[qt]["correct"]
        type_stats[qt]["accuracy"] = round(c / t * 100, 1) if t > 0 else 0

    # ── 2. 知识点掌握度分析（基于 tags） ──
    tag_stats = {}  # tag -> {total, correct}
    for a in answers:
        tags = a.get("tags", [])
        for tag in tags:
            if tag not in tag_stats:
                tag_stats[tag] = {"total": 0, "correct": 0}
            tag_stats[tag]["total"] += 1
            if a.get("is_correct"):
                tag_stats[tag]["correct"] += 1

    radar_data = []
    for tag, stats in tag_stats.items():
        if tag in ("基础", "进阶", "拔高"):
            continue  # 难度标签跳过
        mastery = round(stats["correct"] / stats["total"] * 100, 1) if stats["total"] > 0 else 0
        radar_data.append({
            "tag": tag,
            "mastery": mastery,
            "total": stats["total"],
            "correct": stats["correct"]
        })
    radar_data.sort(key=lambda x: x["mastery"])

    # ── 3. 错题与薄弱点汇总 ──
    wrong_list = []
    with get_db() as conn:
        for a in answers:
            if a.get("is_correct"):
                continue
            qid = a.get("question_id")
            if not qid:
                continue
            row = conn.execute("SELECT * FROM quiz_questions WHERE id=?", (qid,)).fetchone()
            if not row:
                continue
            q = row_to_dict(row)
            try:
                tags = json.loads(q["tags"]) if isinstance(q["tags"], str) else q.get("tags", [])
            except:
                tags = []
            try:
                source_chunks = json.loads(q["source_chunks"]) if isinstance(q["source_chunks"], str) else q.get("source_chunks", [])
            except:
                source_chunks = []

            # 错误原因分析
            explanation = {}
            try:
                explanation = json.loads(q["explanation"]) if isinstance(q["explanation"], str) else q.get("explanation", {})
            except:
                pass

            wrong_list.append({
                "question_id": qid,
                "question": q["question"],
                "tags": tags,
                "source_chunks": source_chunks,
                "explanation": explanation,
                "error_reason": _classify_error(a.get("user_answer", ""), q)
            })

    # ── 4. 个性化学习建议 ──
    suggestions = _generate_suggestions(radar_data, wrong_list, accuracy, total_q)

    # ── 5. 构建完整报告 ──
    report = {
        "overview": {
            "total_questions": total_q,
            "correct": correct_q,
            "wrong": wrong_q,
            "accuracy": accuracy,
            "total_time_seconds": total_time,
            "by_type": type_stats
        },
        "radar": radar_data,
        "wrong_detail": wrong_list,
        "suggestions": suggestions,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }

    return jsonify(report)


def _classify_error(user_answer, question):
    """简单分类错误原因"""
    qt = question.get("question_type", "choice")
    correct_idx = question.get("correct_index", 0)

    if not user_answer or user_answer == "":
        return "未作答"

    if qt in ("choice", "judge"):
        try:
            ua = int(user_answer)
        except:
            return "答案格式错误"
        if ua == correct_idx:
            return "判分有误"  # should not happen
        # 尝试从 tags 推断
        tags = question.get("tags", [])
        if isinstance(tags, str):
            try:
                tags = json.loads(tags)
            except:
                tags = []
        if "易错点" in tags:
            return "易错概念混淆"
        if "公式" in tags:
            return "公式记忆/应用错误"
        return "概念理解偏差"
    elif qt == "fill":
        return "知识记忆不牢"
    return "理解偏差"


def _generate_suggestions(radar_data, wrong_list, accuracy, total_q):
    """根据掌握度生成可执行的学习建议"""
    suggestions = []

    # 薄弱知识点
    weak_points = [r for r in radar_data if r["mastery"] < 60]
    strong_points = [r for r in radar_data if r["mastery"] >= 80]

    if accuracy >= 90:
        suggestions.append({
            "type": "encourage",
            "title": "表现优秀！",
            "detail": f"正确率 {accuracy}%，你对这些知识点掌握得很好。",
            "action": "尝试挑战更高难度的题目，或者做跨知识点的综合延伸练习。"
        })
    elif accuracy >= 60:
        suggestions.append({
            "type": "focus",
            "title": "总体不错，仍有提升空间",
            "detail": f"正确率 {accuracy}%，建议针对性巩固薄弱环节。",
            "action": "重点关注下面列出的薄弱知识点，使用「强化练习」功能。"
        })
    else:
        suggestions.append({
            "type": "warning",
            "title": "需要加强复习",
            "detail": f"正确率仅 {accuracy}%，建议系统性地重读笔记相关内容。",
            "action": "建议先回顾原文笔记，再用题目巩固。"
        })

    if weak_points:
        weak_tags = "、".join([r["tag"] for r in weak_points[:5]])
        suggestions.append({
            "type": "weakness",
            "title": f"薄弱知识点（掌握度 < 60%）：{weak_tags}",
            "detail": "这些知识点需要重点复习。",
            "action": "建议重新阅读笔记中相关章节，再做一遍错题。",
            "weak_tags": [r["tag"] for r in weak_points]
        })

    if strong_points:
        strong_tags = "、".join([r["tag"] for r in strong_points[:3]])
        suggestions.append({
            "type": "extend",
            "title": f"已掌握知识点：{strong_tags}",
            "detail": "这些知识点你已经很熟练了。",
            "action": "可以尝试更深入的延伸学习，或跨知识点综合应用。",
            "strong_tags": [r["tag"] for r in strong_points]
        })

    # 错题量提醒
    if len(wrong_list) > 0:
        suggestions.append({
            "type": "redo",
            "title": f"已生成 {len(wrong_list)} 道错题",
            "detail": "建议使用「错题重做」功能巩固这些题目。",
            "action": "点击「生成强化题」从薄弱知识点抽取针对性练习题。"
        })

    if total_q < 5:
        suggestions.append({
            "type": "more",
            "title": "题量较小，参考价值有限",
            "detail": f"仅 {total_q} 道题，建议做更多题目以获得更准确的学习评估。",
            "action": "再生成一批题目，覆盖更多知识点。"
        })

    return suggestions


# ── 错题本 CRUD ──────────────────────────────────────────────────────────

@app.route("/api/wrong-questions", methods=["GET"])
def get_wrong_questions():
    """获取所有错题"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM wrong_questions ORDER BY created_at DESC"
        ).fetchall()
    return jsonify([row_to_dict(r) for r in rows])


@app.route("/api/wrong-questions", methods=["POST"])
def add_wrong_question():
    """添加一道错题"""
    data = request.get_json() or {}
    question = (data.get("question") or "").strip()
    if not question:
        return jsonify({"error": "题目内容不能为空"}), 400

    options = json.dumps(data.get("options") or [])
    qtype = data.get("question_type", "choice")
    if qtype == "fill":
        correct_index = str(data.get("correct_index", ""))
        user_index = str(data.get("user_index", ""))
    else:
        correct_index = int(data.get("correct_index", 0))
        user_index = int(data.get("user_index", -1))
    note_id = data.get("note_id")
    note_title = (data.get("note_title") or "").strip()
    explanation = (data.get("explanation") or "").strip()
    category = (data.get("category") or "其他").strip()

    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO wrong_questions
               (question, options, correct_index, user_index, note_id, note_title, explanation, category,
                review_stage, next_review_at)
               VALUES (?,?,?,?,?,?,?,?, 0, datetime('now','localtime','+1 days'))""",
            (question, options, correct_index, user_index, note_id, note_title, explanation, category)
        )
        conn.commit()
        row = conn.execute("SELECT * FROM wrong_questions WHERE id=?", (cur.lastrowid,)).fetchone()
    return jsonify(row_to_dict(row)), 201


@app.route("/api/wrong-questions/batch", methods=["POST"])
def add_wrong_questions_batch():
    """批量添加错题"""
    data = request.get_json() or {}
    questions = data.get("questions") or []
    if not questions:
        return jsonify({"error": "请提供错题列表"}), 400

    added = []
    with get_db() as conn:
        for q in questions:
            cur = conn.execute(
                """INSERT INTO wrong_questions
                   (question, options, correct_index, user_index, note_id, note_title, explanation, category,
                    review_stage, next_review_at)
                   VALUES (?,?,?,?,?,?,?,?, 0, datetime('now','localtime','+1 days'))""",
                (
                    q.get("question", ""),
                    json.dumps(q.get("options") or []),
                str(q.get("correct_index", "0")) if q.get("question_type") == "fill" else int(q.get("correct_index", 0)),
                str(q.get("user_index", "")) if q.get("question_type") == "fill" else int(q.get("user_index", -1)),
                    q.get("note_id"),
                    q.get("note_title", ""),
                    q.get("explanation", ""),
                    q.get("category", "其他")
                )
            )
            added.append(cur.lastrowid)
        conn.commit()

    return jsonify({"message": f"已添加 {len(added)} 道错题", "ids": added}), 201


@app.route("/api/wrong-questions/<int:wid>", methods=["DELETE"])
def delete_wrong_question(wid):
    """删除一道错题"""
    with get_db() as conn:
        row = conn.execute("SELECT id FROM wrong_questions WHERE id=?", (wid,)).fetchone()
        if not row:
            return jsonify({"error": "错题不存在"}), 404
        conn.execute("DELETE FROM wrong_questions WHERE id=?", (wid,))
        conn.commit()
    return jsonify({"message": "删除成功"})


@app.route("/api/wrong-questions", methods=["DELETE"])
def clear_wrong_questions():
    """清空所有错题"""
    with get_db() as conn:
        conn.execute("DELETE FROM wrong_questions")
        conn.commit()
    return jsonify({"message": "已清空所有错题"})


# ══════════════════════════════════════════════════════════════════════════════
# 错题重做 — 基于错题本出题
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/quiz/redo", methods=["POST"])
def redo_quiz():
    """从错题本中选题重新作答"""
    data = request.get_json() or {}
    ids = data.get("ids")        # 指定错题 id 列表，为空则全部
    category = data.get("category", "")
    num = int(data.get("num", 0))  # 0 表示全部
    shuffle_q = data.get("shuffle", True)

    with get_db() as conn:
        if ids and len(ids) > 0:
            placeholders = ",".join("?" * len(ids))
            rows = conn.execute(
                f"SELECT * FROM wrong_questions WHERE id IN ({placeholders}) ORDER BY created_at DESC",
                ids
            ).fetchall()
        else:
            where = ""
            params = []
            if category:
                where = " WHERE category = ?"
                params.append(category)
            rows = conn.execute(
                f"SELECT * FROM wrong_questions{where} ORDER BY created_at DESC",
                params
            ).fetchall()

    if not rows:
        return jsonify({"error": "错题本里还没有题目，先去做题吧！"}), 404

    questions = []
    for row in rows:
        q = row_to_dict(row)
        try:
            opts = json.loads(q["options"]) if isinstance(q["options"], str) else q["options"]
        except:
            opts = []
        questions.append({
            "id": q["id"],
            "question": q["question"],
            "options": opts,
            "correct_index": q["correct_index"],
            "explanation": q.get("explanation", ""),
            "category": q.get("category", "其他"),
            "note_title": q.get("note_title", ""),
            "attempt_count": q.get("attempt_count", 0)
        })

    if num > 0 and num < len(questions):
        import random as _random
        _random.shuffle(questions) if shuffle_q else None
        questions = questions[:num]
    elif shuffle_q:
        import random as _random
        _random.shuffle(questions)

    return jsonify({
        "questions": questions,
        "total": len(questions),
        "source": "wrong_book"
    })


# ══════════════════════════════════════════════════════════════════════════════
# 间隔复习（艾宾浩斯遗忘曲线）
# ══════════════════════════════════════════════════════════════════════════════

# 艾宾浩斯间隔（天）：stage 0→1d, 1→2d, 2→4d, 3→7d, 4→15d, 5→30d, 6=掌握
EBBINGHAUS_INTERVALS = [1, 2, 4, 7, 15, 30]


@app.route("/api/review/due", methods=["GET"])
def get_due_review():
    """获取今天待复习的错题"""
    category = request.args.get("category", "")
    today = datetime.now().strftime("%Y-%m-%d")

    with get_db() as conn:
        where = "WHERE review_stage >= 0 AND review_stage < 6 AND next_review_at IS NOT NULL AND next_review_at <= ?"
        params = [f"{today} 23:59:59"]
        if category:
            where += " AND category = ?"
            params.append(category)

        rows = conn.execute(
            f"SELECT * FROM wrong_questions {where} ORDER BY next_review_at ASC",
            params
        ).fetchall()

    questions = []
    for row in rows:
        q = row_to_dict(row)
        try:
            opts = json.loads(q["options"]) if isinstance(q["options"], str) else q["options"]
        except:
            opts = []
        questions.append({
            "id": q["id"],
            "question": q["question"],
            "options": opts,
            "correct_index": q["correct_index"],
            "user_index": q["user_index"],
            "explanation": q.get("explanation", ""),
            "category": q.get("category", "其他"),
            "note_title": q.get("note_title", ""),
            "review_stage": q.get("review_stage", 0),
            "next_review_at": q.get("next_review_at"),
            "attempt_count": q.get("attempt_count", 0),
            "correct_count": q.get("correct_count", 0)
        })

    # 按 stage 分组统计
    stage_names = {0: "第1次", 1: "第2次", 2: "第3次", 3: "第4次", 4: "第5次", 5: "第6次"}
    by_stage = {}
    for q in questions:
        s = q["review_stage"]
        by_stage[str(s)] = by_stage.get(str(s), 0) + 1

    return jsonify({
        "questions": questions,
        "total": len(questions),
        "by_stage": by_stage,
        "stage_labels": stage_names
    })


@app.route("/api/review/<int:wid>", methods=["POST"])
def submit_review(wid):
    """提交复习结果：correct=true 答对 / false 答错"""
    data = request.get_json() or {}
    is_correct = data.get("correct", False)

    with get_db() as conn:
        row = conn.execute("SELECT * FROM wrong_questions WHERE id=?", (wid,)).fetchone()
        if not row:
            return jsonify({"error": "错题不存在"}), 404

        q = row_to_dict(row)
        stage = int(q.get("review_stage", 0))
        attempt = int(q.get("attempt_count", 0)) + 1
        correct_count = int(q.get("correct_count", 0))
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if is_correct:
            correct_count += 1
            new_stage = min(stage + 1, 6)  # 最高 stage 6 = 掌握
            if new_stage >= 6:
                # 已掌握，从错题本移除
                conn.execute("DELETE FROM wrong_questions WHERE id=?", (wid,))
                conn.commit()
                return jsonify({
                    "message": "🎉 已掌握！从错题本中移除",
                    "mastered": True,
                    "stage": 6,
                    "attempt": attempt,
                    "correct_count": correct_count
                })
            # 计算下次复习时间
            next_days = EBBINGHAUS_INTERVALS[new_stage]
            conn.execute("""
                UPDATE wrong_questions SET
                    review_stage=?, next_review_at=datetime('now','localtime','+{0} days'),
                    last_reviewed_at=?, attempt_count=?, correct_count=?
                WHERE id=?
            """.format(next_days), (new_stage, now, attempt, correct_count, wid))
        else:
            new_stage = 0  # 答错重置
            conn.execute("""
                UPDATE wrong_questions SET
                    review_stage=0, next_review_at=datetime('now','localtime','+1 days'),
                    last_reviewed_at=?, attempt_count=?, correct_count=?
                WHERE id=?
            """, (now, attempt, correct_count, wid))

        conn.commit()

    next_days = EBBINGHAUS_INTERVALS[new_stage] if is_correct else 1
    return jsonify({
        "message": "✅ 答对了！" if is_correct else "❌ 已重置复习进度，明天再来",
        "mastered": False,
        "stage": new_stage,
        "next_review_days": next_days,
        "attempt": attempt,
        "correct_count": correct_count
    })


# ══════════════════════════════════════════════════════════════════════════════
# 每日打卡
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/checkin", methods=["GET"])
def get_checkin():
    """获取今日打卡状态和连续天数"""
    today = datetime.now().strftime("%Y-%m-%d")

    with get_db() as conn:
        # 今日打卡
        today_row = conn.execute("SELECT * FROM daily_checkin WHERE date=?", (today,)).fetchone()
        # 计算连续打卡
        streak = 0
        if today_row:
            streak = today_row["streak_count"]
        else:
            # 查最近一次打卡
            last = conn.execute(
                "SELECT date, streak_count FROM daily_checkin ORDER BY date DESC LIMIT 1"
            ).fetchone()
            if last:
                last_date = datetime.strptime(last["date"], "%Y-%m-%d")
                yesterday = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                yesterday = yesterday.replace(day=yesterday.day - 1)
                if last_date.date() == yesterday.date():
                    streak = last["streak_count"]  # 昨天有打卡，但今天还没

        # 本周打卡记录
        week_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = week_start.replace(day=week_start.day - week_start.weekday())
        week_rows = conn.execute(
            "SELECT date FROM daily_checkin WHERE date >= ? ORDER BY date",
            (week_start.strftime("%Y-%m-%d"),)
        ).fetchall()

    return jsonify({
        "checked_in": today_row is not None,
        "streak": streak,
        "today": today_row and row_to_dict(today_row) or None,
        "week_dates": [r["date"] for r in week_rows],
        "total_checkins": _count_checkins()
    })


def _count_checkins():
    with get_db() as conn:
        row = conn.execute("SELECT COUNT(*) as c FROM daily_checkin").fetchone()
        return row["c"] if row else 0


@app.route("/api/checkin", methods=["POST"])
def do_checkin():
    """执行每日打卡"""
    today = datetime.now().strftime("%Y-%m-%d")

    with get_db() as conn:
        # 检查今日是否已打卡
        existing = conn.execute("SELECT * FROM daily_checkin WHERE date=?", (today,)).fetchone()

        # 计算连续天数
        streak = 1
        yesterday = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        yesterday = yesterday.replace(day=yesterday.day - 1)
        yesterday_str = yesterday.strftime("%Y-%m-%d")

        prev = conn.execute("SELECT streak_count FROM daily_checkin WHERE date=?", (yesterday_str,)).fetchone()
        if prev:
            streak = prev["streak_count"] + 1

        if existing:
            # 已打卡，更新活动数据
            data = request.get_json() or {}
            notes = int(data.get("notes_added", existing["notes_added"]))
            quiz = int(data.get("quiz_done", existing["quiz_done"]))
            review = int(data.get("review_done", existing["review_done"]))
            conn.execute(
                "UPDATE daily_checkin SET notes_added=?, quiz_done=?, review_done=? WHERE date=?",
                (notes, quiz, review, today)
            )
        else:
            data = request.get_json() or {}
            notes = int(data.get("notes_added", 0))
            quiz = int(data.get("quiz_done", 0))
            review = int(data.get("review_done", 0))
            conn.execute(
                "INSERT INTO daily_checkin (date, streak_count, notes_added, quiz_done, review_done) VALUES (?,?,?,?,?)",
                (today, streak, notes, quiz, review)
            )
        conn.commit()

        today_row = conn.execute("SELECT * FROM daily_checkin WHERE date=?", (today,)).fetchone()

    return jsonify({
        "message": f"🔥 连续打卡 {streak} 天！" if streak >= 3 else "✅ 打卡成功！",
        "checked_in": True,
        "streak": streak,
        "today": row_to_dict(today_row),
        "total_checkins": _count_checkins()
    })





# ══════════════════════════════════════════════════════════════════════════════
# 今日学习汇总
# ══════════════════════════════════════════════════════════════════════════════

def build_today_summary():
    """构建今日学习汇总数据（统计 + AI 分析）"""
    today_str = date.today().isoformat()

    with get_db() as conn:
        # 今日新增笔记
        today_notes = conn.execute(
            "SELECT id, title, category, keywords FROM notes WHERE date(created_at)=? ORDER BY created_at DESC",
            (today_str,)
        ).fetchall()
        today_notes = [row_to_dict(r) for r in today_notes]

        # 今日复习（answer correct/incorrect）
        today_reviews = conn.execute(
            "SELECT id, question, category, note_title, correct_count, attempt_count FROM wrong_questions "
            "WHERE date(last_reviewed_at)=?",
            (today_str,)
        ).fetchall()
        today_reviews = [row_to_dict(r) for r in today_reviews]

        # 所有笔记的分类分布（用于擅长/薄弱分析）
        all_cats = conn.execute(
            "SELECT category, COUNT(*) as cnt FROM notes GROUP BY category ORDER BY cnt DESC"
        ).fetchall()
        all_cats = [row_to_dict(r) for r in all_cats]

        # 错题本统计（各分类错题数量，错多=薄弱）
        wrong_cats = conn.execute(
            "SELECT category, COUNT(*) as cnt FROM wrong_questions "
            "WHERE review_stage < 6 GROUP BY category ORDER BY cnt DESC"
        ).fetchall()
        wrong_cats = [row_to_dict(r) for r in wrong_cats]

        # 打卡信息
        checkin_row = conn.execute(
            "SELECT * FROM daily_checkin WHERE date=?", (today_str,)
        ).fetchone()
        checkin = row_to_dict(checkin_row) if checkin_row else None

        # 连续打卡天数
        streak = 0
        if checkin_row:
            streak = checkin_row["streak_count"]

        # 本周笔记趋势（最近7天）
        week_trend = conn.execute(
            "SELECT date(created_at) as d, COUNT(*) as cnt FROM notes "
            "WHERE date(created_at) >= date('now','-6 days') GROUP BY d ORDER BY d"
        ).fetchall()
        week_trend = [row_to_dict(r) for r in week_trend]

        # 总笔记数
        total_notes = conn.execute("SELECT COUNT(*) as c FROM notes").fetchone()["c"]

    # 计算擅长领域（笔记多且错题少）
    good_cats = []
    weak_cats = []
    cat_note_map = {r["category"]: r["cnt"] for r in all_cats}
    cat_wrong_map = {r["category"]: r["cnt"] for r in wrong_cats}

    for cat_info in all_cats:
        cat = cat_info["category"]
        note_cnt = cat_info["cnt"]
        wrong_cnt = cat_wrong_map.get(cat, 0)
        if note_cnt >= 2 and wrong_cnt == 0:
            good_cats.append(cat)
        elif wrong_cnt >= 2:
            weak_cats.append(cat)

    # AI 生成文字分析
    summary_prompt = f"""你是学习助手，根据以下今日学习数据，生成一段简洁的学习报告。

今日数据：
- 今日新增笔记：{len(today_notes)} 条，分类：{[n['category'] for n in today_notes]}
- 今日复习题目：{len(today_reviews)} 题
- 连续打卡天数：{streak} 天
- 总笔记数：{total_notes} 条
- 笔记分类分布：{[f"{r['category']}({r['cnt']}条)" for r in all_cats[:5]]}
- 仍有错题的分类（薄弱点）：{[r['category'] for r in wrong_cats[:5]]}
- 擅长领域（笔记多且无错题）：{good_cats[:5]}

要求：
1. 先肯定今天的学习成果
2. 指出擅长领域和薄弱点
3. 给出明天的学习建议
4. 语气鼓励、简洁，不超过200字
5. 使用 Markdown 格式"""

    ai_analysis = call_deepseek([
        {"role": "system", "content": "你是一个关心学生成长的学习助手，擅长给出有针对性的学习建议。"},
        {"role": "user", "content": summary_prompt}
    ]) or "暂时无法生成分析，请稍后再试。"

    return {
        "today_notes": today_notes,
        "today_notes_count": len(today_notes),
        "today_reviews": today_reviews,
        "today_reviews_count": len(today_reviews),
        "streak": streak,
        "total_notes": total_notes,
        "category_distribution": all_cats,
        "good_categories": good_cats,
        "weak_categories": [r["category"] for r in wrong_cats],
        "week_trend": week_trend,
        "ai_analysis": ai_analysis,
        "date": today_str,
    }


@app.route("/api/summary/today", methods=["GET"])
def get_today_summary():
    """获取今日学习汇总（无需 AI 分析，纯数据）"""
    today_str = date.today().isoformat()
    with get_db() as conn:
        today_notes_count = conn.execute(
            "SELECT COUNT(*) as c FROM notes WHERE date(created_at)=?", (today_str,)
        ).fetchone()["c"]
        today_reviews_count = conn.execute(
            "SELECT COUNT(*) as c FROM wrong_questions WHERE date(last_reviewed_at)=?", (today_str,)
        ).fetchone()["c"]
        all_cats = conn.execute(
            "SELECT category, COUNT(*) as cnt FROM notes GROUP BY category ORDER BY cnt DESC"
        ).fetchall()
        wrong_cats = conn.execute(
            "SELECT category, COUNT(*) as cnt FROM wrong_questions "
            "WHERE review_stage < 6 GROUP BY category ORDER BY cnt DESC"
        ).fetchall()
        checkin_row = conn.execute("SELECT * FROM daily_checkin WHERE date=?", (today_str,)).fetchone()
        streak = checkin_row["streak_count"] if checkin_row else 0
        total_notes = conn.execute("SELECT COUNT(*) as c FROM notes").fetchone()["c"]

    good_cats = []
    cat_wrong_map = {r["category"]: r["cnt"] for r in wrong_cats}
    for r in all_cats:
        if r["cnt"] >= 2 and cat_wrong_map.get(r["category"], 0) == 0:
            good_cats.append(r["category"])

    return jsonify({
        "today_notes_count": today_notes_count,
        "today_reviews_count": today_reviews_count,
        "streak": streak,
        "total_notes": total_notes,
        "good_categories": good_cats,
        "weak_categories": [r["category"] for r in wrong_cats],
        "category_distribution": [row_to_dict(r) for r in all_cats],
    })


@app.route("/api/summary/send_email", methods=["POST"])
def send_summary_email():
    """生成学习汇总并发送到指定QQ邮箱"""
    data = request.get_json() or {}
    to_email = data.get("email", "").strip()
    sender = data.get("sender", EMAIL_SENDER).strip()
    password = data.get("password", EMAIL_PASSWORD).strip()

    if not to_email:
        return jsonify({"error": "请提供收件人邮箱"}), 400
    if not sender or not password:
        return jsonify({"error": "请先配置发件人邮箱和授权码"}), 400

    # 构建汇总数据
    try:
        summary = build_today_summary()
    except Exception as e:
        return jsonify({"error": f"汇总数据生成失败：{str(e)}"}), 500

    # 生成 HTML 邮件正文
    today_notes_html = ""
    for n in summary["today_notes"]:
        today_notes_html += f'<li><span style="background:#eef2ff;color:#4f46e5;padding:1px 6px;border-radius:4px;font-size:12px;">{n["category"]}</span> {n["title"]}</li>'
    if not today_notes_html:
        today_notes_html = "<li>今日暂无新增笔记</li>"

    review_html = f'{summary["today_reviews_count"]} 道题目' if summary["today_reviews_count"] else "今日未进行复习练习"

    good_cats_html = "、".join(summary["good_categories"]) if summary["good_categories"] else "暂无（继续加油）"
    weak_cats_html = "、".join(summary["weak_categories"][:5]) if summary["weak_categories"] else "暂无（表现很棒）"

    import markdown as md_lib
    try:
        analysis_html = md_lib.markdown(summary["ai_analysis"])
    except Exception:
        analysis_html = summary["ai_analysis"].replace("\n", "<br>")

    html_body = f"""
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>今日学习报告</title></head>
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f8fafc;margin:0;padding:20px;">
  <div style="max-width:600px;margin:0 auto;background:#fff;border-radius:16px;overflow:hidden;box-shadow:0 4px 20px rgba(0,0,0,.08);">
    <!-- 头部 -->
    <div style="background:linear-gradient(135deg,#4f46e5,#7c3aed);padding:28px 32px;color:#fff;">
      <div style="font-size:22px;font-weight:700;">📚 今日学习报告</div>
      <div style="font-size:13px;opacity:.85;margin-top:4px;">{summary["date"]} · 连续打卡 {summary["streak"]} 天 🔥</div>
    </div>
    <!-- 数据概览 -->
    <div style="display:flex;gap:0;border-bottom:1px solid #e2e8f0;">
      <div style="flex:1;text-align:center;padding:20px 0;border-right:1px solid #e2e8f0;">
        <div style="font-size:28px;font-weight:700;color:#4f46e5;">{summary["today_notes_count"]}</div>
        <div style="font-size:12px;color:#94a3b8;margin-top:3px;">今日新增笔记</div>
      </div>
      <div style="flex:1;text-align:center;padding:20px 0;border-right:1px solid #e2e8f0;">
        <div style="font-size:28px;font-weight:700;color:#0d9488;">{summary["today_reviews_count"]}</div>
        <div style="font-size:12px;color:#94a3b8;margin-top:3px;">今日复习题目</div>
      </div>
      <div style="flex:1;text-align:center;padding:20px 0;">
        <div style="font-size:28px;font-weight:700;color:#7c3aed;">{summary["total_notes"]}</div>
        <div style="font-size:12px;color:#94a3b8;margin-top:3px;">笔记总数</div>
      </div>
    </div>
    <!-- 今日笔记 -->
    <div style="padding:20px 32px;border-bottom:1px solid #e2e8f0;">
      <div style="font-size:14px;font-weight:600;color:#0f172a;margin-bottom:10px;">📝 今日新增笔记</div>
      <ul style="margin:0;padding-left:18px;color:#475569;font-size:13px;line-height:2;">{today_notes_html}</ul>
    </div>
    <!-- 擅长 & 薄弱 -->
    <div style="display:flex;gap:0;border-bottom:1px solid #e2e8f0;">
      <div style="flex:1;padding:18px 24px;border-right:1px solid #e2e8f0;">
        <div style="font-size:13px;font-weight:600;color:#059669;margin-bottom:6px;">✅ 擅长领域</div>
        <div style="font-size:13px;color:#475569;">{good_cats_html}</div>
      </div>
      <div style="flex:1;padding:18px 24px;">
        <div style="font-size:13px;font-weight:600;color:#e11d48;margin-bottom:6px;">⚠️ 薄弱点</div>
        <div style="font-size:13px;color:#475569;">{weak_cats_html}</div>
      </div>
    </div>
    <!-- AI 分析 -->
    <div style="padding:20px 32px;border-bottom:1px solid #e2e8f0;">
      <div style="font-size:14px;font-weight:600;color:#0f172a;margin-bottom:10px;">🤖 AI 学习建议</div>
      <div style="font-size:13px;color:#475569;line-height:1.8;">{analysis_html}</div>
    </div>
    <!-- 底部 -->
    <div style="padding:16px 32px;background:#f8fafc;text-align:center;">
      <div style="font-size:12px;color:#94a3b8;">由 智能学习笔记助手 自动生成 · {summary["date"]}</div>
    </div>
  </div>
</body>
</html>"""

    # 发送邮件
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"📚 今日学习报告 | {summary['date']} | 新增{summary['today_notes_count']}条笔记"
        msg["From"] = sender
        msg["To"] = to_email
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        with smtplib.SMTP(EMAIL_SMTP, EMAIL_PORT) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.login(sender, password)
            smtp.sendmail(sender, [to_email], msg.as_string())

        return jsonify({
            "success": True,
            "message": f"学习报告已发送到 {to_email}",
            "summary": summary
        })
    except smtplib.SMTPAuthenticationError:
        return jsonify({"error": "邮箱授权码错误，请检查QQ邮箱授权码（不是登录密码）"}), 400
    except Exception as e:
        return jsonify({"error": f"邮件发送失败：{str(e)}"}), 500




# ══════════════════════════════════════════════════════════════════════════════
# 新 API 路由：外部数据 / 异常检测 / 学习画像 / 趋势 / 周报
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/external/daily", methods=["GET"])
def get_daily_external():
    """获取今日外部数据：每日一言 + 天气 + 知识拓展（L1）"""
    city = request.args.get("city", "Beijing")
    quote_data = fetch_hitokoto()
    weather_data = fetch_weather(city)
    # 根据用户最活跃分类获取知识拓展
    with get_db() as conn:
        top_cat_row = conn.execute(
            "SELECT category FROM notes GROUP BY category ORDER BY COUNT(*) DESC LIMIT 1"
        ).fetchone()
    top_cat = top_cat_row["category"] if top_cat_row else ""
    tip_data = fetch_study_tip(top_cat)
    return jsonify({
        "quote": quote_data,
        "weather": weather_data,
        "study_tip": tip_data,
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })


@app.route("/api/external/history", methods=["GET"])
def get_external_history():
    """获取外部数据历史记录（L1 持久化验证）"""
    data_type = request.args.get("type", "hitokoto")
    limit = min(int(request.args.get("limit", 10)), 50)
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM external_data WHERE data_type=? ORDER BY id DESC LIMIT ?",
            (data_type, limit)
        ).fetchall()
    return jsonify({"data": [row_to_dict(r) for r in rows], "total": len(rows)})


# ── L1: 模拟外部数据源推送（番茄钟学习记录）────────────────────────────────

@app.route("/api/external/study-push", methods=["POST"])
def external_study_push():
    """接收外部系统（如番茄钟、计时器）推送的学习行为数据"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求体不能为空"}), 400

    session_duration = data.get("session_duration", 0)
    focus_score = data.get("focus_score", 0)
    interruptions = data.get("interruptions", 0)
    subject = data.get("subject", "")
    source = data.get("source", "simulator")
    record_at = data.get("record_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    target_date = data.get("date", date.today().isoformat())

    with get_db() as conn:
        conn.execute(
            """INSERT INTO external_study_records
               (source, session_duration, focus_score, interruptions, subject, record_at, date)
               VALUES (?,?,?,?,?,?,?)""",
            (source, session_duration, focus_score, interruptions, subject, record_at, target_date)
        )
        conn.commit()
        rid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    # 推送后自动触发异常检测
    alerts = _detect_external_study_anomalies()

    return jsonify({
        "message": "学习记录已接收",
        "record_id": rid,
        "alerts_triggered": len(alerts),
        "alerts": alerts
    }), 201


@app.route("/api/external/study-records", methods=["GET"])
def get_external_study_records():
    """获取外部学习行为记录（L1 持久化验证）"""
    days = min(int(request.args.get("days", 7)), 30)
    limit = min(int(request.args.get("limit", 50)), 200)
    with get_db() as conn:
        rows = conn.execute(
            """SELECT * FROM external_study_records
               WHERE date >= date('now','localtime',?)
               ORDER BY id DESC LIMIT ?""",
            (f"-{days} days", limit)
        ).fetchall()
    records = [row_to_dict(r) for r in rows]

    # 统计汇总
    if records:
        total_sessions = len(records)
        avg_duration = sum(r["session_duration"] for r in records) / total_sessions
        avg_focus = sum(r["focus_score"] for r in records) / total_sessions
        total_interruptions = sum(r["interruptions"] for r in records)
        subjects = list(set(r["subject"] for r in records if r["subject"]))
    else:
        total_sessions = avg_duration = avg_focus = total_interruptions = 0
        subjects = []

    return jsonify({
        "records": records,
        "total": total_sessions,
        "stats": {
            "avg_duration_min": round(avg_duration, 1),
            "avg_focus_score": round(avg_focus, 1),
            "total_interruptions": total_interruptions,
            "subjects": subjects
        }
    })


def _detect_external_study_anomalies() -> list:
    """基于外部学习数据的 L2 异常检测规则"""
    today_str = date.today().isoformat()
    alerts = []

    with get_db() as conn:
        # 今日主应用学习时长（用于判断是否需要外部学习告警）
        main_study = conn.execute(
            "SELECT COALESCE(study_duration, 0) as dur FROM learning_daily_stats WHERE date=? ORDER BY id DESC LIMIT 1",
            (today_str,)
        ).fetchone()
        main_study_duration = main_study["dur"] if main_study else 0

        # 规则1：今日外部学习时长 < 50 分钟 → 异常（仅当主学习也不足时才告警）
        today_total = conn.execute(
            "SELECT COALESCE(SUM(session_duration), 0) as total FROM external_study_records WHERE date=?",
            (today_str,)
        ).fetchone()["total"]

        # 规则2：近3天专注度持续下降
        three_days = conn.execute(
            """SELECT date, AVG(focus_score) as avg_focus, SUM(session_duration) as total_dur
               FROM external_study_records
               WHERE date >= date('now','localtime','-3 days')
               GROUP BY date ORDER BY date DESC"""
        ).fetchall()

        # ── 规则1：外部学习时长不足（主学习也不足时才告警）──
        if today_total < 50 and main_study_duration < 30:
            alert = {
                "alert_type": "external_study_low",
                "severity": "warning",
                "title": "📱 外部学习时长不足",
                "detail": f"今日外部计时器记录的总学习时长仅 **{today_total} 分钟**（阈值：50分钟）。建议使用番茄钟开始一个25分钟的学习时段。",
                "value": float(today_total),
                "threshold": 50.0,
                "suggestion": "打开番茄钟，设定25分钟专注学习，休息5分钟后继续。"
            }
            exists = conn.execute(
                "SELECT id FROM anomaly_alerts WHERE alert_type='external_study_low' AND date(created_at)=?",
                (today_str,)
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO anomaly_alerts (alert_type,severity,title,detail,value,threshold,suggestion) VALUES (?,?,?,?,?,?,?)",
                    (alert["alert_type"], alert["severity"], alert["title"], alert["detail"],
                     alert["value"], alert["threshold"], alert["suggestion"])
                )
                conn.commit()
            alerts.append(alert)

        # ── 规则2：专注度连续下降趋势 ──
        if len(three_days) >= 3:
            scores = [r["avg_focus"] for r in three_days[:3]]
            if scores[0] < scores[1] < scores[2] or (scores[0] < 50 and scores[1] < 50 and scores[2] < 50):
                alert = {
                    "alert_type": "focus_decline",
                    "severity": "critical" if scores[0] < 40 else "warning",
                    "title": "📉 专注度持续下降",
                    "detail": f"近3天专注度评分趋势：{scores[2]:.0f} → {scores[1]:.0f} → {scores[0]:.0f}。专注度呈下降趋势，可能影响学习效果。",
                    "value": round(scores[0], 1),
                    "threshold": 50.0,
                    "suggestion": "建议减少干扰源，尝试在安静环境中学习，或使用白噪音辅助专注。"
                }
                exists = conn.execute(
                    "SELECT id FROM anomaly_alerts WHERE alert_type='focus_decline' AND date(created_at)=?",
                    (today_str,)
                ).fetchone()
                if not exists:
                    conn.execute(
                        "INSERT INTO anomaly_alerts (alert_type,severity,title,detail,value,threshold,suggestion) VALUES (?,?,?,?,?,?,?)",
                        (alert["alert_type"], alert["severity"], alert["title"], alert["detail"],
                         alert["value"], alert["threshold"], alert["suggestion"])
                    )
                    conn.commit()
                alerts.append(alert)

    return alerts


@app.route("/api/alerts", methods=["GET"])
def get_alerts():
    """获取异常告警列表（L2）— 同时触发一次检测"""
    run_in_bg = request.args.get("bg", "false").lower() == "true"
    if not run_in_bg:
        new_alerts = run_anomaly_detection()
    alerts = get_unread_alerts()
    with get_db() as conn:
        all_count = conn.execute("SELECT COUNT(*) as c FROM anomaly_alerts").fetchone()["c"]
        all_alerts = conn.execute(
            "SELECT * FROM anomaly_alerts ORDER BY created_at DESC LIMIT 20"
        ).fetchall()
    return jsonify({
        "unread": alerts,
        "unread_count": len(alerts),
        "all": [row_to_dict(r) for r in all_alerts],
        "total": all_count
    })


@app.route("/api/alerts/read", methods=["POST"])
def mark_alerts_read_api():
    """标记告警已读（L2）"""
    data = request.get_json() or {}
    ids = data.get("ids", [])
    mark_alerts_read(ids if ids else None)
    return jsonify({"message": "已标记为已读"})


@app.route("/api/learning-profile", methods=["GET"])
def get_learning_profile():
    """获取当前学习画像和模式（L3）"""
    profile = compute_learning_profile()
    mode_map = {
        "boost_weak": {"label": "补弱强化模式", "desc": "检测到薄弱分类，AI将自动增加例题解析", "color": "orange"},
        "encourage": {"label": "鼓励引导模式", "desc": "学习活跃度较低，AI切换为鼓励语气", "color": "blue"},
        "challenge": {"label": "挑战进阶模式", "desc": "学习状态极佳，AI推荐进阶内容", "color": "green"},
        "normal": {"label": "正常学习模式", "desc": "AI保持标准回答风格", "color": "gray"},
    }
    mode_info = mode_map.get(profile["mode"], mode_map["normal"])
    return jsonify({**profile, "mode_info": mode_info})


@app.route("/api/trend", methods=["GET"])
def get_trend():
    """获取学习趋势数据（加分项）"""
    days = min(int(request.args.get("days", 14)), 30)
    trend_data = compute_trend_data(days)
    return jsonify(trend_data)


@app.route("/api/report/weekly", methods=["GET"])
def get_weekly_report():
    """生成本周学习周报（加分项）"""
    try:
        trend_data = compute_trend_data(7)
        profile = compute_learning_profile()
        total_notes_7d = sum(d["notes"] for d in trend_data["daily"])
        total_reviews_7d = sum(d["reviews"] for d in trend_data["daily"])
        weak_str = "、".join(profile["weak_categories"][:3]) or "暂无"
        strong_str = "、".join(profile["strong_categories"][:3]) or "暂无"
        mode_map = {"boost_weak": "补弱强化", "encourage": "鼓励引导", "challenge": "挑战进阶", "normal": "正常"}
        current_mode = mode_map.get(profile["mode"], "正常")
        report_prompt = f"""请生成一份简洁的本周学习周报（Markdown 格式，约300字）：
数据：近7天新增笔记 {total_notes_7d} 条，完成复习 {total_reviews_7d} 次，
擅长领域：{strong_str}，薄弱点：{weak_str}，
学习趋势：{trend_data['trend_direction']}，连续打卡：{profile['streak_days']} 天，
当前学习模式：{current_mode}，错题率：{profile['wrong_rate']:.0%}。
要求：包含本周总结、亮点成就、待改进点、下周建议，语气积极鼓励。"""
        ai_report = call_deepseek([
            {"role": "system", "content": "你是一个学习分析师，请用 Markdown 生成专业但友好的周报。"},
            {"role": "user", "content": report_prompt}
        ]) or "周报生成失败，请稍后再试。"
        return jsonify({
            "report": ai_report,
            "stats": {"notes_7d": total_notes_7d, "reviews_7d": total_reviews_7d,
                      "trend": trend_data["trend_direction"], "mode": current_mode},
            "trend": trend_data,
            "profile": profile
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/seed-test-data", methods=["POST"])
def seed_test_data():
    """注入5条测试外部数据（演示用）"""
    test_records = [
        ("hitokoto", '{"hitokoto": "学而时习之，不亦说乎？", "from": "《论语》", "from_who": "孔子"}', "2026-05-27"),
        ("hitokoto", '{"hitokoto": "天才是百分之一的灵感加百分之九十九的汗水。", "from": "爱迪生", "from_who": "Thomas Edison"}', "2026-05-28"),
        ("hitokoto", '{"hitokoto": "不积跬步，无以至千里；不积小流，无以成江海。", "from": "《荀子·劝学》", "from_who": "荀子"}', "2026-05-29"),
        ("weather", '{"city": "Beijing", "temp_c": "23", "feels_like": "21", "humidity": "55", "desc": "Partly cloudy", "wind_kmph": "12"}', "2026-05-30"),
        ("study_tip_Python_(编程语言)", '{"topic": "Python_(编程语言)", "title": "Python", "extract": "Python是一种广泛使用的高级编程语言，以其清晰的语法和代码可读性著称。Python支持多种编程范式，包括结构化、面向对象和函数式编程。", "source": "Wikipedia", "url": "https://zh.wikipedia.org/wiki/Python"}', "2026-05-31"),
    ]
    inserted = 0
    with get_db() as conn:
        for dtype, content, d in test_records:
            conn.execute(
                "INSERT INTO external_data (data_type, content, source_url, date) VALUES (?,?,?,?)",
                (dtype, content, "test", d)
            )
            inserted += 1
        conn.commit()
    return jsonify({"message": f"已插入 {inserted} 条测试数据", "inserted": inserted})


# ══════════════════════════════════════════════════════════════════════════════
# 学习数据看板 ── 模拟学习数据 API
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/learning-stats/seed", methods=["POST"])
def seed_learning_stats():
    """注入7天模拟学习数据 — 模拟真实学习节奏起伏"""
    today_str = date.today().isoformat()
    # 从6天前到今天的7天数据，模拟真实学习波动
    test_records = [
        # 6天前：周末型，少量笔记
        {"note_count": 2, "review_count": 1, "study_duration": 25,  "date": (date.today() - timedelta(days=6)).isoformat()},
        # 5天前：状态回升
        {"note_count": 4, "review_count": 3, "study_duration": 55,  "date": (date.today() - timedelta(days=5)).isoformat()},
        # 4天前：高效日
        {"note_count": 6, "review_count": 4, "study_duration": 80,  "date": (date.today() - timedelta(days=4)).isoformat()},
        # 3天前：复习日
        {"note_count": 1, "review_count": 7, "study_duration": 45,  "date": (date.today() - timedelta(days=3)).isoformat()},
        # 2天前：小低谷（笔记多但效率低）
        {"note_count": 8, "review_count": 1, "study_duration": 15,  "date": (date.today() - timedelta(days=2)).isoformat()},
        # 昨天：恢复日
        {"note_count": 3, "review_count": 4, "study_duration": 50,  "date": (date.today() - timedelta(days=1)).isoformat()},
        # 今天：当前状态
        {"note_count": 5, "review_count": 3, "study_duration": 60,  "date": today_str},
    ]
    inserted = 0
    with get_db() as conn:
        for rec in test_records:
            try:
                conn.execute(
                    "INSERT INTO learning_daily_stats (date, note_count, review_count, study_duration) VALUES (?,?,?,?)",
                    (rec["date"], rec["note_count"], rec["review_count"], rec["study_duration"])
                )
                inserted += 1
            except sqlite3.IntegrityError:
                # 日期重复则更新
                conn.execute(
                    "UPDATE learning_daily_stats SET note_count=?, review_count=?, study_duration=? WHERE date=?",
                    (rec["note_count"], rec["review_count"], rec["study_duration"], rec["date"])
                )
                inserted += 1
        conn.commit()
    return jsonify({"message": f"已注入 {inserted} 条7日模拟学习数据", "inserted": inserted, "records": test_records})


@app.route("/api/learning-stats/today", methods=["GET"])
def get_today_learning_stats():
    """获取今日学习统计数据"""
    today_str = date.today().isoformat()
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM learning_daily_stats WHERE date=? ORDER BY id DESC LIMIT 1",
            (today_str,)
        ).fetchone()

    if row:
        return jsonify(row_to_dict(row))
    else:
        # 今日无数据 → 尝试从真实数据库统计
        with get_db() as conn:
            note_count = conn.execute(
                "SELECT COUNT(*) as c FROM notes WHERE date(created_at)=?", (today_str,)
            ).fetchone()["c"]
            review_count = conn.execute(
                "SELECT COUNT(*) as c FROM wrong_questions WHERE date(last_reviewed_at)=?", (today_str,)
            ).fetchone()["c"]
        return jsonify({
            "date": today_str,
            "note_count": note_count,
            "review_count": review_count,
            "study_duration": 0  # 无法从现有数据推算
        })


@app.route("/api/learning-stats/trend", methods=["GET"])
def get_learning_stats_trend():
    """获取学习统计数据的历史趋势"""
    days = min(int(request.args.get("days", 7)), 30)
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM learning_daily_stats ORDER BY date DESC LIMIT ?",
            (days,)
        ).fetchall()
    data = [row_to_dict(r) for r in rows]
    data.reverse()  # 按日期升序
    return jsonify({"daily": data, "total_days": len(data)})


# ══════════════════════════════════════════════════════════════════════════════
# L2 异常检测 ── 基于学习数据看板的 2 条规则
# ══════════════════════════════════════════════════════════════════════════════

def run_learning_stats_anomaly_detection() -> list:
    """
    基于 learning_daily_stats 表的 L2 异常检测：
    规则1：未学习异常 — note_count=0 且 study_duration=0
    规则2：学习效率异常 — note_count≥8 且 study_duration≤15
    规则3：未复习告警 — study_duration>0 且 review_count=0
    """
    today_str = date.today().isoformat()
    alerts = []

    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM learning_daily_stats WHERE date=? ORDER BY id DESC LIMIT 1",
            (today_str,)
        ).fetchone()

    if not row:
        return alerts  # 今日无数据，跳过检测

    stats = row_to_dict(row)
    note_count = stats.get("note_count", 0)
    study_duration = stats.get("study_duration", 0)
    review_count = stats.get("review_count", 0)

    with get_db() as conn:
        # ── 规则1：未学习异常 ──
        if note_count == 0 and study_duration == 0:
            alert = {
                "alert_type": "no_study",
                "severity": "warning",
                "title": "⚠️ 检测到你今天还没有学习",
                "detail": f"今日笔记数：**{note_count}**，学习时长：**{study_duration} 分钟**。检测到你今天还没有学习哦，建议记 1 条笔记，学习 10 分钟。",
                "value": 0.0,
                "threshold": 1.0,
                "suggestion": "建议记 1 条笔记，学习 10 分钟。每天坚持一点点，积累就是进步！"
            }
            exists = conn.execute(
                "SELECT id FROM anomaly_alerts WHERE alert_type='no_study' AND date(created_at)=?",
                (today_str,)
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO anomaly_alerts (alert_type,severity,title,detail,value,threshold,suggestion) VALUES (?,?,?,?,?,?,?)",
                    (alert["alert_type"], alert["severity"], alert["title"], alert["detail"],
                     alert["value"], alert["threshold"], alert["suggestion"])
                )
                conn.commit()
            alerts.append(alert)

        # ── 规则2：学习效率异常 ──
        if note_count >= 8 and study_duration <= 15:
            alert = {
                "alert_type": "low_efficiency",
                "severity": "warning",
                "title": "⚠️ 你的笔记创建过快、学习时间过短",
                "detail": f"今日笔记数：**{note_count}** 条，学习时长仅：**{study_duration} 分钟**。笔记创建过快、学习时间过短，建议认真理解内容，不要快速记录。",
                "value": float(note_count),
                "threshold": 8.0,
                "suggestion": "建议认真理解每条笔记的内容，不要快速记录。花时间消化比数量更重要！"
            }
            exists = conn.execute(
                "SELECT id FROM anomaly_alerts WHERE alert_type='low_efficiency' AND date(created_at)=?",
                (today_str,)
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO anomaly_alerts (alert_type,severity,title,detail,value,threshold,suggestion) VALUES (?,?,?,?,?,?,?)",
                    (alert["alert_type"], alert["severity"], alert["title"], alert["detail"],
                     alert["value"], alert["threshold"], alert["suggestion"])
                )
                conn.commit()
            alerts.append(alert)

        # ── 规则3：未复习告警 ──
        if study_duration > 0 and review_count == 0:
            alert = {
                "alert_type": "no_review",
                "severity": "warning",
                "title": "⚠️ 今日有学习但未复习",
                "detail": f"今日学习时长：**{study_duration} 分钟**，但复习次数：**{review_count}** 次。有学习但未复习，建议开始复习巩固已学内容。",
                "value": float(review_count),
                "threshold": 1.0,
                "suggestion": "建议开始复习巩固已学内容，避免遗忘。复习比学习更重要！"
            }
            exists = conn.execute(
                "SELECT id FROM anomaly_alerts WHERE alert_type='no_review' AND date(created_at)=?",
                (today_str,)
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO anomaly_alerts (alert_type,severity,title,detail,value,threshold,suggestion) VALUES (?,?,?,?,?,?,?)",
                    (alert["alert_type"], alert["severity"], alert["title"], alert["detail"],
                     alert["value"], alert["threshold"], alert["suggestion"])
                )
                conn.commit()
            alerts.append(alert)

    return alerts


# ══════════════════════════════════════════════════════════════════════════════
# L2 自动异常检测 + 通知（聊天页自动触发 + 邮件推送）
# ══════════════════════════════════════════════════════════════════════════════

NOTIFY_EMAIL = os.getenv("NOTIFY_EMAIL", "")  # 异常通知收件邮箱


def auto_check_anomalies_and_notify() -> dict:
    """
    综合异常检测：合并 L2 两路检测器，自动发送邮件通知。
    返回：{alerts: [...], suggestions: [...], email_sent: bool, count: int}
    """
    # 运行三路检测
    l2_alerts = run_anomaly_detection()           # 断学/错题率飙升/复习积压
    stats_alerts = run_learning_stats_anomaly_detection()  # 未学习/效率异常
    external_alerts = _detect_external_study_anomalies()   # 外部学习数据异常

    # 合并去重（按 alert_type 去重，优先保留 stats_alerts 的版本——更详细）
    merged = {}
    for a in l2_alerts:
        merged[a["alert_type"]] = a
    for a in stats_alerts:
        merged[a["alert_type"]] = a
    for a in external_alerts:
        merged[a["alert_type"]] = a

    # 补充 anomaly_alerts 表中今天已持久化的告警
    today_str = date.today().isoformat()
    with get_db() as conn:
        persisted = conn.execute(
            "SELECT * FROM anomaly_alerts WHERE date(created_at)=? ORDER BY id",
            (today_str,)
        ).fetchall()
    for row in persisted:
        a = row_to_dict(row)
        if a["alert_type"] not in merged:
            merged[a["alert_type"]] = a

    alerts = list(merged.values())

    # 生成数据驱动建议
    suggestions_data = compute_learning_stats_suggestions()
    suggestions = suggestions_data.get("suggestions", [])

    # 自动发送邮件通知
    email_sent = False
    if alerts and NOTIFY_EMAIL:
        try:
            _send_anomaly_email(NOTIFY_EMAIL, alerts, suggestions)
            email_sent = True
        except Exception:
            pass  # 邮件发送失败不阻碍主流程

    return {
        "alerts": alerts,
        "suggestions": suggestions,
        "email_sent": email_sent,
        "count": len(alerts)
    }


_ANOMALY_EMAIL_SENT_FILE = os.path.join(os.path.dirname(__file__), "_anomaly_email_sent.txt")


def _anomaly_email_already_sent_today() -> bool:
    """检查今天是否已发送过异常邮件"""
    try:
        if os.path.exists(_ANOMALY_EMAIL_SENT_FILE):
            with open(_ANOMALY_EMAIL_SENT_FILE, "r") as f:
                return f.read().strip() == date.today().isoformat()
    except Exception:
        pass
    return False


def _mark_anomaly_email_sent():
    """标记今天已发送异常邮件"""
    try:
        with open(_ANOMALY_EMAIL_SENT_FILE, "w") as f:
            f.write(date.today().isoformat())
    except Exception:
        pass


def _send_anomaly_email(to_email: str, alerts: list, suggestions: list):
    """发送异常告警邮件（HTML 格式），同一天仅发送一次"""
    if not EMAIL_SENDER or not EMAIL_PASSWORD:
        return  # 未配置发件人，跳过

    if _anomaly_email_already_sent_today():
        return  # 今天已发送过，跳过

    today_str = date.today().isoformat()
    alert_html = ""
    for a in alerts:
        icon = "🔴" if a["severity"] == "critical" else "🟡"
        alert_html += f'''
        <div style="padding:14px;margin-bottom:10px;background:#fff7ed;border-left:3px solid #f59e0b;border-radius:6px;">
            <div style="font-size:14px;font-weight:600;color:#92400e;margin-bottom:6px;">{icon} {a["title"]}</div>
            <div style="font-size:13px;color:#475569;line-height:1.6;">{a["detail"]}</div>
            <div style="font-size:12px;color:#4f46e5;margin-top:8px;">💡 {a["suggestion"]}</div>
        </div>'''

    sug_html = ""
    if suggestions:
        sug_html = '<div style="margin-top:16px;"><div style="font-size:14px;font-weight:600;color:#0f172a;margin-bottom:10px;">🤖 智能建议</div>'
        for sug in suggestions[:3]:
            sug_html += f'<div style="padding:10px;margin-bottom:8px;background:#eef2ff;border-radius:6px;font-size:13px;color:#475569;">📌 <b>{sug["title"]}</b><br>{sug["action"]}</div>'
        sug_html += '</div>'

    html_body = f'''
    <!DOCTYPE html>
    <html>
    <head><meta charset="utf-8"><title>学习异常提醒</title></head>
    <body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f8fafc;margin:0;padding:20px;">
        <div style="max-width:580px;margin:0 auto;background:#fff;border-radius:16px;overflow:hidden;box-shadow:0 4px 20px rgba(0,0,0,.08);">
            <div style="background:linear-gradient(135deg,#f59e0b,#ef4444);padding:24px 28px;color:#fff;">
                <div style="font-size:20px;font-weight:700;">⚠️ 学习异常提醒</div>
                <div style="font-size:13px;opacity:.85;margin-top:4px;">{today_str} · 检测到 {len(alerts)} 条异常</div>
            </div>
            <div style="padding:20px 24px;">
                {alert_html}
                {sug_html}
            </div>
            <div style="padding:14px 24px;background:#f8fafc;text-align:center;font-size:11px;color:#94a3b8;">
                由 智能学习笔记助手 自动检测并推送
            </div>
        </div>
    </body>
    </html>'''

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"⚠️ 学习异常提醒 · {today_str} · {len(alerts)} 条告警"
    msg["From"] = EMAIL_SENDER
    msg["To"] = to_email
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP(EMAIL_SMTP, EMAIL_PORT) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.login(EMAIL_SENDER, EMAIL_PASSWORD)
        smtp.sendmail(EMAIL_SENDER, [to_email], msg.as_string())

    _mark_anomaly_email_sent()


@app.route("/api/anomalies/auto-check", methods=["GET"])
def auto_check_anomalies():
    """
    自动异常检测端点（聊天页 onMounted 时调用，也可在操作后调用）。
    返回异常列表 + 建议 + 邮件推送状态。
    可选 ?silent=true 跳过邮件发送。
    """
    silent = request.args.get("silent", "false").lower() == "true"
    if silent:
        # 静默模式：检测 + 合并 anomaly_alerts 表中今天已持久化的告警
        l2_alerts = run_anomaly_detection()
        stats_alerts = run_learning_stats_anomaly_detection()
        merged = {}
        for a in l2_alerts:
            merged[a["alert_type"]] = a
        for a in stats_alerts:
            merged[a["alert_type"]] = a

        # 补充 anomaly_alerts 表中今天已持久化的告警（解决同一天多种异常场景合并显示问题）
        today_str = date.today().isoformat()
        with get_db() as conn:
            persisted = conn.execute(
                "SELECT * FROM anomaly_alerts WHERE date(created_at)=? ORDER BY id",
                (today_str,)
            ).fetchall()
        for row in persisted:
            a = row_to_dict(row)
            if a["alert_type"] not in merged:
                merged[a["alert_type"]] = a

        alerts = list(merged.values())
        suggestions_data = compute_learning_stats_suggestions()
        return jsonify({
            "alerts": alerts,
            "suggestions": suggestions_data.get("suggestions", []),
            "email_sent": False,
            "count": len(alerts)
        })
    else:
        result = auto_check_anomalies_and_notify()
        return jsonify(result)


# ══════════════════════════════════════════════════════════════════════════════
# L3 数据驱动建议 ── 基于学习数据看板的 2 条联动规则
# ══════════════════════════════════════════════════════════════════════════════

def compute_learning_stats_suggestions() -> dict:
    """
    基于 learning_daily_stats 表的数据驱动建议：
    规则1：根据学习强度调整推荐内容
      - 学习时长 ≥60 分钟 → 推荐高难度知识点
      - 学习时长 <20 分钟 → 推荐基础知识点、简单内容
    规则2：根据复习次数调整记忆曲线
      - review_count ≥4 → 延长复习间隔
      - review_count = 0 → 加强提醒，缩短复习间隔
    """
    today_str = date.today().isoformat()
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM learning_daily_stats WHERE date=? ORDER BY id DESC LIMIT 1",
            (today_str,)
        ).fetchone()

    suggestions = {"mode": "normal", "rules": [], "suggestions": []}

    if not row:
        suggestions["mode"] = "no_data"
        suggestions["suggestions"].append({
            "type": "no_data",
            "title": "暂无今日学习数据",
            "detail": "今天还没有学习记录，开始学习吧！",
            "action": "记一条笔记或做几道题来开始今天的学习"
        })
        return suggestions

    stats = row_to_dict(row)
    study_duration = stats.get("study_duration", 0)
    review_count = stats.get("review_count", 0)

    # ── 规则1：学习强度调整推荐 ──
    if study_duration >= 60:
        suggestions["mode"] = "challenge"
        suggestions["rules"].append("rule1_intensity_high")
        suggestions["suggestions"].append({
            "type": "challenge",
            "title": "🔥 高难度知识推荐",
            "detail": f"今日学习时长已达 {study_duration} 分钟，表现很好！",
            "action": "推荐进阶知识点，挑战难题保持学习热情"
        })
    elif study_duration < 20:
        suggestions["mode"] = "basic"
        suggestions["rules"].append("rule1_intensity_low")
        suggestions["suggestions"].append({
            "type": "basic",
            "title": "📖 基础知识推荐",
            "detail": f"今日学习时长仅 {study_duration} 分钟，建议从基础开始",
            "action": "推荐基础知识点、简单内容，循序渐进建立学习节奏"
        })

    # ── 规则2：复习次数调整记忆曲线 ──
    if review_count >= 4:
        suggestions["rules"].append("rule2_review_extend")
        suggestions["suggestions"].append({
            "type": "extend",
            "title": "📈 复习间隔延长",
            "detail": f"今日已复习 {review_count} 次，复习频率较高",
            "action": "延长复习间隔，减少重复负担，把时间留给新知识"
        })
    elif review_count == 0:
        suggestions["rules"].append("rule2_review_shorten")
        suggestions["suggestions"].append({
            "type": "shorten",
            "title": "⏰ 加强复习提醒",
            "detail": "今日尚未进行复习，建议开始复习巩固已学内容",
            "action": "缩短复习间隔，增加提醒频率，避免遗忘"
        })

    if not suggestions["rules"]:
        suggestions["mode"] = "normal"

    return suggestions


@app.route("/api/learning-stats/anomaly", methods=["GET"])
def get_learning_stats_anomaly():
    """获取基于学习数据的 L2 异常检测结果"""
    alerts = run_learning_stats_anomaly_detection()
    return jsonify({"alerts": alerts, "count": len(alerts)})


@app.route("/api/learning-stats/suggestions", methods=["GET"])
def get_learning_stats_suggestions():
    """获取基于学习数据的 L3 建议"""
    suggestions = compute_learning_stats_suggestions()
    return jsonify(suggestions)


# ══════════════════════════════════════════════════════════════════════════════
# 启动
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    init_db()
    print("=" * 50)
    print("[AI] Smart Note App - Flask REST API + RAG (DashScope Embedding)")
    print("=" * 50)
    print(f"[OK] Model: {DEEPSEEK_MODEL}")
    print(f"[OK] Embedding: {EMBEDDING_MODEL} (DashScope Cloud)")
    print(f"[DB] Database: {DATABASE}")
    print(f"[URL] API: http://127.0.0.1:5000/api")
    print("=" * 50)
    app.run(debug=False, host="0.0.0.0", port=5000)
