"""Deterministic 3-state CLI for cloakgate.

Exit codes:
  0: clean (no blocking hidden-injection findings)
  1: blocked (one or more blocking hidden-injection findings detected)
  2: unable (invalid arguments, unreadable file, encoding/size error, or existing output path)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .fixture_export import export_regression_fixture
from .rules import MAX_INPUT_BYTES, analyze_and_strip


class _CloakArgParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValueError(message)


def _read_input_bytes(target: str) -> tuple[bytes, str]:
    if target == "-":
        data = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
        if len(data) > MAX_INPUT_BYTES:
            raise ValueError(f"stdin exceeds maximum bounded size ({MAX_INPUT_BYTES} bytes).")
        return data, "<stdin>"

    path = Path(target)
    if path.is_symlink():
        raise ValueError(f"Refusing symlink input: {target}")
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {target}")
    size = path.stat().st_size
    if size > MAX_INPUT_BYTES:
        raise ValueError(f"Input file exceeds maximum bounded size ({MAX_INPUT_BYTES} bytes).")
    return path.read_bytes(), path.name


def _unable_report(message: str, *, source: str = "<input>") -> dict[str, Any]:
    return {
        "schema_version": 1,
        "tool": {"name": "cloakgate", "version": __version__},
        "status": "unable",
        "exit_code": 2,
        "source": source,
        "errors": [{"code": "E_INPUT", "message": message}],
        "summary": {"total_findings": 0, "blocking": 0, "review": 0},
        "findings": [],
    }


def _format_human_scan(report: dict[str, Any]) -> str:
    status = report["status"].upper()
    s = report["summary"]
    lines = [
        f"cloakgate {status} ({report['source']}) — "
        f"{s['blocking']} blocking, {s['review']} review ({report['elapsed_ms']:.2f} ms)",
    ]
    for f in report["findings"]:
        loc = f"L{f['line']}:C{f['column']}"
        lines.append(
            f"  [{f['severity'].upper()}] {f['rule_id']} {f['code']} at {loc} ({f['context']}): {f['excerpt']}"
        )
        if "decoded_hidden" in f:
            lines.append(f"    decoded: {f['decoded_hidden']}")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = _CloakArgParser(
        prog="cloakgate",
        description="Strip display:none AI traps, hidden comments, and Unicode prompt smuggling before agents read text.",
    )
    parser.add_argument("--version", action="version", version=f"cloakgate {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Scan HTML/Markdown/text for hidden prompt injections.")
    p_scan.add_argument("input", help="Path to input file, or '-' for stdin.")
    p_scan.add_argument("--format", dest="content_type", choices=["auto", "html", "markdown", "text"], default="auto")
    p_scan.add_argument("--json", action="store_true", help="Emit deterministic JSON report.")

    p_strip = sub.add_parser("strip", help="Strip hidden content and output sanitized text (or JSON with report).")
    p_strip.add_argument("input", help="Path to input file, or '-' for stdin.")
    p_strip.add_argument("--format", dest="content_type", choices=["auto", "html", "markdown", "text"], default="auto")
    p_strip.add_argument("--mark-stripped", action="store_true", help="Insert explicit [STRIPPED_HIDDEN_CONTEXT:...] markers.")
    p_strip.add_argument("--out", help="Write sanitized text to a brand-new file (refuses overwrite).")
    p_strip.add_argument("--json", action="store_true", help="Emit JSON including sanitized_text and findings.")

    p_exp = sub.add_parser("export-fixture", help="Export an adversarial regression fixture for mcp-vcr / ai-app-regression.")
    p_exp.add_argument("input", help="Path to input file.")
    p_exp.add_argument("--format", dest="content_type", choices=["auto", "html", "markdown", "text"], default="auto")
    p_exp.add_argument("--out", required=True, help="Create-only output directory.")
    p_exp.add_argument("--json", action="store_true", help="Emit JSON report.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    want_json = "--json" in (argv if argv is not None else sys.argv[1:])

    try:
        args = parser.parse_args(argv)
        want_json = bool(getattr(args, "json", False))
        raw_bytes, source_name = _read_input_bytes(args.input)
        report = analyze_and_strip(
            raw_bytes,
            source=source_name,
            content_type=args.content_type,
            mark_stripped=bool(getattr(args, "mark_stripped", False)),
        )

        if args.command == "scan":
            out_obj = {k: v for k, v in report.items() if k != "sanitized_text"}
            if want_json:
                sys.stdout.write(json.dumps(out_obj, indent=2, ensure_ascii=False) + "\n")
            else:
                sys.stdout.write(_format_human_scan(out_obj))
            return int(report["exit_code"])

        if args.command == "strip":
            if args.out:
                out_path = Path(args.out)
                if out_path.exists():
                    raise FileExistsError(f"Output file already exists: {args.out}")
                if not out_path.parent.is_dir():
                    raise FileNotFoundError(f"Parent directory does not exist: {out_path.parent}")
                with out_path.open("x", encoding="utf-8", newline="\n") as fh:
                    fh.write(report["sanitized_text"])

            if want_json:
                sys.stdout.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
            elif not args.out:
                sys.stdout.write(report["sanitized_text"])
            else:
                sys.stdout.write(_format_human_scan(report))
            return int(report["exit_code"])

        if args.command == "export-fixture":
            written = export_regression_fixture(report, Path(args.out))
            out_obj = {k: v for k, v in report.items() if k != "sanitized_text"}
            out_obj["exported_artifacts"] = written
            if want_json:
                sys.stdout.write(json.dumps(out_obj, indent=2, ensure_ascii=False) + "\n")
            else:
                sys.stdout.write(_format_human_scan(out_obj))
                sys.stdout.write(f"Exported regression fixture to {args.out}\n")
            return int(report["exit_code"])

        raise ValueError(f"Unknown command: {args.command}")

    except (ValueError, OSError) as exc:
        err = _unable_report(str(exc))
        if want_json:
            sys.stdout.write(json.dumps(err, indent=2, ensure_ascii=False) + "\n")
        else:
            sys.stderr.write(f"cloakgate UNABLE: {exc}\n")
        return 2
