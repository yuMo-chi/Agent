# -*- coding: utf-8 -*-
"""
测试数据生成脚本（seed_test_data.py）
用途：向数据库注入5条外部数据测试记录，验证L1数据持久化功能

使用方式：
  python seed_test_data.py
  或通过 API：POST http://localhost:5000/api/seed-test-data
"""

import sqlite3
import json
import os

DATABASE = os.path.join(os.path.dirname(__file__), "notes.db")

# 5条测试外部数据（每日一言 × 3 + 天气 × 1 + 知识拓展 × 1）
TEST_DATA = [
    {
        "data_type": "hitokoto",
        "content": json.dumps({
            "hitokoto": "学而时习之，不亦说乎？有朋自远方来，不亦乐乎？",
            "from": "《论语·学而》",
            "from_who": "孔子"
        }, ensure_ascii=False),
        "source_url": "https://v1.hitokoto.cn",
        "date": "2026-05-27"
    },
    {
        "data_type": "hitokoto",
        "content": json.dumps({
            "hitokoto": "天才是百分之一的灵感，加上百分之九十九的汗水。",
            "from": "名人名言",
            "from_who": "爱迪生"
        }, ensure_ascii=False),
        "source_url": "https://v1.hitokoto.cn",
        "date": "2026-05-28"
    },
    {
        "data_type": "hitokoto",
        "content": json.dumps({
            "hitokoto": "不积跬步，无以至千里；不积小流，无以成江海。",
            "from": "《荀子·劝学》",
            "from_who": "荀子"
        }, ensure_ascii=False),
        "source_url": "https://v1.hitokoto.cn",
        "date": "2026-05-29"
    },
    {
        "data_type": "weather",
        "content": json.dumps({
            "city": "Beijing",
            "temp_c": "26",
            "feels_like": "24",
            "humidity": "58",
            "desc": "Partly cloudy",
            "wind_kmph": "14"
        }, ensure_ascii=False),
        "source_url": "https://wttr.in/Beijing?format=j1",
        "date": "2026-05-30"
    },
    {
        "data_type": "study_tip_Python_(编程语言)",
        "content": json.dumps({
            "topic": "Python_(编程语言)",
            "title": "Python 编程语言",
            "extract": "Python是一种广泛使用的高级编程语言，以其清晰的语法和代码可读性著称。"
                       "Python支持多种编程范式，包括结构化、面向对象和函数式编程。"
                       "它由吉多·范罗苏姆于1991年首次发布，目前在数据科学、人工智能等领域被广泛使用。",
            "source": "Wikipedia",
            "url": "https://zh.wikipedia.org/wiki/Python"
        }, ensure_ascii=False),
        "source_url": "https://zh.wikipedia.org/api/rest_v1/page/summary/Python_(编程语言)",
        "date": "2026-05-31"
    }
]


def seed():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    # 确保表存在（仅插入，不建表）
    inserted = 0
    for record in TEST_DATA:
        try:
            conn.execute(
                "INSERT INTO external_data (data_type, content, source_url, date) VALUES (?,?,?,?)",
                (record["data_type"], record["content"], record["source_url"], record["date"])
            )
            inserted += 1
            print(f"  [OK] inserted [{record['data_type']}] date={record['date']}")
        except Exception as e:
            print(f"  [SKIP] [{record['data_type']}]: {e}")

    conn.commit()
    conn.close()
    print(f"\n共插入 {inserted} / {len(TEST_DATA)} 条测试数据。")
    print("可在后台 GET /api/external/history?type=hitokoto 验证。")


if __name__ == "__main__":
    print("=" * 50)
    print("智能笔记助手 - 外部数据测试种子脚本")
    print("=" * 50)
    seed()
