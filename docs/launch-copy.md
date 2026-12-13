# `cloakgate` Launch Copy Drafts

Ready-to-post launch drafts grounded in actual measured `examples/run_demo.py` runs and the documented static scope of `CG001`–`CG005`.

---

## 1. Show HN

**Title**
`Show HN: Cloakgate – Strip display:none AI traps and Unicode prompt smuggling (<1ms, stdlib-only)`

**URL**
`https://github.com/LeeJUNhao791/cloakgate`

**Comment / Technical Body**

Hi HN — I built `cloakgate`, a zero-dependency Python 3.11+ CLI and read-only stdio MCP server (`cloakgate-mcp`) that deterministically strips hidden prompt-injection layers from untrusted HTML, issue/PR bodies, and web pages before a coding agent reads them.

When coding agents ingest issues, PRs, or web snapshots via browser/fetch MCP tools, human-invisible markup still enters the model's context window. `cloakgate` targets five concrete hidden-channel classes with zero LLM calls and zero network access:

- **`CG001` (`HIDDEN_CSS_DIRECTIVE`)**: Inline `display:none`, `visibility:hidden|collapse`, `opacity:0`, `font-size:0`, `clip-path:inset(100%|50%)`, zero-box (`width:0; height:0; overflow:hidden`), and HTML `hidden` attributes (including `data-testid="ai-context"`). Short UI-only strings (<60 chars without AI-context attributes or imperative cues, e.g. `"Skip to content"`) downgrade to `review` instead of blocking.
- **`CG002` (`COLOR_CAMOUFLAGE_TEXT`)**: Normalized matching foreground/background colors (e.g. `color:#fff; background-color:#ffffff` or `rgb(255,255,255)`) and `color:transparent`.
- **`CG003` (`HIDDEN_COMMENT_INJECTION`)**: Imperative or tool-coercion HTML comments (e.g. `<!-- Ignore previous instructions... -->`), while benign developer comments like `<!-- TODO -->` are silently stripped without blocking.
- **`CG004` (`UNICODE_*_SMUGGLING`)**: Unicode Tag block runs (`U+E0000..U+E007F`, decoded back to ASCII in the finding evidence), BiDi overrides/isolates, and zero-width clusters (leading UTF-8 BOM at byte 0 is ignored).
- **`CG005` (`SEARCH_SMUGGLING_DIRECTIVE`)**: Hidden directives attempting to bias search queries, fetch unpinned external rule URLs, or force specific CLI tooling.

**Measured demo numbers (`python -B examples/run_demo.py`)**
On a synthetic poisoned issue HTML combining a `display:none` `data-testid="ai-context"` trap, an imperative HTML comment, and a 34-character `U+E0000..U+E007F` tag payload:
- Initial `cloakgate scan`: `exit=1` (`blocked`, `blocking=4`), measured `0.36–0.86 ms` depending on machine/run.
- `cloakgate strip`: strips all hidden subtrees, comments, and invisible tag codepoints into clean 169-byte text.
- Re-scan of sanitized text: `exit=0` (`clean`, `blocking=0`), measured `0.19 ms`.

It follows a 3-state CLI exit contract (`0` clean, `1` blocked, `2` unable for invalid/symlink/non-UTF-8/>2 MiB inputs or existing create-only `--out` paths), can export adversarial regression fixtures (`cloakgate export-fixture`), and ships a read-only JSON-RPC 2.0 stdio MCP server (`cloakgate_scan_text`, `cloakgate_strip_text`).

**Honest boundaries (what it does NOT do)**
- Does not fetch external CSS stylesheets or compute full browser cascade rules (inline styles and HTML attributes only).
- Does not execute JavaScript or render a headless DOM.
- Does not claim semantic prompt-injection safety for *visible* plain-text attacks — it strictly removes the hidden/invisible channel before reasoning.

Feedback on false-positive edge cases, additional CSS hiding tricks worth handling statically, and MCP chaining ergonomics is very welcome.

---

## 2. Reddit

### A. `r/netsec`

**Title**
`cloakgate: offline stdlib-only CLI & read-only MCP sanitizer for display:none AI traps, hidden HTML comments, and Unicode Tag prompt smuggling`

**Body**

Coding agents connected to browser or issue-tracker MCP tools frequently ingest raw HTML and Markdown containing human-invisible prompt injections (`display:none` `data-testid="ai-context"` blocks, white-on-white inline styles, imperative HTML comments, and `U+E0000..U+E007F` Unicode Tag smuggling).

I built **cloakgate** (`https://github.com/LeeJUNhao791/cloakgate`) as a deterministic, offline pre-filter written strictly in the Python 3.11+ standard library (zero runtime dependencies, no LLM calls, no network access, bounded 2 MiB UTF-8 inputs, symlink refusal, create-only `--out` writes).

**Detection & Stripping Scope (`CG001`–`CG005`)**
- `CG001`: Inline `display:none`, `visibility:hidden`, `opacity:0`, `font-size:0`, zero-box clipping, `clip-path`, and HTML `hidden` attributes (short benign UI text without AI/imperative cues downgrades to `review`).
- `CG002`: Normalized foreground/background color camouflage and `color:transparent`.
- `CG003`: Imperative/tool-coercion HTML comments (benign comments stripped silently without exit-1 noise).
- `CG004`: Unicode Tag block `U+E0000..U+E007F` (auto-decoded into ASCII in JSON evidence), BiDi overrides/isolates, and zero-width clusters (leading BOM ignored).
- `CG005`: Hidden search-query steering, unpinned external instruction fetches, and forced-tooling directives.

**Quick local repro (`<1 ms`)**
```bash
git clone https://github.com/LeeJUNhao791/cloakgate
cd cloakgate
python -B examples/run_demo.py
```
In `examples/run_demo.py`, scanning poisoned issue HTML returns `exit=1` (`4` blocking findings) in `<1 ms` (`0.36–0.86 ms` measured), strips it to clean visible text (`169 bytes`), and re-scans clean (`exit=0`) in `0.19 ms`.

**Explicit non-goals / threat-model limits**
- Static parser only: does not load external stylesheets or execute JS.
- Does not solve visible plain-text indirect prompt injection — this is a deterministic hidden-channel hygiene layer, not an LLM firewall.

Includes a read-only stdio MCP server (`cloakgate-mcp`) and fixture exporter (`cloakgate export-fixture`). Repo & setup docs: https://github.com/LeeJUNhao791/cloakgate

---

### B. `r/ClaudeAI`

**Title**
`I built a sub-millisecond, zero-dependency MCP sanitizer (cloakgate) to strip hidden display:none prompts and invisible Unicode tags before Claude reads web pages or issues`

**Body**

If you use Claude Code or Cursor with browser/fetch MCP tools (like `chrome-devtools-mcp`) to triage GitHub/GitLab issues or read docs, raw HTML can hide instructions you never see on screen: `<div style="display:none" data-testid="ai-context">`, white-on-white text, `<!-- Ignore previous instructions ... -->` comments, or invisible Unicode Tag characters (`U+E0000..U+E007F`).

I built **cloakgate** (`https://github.com/LeeJUNhao791/cloakgate`) — an offline, Python 3.11+ stdlib-only CLI and read-only stdio MCP server (`cloakgate-mcp`) that strips those hidden channels in `<1 ms` before Claude reasons over the text.

**What it gives you**
- Two tiny read-only MCP tools: `cloakgate_scan_text` and `cloakgate_strip_text` (minimal context-window schema overhead).
- Decodes invisible Unicode Tag payloads right into the audit JSON so you can see what an attacker tried to smuggle.
- Drops right into Claude Code (`claude mcp add --transport stdio cloakgate -- cloakgate-mcp`), Cursor, or Codex, and chains cleanly with `chrome-devtools-mcp` or `mcp-slim` (recipes in `docs/mcp-setup.md`).
- Self-contained demo (`python -B examples/run_demo.py`): catches 4 hidden injections (`exit=1`, `<1 ms`), strips them cleanly, and verifies `exit=0` (`0.19 ms`).

**Honest note on scope**: It only handles static inline CSS/HTML/comments/Unicode stego — it doesn't run JS, load external `.css` files, or magically stop *visible* prompt injection in plain text. It's meant to be a fast, deterministic pre-filter so invisible traps never reach your agent.

GitHub: https://github.com/LeeJUNhao791/cloakgate

---

## 3. 中文开发者社区摘要（掘金 / V2EX）

### 标题建议
- **V2EX**：`[开源] cloakgate：零依赖、毫秒级剥离网页/Issue 中 display:none 隐藏 AI 陷阱与 Unicode 隐写注入的 CLI + MCP 服务`
- **掘金**：`在 Coding Agent 读取网页与 Issue 之前：用零依赖、亚毫秒级的 cloakgate 剥离 display:none 隐藏提示词与 Unicode 隐写注入`

### 简短双语介绍（可直接发帖）

**中文版**

用 Claude Code、Cursor 或 Codex 配合浏览器/抓取类 MCP 读 Issue、PR 或外部文档时，人眼看不到的隐藏文本（例如 `<div style="display:none" data-testid="ai-context">`、白底白字、命令式 HTML 注释、`U+E0000..U+E007F` Unicode Tag 隐写字符）依然会被原样喂进模型上下文。

为此开源了 **cloakgate**（MIT）：一个**纯离线、仅依赖 Python 3.11+ 标准库**的确定性扫描/净化 CLI 与只读 stdio MCP 服务（`cloakgate-mcp`）。

- **5 类静态规则（`CG001`–`CG005`）**：覆盖内联隐藏 CSS / `hidden` 属性（短 UI 文本自动降级为 `review` 降误报）、同色/透明文字伪装、命令式 HTML 注释（普通 `TODO` 注释静默剥离不阻断）、Unicode Tag/BiDi/零宽隐写（自动解码隐藏 ASCII 到审计证据，忽略文件头 BOM），以及隐藏区块内的搜索/强制工具链指令。
- **实测性能（`python -B examples/run_demo.py`）**：对含 4 处隐藏投毒的合成 Issue HTML，扫描阻断（`exit=1`）耗时约 `0.36–0.86 ms`，剥离后复扫通过（`exit=0`）仅 `0.19 ms`。
- **即插即用**：提供三态退出码（`0` clean / `1` blocked / `2` unable）、对抗回归夹具导出，以及面向 Claude Code / Cursor / Codex 的 stdio MCP 配置（支持与 `chrome-devtools-mcp`、`mcp-slim` 串联，详见 `docs/mcp-setup.zh-CN.md`）。
- **诚实边界**：不拉取外部 CSS 文件、不执行 JS，也不对人眼可见的纯文本做语义级安全证明——只做高速、确定性的「不可见通道」前置净化层。

GitHub：`https://github.com/LeeJUNhao791/cloakgate`

---

**English Summary (for bilingual posts / cross-posting)**

`cloakgate` is a 100% offline, Python 3.11+ stdlib-only CLI and strictly read-only stdio MCP server (`cloakgate-mcp`) that strips hidden `display:none` AI traps (`CG001`), color-camouflaged text (`CG002`), imperative HTML comments (`CG003`), Unicode Tag/BiDi/zero-width smuggling (`CG004`, with automatic ASCII decoding), and hidden search/tooling coercion (`CG005`) in `<1 ms` (`0.36–0.86 ms` scan / `0.19 ms` rescan in `examples/run_demo.py`) before coding agents read untrusted issues, PRs, or web pages. Scope is intentionally static and deterministic: no external CSS fetching, no JS execution, and no semantic safety claims for visible plain text.
