import sqlite3
conn = sqlite3.connect('C:/Users/晨会/Desktop/smart-note-app/backend/notes.db')
cur = conn.cursor()

# 把 5.31 的数据改成 5.29 的场景：笔记2 复习0 学习28分钟
cur.execute('DELETE FROM learning_daily_stats WHERE date="2026-05-31"')
cur.execute(
    "INSERT INTO learning_daily_stats (date,note_count,review_count,study_duration) VALUES ('2026-05-31',2,0,28)"
)
conn.commit()

row = cur.execute(
    "SELECT date,note_count,review_count,study_duration FROM learning_daily_stats WHERE date='2026-05-31'"
).fetchone()
print('今日(5.31)数据已更新:', row)
conn.close()
