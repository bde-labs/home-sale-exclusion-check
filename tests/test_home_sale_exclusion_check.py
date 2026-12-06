import contextlib
import copy
import io
import json
import os
import unittest
from typing import Any, Dict, List, Tuple

from home_sale_exclusion_check.checks import evaluate
from home_sale_exclusion_check.cli import main
from home_sale_exclusion_check.gain import Split, split
from home_sale_exclusion_check.limits import Limit, compute
from home_sale_exclusion_check.model import Case, InputError, load_case

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def path(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


def person(pid: str, own: List[List[str]], use: List[List[str]], **kw: str) -> Dict[str, Any]:
    d: Dict[str, Any] = {"id": pid, "ownership": own, "use": use}
    d.update(kw)
    return d


def cs(**kw: Any) -> Dict[str, Any]:
    d: Dict[str, Any] = {"filing": "single", "sale_date": "2025-01-01", "amount_realized": "700000.00", "adjusted_basis": "380000.00",
                         "depreciation_after_1997_05_06": "20000.00", "owners": [person("A", [["2020-01-01", "2025-01-01"]], [["2022-01-01", "2024-01-01"]])],
                         "nonuse_exceptions": [], "partial_reason": "none", "measure": "days", "stated": {}}
    d.update(kw)
    return d


def build(o: Dict[str, Any]) -> Case:
    return load_case(json.dumps(o).encode("utf-8"))


def calc(o: Dict[str, Any]) -> Tuple[Limit, Split]:
    c = build(o)
    lim = compute(c)
    return lim, split(c, lim.amount)


def lines(o: Dict[str, Any]) -> List[str]:
    return [f.line("x") for f in evaluate(build(o))]


def has(out: List[str], text: str) -> bool:
    return any(text in x for x in out)


def run_cli(args: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


def solo(own: str, use: str, end: str) -> List[Dict[str, Any]]:
    return [person("A", [[own, end]], [[use, end]])]


class HomeSaleTests(unittest.TestCase):
    def test_pub523_finley_days_120032_84(self) -> None:
        lim, s = calc(cs())
        self.assertEqual((s.gain, s.recapture, s.after, s.owned, s.nonuse), (32000000, 2000000, 30000000, 1827, 731))
        self.assertEqual((s.nonqualified, s.excluded, s.taxable, s.by_years), (12003284, 17996716, 14003284, 12000000))
        self.assertEqual((lim.amount, lim.kind), (25000000, "single"))
        self.assertFalse(has(lines(cs(stated={"nonqualified_gain": "120032.84"})), " warn: "))
        out = lines(cs(stated={"nonqualified_gain": "120000.00"}))
        self.assertTrue(has(out, "nonqualified-use warn: nonqualified_gain 120000.00 counts whole years; the worksheet counts days: expected 120032.84"))
        self.assertFalse(has(out, " error: "))

    def test_pub523_taylor_post_moveout_rental_not_nqu(self) -> None:
        o = cs(sale_date="2024-12-01", amount_realized="600000.00", adjusted_basis="373000.00", depreciation_after_1997_05_06="27000.00",
               owners=[person("A", [["2020-01-01", "2024-12-01"]], [["2020-01-01", "2023-01-01"]])],
               stated={"gain": "227000.00", "recapture": "27000.00", "nonqualified_gain": "0.00", "excluded": "200000.00", "taxable": "27000.00"})
        _, s = calc(o)
        self.assertEqual((s.nonuse, s.nonqualified, s.excluded, s.recapture), (0, 0, 20000000, 2700000))
        self.assertEqual([x for x in lines(o) if " info: " not in x], [])

    def test_reg_121_1_d_example_26000(self) -> None:
        o = cs(sale_date="2020-06-01", amount_realized="140000.00", adjusted_basis="100000.00", depreciation_after_1997_05_06="14000.00",
               owners=solo("2015-01-01", "2015-01-01", "2020-06-01"), stated={"gain": "40000.00", "recapture": "14000.00", "excluded": "26000.00", "taxable": "14000.00"})
        _, s = calc(o)
        self.assertEqual((s.gain, s.recapture, s.after, s.excluded, s.taxable), (4000000, 1400000, 2600000, 2600000, 1400000))
        self.assertEqual([x for x in lines(o) if " info: " not in x], [])
        out = lines(dict(o, stated={"excluded": "40000.00"}))
        self.assertTrue(has(out, "depreciation-first error: excluded 40000.00 is more than the gain left after depreciation 26000.00: depreciation is never excluded"))

    def test_reg_121_3_g_ex2_375000(self) -> None:
        o = cs(filing="joint", sale_date="2000-01-15", amount_realized="800000.00", adjusted_basis="300000.00", depreciation_after_1997_05_06="0.00",
               partial_reason="employment", owners=[person("H", [["1996-01-01", "2000-01-15"]], [["1996-01-01", "2000-01-15"]]), person("W", [], [["1999-01-15", "2000-01-15"]])],
               stated={"max_exclusion": "375000.00", "excluded": "375000.00", "taxable": "125000.00"})
        lim, s = calc(o)
        self.assertEqual((lim.amount, lim.kind, lim.partial, s.excluded, s.taxable), (37500000, "sum", True, 37500000, 12500000))
        out = lines(o)
        self.assertTrue(has(out, "W: owned 1475 days (48 months) and used 365 days (12 months)"))
        self.assertTrue(has(out, "own limit 125000.00 (partial)"))
        self.assertEqual([x for x in out if " info: " not in x], [])

    def test_pre_2009_rental_denominator_only(self) -> None:
        use = [["2000-01-02", "2005-01-01"], ["2009-01-01", "2010-01-01"], ["2011-07-01", "2020-01-01"]]
        o = cs(sale_date="2020-01-01", amount_realized="482000.00", adjusted_basis="0.00", depreciation_after_1997_05_06="0.00",
               owners=[person("A", [["2000-01-02", "2020-01-01"]], use)], stated={"nonqualified_gain": "36031.22"})
        _, s = calc(o)
        self.assertEqual((s.owned, s.nonuse, s.nonqualified), (7304, 546, 3603122))
        self.assertFalse(has(lines(o), " error: "))
        self.assertTrue(has(lines(dict(o, stated={"nonqualified_gain": "36031.23"})), "nonqualified_gain: expected 36031.22, stated 36031.23"))

    def test_post_use_exemption_requires_use_inside_five_year_window(self) -> None:
        alive = person("S", [["2018-06-01", "2025-06-01"]], [["2018-06-01", "2020-05-31"]])
        dead = person("D", [["2018-06-01", "2023-06-01"]], [["2018-06-01", "2020-05-31"]], date_of_death="2023-06-01")
        o = cs(filing="surviving_spouse", sale_date="2025-06-01", amount_realized="500000.00", adjusted_basis="0.00",
               depreciation_after_1997_05_06="0.00", owners=[alive, dead])
        lim, s = calc(o)
        self.assertEqual((lim.amount, lim.kind), (50000000, "survivor"))
        self.assertEqual((s.owned, s.nonuse, s.nonqualified, s.excluded, s.taxable), (2557, 1827, 35725460, 14274540, 35725460))
        # Use ending right on the 5-year window start (half-open) has 0 days in window, so post-use days are not exempt.
        at_edge = cs(sale_date="2025-06-01", amount_realized="500000.00", adjusted_basis="0.00", depreciation_after_1997_05_06="0.00",
                     owners=[person("A", [["2018-06-01", "2025-06-01"]], [["2018-06-01", "2020-06-01"]])])
        self.assertEqual(calc(at_edge)[1].nonuse, 1826)
        # Use whose last day is the first day of the 5-year window (2020-06-01) is inside [2020-06-01, 2025-06-01), so post-use days are exempt.
        on_boundary = cs(sale_date="2025-06-01", amount_realized="500000.00", adjusted_basis="0.00", depreciation_after_1997_05_06="0.00",
                         owners=[person("A", [["2018-06-01", "2025-06-01"]], [["2018-06-01", "2020-06-02"]])])
        self.assertEqual(calc(on_boundary)[1].nonuse, 0)
        # Surviving-spouse case with last day of use on the first day of the 5-year window exempts post-use rental days.
        surv_boundary = cs(
            filing="surviving_spouse", sale_date="2025-06-01", amount_realized="500000.00", adjusted_basis="0.00",
            depreciation_after_1997_05_06="0.00",
            owners=[
                person("S", [["2018-06-01", "2025-06-01"]], [["2018-06-01", "2020-06-02"]]),
                person("D", [["2018-06-01", "2023-06-01"]], [["2018-06-01", "2020-06-02"]], date_of_death="2023-06-01"),
            ],
        )
        lim_b, s_b = calc(surv_boundary)
        self.assertEqual((lim_b.amount, lim_b.kind), (50000000, "survivor"))
        self.assertEqual((s_b.owned, s_b.nonuse, s_b.nonqualified, s_b.excluded, s_b.taxable), (2557, 0, 0, 50000000, 0))
        # Use on a day strictly after the 5-year boundary day also exempts the remaining post-use days.
        in_window = cs(sale_date="2025-06-01", amount_realized="500000.00", adjusted_basis="0.00", depreciation_after_1997_05_06="0.00",
                       owners=[person("A", [["2018-06-01", "2025-06-01"]], [["2018-06-01", "2020-06-03"]])])
        self.assertEqual(calc(in_window)[1].nonuse, 0)

    def test_exactly_730_days_passes(self) -> None:
        o = cs(owners=solo("2023-01-02", "2023-01-02", "2025-01-01"), depreciation_after_1997_05_06="0.00")
        lim, _ = calc(o)
        self.assertEqual((lim.amount, lim.kind), (25000000, "single"))
        self.assertTrue(has(lines(o), "owned 730 days (23 months) and used 730 days (23 months)"))
        lim2, s2 = calc(dict(o, owners=solo("2023-01-03", "2023-01-02", "2025-01-01")))
        self.assertEqual((lim2.amount, s2.excluded), (0, 0))
        lim3, _ = calc(dict(o, owners=solo("2023-01-02", "2023-01-03", "2025-01-01")))
        self.assertEqual(lim3.amount, 0)

    def test_partial_days_vs_months(self) -> None:
        o = cs(sale_date="2023-12-18", amount_realized="400000.00", adjusted_basis="200000.00", depreciation_after_1997_05_06="0.00",
               partial_reason="employment", owners=solo("2023-01-01", "2023-01-01", "2023-12-18"))
        days, months = calc(o)[0], calc(dict(o, measure="months"))[0]
        self.assertEqual((days.amount, days.other, days.partial), (12020548, 11458333, True))
        self.assertEqual((months.amount, months.other), (11458333, 12020548))
        self.assertFalse(has(lines(dict(o, stated={"max_exclusion": "120205.48"})), " error: "))
        self.assertFalse(has(lines(dict(o, measure="months", stated={"max_exclusion": "114583.33"})), " error: "))
        out = lines(dict(o, stated={"max_exclusion": "114583.33"}))
        self.assertTrue(has(out, "nonqualified-use error: max_exclusion mixes units: stated 114583.33 is the months figure but measure is days (expected 120205.48)"))
        self.assertTrue(has(lines(dict(o, stated={"max_exclusion": "100000.00"})), "nonqualified-use error: max_exclusion: expected 120205.48, stated 100000.00"))

    def test_joint_one_spouse_prior_sale_sum_of_limits(self) -> None:
        both = [["2015-01-01", "2025-06-01"]]
        o = cs(filing="joint", sale_date="2025-06-01", amount_realized="900000.00", adjusted_basis="200000.00", depreciation_after_1997_05_06="0.00",
               owners=[person("A", both, both), person("B", both, both, prior_121_sale_date="2024-06-01")])
        lim, s = calc(o)
        self.assertEqual((lim.amount, lim.kind, s.excluded), (25000000, "sum", 25000000))
        self.assertTrue(has(lines(o), "B: owned 1826 days (60 months) and used 1826 days (60 months) in the window from 2020-06-01; prior sale 2024-06-01; own limit 0.00 (none)"))
        lim2, _ = calc(dict(o, partial_reason="employment"))
        self.assertEqual(lim2.amount, 37500000)
        clean = copy.deepcopy(o)
        del clean["owners"][1]["prior_121_sale_date"]
        lim3, _ = calc(clean)
        self.assertEqual((lim3.amount, lim3.kind), (50000000, "joint"))
        self.assertTrue(has(lines(dict(o, stated={"max_exclusion": "500000.00"})), "two-of-five error: max_exclusion: expected 250000.00, stated 500000.00"))

    def test_surviving_spouse_two_year_window(self) -> None:
        alive = person("S", [["2015-01-01", "2025-06-01"]], [["2015-01-01", "2025-06-01"]])
        dead = person("D", [["2015-01-01", "2023-06-01"]], [["2015-01-01", "2023-06-01"]], date_of_death="2023-06-01")
        o = cs(filing="surviving_spouse", sale_date="2025-06-01", amount_realized="900000.00", adjusted_basis="200000.00", depreciation_after_1997_05_06="0.00", owners=[alive, dead])
        lim, s = calc(o)
        self.assertEqual((lim.amount, lim.kind, s.excluded), (50000000, "survivor", 50000000))
        self.assertTrue(has(lines(o), "surviving-spouse info: death 2023-06-01; sale inside the 2-year window; joint tests just before death met"))
        late = dict(o, sale_date="2025-06-02", owners=[person("S", [["2015-01-01", "2025-06-02"]], [["2015-01-01", "2025-06-02"]]), dead])
        lim2, _ = calc(late)
        self.assertEqual((lim2.amount, lim2.kind), (25000000, "single"))
        self.assertTrue(has(lines(late), "sale outside the 2-year window"))
        leap = person("D", [["2015-01-01", "2024-02-29"]], [["2015-01-01", "2024-02-29"]], date_of_death="2024-02-29")
        feb = dict(o, sale_date="2026-02-28", owners=[person("S", [["2015-01-01", "2026-02-28"]], [["2015-01-01", "2026-02-28"]]), leap])
        self.assertEqual(calc(feb)[0].amount, 50000000)
        self.assertTrue(has(lines(feb), "surviving-spouse warn: the date of death is Feb 29; the second anniversary is taken as Feb 28"))

    def test_surviving_spouse_post_death_prior_exclusion_blocks_500k(self) -> None:
        alive = person("S", [["2015-01-01", "2025-01-01"]], [["2015-01-01", "2025-01-01"]], prior_121_sale_date="2024-01-01")
        dead = person("D", [["2015-01-01", "2023-06-01"]], [["2015-01-01", "2023-06-01"]], date_of_death="2023-06-01")
        o = cs(filing="surviving_spouse", sale_date="2025-01-01", amount_realized="900000.00", adjusted_basis="200000.00",
               depreciation_after_1997_05_06="0.00", owners=[alive, dead], stated={"max_exclusion": "500000.00"})
        lim, _ = calc(o)
        self.assertEqual((lim.amount, lim.kind, lim.partial), (0, "single", False))
        out = lines(o)
        self.assertTrue(has(out, "surviving-spouse info: S: prior sale 2024-01-01 is within 2 years of sale_date 2025-01-01"))
        self.assertTrue(has(out, "surviving-spouse error: max_exclusion: expected 0.00, stated 500000.00"))
        lim_partial, _ = calc(dict(o, partial_reason="employment", stated={}))
        self.assertEqual((lim_partial.kind, lim_partial.partial), ("single", True))
        self.assertGreater(lim_partial.amount, 0)
        self.assertLess(lim_partial.amount, 25000000)

    def test_loss_worksheet_allows_negative_stated_gain(self) -> None:
        o = cs(amount_realized="300000.00", adjusted_basis="380000.00", depreciation_after_1997_05_06="0.00",
               stated={"gain": "-80000.00", "recapture": "0.00", "nonqualified_gain": "0.00", "excluded": "0.00", "taxable": "0.00"})
        _, s = calc(o)
        self.assertEqual((s.gain, s.recapture, s.excluded, s.taxable), (-8000000, 0, 0, 0))
        self.assertEqual([x for x in lines(o) if " info: " not in x], [])
        wrong = lines(dict(o, stated={"gain": "-50000.05"}))
        self.assertTrue(has(wrong, "depreciation-first error: gain: expected -80000.00, stated -50000.05"))
        for bad_stated in ({"taxable": "-1.00"}, {"excluded": "-1.00"}, {"recapture": "-1.00"}):
            with self.assertRaises(InputError):
                build(dict(o, stated=bad_stated))

    def test_cap_applied_before_ratio_flagged(self) -> None:
        o = cs(amount_realized="1000000.00", adjusted_basis="400000.00", depreciation_after_1997_05_06="0.00",
               owners=[person("A", [["2015-01-01", "2025-01-01"]], [["2020-01-01", "2025-01-01"]])])
        _, s = calc(o)
        self.assertEqual((s.nonuse, s.owned, s.nonqualified, s.excluded, s.wrong_order), (1826, 3653, 29991788, 25000000, 12503422))
        self.assertFalse(has(lines(dict(o, stated={"excluded": "250000.00"})), " error: "))
        out = lines(dict(o, stated={"excluded": "125034.22"}))
        self.assertTrue(has(out, "nonqualified-use error: excluded 125034.22 applies the dollar cap before the nonqualified-use ratio: expected 250000.00"))

    def test_float_input_exit_2(self) -> None:
        code, out, err = run_cli([path("float.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "error: " + path("float.json") + ": a float literal is not allowed; use a decimal string" + chr(10))
        self.assertEqual(run_cli([])[0], 2)
        self.assertEqual(run_cli(["--bogus"])[2], "error: expected one or more case files" + chr(10))
        bad = cs(filing="joint")
        with self.assertRaises(InputError):
            build(bad)

    def test_cli_clean_sample_exit_0(self) -> None:
        code, out, err = run_cli([path("case.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith("files: 1, errors: 0, warnings: 0" + chr(10)))
        self.assertTrue(all(32 <= ord(ch) < 127 or ch == chr(10) for ch in out))

    def test_cli_bad_sample_exit_1(self) -> None:
        code, out, err = run_cli([path("bad_case.json")])
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(out.endswith("files: 1, errors: 3, warnings: 1" + chr(10)))
        self.assertTrue(has(out.split(chr(10)), "depreciation-first error: recapture: expected 20000.00, stated 0.00"))


if __name__ == "__main__":
    unittest.main()
