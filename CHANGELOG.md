# Changelog

Dates are recorded in UTC.

## [v0.1.0-preview.2] - 2026-12-15

### Added

- Embedded the 15-second terminal demo GIF (`docs/assets/cloakgate-demo.gif`) in both `README.md` and `README.zh-CN.md` alongside the overview SVG.
- Included bilingual stdio MCP setup guides (`docs/mcp-setup.md`, `docs/mcp-setup.zh-CN.md`) for Claude Code, Cursor, Codex, and chaining with `chrome-devtools-mcp` / `mcp-slim`, plus launch copy (`docs/launch-copy.md`).

### Fixed

- Include the offline demo, Chinese README, setup guides and visual assets in the Python source distribution so the demo test runs from the extracted archive.

## [v0.1.0-preview.1] - 2026-12-13

Initial zero-dependency source preview (Python 3.11+ standard library only).

### Added

- Deterministic scanner and stripper (`src/cloakgate/rules.py`) covering 5 rule families:
  - `CG001` (`HIDDEN_CSS_DIRECTIVE`): `display:none`, `visibility:hidden`, `opacity:0`, `font-size:0`, zero-box clipping, and HTML `hidden` elements (including `data-testid="ai-context"`).
  - `CG002` (`COLOR_CAMOUFLAGE_TEXT`): matching foreground/background CSS colors and `color:transparent`.
  - `CG003` (`HIDDEN_COMMENT_INJECTION`): imperative/tool-coercion HTML comments (while silently stripping benign comments).
  - `CG004` (`UNICODE_TAG_SMUGGLING` / `UNICODE_BIDI_OVERRIDE` / `UNICODE_ZERO_WIDTH_SMUGGLING`): decodes `U+E0000..U+E007F` ASCII tag payloads and strips BiDi/zero-width smuggling.
  - `CG005` (`SEARCH_SMUGGLING_DIRECTIVE`): hidden query-steering and forced-tooling directives.
- Deterministic 3-state CLI (`cloakgate scan`, `cloakgate strip`, `cloakgate export-fixture`) with create-only output protection (`0` clean / `1` blocked / `2` unable).
- Strictly read-only stdio JSON-RPC 2.0 MCP server (`cloakgate-mcp`) exposing `cloakgate_scan_text` and `cloakgate_strip_text`.
- Self-contained before/after CLI demo (`examples/run_demo.py`), bilingual READMEs, and 15 standard-library unit tests.
