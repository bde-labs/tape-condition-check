# tape-condition-check

Rebuild the consolidated high, low, last and volume from trade sale conditions and see exactly where a stated bar disagrees.

[![Checks](https://github.com/bde-labs/tape-condition-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/tape-condition-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/tape-condition-check tape-condition-check trades.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/tape-condition-check
tape-condition-check trades.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/tape-condition-check.git && cd tape-condition-check
python3 -B -m tape_condition_check samples/valid-utp.json
python3 -B -m tape_condition_check samples/fail.json
bash check
```

Output of `python3 -B -m tape_condition_check samples/fail.json` (exit code 1):

```text
samples/fail.json:TEST cond-slots error: trade 6 cond '   W': 'W' is not a CTS code (it is a UTP code)
samples/fail.json:TEST eligibility info: trade 2 cond '   I': no last (I); no high-low (I)
samples/fail.json:TEST eligibility info: trade 3 cond '   B': no last (B); no high-low (B)
samples/fail.json:TEST eligibility info: trade 4 cond '  Z ': no last (Z first-last)
samples/fail.json:TEST eligibility info: trade 5 cond '  L ': no last (L cts-note3)
samples/fail.json:TEST eligibility info: trade 6 cond '   W': no last (W); no high-low (W); no volume (W)
samples/fail.json:TEST last-notes error: trade 5 at 10.10 is the stated last, but L (cts-note3) stops it from setting the last
samples/fail.json:TEST bar error: last recomputed 10.00, stated 10.10
samples/fail.json:TEST bar info: cause=notes-ignored
samples/fail.json:TEST bar: high=10.10 low=9.50 last=10.00 volume=850
```

**Engineering demo on made-up trades.** This repository holds no real tape data, and the tool never downloads anything. It reads small JSON files of invented trades, rebuilds the consolidated high, low, last and volume from the published sale-condition update tables, and says where a stated bar disagrees. The symbol is `TEST` and the participant letters are illustrative. It gives no price view, no signal and no trading or investment advice. The two tape specifications govern; this tool is a restatement and can be wrong.

## Usage

```
python3 -B -m tape_condition_check FILE.json...
```

Each file is one JSON object:

```
{"tape": "A" | "B" | "C", "symbol": "TEST", "listing_participant": "N",
 "end_of_last_sale_eligibility": "16:00:10",
 "trades": [{"time": "09:30:00", "report_time": "09:30:00", "price": "10.00",
             "size": 100, "cond": "@   ", "participant": "N"}],
 "stated": {"high": "10.00", "low": "10.00", "last": "10.00", "volume": 100}}
```

Tapes `A` and `B` use the CTS table. Tape `C` uses the UTP table. `cond` is the four-character sale condition, one code per slot, padded with spaces. Prices are decimal strings and sizes are integers. `report_time` is optional and defaults to `time`. Any key in `stated` may be left out, and only the keys present are compared. Trades are read in file order.

## Output and exit codes

Each finding is one line: `<file>:<symbol> <check> <severity>: <message>`. The last line for each file is the rebuilt bar: `<file>:<symbol> bar: high=H low=L last=X volume=V`. A `-` means that no trade could set that price.

- Exit 0: no `error`.
- Exit 1: at least one `error`.
- Exit 2: some file could not be used. This covers a missing file, bytes that are not UTF-8, invalid JSON, a duplicate key, any JSON float, `NaN`, a missing or unknown key, or a value outside the allowed form. Each such file gets one line on stderr.

## The checks

- `cond-slots`: each code must be in its own slot. The checker reports a code in the wrong slot, a code that only the other tape defines, a letter that neither tape defines, and a blank first slot on UTP. It reports a code with a TBD or reserved rule (`N` and `8` on both tapes, `E` on UTP) as an error. An `@` in slot 1 of a CTS file is a warning, because CTS replaced `@` with a space for a regular sale.
- `eligibility`: one `info` line for each trade that does not update last, high-low and volume. The line names the code or the note that stopped it. With several codes, any "no" wins. A TBD rule or an undefined letter counts as "no".
- `last-notes`: some codes may set the last only in limited cases.
  - `P`, `Z`, `4`, and `G` on UTP: only if no earlier trade set the last.
  - `L` on CTS: only if it is the first last, or comes from the participant of the current last, or from the listing participant.
  - `L` on UTP: only if `report_time` is strictly before `end_of_last_sale_eligibility`.

  The checker reports an error when the stated last is the price of a trade that one of these rules blocked.
- `bar`: compares each stated value with the rebuilt one. If any value differs, the checker prints the first of these causes that reproduces every stated value: `all-prints` (no filtering), `other-tape-table` (the other tape's rows for the same letters), `notes-ignored` (the last-price rules skipped), `volume-eligible-only` (volume summed only over trades that set the last). If none reproduces them, it prints `none`.

The tables are in `tape_condition_check/tables.json`, dated 2026-12-01, with the source section for each row.

## Limits

- The checker uses strictly before for the UTP cutoff. Whether a report at exactly the cutoff instant counts is not settled.
- It does not model these CTS combination rules: `U` with a Category 2 code, and `L`, `O`, `P` and `Z` together.
- It does not model the UTP 611-exempt flag combinations.
- It covers no open price, no participant or market-center values, no quotes, and no cancels or corrections.
- It does not check whether a vendor feed reuses these letters with the same meaning.

## Run the tests

```
bash check
```

`check` runs the unit tests and the tool on the committed samples. It needs only the Python 3.10 or later standard library, uses no network and writes no files.

## Sources

- CTS Multicast Output Binary Specification, version 2.11b, January 29, 2026: Field Descriptions, Sale Condition (update table, Notes 2 to 4, multiple-condition rules, four-category table).
- UTP Data Feed Services Specification, version 4.1, September 2026: sections 3.14.1 to 3.14.5.

## Contributing

Bug reports, new made-up samples and rule fixes are welcome. Open an issue at https://github.com/bde-labs/tape-condition-check/issues or start a thread at https://github.com/bde-labs/tape-condition-check/discussions. Run `bash check` before you send a pull request.
