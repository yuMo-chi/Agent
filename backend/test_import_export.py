import requests
import time
import os

BASE = "http://127.0.0.1:5000"

# 1. Health check
resp = requests.get(f"{BASE}/api/health", timeout=5)
print(f"[1] Health: {resp.status_code} - {resp.json()['status']}")

# 2. Import Markdown file
md_content = """# Python 基础教程

## 变量与数据类型

Python 支持多种数据类型：

| 类型 | 示例 | 说明 |
|------|------|------|
| int | 42 | 整数 |
| float | 3.14 | 浮点数 |
| str | "hello" | 字符串 |
| bool | True | 布尔值 |

## 控制流

### if 语句

```python
if x > 0:
    print("positive")
elif x == 0:
    print("zero")
else:
    print("negative")
```

### for 循环

```python
for i in range(10):
    print(i)
```

## 函数定义

使用 `def` 关键字定义函数：

```python
def fibonacci(n):
    if n <= 1:
        return n
    return fibonacci(n-1) + fibonacci(n-2)
```

时间复杂度为 O(2^n)。
"""

files = {'file': ('python_basics.md', md_content.encode('utf-8'), 'text/markdown')}
resp = requests.post(f"{BASE}/api/notes/import", files=files, timeout=60)
data = resp.json()
print(f"[2] Import: {resp.status_code}")
note_id = data['note']['id']
print(f"    ID: {note_id}")
print(f"    Title: {data['note']['title']}")
print(f"    Category: {data['note']['category']}")
print(f"    Keywords: {data['note']['keywords']}")
print(f"    Source: {data['note']['source_type']}")
print(f"    Chapters: {len(data['structure'].get('chapters', []))}")
formulas = data['structure'].get('formulas', [])
print(f"    Formulas: {len(formulas)}")
if formulas:
    print(f"    First formula: {formulas[0]}")
tables = data['structure'].get('tables', [])
print(f"    Tables: {len(tables)}")
if tables:
    print(f"    First table: {tables[0]}")
print(f"    Chunks: {data['indexed_chunks']}")

# 3. Export as Markdown
try:
    resp = requests.get(f"{BASE}/api/notes/{note_id}/export/md", timeout=30)
    print(f"\n[3] Export MD: {resp.status_code}")
    if resp.status_code == 200:
        content = resp.text[:300]
        print(f"    Preview: {content[:200]}...")
        print(f"    Size: {len(resp.text)} chars")
    else:
        print(f"    Error: {resp.text[:200]}")
except Exception as e:
    print(f"\n[3] Export MD: ERROR - {e}")

# 4. Export as HTML
try:
    resp = requests.get(f"{BASE}/api/notes/{note_id}/export/html", timeout=30)
    print(f"\n[4] Export HTML: {resp.status_code}")
    if resp.status_code == 200:
        print(f"    Size: {len(resp.text)} chars")
        print(f"    Has <html>: {'<html' in resp.text}")
    else:
        print(f"    Error: {resp.text[:200]}")
except Exception as e:
    print(f"\n[4] Export HTML: ERROR - {e}")

# 5. Test URL import
try:
    resp = requests.post(f"{BASE}/api/notes/import", json={"url": "https://example.com"}, timeout=30)
    data = resp.json()
    print(f"\n[5] URL Import (example.com): {resp.status_code}")
    if resp.status_code == 201:
        print(f"    Title: {data['note']['title']}")
        print(f"    Source: {data['note']['source_type']}")
except Exception as e:
    print(f"\n[5] URL Import: ERROR - {e}")

print("\n" + "=" * 50)
print("ALL TESTS COMPLETE")
print("=" * 50)
