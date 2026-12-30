"""CLI entry: python -m fury_bridge [--demo]"""

from __future__ import annotations

import argparse
import os
import sys

from .ipc import run_loop


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fury computer-use bridge")
    parser.add_argument("--demo", action="store_true", help="Run the deterministic fake agent")
    parser.add_argument("--health", action="store_true", help="Print a health line and exit")
    args = parser.parse_args(argv)
    demo = args.demo or os.environ.get("FURY_DEMO") == "1"
    if args.health:
        mode = "demo" if demo else "live"
        sys.stdout.write(f"fury-bridge ok ({mode})\n")
        return 0
    if demo:
        os.environ["FURY_DEMO"] = "1"
    return run_loop(demo=demo)


if __name__ == "__main__":
    raise SystemExit(main())
