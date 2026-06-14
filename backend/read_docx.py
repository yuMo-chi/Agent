#!/usr/bin/env python
# -*- coding: utf-8 -*-
import sys
sys.path.insert(0, r'C:\Users\晨会\Desktop\smart-note-app\backend')

from docx import Document

doc = Document(r'C:\Users\晨会\Desktop\智能笔记助手 — 外部数据接入设计提取内容.docx')

output_file = r'C:\Users\晨会\Desktop\docx_content.txt'

with open(output_file, 'w', encoding='utf-8') as f:
    f.write("=" * 80 + "\n")
    f.write("文档内容提取\n")
    f.write("=" * 80 + "\n")
    
    # 读取段落
    for i, para in enumerate(doc.paragraphs):
        if para.text.strip():
            f.write(f"\n[段落 {i}] {para.text}\n")
    
    # 读取表格
    if doc.tables:
        f.write("\n" + "=" * 80 + "\n")
        f.write(f"表格数量: {len(doc.tables)}\n")
        f.write("=" * 80 + "\n")
        for t_idx, table in enumerate(doc.tables):
            f.write(f"\n【表格 {t_idx + 1}】\n")
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                f.write(" | ".join(cells) + "\n")
    
    f.write("\n" + "=" * 80 + "\n")
    f.write("提取完成\n")
    f.write("=" * 80 + "\n")

print(f"内容已保存到: {output_file}")
