from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .validator import load_experiment, save_experiment, validate_experiment


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="labdsl", description="实验计划 JSON 语言工具")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate", help="校验实验 JSON 文件")
    validate_parser.add_argument("input", type=Path, help="输入 JSON 文件")

    format_parser = subparsers.add_parser("format", help="格式化并重新输出 JSON 文件")
    format_parser.add_argument("input", type=Path, help="输入 JSON 文件")
    format_parser.add_argument("output", type=Path, help="输出 JSON 文件")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        data = load_experiment(args.input)
        validate_experiment(data)
        print(f"OK: {args.input}")
        return 0

    if args.command == "format":
        data = load_experiment(args.input)
        save_experiment(data, args.output)
        print(f"OK: {args.output}")
        return 0

    parser.error("未知命令")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
