from typing import List

from .gain import split
from .limits import compute, money
from .model import Case, Finding


def fmt_amount(c: int) -> str:
    return ("-" if c < 0 else "") + money(abs(c))


def evaluate(c: Case) -> List[Finding]:
    lim = compute(c)
    s = split(c, lim.amount)
    st = c.stated
    out: List[Finding] = []
    check = "surviving-spouse" if c.filing == "surviving_spouse" else ("nonqualified-use" if lim.partial else "two-of-five")
    out += lim.findings
    if "max_exclusion" in st and st["max_exclusion"] != lim.amount:
        if lim.partial and st["max_exclusion"] == lim.other:
            out.append(Finding("nonqualified-use", "error", "max_exclusion mixes units: stated %s is the %s figure but measure is %s (expected %s)" % (
                money(st["max_exclusion"]), "months" if c.measure == "days" else "days", c.measure, money(lim.amount))))
        else:
            out.append(Finding(check, "error", "max_exclusion: expected %s, stated %s" % (money(lim.amount), money(st["max_exclusion"]))))
    out.append(Finding("depreciation-first", "info", "gain %s, depreciation recognized first %s, gain left to exclude %s" % (fmt_amount(s.gain), money(s.recapture), money(s.after))))
    if "gain" in st and st["gain"] != s.gain:
        out.append(Finding("depreciation-first", "error", "gain: expected %s, stated %s" % (fmt_amount(s.gain), fmt_amount(st["gain"]))))
    if "recapture" in st and st["recapture"] != s.recapture:
        out.append(Finding("depreciation-first", "error", "recapture: expected %s, stated %s" % (money(s.recapture), money(st["recapture"]))))
    out.append(Finding("nonqualified-use", "info", "nonqualified use %d of %d owned days, nonqualified gain %s, excluded %s, taxable %s" % (
        s.nonuse, s.owned, money(s.nonqualified), money(s.excluded), money(s.taxable))))
    if "nonqualified_gain" in st and st["nonqualified_gain"] != s.nonqualified:
        if s.by_years is not None and st["nonqualified_gain"] == s.by_years:
            out.append(Finding("nonqualified-use", "warn", "nonqualified_gain %s counts whole years; the worksheet counts days: expected %s" % (money(st["nonqualified_gain"]), money(s.nonqualified))))
        else:
            out.append(Finding("nonqualified-use", "error", "nonqualified_gain: expected %s, stated %s" % (money(s.nonqualified), money(st["nonqualified_gain"]))))
    if "excluded" in st and st["excluded"] != s.excluded:
        if st["excluded"] > s.after:
            out.append(Finding("depreciation-first", "error", "excluded %s is more than the gain left after depreciation %s: depreciation is never excluded" % (money(st["excluded"]), money(s.after))))
        elif st["excluded"] == s.wrong_order:
            out.append(Finding("nonqualified-use", "error", "excluded %s applies the dollar cap before the nonqualified-use ratio: expected %s" % (money(st["excluded"]), money(s.excluded))))
        else:
            out.append(Finding("nonqualified-use", "error", "excluded: expected %s, stated %s" % (money(s.excluded), money(st["excluded"]))))
    if "taxable" in st and st["taxable"] != s.taxable:
        out.append(Finding("nonqualified-use", "error", "taxable: expected %s, stated %s" % (money(s.taxable), money(st["taxable"]))))
    return out
