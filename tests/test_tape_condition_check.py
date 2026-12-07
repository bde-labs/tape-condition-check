"""Closed test list for tape-condition-check. Reads committed samples or builds data in memory; writes no files."""
import contextlib
import io
import json
import os
import unittest
from decimal import Decimal

from tape_condition_check.checks import Bar, evaluate
from tape_condition_check.cli import main
from tape_condition_check.loader import InputError, load

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def trade(time, price, size, cond, participant="Q", **extra):
    out = {"time": time, "price": price, "size": size, "cond": cond, "participant": participant}
    out.update(extra)
    return out


def doc(tape, trades, stated, listing="N", cutoff="16:00:10"):
    return {"tape": tape, "symbol": "TEST", "listing_participant": listing,
            "end_of_last_sale_eligibility": cutoff, "trades": trades, "stated": stated}


def run(d):
    return evaluate(load(json.dumps(d).encode("utf-8")))


def dec(text):
    return None if text is None else Decimal(text)


def bar(high, low, last, volume):
    return Bar(dec(high), dec(low), dec(last), volume)


UTP_TRADES = [
    trade("09:30:00", "10.00", 100, "@   "), trade("09:31:00", "12.00", 50, "@  I"),
    trade("09:32:00", "9.00", 300, "@  W"), trade("09:33:00", "11.00", 400, "@  B"),
    trade("15:00:00", "8.00", 100, "@ Z "), trade("16:00:05", "10.20", 100, "@ L "),
    trade("16:00:20", "10.40", 100, "@ L "),
]
UTP_INFO = [
    ("eligibility", "info", "trade 2 cond '@  I': no last (I); no high-low (I)"),
    ("eligibility", "info", "trade 3 cond '@  W': no last (W); no high-low (W)"),
    ("eligibility", "info", "trade 5 cond '@ Z ': no last (Z first-last)"),
    ("eligibility", "info", "trade 7 cond '@ L ': no last (L utp-cutoff)"),
]
UTP_BAR = bar("11.00", "8.00", "10.20", 1150)

CTS_TRADES = [
    trade("09:30:00", "10.00", 100, "    ", "N"), trade("09:31:00", "12.00", 50, "   I", "N"),
    trade("09:33:00", "11.00", 400, "   B", "P"), trade("10:00:00", "9.50", 200, "  Z ", "P"),
    trade("10:30:00", "10.10", 100, "  L ", "P"), trade("10:31:00", "10.30", 100, "  L ", "N"),
    trade("11:00:00", "10.60", 100, " F  ", "Q"),
]
CTS_INFO_4 = [
    ("eligibility", "info", "trade 2 cond '   I': no last (I); no high-low (I)"),
    ("eligibility", "info", "trade 3 cond '   B': no last (B); no high-low (B)"),
    ("eligibility", "info", "trade 4 cond '  Z ': no last (Z first-last)"),
]
CTS_INFO_5 = CTS_INFO_4 + [("eligibility", "info", "trade 5 cond '  L ': no last (L cts-note3)")]


def valid_doc():
    return doc("A", [trade("09:30:00", "10.00", 100, "    ")], {})


class LoadTests(unittest.TestCase):
    def bad(self, data):
        with self.assertRaises(InputError):
            load(data)

    def bad_doc(self, d):
        self.bad(json.dumps(d).encode("utf-8"))

    def test_load_invalid_json(self):
        self.bad(b'{"tape": "A",')

    def test_load_not_utf8(self):
        self.bad(b'{"tape": "\xff"}')

    def test_load_duplicate_key(self):
        self.bad(json.dumps(valid_doc()).replace('"tape": "A"', '"tape": "A", "tape": "A"').encode())

    def test_load_float_price(self):
        self.bad(json.dumps(valid_doc()).replace('"10.00"', '10.00').encode())

    def test_load_nan(self):
        self.bad(json.dumps(valid_doc()).replace('"size": 100', '"size": NaN').encode())

    def test_load_huge_integer(self):
        self.bad(json.dumps(valid_doc()).replace('"size": 100', '"size": ' + "1" * 5000).encode())

    def test_load_deep_nesting(self):
        self.bad(b"[" * 100000 + b"]" * 100000)

    def test_load_top_level_not_object(self):
        self.bad(b"[]")

    def test_load_missing_key(self):
        for key in ("tape", "symbol", "listing_participant", "end_of_last_sale_eligibility", "trades", "stated"):
            with self.subTest(key=key):
                d = valid_doc()
                del d[key]
                self.bad_doc(d)

    def test_load_unknown_top_key(self):
        d = valid_doc()
        d["open"] = "10.00"
        self.bad_doc(d)

    def test_load_unknown_tape(self):
        for tape in ("D", "a", 1, None):
            with self.subTest(tape=tape):
                d = valid_doc()
                d["tape"] = tape
                self.bad_doc(d)

    def test_load_bad_symbol(self):
        for symbol in ("", "test", "1ABC", "ABCDEFGHIJKL"):
            with self.subTest(symbol=symbol):
                d = valid_doc()
                d["symbol"] = symbol
                self.bad_doc(d)

    def test_load_bad_listing_participant(self):
        for value in ("", "n", "NN", 1):
            with self.subTest(value=value):
                d = valid_doc()
                d["listing_participant"] = value
                self.bad_doc(d)

    def test_load_bad_cutoff(self):
        for value in ("24:00:00", "16:00", "16:60:00", "4:00:10"):
            with self.subTest(value=value):
                d = valid_doc()
                d["end_of_last_sale_eligibility"] = value
                self.bad_doc(d)

    def test_load_trades_not_list(self):
        d = valid_doc()
        d["trades"] = {}
        self.bad_doc(d)

    def test_load_trade_not_object(self):
        d = valid_doc()
        d["trades"] = ["09:30:00"]
        self.bad_doc(d)

    def test_load_trade_missing_key(self):
        for key in ("time", "price", "size", "cond", "participant"):
            with self.subTest(key=key):
                d = valid_doc()
                del d["trades"][0][key]
                self.bad_doc(d)

    def test_load_trade_unknown_key(self):
        d = valid_doc()
        d["trades"][0]["exchange"] = "N"
        self.bad_doc(d)

    def test_load_bad_time(self):
        for value in ("9:30:00", "24:00:00", "09:30", "09:30:00.1", "٠٩:30:00"):
            with self.subTest(value=value):
                d = valid_doc()
                d["trades"][0]["time"] = value
                self.bad_doc(d)

    def test_load_bad_report_time(self):
        d = valid_doc()
        d["trades"][0]["report_time"] = "16:00:10.5"
        self.bad_doc(d)

    def test_load_bad_price(self):
        for value in ("0", "0.00", "-1", "1e3", "10.0000001", "010.00", "10.", "10.0٥", 10, None):
            with self.subTest(value=value):
                d = valid_doc()
                d["trades"][0]["price"] = value
                self.bad_doc(d)

    def test_load_bad_size(self):
        for value in (-1, True, "100", 10 ** 13, None):
            with self.subTest(value=value):
                d = valid_doc()
                d["trades"][0]["size"] = value
                self.bad_doc(d)

    def test_load_bad_cond(self):
        for value in ("@  ", "@    ", "@  a", "@\t  ", "@  É", 4):
            with self.subTest(value=value):
                d = valid_doc()
                d["trades"][0]["cond"] = value
                self.bad_doc(d)

    def test_load_bad_participant(self):
        for value in ("n", "NN", "", "1"):
            with self.subTest(value=value):
                d = valid_doc()
                d["trades"][0]["participant"] = value
                self.bad_doc(d)

    def test_load_stated_not_object(self):
        d = valid_doc()
        d["stated"] = []
        self.bad_doc(d)

    def test_load_stated_unknown_key(self):
        d = valid_doc()
        d["stated"] = {"open": "10.00"}
        self.bad_doc(d)

    def test_load_stated_bad_values(self):
        for stated in ({"high": "-1"}, {"low": 10}, {"last": "abc"}, {"volume": -1}, {"volume": "100"}):
            with self.subTest(stated=stated):
                d = valid_doc()
                d["stated"] = stated
                self.bad_doc(d)

    def test_load_size_zero_and_report_time_default(self):
        d = doc("C", [trade("16:00:09", "10.00", 0, "@ L "), trade("16:00:09", "10.10", 0, "@ L ", report_time="16:00:10")], {})
        findings, result = run(d)
        self.assertEqual(findings, [("eligibility", "info", "trade 2 cond '@ L ': no last (L utp-cutoff)")])
        self.assertEqual(result, bar("10.10", "10.00", "10.00", 0))


class BarTests(unittest.TestCase):
    def test_utp_bar(self):
        findings, result = run(doc("C", UTP_TRADES, {"high": "11.00", "low": "8.00", "last": "10.20", "volume": 1150}, listing="Q"))
        self.assertEqual(findings, UTP_INFO)
        self.assertEqual(result, UTP_BAR)

    def test_utp_all_prints_cause(self):
        findings, result = run(doc("C", UTP_TRADES, {"high": "12.00", "last": "10.40"}, listing="Q"))
        self.assertEqual(findings, UTP_INFO + [
            ("last-notes", "error", "trade 7 at 10.40 is the stated last, but L (utp-cutoff) stops it from setting the last"),
            ("bar", "error", "high recomputed 11.00, stated 12.00"),
            ("bar", "error", "last recomputed 10.20, stated 10.40"),
            ("bar", "info", "cause=all-prints"),
        ])
        self.assertEqual(result, UTP_BAR)

    def test_utp_other_tape_cause(self):
        findings, _ = run(doc("C", UTP_TRADES, {"high": "10.40"}, listing="Q"))
        self.assertEqual(findings, UTP_INFO + [
            ("bar", "error", "high recomputed 11.00, stated 10.40"),
            ("bar", "info", "cause=other-tape-table"),
        ])

    def test_utp_volume_eligible_cause(self):
        findings, _ = run(doc("C", UTP_TRADES, {"volume": 600}, listing="Q"))
        self.assertEqual(findings, UTP_INFO + [
            ("bar", "error", "volume recomputed 1150, stated 600"),
            ("bar", "info", "cause=volume-eligible-only"),
        ])

    def test_utp_cause_none(self):
        findings, _ = run(doc("C", UTP_TRADES, {"volume": 1}, listing="Q"))
        self.assertEqual(findings, UTP_INFO + [
            ("bar", "error", "volume recomputed 1150, stated 1"),
            ("bar", "info", "cause=none"),
        ])

    def test_utp_cutoff(self):
        trades = [trade("16:00:09", "10.20", 100, "@ L ", report_time="16:00:09"),
                  trade("16:00:09", "10.30", 100, "@ L ", report_time="16:00:10"),
                  trade("16:00:09", "10.40", 100, "@ L ", report_time="16:00:11")]
        findings, result = run(doc("C", trades, {"high": "10.40", "low": "10.20", "last": "10.20", "volume": 300}))
        self.assertEqual(findings, [
            ("eligibility", "info", "trade 2 cond '@ L ': no last (L utp-cutoff)"),
            ("eligibility", "info", "trade 3 cond '@ L ': no last (L utp-cutoff)"),
        ])
        self.assertEqual(result, bar("10.40", "10.20", "10.20", 300))

    def test_cts_bar(self):
        findings, result = run(doc("A", CTS_TRADES, {"high": "10.60", "low": "9.50", "last": "10.60", "volume": 1050}))
        self.assertEqual(findings, CTS_INFO_5)
        self.assertEqual(result, bar("10.60", "9.50", "10.60", 1050))

    def test_cts_tape_b_uses_cts_table(self):
        findings, result = run(doc("B", CTS_TRADES, {}))
        self.assertEqual(findings, CTS_INFO_5)
        self.assertEqual(result, bar("10.60", "9.50", "10.60", 1050))

    def test_cts_first_five(self):
        findings, result = run(doc("A", CTS_TRADES[:5], {"high": "10.10", "low": "9.50", "last": "10.00", "volume": 850}))
        self.assertEqual(findings, CTS_INFO_5)
        self.assertEqual(result, bar("10.10", "9.50", "10.00", 850))

    def test_cts_first_five_listing_p(self):
        findings, result = run(doc("A", CTS_TRADES[:5], {"last": "10.10"}, listing="P"))
        self.assertEqual(findings, CTS_INFO_4)
        self.assertEqual(result, bar("10.10", "9.50", "10.10", 850))

    def test_cts_notes_ignored_cause(self):
        findings, _ = run(doc("A", CTS_TRADES[:5], {"high": "10.10", "last": "10.10"}))
        self.assertEqual(findings, CTS_INFO_5 + [
            ("last-notes", "error", "trade 5 at 10.10 is the stated last, but L (cts-note3) stops it from setting the last"),
            ("bar", "error", "last recomputed 10.00, stated 10.10"),
            ("bar", "info", "cause=notes-ignored"),
        ])

    def test_cts_l_same_participant(self):
        trades = [trade("09:30:00", "10.00", 100, "    ", "Q"), trade("09:31:00", "10.10", 100, "  L ", "Q")]
        findings, result = run(doc("A", trades, {"last": "10.10"}))
        self.assertEqual(findings, [])
        self.assertEqual(result, bar("10.10", "10.00", "10.10", 200))

    def test_cts_l_other_participant(self):
        trades = [trade("09:30:00", "10.00", 100, "    ", "Q"), trade("09:31:00", "10.10", 100, "  L ", "P")]
        findings, result = run(doc("A", trades, {"last": "10.00"}))
        self.assertEqual(findings, [("eligibility", "info", "trade 2 cond '  L ': no last (L cts-note3)")])
        self.assertEqual(result, bar("10.10", "10.00", "10.00", 200))

    def test_cts_l_first_last(self):
        findings, result = run(doc("A", [trade("09:31:00", "10.10", 100, "  L ", "P")], {"last": "10.10"}))
        self.assertEqual(findings, [])
        self.assertEqual(result, bar("10.10", "10.10", "10.10", 100))

    def test_cts_b_vs_utp_b(self):
        findings, result = run(doc("A", [trade("09:33:00", "11.00", 400, "   B", "P")], {"volume": 400}))
        self.assertEqual(findings, [("eligibility", "info", "trade 1 cond '   B': no last (B); no high-low (B)")])
        self.assertEqual(result, bar(None, None, None, 400))
        findings, result = run(doc("C", [trade("09:33:00", "11.00", 400, "@  B", "P")], {"high": "11.00", "low": "11.00", "last": "11.00", "volume": 400}))
        self.assertEqual(findings, [])
        self.assertEqual(result, bar("11.00", "11.00", "11.00", 400))

    def test_z_first(self):
        trades = [trade("10:00:00", "10.00", 100, "  Z "), trade("10:01:00", "10.50", 100, "  Z ")]
        findings, result = run(doc("A", trades, {"high": "10.50", "low": "10.00", "last": "10.00", "volume": 200}))
        self.assertEqual(findings, [("eligibility", "info", "trade 2 cond '  Z ': no last (Z first-last)")])
        self.assertEqual(result, bar("10.50", "10.00", "10.00", 200))

    def test_empty_trades(self):
        findings, result = run(doc("A", [], {"high": "10.00"}))
        self.assertEqual(findings, [("bar", "error", "high recomputed -, stated 10.00"), ("bar", "info", "cause=none")])
        self.assertEqual(result, bar(None, None, None, 0))

    def test_decimal_equal(self):
        findings, result = run(doc("A", [trade("10:00:00", "10.0", 100, "    ")], {"high": "10.00", "last": "10"}))
        self.assertEqual(findings, [])
        self.assertEqual(result, bar("10.0", "10.0", "10.0", 100))

    def test_tie_keeps_earlier_spelling(self):
        trades = [trade("10:00:00", "10.0", 100, "    "), trade("10:01:00", "10.00", 100, "    ")]
        _, result = run(doc("A", trades, {}))
        self.assertEqual((str(result.high), str(result.low), str(result.last)), ("10.0", "10.0", "10.00"))


class SlotTests(unittest.TestCase):
    def test_slots_cts(self):
        trades = [trade("10:00:00", "10.00", 100, c) for c in (" L  ", "   W", "@   ", "N   ")]
        findings, result = run(doc("A", trades, {}))
        self.assertEqual(findings, [
            ("cond-slots", "error", "trade 1 cond ' L  ': 'L' belongs in slot 3 on CTS, not slot 2"),
            ("cond-slots", "error", "trade 2 cond '   W': 'W' is not a CTS code (it is a UTP code)"),
            ("cond-slots", "warning", "trade 3 cond '@   ': '@' in slot 1 is the old CTS regular-sale code; CTS uses a space"),
            ("cond-slots", "error", "trade 4 cond 'N   ': 'N' (Reserved) has a TBD update rule on CTS"),
            ("eligibility", "info", "trade 2 cond '   W': no last (W); no high-low (W); no volume (W)"),
            ("eligibility", "info", "trade 4 cond 'N   ': no last (N); no high-low (N); no volume (N)"),
        ])
        self.assertEqual(result, bar("10.00", "10.00", "10.00", 200))

    def test_slots_utp(self):
        trades = [trade("10:00:00", "10.00", 100, c) for c in ("    ", "@  E")]
        findings, result = run(doc("C", trades, {}))
        self.assertEqual(findings, [
            ("cond-slots", "error", "trade 1 cond '    ': slot 1 may not be blank on UTP"),
            ("cond-slots", "error", "trade 2 cond '@  E': 'E' (Placeholder) has a TBD update rule on UTP"),
            ("eligibility", "info", "trade 2 cond '@  E': no last (E); no high-low (E); no volume (E)"),
        ])
        self.assertEqual(result, bar("10.00", "10.00", "10.00", 100))

    def test_slots_more_cts(self):
        trades = [trade("10:00:00", "10.00", 100, c) for c in ("   J", "   8", "  @ ")]
        findings, result = run(doc("A", trades, {}))
        self.assertEqual(findings, [
            ("cond-slots", "error", "trade 1 cond '   J': 'J' is not a sale condition code"),
            ("cond-slots", "error", "trade 2 cond '   8': '8' belongs in slot 2 on CTS, not slot 4"),
            ("cond-slots", "error", "trade 3 cond '  @ ': '@' is not a CTS code (it is a UTP code)"),
            ("eligibility", "info", "trade 1 cond '   J': no last (J); no high-low (J); no volume (J)"),
            ("eligibility", "info", "trade 2 cond '   8': no last (8); no high-low (8); no volume (8)"),
        ])
        self.assertEqual(result, bar("10.00", "10.00", "10.00", 100))

    def test_slots_more_utp(self):
        trades = [trade("10:00:00", "10.00", 100, c) for c in (" @  ", "N   ", "@ 8 ", "@  8")]
        findings, result = run(doc("C", trades, {}))
        self.assertEqual(findings, [
            ("cond-slots", "error", "trade 1 cond ' @  ': slot 1 may not be blank on UTP"),
            ("cond-slots", "error", "trade 1 cond ' @  ': '@' belongs in slot 1 on UTP, not slot 2"),
            ("cond-slots", "error", "trade 2 cond 'N   ': 'N' (Reserved) has a TBD update rule on UTP"),
            ("cond-slots", "error", "trade 3 cond '@ 8 ': '8' belongs in slot 2 on UTP, not slot 3"),
            ("cond-slots", "error", "trade 4 cond '@  8': '8' belongs in slot 2 on UTP, not slot 4"),
            ("eligibility", "info", "trade 2 cond 'N   ': no last (N); no high-low (N); no volume (N)"),
            ("eligibility", "info", "trade 3 cond '@ 8 ': no last (8); no high-low (8); no volume (8)"),
            ("eligibility", "info", "trade 4 cond '@  8': no last (8); no high-low (8); no volume (8)"),
        ])
        self.assertEqual(result, bar("10.00", "10.00", "10.00", 100))

    def test_tbd_8_own_slot(self):
        findings, result = run(doc("A", [trade("10:00:00", "10.00", 100, " 8  ")], {}))
        self.assertEqual(findings, [
            ("cond-slots", "error", "trade 1 cond ' 8  ': '8' (Reserved) has a TBD update rule on CTS"),
            ("eligibility", "info", "trade 1 cond ' 8  ': no last (8); no high-low (8); no volume (8)"),
        ])
        self.assertEqual(result, bar(None, None, None, 0))
        findings, result = run(doc("C", [trade("10:00:00", "10.00", 100, "@8  ")], {}))
        self.assertEqual(findings, [
            ("cond-slots", "error", "trade 1 cond '@8  ': '8' (Placeholder For 611 Exempt) has a TBD update rule on UTP"),
            ("eligibility", "info", "trade 1 cond '@8  ': no last (8); no high-low (8); no volume (8)"),
        ])
        self.assertEqual(result, bar(None, None, None, 0))


class CliTests(unittest.TestCase):
    def call(self, args):
        out, err = io.StringIO(), io.StringIO()
        cwd = os.getcwd()
        os.chdir(HERE)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(args)
        finally:
            os.chdir(cwd)
        return code, out.getvalue(), err.getvalue()

    def read(self, name):
        with open(os.path.join(HERE, "samples", name), "r", encoding="utf-8") as fh:
            return fh.read()

    def test_cli_no_args(self):
        code, out, err = self.call([])
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.startswith("usage:"))

    def test_cli_samples(self):
        for name, want in (("valid-utp", 0), ("valid-cts", 0), ("fail", 1)):
            with self.subTest(name=name):
                code, out, err = self.call([f"samples/{name}.json"])
                self.assertEqual((code, out, err), (want, self.read(f"{name}.expected"), ""))

    def test_cli_input_errors(self):
        for name in ("invalid-json", "float-price", "unknown-tape", "does-not-exist"):
            with self.subTest(name=name):
                code, out, err = self.call([f"samples/{name}.json"])
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err.startswith(f"samples/{name}.json: input error: "))
                self.assertEqual(err.count("\n"), 1)

    def test_cli_exit_precedence(self):
        code, out, _ = self.call(["samples/fail.json", "samples/unknown-tape.json"])
        self.assertEqual((code, out), (2, self.read("fail.expected")))
        code, out, _ = self.call(["samples/valid-utp.json", "samples/fail.json"])
        self.assertEqual((code, out), (1, self.read("valid-utp.expected") + self.read("fail.expected")))


if __name__ == "__main__":
    unittest.main()
