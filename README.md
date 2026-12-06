# home-sale-exclusion-check

Check made-up section 121 home-sale worksheets for ownership, use, and exclusion arithmetic.

[![Checks](https://github.com/bde-labs/home-sale-exclusion-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/home-sale-exclusion-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing. Pass a file on your machine.
uvx --from git+https://github.com/bde-labs/home-sale-exclusion-check home-sale-exclusion-check path/to/input

# Or install as a CLI command, then pass a local file
pipx install git+https://github.com/bde-labs/home-sale-exclusion-check
home-sale-exclusion-check path/to/input

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/home-sale-exclusion-check.git && cd home-sale-exclusion-check
python3 -B -m home_sale_exclusion_check samples/case.json
```

`uvx` and `pipx` do not ship the bundled samples. Pass a file that already exists on your machine. After you clone the repository, the bundled sample prints:

```
samples/case.json two-of-five info: A: owned 1827 days (60 months) and used 730 days (24 months) in the window from 2020-01-01; prior sale none within 2 years
samples/case.json two-of-five info: limit 250000.00 (full)
samples/case.json depreciation-first info: gain 320000.00, depreciation recognized first 20000.00, gain left to exclude 300000.00
samples/case.json nonqualified-use info: nonqualified use 731 of 1827 owned days, nonqualified gain 120032.84, excluded 179967.16, taxable 140032.84
files: 1, errors: 0, warnings: 0
```

An offline engineering checker and teaching aid for **made-up** home-sale worksheets under the section 121 exclusion. It is not tax advice and not a substitute for a tax professional. It uses only the Python 3 standard library, reads no network and writes no files.

## Use

    python3 -B -m home_sale_exclusion_check CASE [CASE ...]
    bash check

Each case is one JSON file (see `samples/case.json`). Money is a decimal string with at most 2 places; a float literal exits 2. Dates are `YYYY-MM-DD`. A period is `[start, end]` and counts the days from start up to, but not including, end, so a sale date is the first day after the last day owned.

Output is one line per finding, `<case> <check-id> <severity>: <message>`, then `files: N, errors: X, warnings: W`. Exit 0 with no `error`, 1 with at least one `error`, 2 for bad input or usage.

## Checks

- `two-of-five`: the owner passes the ownership test and the use test when each covers at least 730 days (or 24 full months) in the 5-year window. The window is the same calendar date five years before the sale (Feb 29 becomes Feb 28), counted from that date and ending at the sale. Ownership and use need not overlap. A prior section 121 sale within 2 years before the sale (from the same calendar date two years earlier up to the sale date) blocks the full limit. A joint filing gets 500,000.00 when either spouse owned, both used and neither sold within 2 years; otherwise the limit is the sum of each spouse's own limit with ownership tacked. A person who fails a test with a `partial_reason` other than `none` gets 250,000.00 times min(owned, used, time since the prior sale) divided by 730 days or 24 months, set by `measure`.
- `surviving-spouse`: 500,000.00 when the sale is no later than the second anniversary of the death, the joint tests were met just before the death, and the survivor had no prior section 121 exclusion within 2 years before the sale date. Otherwise the survivor's own limit is used, with the deceased spouse's periods tacked. A Feb 29 death gives a `warn` because the anniversary is ambiguous; this tool uses Feb 28.
- `depreciation-first`: gain is amount realized minus adjusted basis. Depreciation after 1997-05-06 (up to the gain) is recognized first and is never excluded.
- `nonqualified-use`: the ratio is the days after 2008-12-31 that the home was owned but not used, divided by all owned days (days before 2009 count only in the denominator). Days after the last use date inside the window do not count as nonuse, and neither do `official_duty` (at most 3650 days) and `temporary_absence` (at most 730 days) periods. The ratio applies to the gain left after depreciation, before the dollar cap. The check compares the stated figures with its own; a nonqualified gain that equals the whole-year fraction gets a `warn`, the dollar cap applied before the ratio is an `error`, and a maximum exclusion that is the figure for the other unit (days or months) is an `error`.

## Not modelled

Remarriage of a surviving spouse, section 121(d)(9) and (d)(10), the expatriate rule, like-kind exchange, MACRS amounts, state rules and any form output.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/home-sale-exclusion-check/issues) or start a [discussion](https://github.com/bde-labs/home-sale-exclusion-check/discussions). Run `bash check` from the repository root to verify all tests offline.
