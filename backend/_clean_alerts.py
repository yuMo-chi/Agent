import sqlite3
conn = sqlite3.connect('C:/Users/晨会/Desktop/smart-note-app/backend/notes.db')
cur = conn.cursor()
cur.execute("DELETE FROM anomaly_alerts WHERE alert_type IN ('external_study_low','focus_decline','no_study','low_efficiency')")
print(f'清理了 {cur.rowcount} 条旧告警')
conn.commit()
conn.close()
