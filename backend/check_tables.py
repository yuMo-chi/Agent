#!/usr/bin/env python
# -*- coding: utf-8 -*-
import sqlite3

db_path = r'C:\Users\晨会\Desktop\smart-note-app\backend\notes.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 查看所有表
cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
tables = cursor.fetchall()

print("=" * 80)
print("数据库表列表")
print("=" * 80)
for t in tables:
    print(f"  - {t[0]}")

# 查看external_study_records表结构
print("\n" + "=" * 80)
print("external_study_records 表结构")
print("=" * 80)
try:
    cursor.execute("PRAGMA table_info(external_study_records)")
    columns = cursor.fetchall()
    for col in columns:
        print(f"  {col[1]} ({col[2]})")
except:
    print("  表不存在")

# 查看external_data表结构
print("\n" + "=" * 80)
print("external_data 表结构")
print("=" * 80)
try:
    cursor.execute("PRAGMA table_info(external_data)")
    columns = cursor.fetchall()
    for col in columns:
        print(f"  {col[1]} ({col[2]})")
except:
    print("  表不存在")

conn.close()
print("\n" + "=" * 80)
print("检查完成")
print("=" * 80)
