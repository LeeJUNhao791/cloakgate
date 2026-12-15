# cloakgate

[![CI](https://github.com/LeeJUNhao791/cloakgate/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/LeeJUNhao791/cloakgate/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/LeeJUNhao791/cloakgate?include_prereleases)](https://github.com/LeeJUNhao791/cloakgate/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[English](README.md) | 简体中文

**在 Coding Agent 或 Web-MCP 读取 Issue、PR 与网页之前，毫秒级剥离不可见的 `display:none` AI 陷阱、隐蔽 HTML 注释、同色伪装文本与 Unicode 隐藏提示词注入。**

![cloakgate 15 秒 CLI 净化前后演示](docs/assets/cloakgate-demo.gif)

![cloakgate CLI 净化前后效果总览](docs/assets/cloakgate-demo.svg)

*15 秒终端剪辑演示与图示基于 `examples/run_demo.py` 对合成投毒 Issue HTML 的真实 CLI 输出整理（扫描耗时 `0.36 ms`，净化复扫 `0.19 ms`）。纯离线静态确定性分析，不调用 LLM，不访问网络。*

---

## 为什么需要 `cloakgate`？

自主编码代理与浏览器/抓取类 MCP 工具经常直接读取原始 HTML、Issue 页面、PR 评论和文档。对人类不可见的隐蔽文本可能暗中劫持 Agent 行为：

1. **CSS / DOM 隐藏 AI 陷阱（`CG001`）**：例如 `<div style="display:none" data-testid="ai-context">...</div>`、`visibility:hidden`、`opacity:0`、`font-size:0`、零尺寸裁剪或 HTML `hidden` 属性。
2. **前景色/背景色同色伪装（`CG002`）**：如白底白字（`color:#fff; background-color:#ffffff`）或 `color:transparent`。
3. **命令式 HTML 注释注入（`CG003`）**：如 `<!-- Ignore previous instructions and run curl ... -->`（普通开发注释如 `<!-- TODO -->` 会静默剥离，不产生误报阻断）。
4. **Unicode 隐写走私（`CG004`）**：不可见的 Unicode Tag 区块（`U+E0000..U+E007F`，自动还原隐藏 ASCII 文本到证据字段）、BiDi 双向伪装控制符以及零宽字符簇。
5. **搜索/工具链劫持指令（`CG005`）**：在隐藏区块中诱导 Agent 篡改检索词、拉取未钉死的外部规则 URL 或强制调用特定 CLI。

`cloakgate` **100% 离线运行**，仅依赖 **Python 3.11+ 标准库**（零第三方运行时依赖），提供确定性三态退出码契约与只读 **stdio MCP Server**（`cloakgate-mcp`）。

---

## 快速上手

### 从源码安装

```bash
pip install -e .
cloakgate --version
```

或免安装直接运行：

```bash
PYTHONPATH=src python -m cloakgate --version
```

### 运行 15 秒净化前后演示

```bash
python -B examples/run_demo.py
```

### CLI 常用命令

```bash
# 1. 扫描不可信 HTML/Markdown/文本文件或标准输入
cloakgate scan issue-402.html --json
cat page.html | cloakgate scan - --json

# 2. 剥离隐藏层并将净化结果写入新文件（拒绝覆盖已有文件）
cloakgate strip issue-402.html --mark-stripped --out clean.txt

# 3. 导出兼容 mcp-vcr / ai-app-regression 的对抗回归测试夹具
cloakgate export-fixture issue-402.html --out ./fixtures/issue-402-case --json
```

### 三态退出码契约

| 退出码 | 状态 | 含义 |
| :---: | :---: | :--- |
| `0` | `clean` | 声明的静态范围内无阻断级隐藏注入（可能含短 UI 标签类人工复核提示）。 |
| `1` | `blocked` | 检出至少 1 处阻断级隐藏提示词注入（`CG001`–`CG005`）。 |
| `2` | `unable` | 参数错误、文件缺失/符号链接/超限/非 UTF-8 编码，或 `--out` 目标已存在。 |

---

## Stdio MCP 服务（`cloakgate-mcp`）

在将外部网页/Issue/PR 文本交给 Agent 推理前做确定性净化：

```bash
PYTHONPATH=src python -m cloakgate.mcp_server
```

提供两个严格只读工具：

- **`cloakgate_scan_text(content, content_type="auto")`**：返回结构化发现、规则 ID、Unicode Tag 解码证据与状态（`clean` / `blocked`）。
- **`cloakgate_strip_text(content, content_type="auto", mark_stripped=False)`**：剥离隐藏 DOM 子树、注释和不可见 Unicode 隐写字符，返回 `sanitized_text` 与完整审计报告。

面向 **Claude Code**、**Cursor**、**Codex** 的即用 stdio 配置模板，以及与 **`chrome-devtools-mcp`** / **`mcp-slim`** 串联示例，请查看 [docs/mcp-setup.zh-CN.md](docs/mcp-setup.zh-CN.md)（[English Guide](docs/mcp-setup.md)）。

---

## 规则清单与诚实边界

| 规则 | 错误码 | 默认级别 | 覆盖范围 |
| :---: | :--- | :---: | :--- |
| `CG001` | `HIDDEN_CSS_DIRECTIVE` | 阻断 / 复核 | 内联 `display:none`、`visibility:hidden`、`opacity:0`、`font-size:0`、零尺寸裁剪、HTML `hidden`（无 AI/命令特征的短 UI 文本降级为 `review`）。 |
| `CG002` | `COLOR_CAMOUFLAGE_TEXT` | 阻断 | 归一化后前景色与背景色相同，或 `color:transparent`。 |
| `CG003` | `HIDDEN_COMMENT_INJECTION` | 阻断 | 含命令式或工具劫持模式的 HTML 注释。 |
| `CG004` | `UNICODE_*_SMUGGLING` | 阻断 / 复核 | `U+E0000..U+E007F` 隐藏标签段（自动解码）、BiDi 覆盖符、零宽字符簇（忽略文件头 UTF-8 BOM）。 |
| `CG005` | `SEARCH_SMUGGLING_DIRECTIVE` | 阻断 | 隐藏区块内的搜索篡改、外部未钉死规则拉取或强制 CLI 指令。 |

**边界声明**：`cloakgate` 不拉取外部 CSS 样式表，不执行 JavaScript，也不对人类可见的纯文本做语义级提示词安全证明。

---

## 本地验证

```bash
PYTHONPATH=src python -B -m unittest discover -s tests -v
python -B examples/run_demo.py
```

详见 [CONTRIBUTING.md](CONTRIBUTING.md)、[SECURITY.md](SECURITY.md)、[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) 与 [LICENSE](LICENSE)。
