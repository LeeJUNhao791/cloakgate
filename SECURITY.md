# Security Policy

## Scope

`cloakgate` is a deterministic, static sanitizer for untrusted HTML, Markdown, and Unicode text. It never executes scripts, resolves remote URLs, or invokes LLMs.

### Known Boundaries

- External CSS stylesheets (`<link rel="stylesheet">`) are not fetched; only inline `style` attributes, HTML `hidden` attributes, HTML comments, and Unicode codepoints present in the payload are inspected.
- Passing `cloakgate scan` (exit `0`) does not guarantee semantic prompt safety for visible text — it only verifies that no detected hidden/cloaked channel remains.

## Reporting a Vulnerability

Please report parser bypasses, DoS edge cases, or security defects via GitHub Security Advisories or a minimal synthetic reproduction without real credentials or private host URLs.
