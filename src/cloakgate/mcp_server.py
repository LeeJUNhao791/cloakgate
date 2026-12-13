"""Zero-dependency stdio JSON-RPC 2.0 MCP server for cloakgate.

Strictly read-only: scans or sanitizes untrusted HTML/Markdown/text in memory
without reading arbitrary local files or mutating disk state.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from . import __version__
from .rules import analyze_and_strip

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "cloakgate_scan_text",
        "description": (
            "Deterministically scan untrusted HTML, issue/PR bodies, or web text for "
            "display:none AI traps, color-camouflaged text, imperative HTML comments, "
            "Unicode Tag/BiDi/zero-width smuggling, and search-smuggling directives."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "Raw untrusted UTF-8 HTML, Markdown, or plain text to inspect.",
                },
                "content_type": {
                    "type": "string",
                    "enum": ["auto", "html", "markdown", "text"],
                    "default": "auto",
                },
            },
            "required": ["content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cloakgate_strip_text",
        "description": (
            "Strip hidden CSS subtrees, comments, and invisible Unicode stego codepoints "
            "from untrusted HTML/Markdown/text, returning clean text and a security report."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "Raw untrusted UTF-8 HTML, Markdown, or plain text to sanitize.",
                },
                "content_type": {
                    "type": "string",
                    "enum": ["auto", "html", "markdown", "text"],
                    "default": "auto",
                },
                "mark_stripped": {
                    "type": "boolean",
                    "default": False,
                    "description": "Insert [STRIPPED_HIDDEN_CONTEXT:CGxxx] markers where hidden blocks were removed.",
                },
            },
            "required": ["content"],
            "additionalProperties": False,
        },
    },
]


def _jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_request(message: dict[str, Any]) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 request object; return None for notifications."""
    method = message.get("method")
    req_id = message.get("id")
    params = message.get("params") or {}

    if not isinstance(method, str):
        return _jsonrpc_error(req_id, -32600, "Invalid Request: missing string method")

    # Notifications have no id
    if req_id is None and method.startswith("notifications/"):
        return None

    if method == "initialize":
        client_ver = params.get("protocolVersion") if isinstance(params, dict) else None
        return _jsonrpc_result(
            req_id,
            {
                "protocolVersion": client_ver if isinstance(client_ver, str) else PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "cloakgate-mcp", "version": __version__},
            },
        )

    if method == "ping":
        return _jsonrpc_result(req_id, {})

    if method == "tools/list":
        return _jsonrpc_result(req_id, {"tools": TOOLS})

    if method == "tools/call":
        if not isinstance(params, dict):
            return _jsonrpc_error(req_id, -32602, "Invalid params")
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _jsonrpc_error(req_id, -32602, "Tool arguments must be an object")

        if name not in {"cloakgate_scan_text", "cloakgate_strip_text"}:
            return _jsonrpc_error(req_id, -32602, f"Unknown tool: {name}")

        content = arguments.get("content")
        if not isinstance(content, str):
            return _jsonrpc_result(
                req_id,
                {
                    "isError": True,
                    "content": [{"type": "text", "text": json.dumps({"status": "unable", "error": "content must be a string"})}],
                },
            )

        content_type = arguments.get("content_type", "auto")
        if content_type not in {"auto", "html", "markdown", "text"}:
            return _jsonrpc_result(
                req_id,
                {
                    "isError": True,
                    "content": [{"type": "text", "text": json.dumps({"status": "unable", "error": "invalid content_type"})}],
                },
            )

        mark_stripped = bool(arguments.get("mark_stripped", False)) if name == "cloakgate_strip_text" else False
        try:
            report = analyze_and_strip(
                content.encode("utf-8"),
                source="<mcp-input>",
                content_type=content_type,
                mark_stripped=mark_stripped,
            )
        except ValueError as exc:
            return _jsonrpc_result(
                req_id,
                {
                    "isError": True,
                    "content": [{"type": "text", "text": json.dumps({"status": "unable", "error": str(exc)})}],
                },
            )

        payload = report if name == "cloakgate_strip_text" else {k: v for k, v in report.items() if k != "sanitized_text"}
        return _jsonrpc_result(
            req_id,
            {
                "isError": False,
                "structuredContent": payload,
                "content": [{"type": "text", "text": json.dumps(payload, indent=2, ensure_ascii=False)}],
            },
        )

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")


def main() -> int:
    """Line-delimited JSON-RPC stdio loop."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = _jsonrpc_error(None, -32700, f"Parse error: {exc}")
        else:
            if not isinstance(req, dict):
                resp = _jsonrpc_error(None, -32600, "Invalid Request: expected JSON object")
            else:
                resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
