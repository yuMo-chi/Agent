import sqlite3
conn = sqlite3.connect('C:/Users/晨会/Desktop/smart-note-app/backend/notes.db')
cur = conn.cursor()
# 删除之前模拟的外部学习记录（专注度异常的那些）
cur.execute("DELETE FROM external_study_records WHERE date IN ('2026-05-29','2026-05-30','2026-05-31')")
print(f'清理了 {cur.rowcount} 条旧外部学习记录')
conn.commit()
# 确认当前数据
rows = conn.execute("SELECT date, SUM(session_duration), AVG(focus_score) FROM external_study_records GROUP BY date").fetchall()
for r in rows:
    print(f'  {r[0]}: duration={r[1]}, focus={r[2]:.1f}')
if not rows:
    print('  (无外部学习记录)')
conn.close()
