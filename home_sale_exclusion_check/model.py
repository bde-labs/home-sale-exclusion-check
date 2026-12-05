import json
from datetime import date
from typing import Any, Dict, List, NamedTuple, Optional

from .dates import Interval

MAX_BYTES = 1000000
FILINGS = ("single", "joint", "surviving_spouse")
REASONS = ("none", "employment", "health", "unforeseen")
MEASURES = ("days", "months")
KINDS = ("official_duty", "temporary_absence")
STATED_KEYS = ("gain", "recapture", "nonqualified_gain", "max_exclusion", "excluded", "taxable")
DIGITS = "0123456789"


class InputError(Exception):
    pass


class Finding(NamedTuple):
    check: str
    severity: str
    message: str

    def line(self, name: str) -> str:
        return "%s %s %s: %s" % (name, self.check, self.severity, self.message)


class Person(NamedTuple):
    pid: str
    ownership: List[Interval]
    use: List[Interval]
    prior: Optional[date]
    death: Optional[date]


class Absence(NamedTuple):
    start: date
    end: date
    kind: str


class Case(NamedTuple):
    filing: str
    sale: date
    realized: int
    basis: int
    depreciation: int
    owners: List[Person]
    exceptions: List[Absence]
    reason: str
    measure: str
    stated: Dict[str, int]


def _no_float(text: str) -> Any:
    raise InputError("a float literal is not allowed; use a decimal string")


def _no_const(text: str) -> Any:
    raise InputError("invalid JSON constant " + text)


def parse_bytes(data: bytes) -> Any:
    if len(data) > MAX_BYTES:
        raise InputError("file is larger than 1000000 bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("not valid UTF-8")
    try:
        return json.loads(text, parse_float=_no_float, parse_constant=_no_const)
    except ValueError:
        raise InputError("invalid JSON")
    except RecursionError:
        raise InputError("invalid JSON")


def keys(obj: Any, names: List[str], where: str, optional: Optional[List[str]] = None) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        raise InputError(where + " must be an object")
    allowed = set(names) | set(optional or [])
    for k in obj:
        if k not in allowed:
            raise InputError(where + ": unknown key " + str(k))
    for k in names:
        if k not in obj:
            raise InputError(where + ": missing key " + k)
    return obj


def cents(v: Any, where: str, signed: bool = False) -> int:
    """A decimal string with at most 2 places, returned as whole cents."""
    if not isinstance(v, str) or not v:
        raise InputError(where + " must be a decimal string")
    neg = signed and v.startswith("-")
    raw = v[1:] if neg else v
    if not raw or len(raw) > 16:
        raise InputError(where + " must be a decimal string")
    parts = raw.split(".")
    if len(parts) > 2 or not all(p and all(c in DIGITS for c in p) for p in parts):
        raise InputError(where + " must be a decimal string")
    frac = parts[1] if len(parts) == 2 else ""
    if len(frac) > 2:
        raise InputError(where + " has more than 2 decimal places")
    value = int(parts[0]) * 100 + int((frac + "00")[:2])
    return -value if neg else value


def day(v: Any, where: str) -> date:
    if not isinstance(v, str) or len(v) != 10 or v[4] != "-" or v[7] != "-":
        raise InputError(where + " must be a date YYYY-MM-DD")
    try:
        d = date(int(v[0:4]), int(v[5:7]), int(v[8:10]))
    except ValueError:
        raise InputError(where + " must be a real date YYYY-MM-DD")
    if d.year < 1950 or d.year > 2040:
        raise InputError(where + " must be between 1950 and 2040")
    return d


def intervals(raw: Any, where: str, last: date) -> List[Interval]:
    if not isinstance(raw, list) or len(raw) > 40:
        raise InputError(where + " must be a list of at most 40 periods")
    out: List[Interval] = []
    for i, p in enumerate(raw):
        w = "%s[%d]" % (where, i)
        if not isinstance(p, list) or len(p) != 2:
            raise InputError(w + " must be [start, end]")
        s, e = day(p[0], w + " start"), day(p[1], w + " end")
        if s >= e:
            raise InputError(w + " must start before it ends")
        if e > last:
            raise InputError(w + " must not end after " + last.isoformat())
        out.append((s, e))
    return out


def load_person(raw: Any, n: int, sale: date) -> Person:
    w = "owners[%d]" % n
    o = keys(raw, ["id", "ownership", "use"], w, ["prior_121_sale_date", "date_of_death"])
    pid = o["id"]
    if not isinstance(pid, str) or not 1 <= len(pid) <= 20 or not all(33 <= ord(c) < 127 for c in pid):
        raise InputError(w + ".id must be 1 to 20 printable characters without spaces")
    prior = None if o.get("prior_121_sale_date") is None else day(o["prior_121_sale_date"], w + ".prior_121_sale_date")
    if prior is not None and prior > sale:
        raise InputError(w + ".prior_121_sale_date must not be after sale_date")
    death = None if o.get("date_of_death") is None else day(o["date_of_death"], w + ".date_of_death")
    if death is not None and death > sale:
        raise InputError(w + ".date_of_death must not be after sale_date")
    last = sale if death is None else death
    return Person(pid, intervals(o["ownership"], w + ".ownership", last), intervals(o["use"], w + ".use", last), prior, death)


def load_exception(raw: Any, n: int, sale: date) -> Absence:
    w = "nonuse_exceptions[%d]" % n
    o = keys(raw, ["start", "end", "kind"], w)
    if o["kind"] not in KINDS:
        raise InputError(w + ".kind must be one of " + ", ".join(KINDS))
    s, e = day(o["start"], w + ".start"), day(o["end"], w + ".end")
    if s >= e or e > sale:
        raise InputError(w + " must start before it ends and not end after sale_date")
    return Absence(s, e, o["kind"])


def load_case(data: bytes) -> Case:
    r = keys(parse_bytes(data), ["filing", "sale_date", "amount_realized", "adjusted_basis", "depreciation_after_1997_05_06", "owners", "nonuse_exceptions",
                                 "partial_reason", "measure", "stated"], "case")
    if r["filing"] not in FILINGS or r["partial_reason"] not in REASONS or r["measure"] not in MEASURES:
        raise InputError("filing, partial_reason or measure has a value that is not allowed")
    sale = day(r["sale_date"], "sale_date")
    owners_raw, exc_raw = r["owners"], r["nonuse_exceptions"]
    if not isinstance(owners_raw, list) or not isinstance(exc_raw, list) or len(exc_raw) > 20:
        raise InputError("owners and nonuse_exceptions must be lists (at most 20 exceptions)")
    want = 1 if r["filing"] == "single" else 2
    if len(owners_raw) != want:
        raise InputError("filing %s needs exactly %d owners" % (r["filing"], want))
    owners = [load_person(x, i, sale) for i, x in enumerate(owners_raw)]
    if len(set(p.pid for p in owners)) != len(owners):
        raise InputError("owner ids must be different")
    deaths = sum(p.death is not None for p in owners)
    if deaths != (1 if r["filing"] == "surviving_spouse" else 0):
        raise InputError("exactly one owner needs date_of_death for surviving_spouse and none for other filings")
    st = keys(r["stated"], [], "stated", list(STATED_KEYS))
    stated = {k: cents(v, "stated " + k, signed=(k == "gain")) for k, v in st.items()}
    return Case(r["filing"], sale, cents(r["amount_realized"], "amount_realized"), cents(r["adjusted_basis"], "adjusted_basis"),
                cents(r["depreciation_after_1997_05_06"], "depreciation_after_1997_05_06"), owners,
                [load_exception(x, i, sale) for i, x in enumerate(exc_raw)], r["partial_reason"], r["measure"], stated)
