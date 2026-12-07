from datetime import date
from typing import List, Tuple

Interval = Tuple[date, date]
CUTOFF = date(2009, 1, 1)


def shift_years(d: date, n: int) -> date:
    """Same calendar date n years later (earlier if n is negative); Feb 29 becomes Feb 28."""
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return date(d.year + n, 2, 28)


def month_len(y: int, m: int) -> int:
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return (nxt - date(y, m, 1)).days


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, min(d.day, month_len(y, m + 1)))


def merge(items: List[Interval]) -> List[Interval]:
    out: List[Interval] = []
    for s, e in sorted(items):
        if s >= e:
            continue
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1] = (out[-1][0], e)
        else:
            out.append((s, e))
    return out


def clip(items: List[Interval], lo: date, hi: date) -> List[Interval]:
    return merge([(max(s, lo), min(e, hi)) for s, e in items])


def subtract(a: List[Interval], b: List[Interval]) -> List[Interval]:
    out: List[Interval] = []
    cuts = merge(b)
    for s, e in merge(a):
        cur = s
        for bs, be in cuts:
            if be <= cur or bs >= e:
                continue
            if bs > cur:
                out.append((cur, bs))
            cur = max(cur, be)
        if cur < e:
            out.append((cur, e))
    return out


def intersect(a: List[Interval], b: List[Interval]) -> List[Interval]:
    return subtract(a, subtract(a, b))


def total_days(items: List[Interval]) -> int:
    return sum((e - s).days for s, e in merge(items))


def full_months(items: List[Interval]) -> int:
    n = 0
    for s, e in merge(items):
        m = (e.year - s.year) * 12 + e.month - s.month
        while m > 0 and add_months(s, m) > e:
            m -= 1
        n += max(m, 0)
    return n
