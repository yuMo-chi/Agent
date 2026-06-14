#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os

dirs = {
    ".workbuddy（配置+技能）": r"C:\Users\晨会\.workbuddy",
    "WorkBuddy工作区": r"C:\Users\晨会\WorkBuddy\20260505220600",
    "AppData缓存": r"C:\Users\晨会\AppData\Roaming\WorkBuddy",
}

def get_dir_size(path):
    total = 0
    file_count = 0
    for root, dirs, files in os.walk(path):
        for f in files:
            fp = os.path.join(root, f)
            try:
                total += os.path.getsize(fp)
                file_count += 1
            except OSError:
                pass
    return total, file_count

grand_total = 0
grand_files = 0

print("=" * 60)
print("WorkBuddy / AI 相关文件磁盘占用")
print("=" * 60)

for label, path in dirs.items():
    if os.path.exists(path):
        size, count = get_dir_size(path)
        size_mb = size / (1024 * 1024)
        print(f"  {label}")
        print(f"    路径: {path}")
        print(f"    大小: {size_mb:.2f} MB")
        print(f"    文件: {count} 个")
        print()
        grand_total += size
        grand_files += count
    else:
        print(f"  {label}: 路径不存在")
        print()

print("-" * 60)
print(f"  合计: {grand_total / (1024 * 1024):.2f} MB / {grand_files} 个文件")
print("=" * 60)
