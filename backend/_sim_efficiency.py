import json, urllib.request

API = 'http://127.0.0.1:5000/api/external/study-push'

# 按图片中三条低效数据精确模拟
rows = [
    # 2026-05-29: 时段4 总时长28分 平均专注18.8 中断26
    {'date': '2026-05-29', 'sessions': [
        {'d': 7, 'f': 18, 'i': 8, 's': '数学'},
        {'d': 8, 'f': 19, 'i': 9, 's': '英语'},
        {'d': 6, 'f': 20, 'i': 5, 's': 'Python'},
        {'d': 7, 'f': 18, 'i': 4, 's': '物理'},
    ]},
    # 2026-05-30: 时段4 总时长20分 平均专注21.0 中断33
    {'date': '2026-05-30', 'sessions': [
        {'d': 5, 'f': 21, 'i': 10, 's': '计算机'},
        {'d': 5, 'f': 22, 'i': 11, 's': '历史'},
        {'d': 5, 'f': 20, 'i': 7, 's': '数学'},
        {'d': 5, 'f': 21, 'i': 5, 's': '英语'},
    ]},
    # 2026-05-31: 时段2 总时长7分 平均专注23.5 中断13
    {'date': '2026-05-31', 'sessions': [
        {'d': 4, 'f': 23, 'i': 7, 's': 'Python'},
        {'d': 3, 'f': 24, 'i': 6, 's': '物理'},
    ]},
]

for day in rows:
    dkey = day['date']
    print(f'\n=== {dkey} ===')
    total_d = 0; total_f = 0; total_i = 0
    for s in day['sessions']:
        payload = {
            'source': 'pomodoro_simulator',
            'session_duration': s['d'],
            'focus_score': s['f'],
            'interruptions': s['i'],
            'subject': s['s'],
            'record_at': f'{dkey} 10:00:00',
            'date': dkey
        }
        req = urllib.request.Request(API,
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                r = json.loads(resp.read().decode())
                alerts = r.get('alerts', [])
                atypes = [a.get('alert_type','?') for a in alerts]
                print(f'  [{"OK" if "record_id" in r else "FAIL"}] '
                      f'{s["s"]:6s} {s["d"]:2d}min focus={s["f"]:>2d} int={s["i"]:>2d}'
                      + (f'  ALERTS:{atypes}' if atypes else ''))
        except Exception as e:
            print(f'  [ERR] {e}')
        total_d += s['d']; total_f += s['f']; total_i += s['i']
    n = len(day['sessions'])
    print(f'  -> 合计: {n}时段 {total_d}min avg_focus={total_f/n:.1f} interrupts={total_i}')

print('\n全部推送完成! 现在调用检测API...')
req2 = urllib.request.Request('http://127.0.0.1:5000/api/anomalies/auto-check?silent=true')
with urllib.request.urlopen(req2, timeout=10) as resp:
    result = json.loads(resp.read().decode())
    print(f'\n检测返回: count={result.get("count")}, email_sent={result.get("email_sent")}')
    for a in result.get('alerts', []):
        print(f'  [{a.get("alert_type")}] {a.get("title")}')
    print('\n建议:')
    for s in result.get('suggestions', []):
        print(f'  [{s.get("type")}] {s.get("title")}: {s.get("detail")} -> {s.get("action")}')
