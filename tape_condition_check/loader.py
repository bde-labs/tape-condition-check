"""Strict input parsing and validation."""
import json
import re
from decimal import Decimal
from typing import Any, TypedDict


class InputError(ValueError):
    """Input is not an accepted tape file."""


class TapeFile(TypedDict):
    tape: str
    symbol: str
    listing_participant: str
    end_of_last_sale_eligibility: str
    trades: list[dict[str, Any]]
    stated: dict[str, Any]


def reject(value: str) -> None:
    raise ValueError("invalid JSON number: " + value[:40])


def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate key: " + key)
        result[key] = value
    return result


def match(value: Any, pattern: str, name: str) -> None:
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise InputError("invalid " + name)


def keys(value: Any, required: set[str], allowed: set[str], name: str) -> None:
    if not isinstance(value, dict) or not required <= value.keys() or not value.keys() <= allowed:
        raise InputError("invalid " + name + " keys")


def price(value: Any) -> Decimal:
    match(value, r"(0|[1-9][0-9]{0,6})(\.[0-9]{1,6})?", "price")
    result = Decimal(value)
    if result <= 0:
        raise InputError("invalid price")
    return result


def size(value: Any) -> None:
    if type(value) is not int or not 0 <= value <= 10**12:
        raise InputError("invalid size")


def load(data: bytes) -> TapeFile:
    try:
        obj = json.loads(data.decode("utf-8"), object_pairs_hook=pairs,
                         parse_float=reject, parse_constant=reject)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise InputError(str(exc)) from exc
    top = {"tape", "symbol", "listing_participant", "end_of_last_sale_eligibility", "trades", "stated"}
    keys(obj, top, top, "top-level")
    if not isinstance(obj["tape"], str) or obj["tape"] not in ("A", "B", "C"):
        raise InputError("unknown tape " + repr(obj["tape"]))
    match(obj["symbol"], r"[A-Z][A-Z0-9.]{0,10}", "symbol")
    match(obj["listing_participant"], r"[A-Z]", "listing_participant")
    time_pattern = r"([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]"
    match(obj["end_of_last_sale_eligibility"], time_pattern, "end_of_last_sale_eligibility")
    if not isinstance(obj["trades"], list):
        raise InputError("invalid trades")
    required = {"time", "price", "size", "cond", "participant"}
    for trade in obj["trades"]:
        keys(trade, required, required | {"report_time"}, "trade")
        match(trade["time"], time_pattern, "time")
        match(trade.get("report_time", trade["time"]), time_pattern, "report_time")
        trade.setdefault("report_time", trade["time"])
        trade["price"] = price(trade["price"])
        size(trade["size"])
        match(trade["cond"], r"[A-Z0-9@ ]{4}", "cond")
        match(trade["participant"], r"[A-Z]", "participant")
    keys(obj["stated"], set(), {"high", "low", "last", "volume"}, "stated")
    for key, value in obj["stated"].items():
        if key == "volume":
            size(value)
        else:
            obj["stated"][key] = price(value)
    return obj
