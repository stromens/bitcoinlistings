#!/usr/bin/env python3
"""Turn compact curation lines into data/curated/*.jsonl.
Line format:  IDX | sells text | +tag1, +tag2, -removeTag
(sells may be empty to keep auto summary)."""
import _paths  # noqa: E402
import json, sys
B = _paths.ROOT_S
order = json.load(open(f'{B}/data/index_order.json'))
src, out = sys.argv[1], sys.argv[2]
with open(out, 'w') as f:
    for line in open(src):
        line = line.strip()
        if not line or line.startswith('#'): continue
        parts = [p.strip() for p in line.split('|')]
        # Skip prose headers and any other non IDX|sells rows.
        if not parts or not parts[0].isdigit():
            continue
        idx = int(parts[0]); sells = parts[1] if len(parts) > 1 else ''
        tags, rem = [], []; o_status = None
        if len(parts) > 2:
            for t in ','.join(parts[2:]).split(','):
                t = t.strip()
                if t.startswith('+'): tags.append(t[1:].strip())
                elif t.startswith('-'): rem.append(t[1:].strip())
                elif t.startswith('status='): o_status = t.split('=',1)[1]
        o = {'id': order[idx]}
        if sells: o['sells'] = sells
        if tags: o['tags'] = tags
        if rem: o['remove'] = rem
        if o_status: o['status'] = o_status
        f.write(json.dumps(o, ensure_ascii=False) + '\n')
print('ok')
