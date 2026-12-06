from datetime import date
from fractions import Fraction
from typing import List, NamedTuple, Optional, Tuple

from .dates import Interval, clip, full_months, merge, shift_years, total_days
from .model import Case, Finding, Person

FULL = 25000000
DAYS = 730
MONTHS = 24


def money(c: int) -> str:
    return "%d.%02d" % (c // 100, c % 100)


def rnd(f: Fraction) -> int:
    """Round a non-negative fraction to a whole number, half up."""
    return (2 * f.numerator + f.denominator) // (2 * f.denominator)


class Basis(NamedTuple):
    start: date
    own_days: int
    own_months: int
    use_days: int
    use_months: int
    prior: Optional[date]
    blocked: bool
    since_days: int
    since_months: int


class Limit(NamedTuple):
    amount: int
    other: int
    kind: str
    partial: bool
    findings: List[Finding]


def measure(own: List[Interval], use: List[Interval], prior: Optional[date], end: date) -> Basis:
    lo = shift_years(end, -5)
    o, u = clip(own, lo, end), clip(use, lo, end)
    blocked = prior is not None and shift_years(end, -2) <= prior <= end
    span: List[Interval] = [(prior, end)] if blocked and prior is not None else []
    return Basis(lo, total_days(o), full_months(o), total_days(u), full_months(u), prior, blocked, total_days(span), full_months(span))


def own_ok(b: Basis) -> bool:
    return b.own_days >= DAYS or b.own_months >= MONTHS


def use_ok(b: Basis) -> bool:
    return b.use_days >= DAYS or b.use_months >= MONTHS


def tests_ok(b: Basis) -> bool:
    return own_ok(b) and use_ok(b) and not b.blocked


def describe(name: str, b: Basis) -> str:
    return "%s: owned %d days (%d months) and used %d days (%d months) in the window from %s; prior sale %s" % (
        name, b.own_days, b.own_months, b.use_days, b.use_months, b.start.isoformat(), b.prior.isoformat() if b.blocked and b.prior else "none within 2 years")


def share(b: Basis, unit: str) -> int:
    if unit == "days":
        parts, den = [b.own_days, b.use_days] + ([b.since_days] if b.blocked else []), DAYS
    else:
        parts, den = [b.own_months, b.use_months] + ([b.since_months] if b.blocked else []), MONTHS
    return rnd(Fraction(FULL * min(min(parts), den), den))


def person_limit(b: Basis, reason: str, unit: str) -> Tuple[int, int, str]:
    """Returns the limit, the limit in the other unit and the kind: full, partial or none."""
    if tests_ok(b):
        return FULL, FULL, "full"
    if reason == "none":
        return 0, 0, "none"
    return share(b, unit), share(b, "months" if unit == "days" else "days"), "partial"


def single(c: Case) -> Limit:
    p = c.owners[0]
    b = measure(p.ownership, p.use, p.prior, c.sale)
    amount, other, kind = person_limit(b, c.reason, c.measure)
    return Limit(amount, other, "single", kind == "partial", [
        Finding("two-of-five", "info", describe(p.pid, b)),
        Finding("two-of-five", "info", "limit %s (%s)" % (money(amount), kind))])


def separate(c: Case, own: List[Interval], people: List[Person], uses: List[List[Interval]]) -> Limit:
    out: List[Finding] = []
    total = other_total = 0
    partial = False
    for p, use in zip(people, uses):
        b = measure(own, use, p.prior, c.sale)
        amount, other, kind = person_limit(b, c.reason, c.measure)
        out.append(Finding("two-of-five", "info", describe(p.pid, b) + "; own limit " + money(amount) + " (" + kind + ")"))
        total += amount
        other_total += other
        partial = partial or kind == "partial"
    return Limit(total, other_total, "sum", partial, out)


def joint(c: Case) -> Limit:
    bs = [measure(p.ownership, p.use, p.prior, c.sale) for p in c.owners]
    if any(own_ok(b) for b in bs) and all(use_ok(b) for b in bs) and not any(b.blocked for b in bs):
        out = [Finding("two-of-five", "info", describe(p.pid, b)) for p, b in zip(c.owners, bs)]
        out.append(Finding("two-of-five", "info", "joint limit %s: either spouse owned, both used, neither sold within 2 years" % money(2 * FULL)))
        return Limit(2 * FULL, 2 * FULL, "joint", False, out)
    tacked = merge([iv for p in c.owners for iv in p.ownership])
    res = separate(c, tacked, c.owners, [p.use for p in c.owners])
    res.findings.append(Finding("two-of-five", "info", "the joint limit is not available; the limit is the sum of each spouse's own limit, with ownership tacked"))
    return res


def surviving(c: Case) -> Limit:
    dead = [p for p in c.owners if p.death is not None][0]
    alive = [p for p in c.owners if p.death is None][0]
    death = dead.death if dead.death is not None else c.sale
    out: List[Finding] = []
    if death.month == 2 and death.day == 29:
        out.append(Finding("surviving-spouse", "warn", "the date of death is Feb 29; the second anniversary is taken as Feb 28"))
    within = c.sale <= shift_years(death, 2)
    bs = [measure(p.ownership, p.use, p.prior, death) for p in c.owners]
    ok = any(own_ok(b) for b in bs) and all(use_ok(b) for b in bs) and not any(b.blocked for b in bs)
    alive_blocked = alive.prior is not None and shift_years(c.sale, -2) <= alive.prior <= c.sale
    out.append(Finding("surviving-spouse", "info", "death %s; sale %s the 2-year window; joint tests just before death %s" % (
        death.isoformat(), "inside" if within else "outside", "met" if ok else "not met")))
    if alive_blocked and alive.prior is not None:
        out.append(Finding("surviving-spouse", "info", "%s: prior sale %s is within 2 years of sale_date %s" % (
            alive.pid, alive.prior.isoformat(), c.sale.isoformat())))
    if within and ok and not alive_blocked:
        out.append(Finding("surviving-spouse", "info", "survivor limit %s" % money(2 * FULL)))
        return Limit(2 * FULL, 2 * FULL, "survivor", False, out)
    tacked_own = merge(dead.ownership + alive.ownership)
    tacked_use = merge(dead.use + alive.use)
    res = separate(c, tacked_own, [alive], [tacked_use])
    return Limit(res.amount, res.other, "single", res.partial, out + res.findings)


def compute(c: Case) -> Limit:
    if c.filing == "single":
        return single(c)
    if c.filing == "joint":
        return joint(c)
    return surviving(c)
