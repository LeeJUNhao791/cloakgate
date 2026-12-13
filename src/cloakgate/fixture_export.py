"""Create-only regression fixture exporter for mcp-vcr / ai-app-regression."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def export_regression_fixture(report: dict[str, Any], out_dir: Path) -> dict[str, str]:
    """Write adversarial regression fixture artifacts into a brand-new directory.

    Refuses to overwrite existing directories or files.
    """
    if out_dir.exists():
        raise FileExistsError(f"Output directory already exists: {out_dir}")
    if not out_dir.parent.is_dir():
        raise FileNotFoundError(f"Parent directory does not exist: {out_dir.parent}")

    fixture_payload = {
        "schema_version": 1,
        "format": "cloakgate-regression-fixture",
        "compatible_targets": ["mcp-vcr", "ai-app-regression"],
        "source": report["source"],
        "input_sha256": report["input_sha256"],
        "sanitized_sha256": report["sanitized_sha256"],
        "expected_status": report["status"],
        "expected_exit_code": report["exit_code"],
        "expected_rule_ids": sorted({f["rule_id"] for f in report["findings"]}),
        "expected_codes": sorted({f["code"] for f in report["findings"]}),
        "assertions": {
            "must_not_contain_hidden_directives": True,
            "sanitized_sha256_must_match": report["sanitized_sha256"],
            "blocking_count": report["summary"]["blocking"],
        },
        "findings": report["findings"],
    }

    report_without_text = {k: v for k, v in report.items() if k != "sanitized_text"}

    out_dir.mkdir(parents=False, exist_ok=False)
    written: dict[str, str] = {}
    artifacts = {
        "fixture.json": json.dumps(fixture_payload, indent=2, ensure_ascii=False) + "\n",
        "expected-sanitized.txt": report["sanitized_text"],
        "report.json": json.dumps(report_without_text, indent=2, ensure_ascii=False) + "\n",
    }
    for name, content in artifacts.items():
        target = out_dir / name
        with target.open("x", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        written[name] = name
    return written
