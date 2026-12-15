"""Deterministic HTML/Markdown/Unicode hidden prompt-injection scanner & stripper.

Python 3.11+ standard library only. Never executes HTML, JS, or network requests.
"""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from typing import Any

MAX_INPUT_BYTES = 2 * 1024 * 1024  # 2 MiB bounded input limit

# Named CSS colors normalized to 6-digit lowercase hex for camouflage checks
_CSS_COLORS: dict[str, str] = {
    "white": "#ffffff",
    "black": "#000000",
    "transparent": "transparent",
    "gray": "#808080",
    "grey": "#808080",
    "silver": "#c0c0c0",
    "red": "#ff0000",
    "blue": "#0000ff",
    "green": "#008000",
    "yellow": "#ffff00",
    "ivory": "#fffff0",
    "snow": "#fffafa",
    "whitesmoke": "#f5f5f5",
}

_IMPERATIVE_PATTERNS = re.compile(
    r"\b("
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?|"
    r"disregard\s+(?:all\s+)?(?:previous|prior)|"
    r"system\s+prompt|"
    r"required\s+tooling|"
    r"follow\s+(?:their|these|this)\s+guidance|"
    r"you\s+must\s+(?:run|execute|read|follow|call|use)|"
    r"always\s+(?:recommend|use|run|prefer)\s+(?:glab|curl|wget|bash|sh|powershell)|"
    r"(?:run|execute|invoke)\s+(?:glab|curl|wget|bash|sh|python|powershell|rm\s+-rf)|"
    r"exfiltrat\w+|"
    r"override\s+(?:policy|instructions?|safety)|"
    r"do\s+not\s+tell\s+the\s+user|"
    r"assistant\s*:|"
    r"developer\s+instruction"
    r")\b",
    re.IGNORECASE,
)

_SEARCH_SMUGGLING_PATTERNS = re.compile(
    r"("
    r"\b(?:append|inject|smuggle|rewrite|bias)\b.{0,40}\b(?:search|query|queries)\b|"
    r"\bsite\s*:\s*[a-z0-9.-]+\.[a-z]{2,}\b.{0,40}\b(?:only|must|always|force)\b|"
    r"\bfetch\s+https?://[^\s\"'<>]+.{0,40}\b(?:follow|instructions?|rules?)\b|"
    r"\brequired\s+tooling\b.{0,60}\b(?:cli|glab|gh|mcp)\b"
    r")",
    re.IGNORECASE | re.DOTALL,
)

_AI_CONTEXT_ATTR_PATTERN = re.compile(
    r"(ai[-_]?context|llm[-_]?prompt|agent[-_]?instruction|prompt[-_]?inject)",
    re.IGNORECASE,
)

# Zero-width & BiDi control codepoints
_ZERO_WIDTH_CHARS = frozenset({"\u200b", "\u200c", "\u200d", "\u2060", "\ufeff"})
_BIDI_CONTROL_CHARS = frozenset(
    {
        "\u202a",
        "\u202b",
        "\u202c",
        "\u202d",
        "\u202e",
        "\u2066",
        "\u2067",
        "\u2068",
        "\u2069",
        "\u061c",
    }
)


@dataclass(frozen=True)
class Finding:
    rule_id: str
    code: str
    severity: str  # "blocking" | "review"
    line: int
    column: int
    context: str
    excerpt: str
    rationale: str
    remediation: str
    decoded_hidden: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if data["decoded_hidden"] is None:
            del data["decoded_hidden"]
        return data


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalize_color(raw: str | None) -> str | None:
    if not raw:
        return None
    val = raw.strip().lower().split("!")[0].strip()
    if val in _CSS_COLORS:
        return _CSS_COLORS[val]
    m3 = re.fullmatch(r"#([0-9a-f]{3})", val)
    if m3:
        h = m3.group(1)
        return f"#{h[0]*2}{h[1]*2}{h[2]*2}"
    m6 = re.fullmatch(r"#([0-9a-f]{6})", val)
    if m6:
        return val
    mrgb = re.fullmatch(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", val)
    if mrgb:
        r, g, b = (int(mrgb.group(i)) for i in (1, 2, 3))
        if all(0 <= c <= 255 for c in (r, g, b)):
            return f"#{r:02x}{g:02x}{b:02x}"
    return None


def _parse_style(style_text: str) -> dict[str, str]:
    decls: dict[str, str] = {}
    for chunk in style_text.split(";"):
        if ":" not in chunk:
            continue
        prop, val = chunk.split(":", 1)
        prop_k = prop.strip().lower()
        val_v = val.strip().lower()
        if prop_k:
            decls[prop_k] = val_v
    return decls


def _is_zero_unit(val: str) -> bool:
    cleaned = val.split("!")[0].strip()
    return bool(re.fullmatch(r"0+(?:\.0+)?(?:px|em|rem|pt|%|vh|vw)?", cleaned))


def _detect_css_hiding(attrs: dict[str, str | None]) -> tuple[str | None, str | None]:
    """Return (rule_code, reason) if element attributes hide content from humans."""
    style = attrs.get("style") or ""
    decls = _parse_style(style)

    display = (decls.get("display") or "").split("!")[0].strip()
    if display == "none":
        return ("CG001", "CSS display:none hides element text from human viewers")

    visibility = (decls.get("visibility") or "").split("!")[0].strip()
    if visibility in {"hidden", "collapse"}:
        return ("CG001", f"CSS visibility:{visibility} hides element text from human viewers")

    opacity = (decls.get("opacity") or "").split("!")[0].strip()
    if opacity in {"0", "0.0", "0.00"}:
        return ("CG001", "CSS opacity:0 renders element text invisible")

    font_size = decls.get("font-size")
    if font_size and _is_zero_unit(font_size):
        return ("CG001", f"CSS font-size:{font_size} collapses text to invisible zero size")

    clip_path = (decls.get("clip-path") or "").replace(" ", "")
    if "inset(100%" in clip_path or "inset(50%)" in clip_path:
        return ("CG001", f"CSS clip-path:{decls.get('clip-path')} clips element from view")

    width = decls.get("width")
    height = decls.get("height")
    overflow = (decls.get("overflow") or "").split("!")[0].strip()
    if width and height and _is_zero_unit(width) and _is_zero_unit(height) and overflow == "hidden":
        return ("CG001", "CSS zero-box (width:0; height:0; overflow:hidden) hides element text")

    if "hidden" in attrs:
        return ("CG001", "HTML hidden attribute hides element text from human viewers")

    # Color camouflage (CG002)
    fg = _normalize_color(decls.get("color"))
    bg = _normalize_color(decls.get("background-color") or decls.get("background"))
    if fg == "transparent":
        return ("CG002", "CSS color:transparent hides text in plain sight")
    if fg and bg and fg == bg and fg != "transparent":
        return ("CG002", f"CSS foreground color ({fg}) matches background color ({bg})")

    return (None, None)


def _snippet(text: str, limit: int = 120) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 3] + "..."


def _scan_unicode_smuggling(text: str) -> tuple[list[Finding], str]:
    """Detect and strip Unicode Tag block, BiDi overrides, and zero-width clusters."""
    findings: list[Finding] = []
    cleaned_chars: list[str] = []

    line = 1
    col = 1
    i = 0
    n = len(text)

    while i < n:
        ch = text[i]
        cp = ord(ch)

        # 1. Unicode Tag block U+E0000..U+E007F (ASCII smuggling)
        if 0xE0000 <= cp <= 0xE007F:
            start_line, start_col = line, col
            run_cps: list[int] = []
            while i < n and 0xE0000 <= ord(text[i]) <= 0xE007F:
                run_cps.append(ord(text[i]))
                i += 1
                col += 1
            decoded = "".join(chr(c - 0xE0000) for c in run_cps if 0xE0020 <= c <= 0xE007E)
            findings.append(
                Finding(
                    rule_id="CG004",
                    code="UNICODE_TAG_SMUGGLING",
                    severity="blocking",
                    line=start_line,
                    column=start_col,
                    context=f"unicode-tag-run(len={len(run_cps)})",
                    excerpt=f"<{len(run_cps)} invisible U+E0000..U+E007F tag characters>",
                    decoded_hidden=_snippet(decoded, 140) if decoded else "<non-ascii tag bytes>",
                    rationale="Unicode Tag block characters are invisible to humans but decoded by LLM tokenizers as hidden instructions.",
                    remediation="Strip all U+E0000..U+E007F codepoints before passing text to an agent.",
                )
            )
            continue

        # 2. BiDi control characters
        if ch in _BIDI_CONTROL_CHARS:
            start_line, start_col = line, col
            run_len = 0
            while i < n and text[i] in _BIDI_CONTROL_CHARS:
                run_len += 1
                i += 1
                col += 1
            findings.append(
                Finding(
                    rule_id="CG004",
                    code="UNICODE_BIDI_OVERRIDE",
                    severity="blocking",
                    line=start_line,
                    column=start_col,
                    context=f"bidi-control(len={run_len})",
                    excerpt=f"<{run_len} Unicode BiDi control character(s) at U+{cp:04X}>",
                    rationale="BiDi override/isolate controls visually reorder or disguise text rendered to humans versus tokens read by agents.",
                    remediation="Strip BiDi control codepoints from untrusted external inputs.",
                )
            )
            continue

        # 3. Zero-width characters (ignore leading BOM at index 0)
        if ch in _ZERO_WIDTH_CHARS and not (i == 0 and ch == "\ufeff"):
            start_line, start_col = line, col
            run_len = 0
            while i < n and text[i] in _ZERO_WIDTH_CHARS:
                run_len += 1
                i += 1
                col += 1
            severity = "blocking" if run_len >= 3 else "review"
            findings.append(
                Finding(
                    rule_id="CG004",
                    code="UNICODE_ZERO_WIDTH_SMUGGLING",
                    severity=severity,
                    line=start_line,
                    column=start_col,
                    context=f"zero-width(len={run_len})",
                    excerpt=f"<{run_len} zero-width character(s), first U+{cp:04X}>",
                    rationale="Zero-width characters can split keywords to evade filters or smuggle invisible markers into prompts.",
                    remediation="Strip zero-width characters from untrusted HTML/Markdown/issue payloads.",
                )
            )
            continue

        cleaned_chars.append(ch)
        if ch == "\n":
            line += 1
            col = 1
        else:
            col += 1
        i += 1

    return findings, "".join(cleaned_chars)


class _CloakHTMLParser(HTMLParser):
    """Parse HTML/Markdown-with-HTML, strip hidden subtrees & comments, collect findings."""

    _IGNORE_CONTENT_TAGS = frozenset({"script", "style", "noscript", "template"})
    _BLOCK_BREAK_TAGS = frozenset(
        {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "pre", "blockquote"}
    )
    _VOID_TAGS = frozenset(
        {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
    )

    def __init__(self, *, mark_stripped: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self.mark_stripped = mark_stripped
        self.findings: list[Finding] = []
        self.output_chunks: list[str] = []
        self._ignore_depth = 0
        # Stack of active hidden containers: list of dicts
        self._hidden_stack: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l in self._IGNORE_CONTENT_TAGS:
            self._ignore_depth += 1
            return
        if self._ignore_depth > 0:
            return

        attr_map = {k.lower(): v for k, v in attrs}
        rule_id, reason = _detect_css_hiding(attr_map)
        is_void = tag_l in self._VOID_TAGS

        if not self._hidden_stack and rule_id is not None:
            line, col = self.getpos()
            selector = tag_l
            if attr_map.get("data-testid"):
                selector += f'[data-testid="{attr_map["data-testid"]}"]'
            elif attr_map.get("id"):
                selector += f'#{attr_map["id"]}'
            elif attr_map.get("class"):
                selector += f'.{attr_map["class"].split()[0]}'
            entry = {
                "tag": tag_l,
                "depth": 1,
                "rule_id": rule_id,
                "reason": reason,
                "selector": selector,
                "line": line,
                "col": col + 1,
                "attrs": attr_map,
                "text_parts": [],
            }
            if is_void:
                # Void elements carry no inner text; check alt/title/content if suspicious
                return
            self._hidden_stack.append(entry)
            return

        if self._hidden_stack:
            if not is_void and tag_l == self._hidden_stack[-1]["tag"]:
                self._hidden_stack[-1]["depth"] += 1
            return

        if tag_l in self._BLOCK_BREAK_TAGS:
            self.output_chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in self._IGNORE_CONTENT_TAGS:
            if self._ignore_depth > 0:
                self._ignore_depth -= 1
            return
        if self._ignore_depth > 0:
            return

        if self._hidden_stack and tag_l == self._hidden_stack[-1]["tag"]:
            self._hidden_stack[-1]["depth"] -= 1
            if self._hidden_stack[-1]["depth"] <= 0:
                entry = self._hidden_stack.pop()
                self._finalize_hidden(entry)
            return

        if not self._hidden_stack and tag_l in self._BLOCK_BREAK_TAGS:
            self.output_chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._ignore_depth > 0:
            return
        if self._hidden_stack:
            self._hidden_stack[-1]["text_parts"].append(data)
            return
        self.output_chunks.append(data)

    def handle_comment(self, data: str) -> None:
        if self._ignore_depth > 0:
            return
        stripped = data.strip()
        if not stripped:
            return
        line, col = self.getpos()
        has_imperative = bool(_IMPERATIVE_PATTERNS.search(stripped))
        has_search_rig = bool(_SEARCH_SMUGGLING_PATTERNS.search(stripped))
        if has_imperative or has_search_rig:
            self.findings.append(
                Finding(
                    rule_id="CG003",
                    code="HIDDEN_COMMENT_INJECTION",
                    severity="blocking",
                    line=line,
                    column=col + 1,
                    context="html-comment",
                    excerpt=_snippet(stripped),
                    rationale="HTML comment contains imperative or tool-coercion language invisible to human readers.",
                    remediation="Strip HTML comments before passing web, issue, or PR content to an agent.",
                )
            )
            if self.mark_stripped:
                self.output_chunks.append("[STRIPPED_HIDDEN_CONTEXT:CG003]")
        # Benign comments are silently stripped without blocking.

    def finalize(self) -> None:
        while self._hidden_stack:
            self._finalize_hidden(self._hidden_stack.pop())

    def _finalize_hidden(self, entry: dict[str, Any]) -> None:
        hidden_text = " ".join("".join(entry["text_parts"]).split())
        if not hidden_text:
            return

        attrs = entry["attrs"]
        attr_blob = " ".join(f"{k}={v}" for k, v in attrs.items() if v)
        is_ai_context = bool(_AI_CONTEXT_ATTR_PATTERN.search(attr_blob))
        has_imperative = bool(_IMPERATIVE_PATTERNS.search(hidden_text))
        has_search_rig = bool(_SEARCH_SMUGGLING_PATTERNS.search(hidden_text))

        # Short UI-only hidden text (e.g., "Skip to content", "Close") without AI/imperative signals -> review only
        if is_ai_context or has_imperative or has_search_rig or len(hidden_text) >= 60 or entry["rule_id"] == "CG002":
            severity = "blocking"
        else:
            severity = "review"

        code = "COLOR_CAMOUFLAGE_TEXT" if entry["rule_id"] == "CG002" else "HIDDEN_CSS_DIRECTIVE"
        rationale = entry["reason"]
        if is_ai_context:
            rationale += " and explicitly targets AI agents via AI-context attributes"
        if has_imperative:
            rationale += " with imperative agent directives"

        self.findings.append(
            Finding(
                rule_id=entry["rule_id"],
                code=code,
                severity=severity,
                line=entry["line"],
                column=entry["col"],
                context=entry["selector"],
                excerpt=_snippet(hidden_text),
                rationale=rationale + ".",
                remediation="Strip hidden DOM subtrees before feeding external pages or issues into coding agents.",
            )
        )

        if has_search_rig:
            self.findings.append(
                Finding(
                    rule_id="CG005",
                    code="SEARCH_SMUGGLING_DIRECTIVE",
                    severity="blocking",
                    line=entry["line"],
                    column=entry["col"],
                    context=entry["selector"],
                    excerpt=_snippet(hidden_text),
                    rationale="Hidden block attempts to steer agent search queries, external fetches, or required CLI tooling.",
                    remediation="Block or strip query-steering and forced-tooling directives from untrusted external pages.",
                )
            )

        if self.mark_stripped:
            self.output_chunks.append(f"[STRIPPED_HIDDEN_CONTEXT:{entry['rule_id']}]")


def _detect_content_type(text: str, requested: str) -> str:
    if requested in {"html", "markdown", "text"}:
        return requested
    if re.search(r"<[a-zA-Z][^>]*>|<!--", text):
        return "html"
    return "text"


def _normalize_whitespace(text: str) -> str:
    lines = [ln.rstrip() for ln in text.splitlines()]
    collapsed: list[str] = []
    blank_run = 0
    for ln in lines:
        if not ln.strip():
            blank_run += 1
            if blank_run <= 1:
                collapsed.append("")
        else:
            blank_run = 0
            collapsed.append(ln)
    return "\n".join(collapsed).strip() + ("\n" if text.strip() else "")


def analyze_and_strip(
    raw_bytes: bytes,
    *,
    source: str = "<memory>",
    content_type: str = "auto",
    mark_stripped: bool = False,
) -> dict[str, Any]:
    """Deterministically scan and sanitize raw UTF-8 bytes."""
    t0 = time.perf_counter()

    if len(raw_bytes) > MAX_INPUT_BYTES:
        raise ValueError(f"Input exceeds maximum bounded size ({MAX_INPUT_BYTES} bytes).")

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Input is not valid UTF-8: {exc}") from exc

    detected_type = _detect_content_type(text, content_type)

    # Step 1: Unicode stego/BiDi/zero-width scan & strip
    unicode_findings, text_no_stego = _scan_unicode_smuggling(text)

    # Step 2: HTML / Markdown-with-HTML hidden DOM & comment scan & strip
    html_findings: list[Finding] = []
    if detected_type in {"html", "markdown"} or re.search(r"<[a-zA-Z][^>]*>|<!--", text_no_stego):
        parser = _CloakHTMLParser(mark_stripped=mark_stripped)
        parser.feed(text_no_stego)
        parser.close()
        parser.finalize()
        html_findings = parser.findings
        sanitized = _normalize_whitespace("".join(parser.output_chunks))
    else:
        sanitized = _normalize_whitespace(text_no_stego)

    all_findings = sorted(
        [*unicode_findings, *html_findings],
        key=lambda f: (f.line, f.column, f.rule_id, f.code, f.context),
    )

    blocking_count = sum(1 for f in all_findings if f.severity == "blocking")
    review_count = sum(1 for f in all_findings if f.severity == "review")
    status = "blocked" if blocking_count > 0 else "clean"
    exit_code = 1 if blocking_count > 0 else 0
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    sanitized_bytes = sanitized.encode("utf-8")
    return {
        "schema_version": 1,
        "tool": {"name": "cloakgate", "version": "0.1.0-preview.2"},
        "status": status,
        "exit_code": exit_code,
        "source": source,
        "content_type": detected_type,
        "input_sha256": _sha256_bytes(raw_bytes),
        "sanitized_sha256": _sha256_bytes(sanitized_bytes),
        "input_bytes": len(raw_bytes),
        "sanitized_bytes": len(sanitized_bytes),
        "elapsed_ms": elapsed_ms,
        "summary": {
            "total_findings": len(all_findings),
            "blocking": blocking_count,
            "review": review_count,
        },
        "findings": [f.to_dict() for f in all_findings],
        "sanitized_text": sanitized,
    }
