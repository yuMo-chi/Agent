# -*- coding: utf-8 -*-
import requests, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

print("1. Create test note...")
r = requests.post('http://127.0.0.1:5000/api/notes', json={
    "title": "高数：极限与连续",
    "content": "极限的定义：设函数f(x)在点x0的某个去心邻域内有定义，若存在常数A，使得对于任意给定的正数ε（无论多小），总存在正数δ，使得当0<|x-x0|<δ时，恒有|f(x)-A|<ε，则称当x→x0时，f(x)以A为极限，记作lim(x→x0)f(x)=A。\n\n数列极限：如果对于任意给定的ε>0，存在正整数N，使得当n>N时，恒有|an-A|<ε，则称数列{an}的极限为A。\n\n极限的四则运算法则：若lim f(x)=A, lim g(x)=B，则lim[f(x)±g(x)]=A±B，lim[f(x)·g(x)]=A·B，lim[f(x)/g(x)]=A/B（B≠0）。",
    "category": "数学"
})
print("   Created:", r.json()['title'])

print("\n2. Reindex...")
r = requests.post('http://127.0.0.1:5000/api/rag/reindex')
print("   ", r.json())

print("\n3. RAG query: '数列极限的定义是什么'")
r = requests.post('http://127.0.0.1:5000/api/rag', json={'query': '数列极限的定义是什么'})
d = r.json()
print("   found:", d.get('found'))
print("   sources:", len(d.get('sources', [])))
for s in d.get('sources', [])[:3]:
    print(f"   [{s['similarity']}] {s['title']} | {s['category']}")
print("\n   === Answer ===")
print(d.get('answer', '')[:500])
