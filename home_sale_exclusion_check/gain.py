from datetime import timedelta
from fractions import Fraction
from typing import List, NamedTuple, Optional

from .dates import CUTOFF, Interval, clip, intersect, merge, shift_years, subtract, total_days
from .limits import rnd
from .model import Case

CAPS = {"official_duty": 3650, "temporary_absence": 730}


class Split(NamedTuple):
    gain: int
    recapture: int
    after: int
    owned: int
    nonuse: int
    nonqualified: int
    excluded: int
    taxable: int
    wrong_order: int
    by_years: Optional[int]


def years(d: int) -> int:
    return (2 * d + 365) // 730


def nonuse_days(c: Case) -> List[int]:
    owned_iv = merge([iv for p in c.owners for iv in p.ownership])
    used = merge([iv for p in c.owners for iv in p.use])
    base = subtract(clip(owned_iv, CUTOFF, c.sale), used)
    window_used = clip(used, shift_years(c.sale, -5) + timedelta(days=1), c.sale)
    if window_used:
        lo = window_used[-1][1]
        if lo < c.sale:
            base = subtract(base, [(lo, c.sale)])
    for kind in ("official_duty", "temporary_absence"):
        left = CAPS[kind]
        kept: List[Interval] = []
        for s, e in intersect(merge([(a.start, a.end) for a in c.exceptions if a.kind == kind]), base):
            n = min((e - s).days, left)
            kept.append((s, s + timedelta(days=n)))
            left -= n
        base = subtract(base, kept)
    return [total_days(merge([iv for p in c.owners for iv in p.ownership])), total_days(base)]


def split(c: Case, limit: int) -> Split:
    gain = c.realized - c.basis
    recapture = min(c.depreciation, gain) if gain > 0 else 0
    after = gain - recapture if gain > 0 else 0
    owned, nonuse = nonuse_days(c)
    nq = rnd(Fraction(after * nonuse, owned)) if owned else 0
    excluded = min(after - nq, limit)
    wrong = rnd(Fraction(min(after, limit) * (owned - nonuse), owned)) if owned else min(after, limit)
    by_years = rnd(Fraction(after * years(nonuse), years(owned))) if years(owned) else None
    return Split(gain, recapture, after, owned, nonuse, nq, excluded, max(gain, 0) - excluded, wrong, by_years)
