import sqlite3
conn = sqlite3.connect('C:/Users/晨会/Desktop/smart-note-app/backend/notes.db')

# 覆盖后三天的学习数据（低效模式）
updates = [
    ('2026-05-29', 2, 0, 28),   # 笔记2, 复习0, 学习28分钟
    ('2026-05-30', 1, 0, 20),   # 笔记1, 复习0, 学习20分钟
    ('2026-05-31', 0, 0, 7),    # 笔记0, 复习0, 学习7分钟
]
for d, n, r, s in updates:
    conn.execute('DELETE FROM learning_daily_stats WHERE date=?', (d,))
    conn.execute('INSERT INTO learning_daily_stats (date, note_count, review_count, study_duration) VALUES (?,?,?,?)', (d, n, r, s))
    print(f'{d}: notes={n}, reviews={r}, study={s}')
conn.commit()

# 删除旧告警让系统重新检测
c = conn.execute("DELETE FROM anomaly_alerts WHERE alert_type IN ('no_study','low_efficiency')")
print(f'删除 {c.rowcount} 条旧告警')
conn.commit()

print('done')
conn.close()
