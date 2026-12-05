#!/usr/bin/env python3
"""before/after table for tools/xlang_eval.ts output. usage: xlang_report.py before.json after.json [after_nohint.json]"""
import json, re, sys
b = json.load(open(sys.argv[1])); a = json.load(open(sys.argv[2]))
n = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else None
src = open(__file__.replace('xlang_report.py', 'xlang_eval.ts')).read()
XQ = re.findall(r"\['([^']+)', '(\w+)', '([^']+)'\]", src.split('export const EN')[0])
EN = re.findall(r"'([^']+)'", src.split('export const EN = [')[1].split(']')[0])
def ov(x, y):
    X = set(t.lower() for t in x['top']); Y = set(t.lower() for t in y['top'])
    return len(X & Y)
print(f"| query | lang | English | before | after | after, no language hint | English total | top-40 shared with English (after) | after #1 |")
print("|---|---|---|---:|---:|---:|---:|---:|---|")
for q, l, en in XQ:
    print(f"| {q} | {l} | {en} | {b[q]['total']} | {a[q]['total']} | {n[q]['total'] if n else ''} | {a[en]['total']} | {ov(a[q], a[en])}/40 | {(a[q]['top'] or [''])[0][:55]} |")
print()
print("| English query | before | after | top-40 unchanged | top-10 unchanged |")
print("|---|---:|---:|---:|---:|")
for q in EN:
    t40 = len(set(b[q]['top']) & set(a[q]['top'])); t10 = len(set(b[q]['top'][:10]) & set(a[q]['top'][:10]))
    print(f"| {q} | {b[q]['total']} | {a[q]['total']} | {t40}/{len(b[q]['top'])} | {t10}/{min(10, len(b[q]['top']))} |")
