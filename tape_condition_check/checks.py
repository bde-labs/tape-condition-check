"""Validate condition slots and rebuild bars."""
from decimal import Decimal
from typing import NamedTuple, Optional

from .loader import TapeFile
from .tables import FAMILIES, ROWS


class Bar(NamedTuple):
    high: Optional[Decimal]
    low: Optional[Decimal]
    last: Optional[Decimal]
    volume: int


def display(value: object) -> str:
    return "-" if value is None else str(value)


def build(tf: TapeFile, family: str, mode: str = "normal"):
    high = low = last = None
    volume = 0
    last_participant = None
    details = []
    for trade in tf["trades"]:
        blocks = {column: [] for column in ("last", "high_low", "volume")}
        notes = []
        for code in trade["cond"]:
            if code in " @":
                continue
            row = ROWS[family].get(code)
            for column in blocks:
                rule = row[column] if row else "no"
                if rule in ("no", "tbd"):
                    blocks[column].append(code)
                elif column == "last" and rule != "yes":
                    notes.append((code, rule))
        blocked_notes = []
        if not blocks["last"] and mode not in ("all-prints", "notes-ignored"):
            for code, note in notes:
                if ((note == "first-last" and last is not None)
                    or (note == "cts-note3" and last is not None and trade["participant"] not in (last_participant, tf["listing_participant"]))
                    or (note == "utp-cutoff" and trade["report_time"] >= tf["end_of_last_sale_eligibility"])):
                    blocked_notes.append((code, note))
        set_last = mode == "all-prints" or (not blocks["last"] and not blocked_notes)
        if mode == "all-prints" or not blocks["high_low"]:
            if high is None or trade["price"] > high:
                high = trade["price"]
            if low is None or trade["price"] < low:
                low = trade["price"]
        if set_last:
            last = trade["price"]
            last_participant = trade["participant"]
        if mode == "all-prints" or (not blocks["volume"] and (mode != "volume-eligible-only" or set_last)):
            volume += trade["size"]
        details.append((blocks, blocked_notes))
    return Bar(high, low, last, volume), details


def evaluate(tf: TapeFile) -> tuple[list[tuple[str, str, str]], Bar]:
    family = "UTP" if tf["tape"] == "C" else "CTS"
    other = "CTS" if family == "UTP" else "UTP"
    slots = FAMILIES[family]["slots"]
    findings = []
    for number, trade in enumerate(tf["trades"], 1):
        prefix = f"trade {number} cond '{trade['cond']}': "
        for index, code in enumerate(trade["cond"]):
            severity = "error"
            message = None
            if family == "CTS" and index == 0 and code == "@":
                severity = "warning"
                message = "'@' in slot 1 is the old CTS regular-sale code; CTS uses a space"
            elif code in slots[index]:
                row = ROWS[family].get(code)
                if code != " " and row and "tbd" in (row["last"], row["high_low"], row["volume"]):
                    message = f"'{code}' ({row['name']}) has a TBD update rule on {family}"
            elif code == " ":
                message = f"slot {index + 1} may not be blank on {family}"
            elif any(code in slot for slot in slots):
                target = next(i + 1 for i, slot in enumerate(slots) if code in slot)
                message = f"'{code}' belongs in slot {target} on {family}, not slot {index + 1}"
            elif any(code in slot for slot in FAMILIES[other]["slots"]):
                message = f"'{code}' is not a {family} code (it is a {other} code)"
            else:
                message = f"'{code}' is not a sale condition code"
            if message is not None:
                findings.append(("cond-slots", severity, prefix + message))
    bar, details = build(tf, family)
    for number, (trade, (blocks, notes)) in enumerate(zip(tf["trades"], details), 1):
        parts = []
        for key, label in (("last", "last"), ("high_low", "high-low"), ("volume", "volume")):
            if blocks[key]:
                parts.append(f"no {label} ({','.join(blocks[key])})")
        parts.extend(f"no last ({code} {note})" for code, note in notes)
        if parts:
            findings.append(("eligibility", "info", f"trade {number} cond '{trade['cond']}': " + "; ".join(parts)))
    stated = tf["stated"]
    if "last" in stated and stated["last"] != bar.last:
        for number, (trade, (_, notes)) in enumerate(zip(tf["trades"], details), 1):
            if notes and trade["price"] == stated["last"]:
                code, note = notes[0]
                findings.append(("last-notes", "error", f"trade {number} at {trade['price']} is the stated last, but {code} ({note}) stops it from setting the last"))
    mismatch = False
    for key in ("high", "low", "last", "volume"):
        value = getattr(bar, key)
        if key in stated and stated[key] != value:
            mismatch = True
            findings.append(("bar", "error", f"{key} recomputed {display(value)}, stated {stated[key]}"))
    if mismatch:
        cause = "none"
        for mode in ("all-prints", "other-tape-table", "notes-ignored", "volume-eligible-only"):
            candidate, _ = build(tf, other if mode == "other-tape-table" else family, mode)
            if all(getattr(candidate, key) == value for key, value in stated.items()):
                cause = mode
                break
        findings.append(("bar", "info", f"cause={cause}"))
    return findings, bar
