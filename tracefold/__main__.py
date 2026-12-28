"""Run the workbench or write JSON to stdout for repeatable experiments."""

import argparse
import json
import os
from pathlib import Path

for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

from . import engine
from .server import serve


def main():
    parser = argparse.ArgumentParser(prog="python -m tracefold")
    commands = parser.add_subparsers(dest="action")
    web = commands.add_parser("serve", help="start a local web server")
    web.add_argument("--port", type=int, default=8765)
    for name in ("preview", "tune", "benchmark"):
        cmd = commands.add_parser(name, help=f"write {name} JSON")
        cmd.add_argument("--preset", type=Path)
        if name == "tune":
            cmd.add_argument("--preset-only", action="store_true")
        if name == "benchmark":
            cmd.add_argument("--tune", action="store_true")
    args = parser.parse_args()
    try:
        if args.action in (None, "serve"):
            port = getattr(args, "port", 8765)
            if not 0 <= port <= 65535:
                parser.error("Expected a port from 0 to 65535.")
            return serve(port)
        cfg = engine.DEFAULT
        if args.preset:
            with args.preset.open("rb") as file:
                cfg = engine.parse(file.read(engine.MAX_BYTES + 1))
        sweep = engine.tune(cfg) if getattr(args, "tune", False) else None
        result = getattr(engine, args.action)(sweep["preset"] if sweep else cfg)
        if sweep:
            result["validation"] = sweep["validation"]
        if getattr(args, "preset_only", False):
            result = result["preset"]
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
