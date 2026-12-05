"""Catalog size helpers.

cap <= 0 means no per-shop catalog cap: follow the shop's API or sitemap
until it ends. A runaway guard only stops a broken paginator from looping
forever (not a product budget).
"""
from __future__ import annotations

RUNAWAY_MAX = 500_000


def hit_cap(n, cap, runaway=RUNAWAY_MAX) -> bool:
    n = n or 0
    if n >= runaway:
        return True
    return 0 < (cap or 0) <= n


def under_cap(n, cap, runaway=RUNAWAY_MAX) -> bool:
    return not hit_cap(n, cap, runaway)


def take(items, cap, runaway=RUNAWAY_MAX):
    if not items:
        return items
    if 0 < (cap or 0) < len(items):
        return items[:cap]
    if len(items) > runaway:
        return items[:runaway]
    return items


def pages_for(cap, per_page, hard_max=2000) -> int:
    per_page = max(1, int(per_page or 1))
    if not cap or int(cap) <= 0:
        return max(1, int(hard_max))
    cap = max(1, int(cap))
    return max(1, min(int(hard_max), (cap + per_page - 1) // per_page))
