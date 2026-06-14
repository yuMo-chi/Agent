import sqlite3
conn = sqlite3.connect('C:/Users/晨会/Desktop/smart-note-app/backend/notes.db')
cur = conn.cursor()

# 清空近3天
for d in ('2026-05-29','2026-05-30','2026-05-31'):
    cur.execute('DELETE FROM learning_daily_stats WHERE date=?', (d,))

# 只模拟 5.29：笔记2 复习0 学习28
cur.execute(
    "INSERT INTO learning_daily_stats (date,note_count,review_count,study_duration) VALUES ('2026-05-29',2,0,28)"
)
conn.commit()

row = cur.execute(
    "SELECT date,note_count,review_count,study_duration FROM learning_daily_stats WHERE date='2026-05-29'"
).fetchone()
print('5.29 模拟结果:', row)
conn.close()
