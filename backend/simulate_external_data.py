# -*- coding: utf-8 -*-
"""
外部数据模拟器 — 模拟番茄钟/学习计时器向智能笔记助手推送学习行为数据

用法：
  python simulate_external_data.py [--mode normal|anomaly|mix] [--days 5]

模式：
  normal   — 生成正常学习数据（专注度高、学习时间长）
  anomaly  — 生成异常学习数据（专注度低、学习时间短、专注度下降趋势）
  mix      — 混合模式（前2天正常，后3天异常，触发趋势告警）
"""

import sys
import json
import random
import argparse
import urllib.request
from datetime import date, timedelta

API_URL = "http://127.0.0.1:5000/api/external/study-push"
SUBJECTS = ["数学", "英语", "Python", "物理", "计算机", "历史"]


def push_record(session_duration, focus_score, interruptions, subject, record_date=None):
    """推送一条学习记录到后端"""
    payload = {
        "source": "pomodoro_simulator",
        "session_duration": session_duration,
        "focus_score": focus_score,
        "interruptions": interruptions,
        "subject": subject,
    }
    if record_date:
        payload["record_at"] = f"{record_date} 10:00:00"
        payload["date"] = record_date  # 关键：指定 date 字段到对应天

    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result
    except Exception as e:
        return {"error": str(e)}


def generate_normal_session(subject=None):
    """生成一次正常的学习会话"""
    return {
        "session_duration": random.randint(20, 45),
        "focus_score": random.randint(70, 95),
        "interruptions": random.randint(0, 2),
        "subject": subject or random.choice(SUBJECTS),
    }


def generate_anomaly_session(subject=None, mode="low_focus"):
    """生成一次异常的学习会话"""
    if mode == "low_focus":
        return {
            "session_duration": random.randint(3, 8),
            "focus_score": random.randint(10, 30),
            "interruptions": random.randint(4, 10),
            "subject": subject or random.choice(SUBJECTS),
        }
    elif mode == "short":
        return {
            "session_duration": random.randint(1, 5),
            "focus_score": random.randint(20, 40),
            "interruptions": random.randint(2, 5),
            "subject": subject or random.choice(SUBJECTS),
        }


def main():
    parser = argparse.ArgumentParser(description="外部学习数据模拟器")
    parser.add_argument("--mode", choices=["normal", "anomaly", "mix"], default="mix",
                        help="数据模式 (default: mix)")
    parser.add_argument("--days", type=int, default=5,
                        help="模拟多少天的数据 (default: 5)")
    args = parser.parse_args()

    print("=" * 60)
    print("  外部数据模拟器 -- 番茄钟学习记录推送")
    print(f"  模式: {args.mode}  |  天数: {args.days}  |  目标: {API_URL}")
    print("=" * 55)

    total_pushed = 0
    all_alerts = []

    for day_offset in range(args.days - 1, -1, -1):
        d = date.today() - timedelta(days=day_offset)
        print(f"\n── {d.isoformat()} ──")

        # 每天 2-4 个学习时段
        sessions_per_day = random.randint(2, 4)

        for s in range(sessions_per_day):
            if args.mode == "normal":
                rec = generate_normal_session()
            elif args.mode == "anomaly":
                rec = generate_anomaly_session()
            else:  # mix
                # 前2天正常，后几天异常（制造趋势）
                if day_offset >= args.days - 2:
                    rec = generate_normal_session()
                else:
                    rec = generate_anomaly_session()

            # 最后一天只推送特别短的数据触发"外部学习时长不足"告警
            if day_offset == 0 and s == 0:
                rec["session_duration"] = random.randint(2, 5)
                rec["focus_score"] = random.randint(10, 25)

            result = push_record(record_date=d.isoformat(), **rec)
            total_pushed += 1

            status = "[OK]" if "record_id" in result else "[FAIL]"
            alerts = result.get("alerts", [])
            alert_str = ""
            if alerts:
                alert_types = [a.get("alert_type", "?") for a in alerts]
                alert_str = f"  触发告警: {', '.join(alert_types)}"
                all_alerts.extend(alerts)

            print(f"  {status} 时段{s+1} | {rec['subject']:4s} | "
                  f"{rec['session_duration']:2d}分钟 | 专注度{rec['focus_score']:2d} | "
                  f"中断{rec['interruptions']}次{alert_str}")

    print(f"\n{'=' * 60}")
    print(f"  总计推送: {total_pushed} 条记录")
    print(f"  触发告警: {len(all_alerts)} 条")

    if all_alerts:
        print("\n  告警详情:")
        seen = set()
        for a in all_alerts:
            key = a.get("alert_type", "")
            if key not in seen:
                seen.add(key)
                print(f"  [{a.get('severity','?')}] {a.get('title','')}")

    print("\n  接下来去 http://localhost:3000/chat 查看智能体主动提醒")
    print("  或访问 http://127.0.0.1:5000/api/anomalies/auto-check 检测所有异常")


if __name__ == "__main__":
    main()
