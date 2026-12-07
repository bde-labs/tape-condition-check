"""Command-line interface."""
import sys

from .checks import display, evaluate
from .loader import InputError, load


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: python3 -B -m tape_condition_check FILE.json...", file=sys.stderr)
        return 2
    status = 0
    for path in argv:
        try:
            with open(path, "rb") as source:
                tf = load(source.read())
        except (OSError, InputError) as exc:
            reason = " ".join(str(exc).splitlines())
            print(f"{path}: input error: {reason}", file=sys.stderr)
            status = 2
            continue
        findings, bar = evaluate(tf)
        for check, severity, message in findings:
            print(f"{path}:{tf['symbol']} {check} {severity}: {message}")
            if severity == "error" and status == 0:
                status = 1
        print(f"{path}:{tf['symbol']} bar: high={display(bar.high)} low={display(bar.low)} last={display(bar.last)} volume={bar.volume}")
    return status
