---
name: daily-report
description: >
  每天生成一份日报：聚合本地多个工作数据源（AI 工具会话、Git commit、Shell 历史、
  文件改动、浏览器历史、可选 iCafe 卡片），按项目归类，输出「今日工作 + 明日计划」
  两段式 Markdown，同时落盘到 reports 目录并打印到终端。
  触发场景包括："写日报"、"今天做了什么"、"今天的日报"、"daily report"、
  "帮我生成日报"、"今天的日报跑一下"、"补昨天的日报"、"复盘下今天"。
  本 skill 与 ai-tool-history-audit（周报/审计）职责分离：日报（单日）→ 本 skill；
  周报/月报/任意时段回顾 → ai-tool-history-audit。
---

# Daily Report

每天自动汇总工作活动，生成结构化日报。覆盖 5+ 数据源，零交互。

**语言规则**: 默认中文；用户用英文则用英文。

**核心原则**: 零交互、稳定、不啰嗦。日报是高频任务，不能每天问问题。

---

## 适用范围与前置条件

### 适用范围

- **OS**：仅 macOS（路径假设 `~/Library/Application Support/...`）。Linux 的 Chrome 路径不同，需自行扩展 `browser_history._find_history_path`。Windows 不支持。
- **Shell**：默认 zsh。bash 也可（需 HISTTIMEFORMAT 才能精确按日过滤）。
- **语言**：默认中文输出。可配 `language: en` 切换英文。

### 必需依赖

| 依赖 | 用途 | 说明 |
|------|------|------|
| Python **3.10+** | 采集脚本（用了 PEP 604 类型语法） | 必装 |
| git | `git_activity` collector | 必装 |

### 可选依赖（缺失则对应 collector 返回空）

| 依赖 | 启用 collector | 备注 |
|------|---------------|------|
| Chrome / Edge / Arc | `browser_history` | macOS 路径自动识别 |
| Codex CLI | `ai_sessions` (codex 部分) | 需 `~/.codex/sessions/` 存在 |
| Claude Code | `ai_sessions` (claude_code 部分) | 需 `~/.claude/projects/` 存在 |
| Comate（带本地落盘） | `ai_sessions` (comate 部分) | 当前 Comate 默认不落盘 JSONL，本源可能为空 |
| zsh extended history | `shell_history` 精确过滤 | `~/.zshrc` 加 `setopt EXTENDED_HISTORY INC_APPEND_HISTORY` |
| iCafe 导出目录 | `icafe_cards` | 需用户配置 `icafe_export_dir` |

### 安装（注册到 Comate / Claude Code）

```bash
# Comate
ln -s /path/to/daily-report ~/.comate/skills/daily-report

# Claude Code
ln -s /path/to/daily-report ~/.claude/skills/daily-report
```

注册后，description 里的触发短语会自动激活。

### 配置文件

首次运行自动创建 `~/.claude/skills/daily-report/user-prefs.json`（**不进 git**）。
建议至少填 `user_name` 和 `scan_dirs`。详见 `references/config-spec.md`。

---

## 设计原则（执行时必须遵守）

1. **零交互默认**：除非用户首次运行且 `user-prefs.json` 不存在，否则不问问题。
2. **脚本采集，LLM 整理**：先用 `scripts/collect_today.py` 拿到确定性 JSON（多源聚合），再让 LLM 做语义整理。不要让 LLM 直接扫文件系统。
3. **不越界**：日报只输出「今日工作 + 明日计划」两段。不写踩坑、风险、改进建议。那是周报的活。

---

## Phase 0: 读配置

读取 `~/.claude/skills/daily-report/user-prefs.json`：

- **文件不存在**：用默认值创建（不阻塞执行），输出尾部提示用户填 `user_name`
- **文件存在**：直接使用

如果用户在请求里指定日期（如「补 7 月 20 号的日报」），用该日期；否则今天。

字段说明见 `references/config-spec.md`。

---

## Phase 1: 多源采集（确定性脚本）

执行：

```bash
python3 <skill-dir>/scripts/collect_today.py --date YYYY-MM-DD --pretty
```

`<skill-dir>` 是本 SKILL.md 所在目录的绝对路径。

可选参数：
- `--only git,shell` 只跑指定 collector
- `--skip browser` 跳过指定 collector
- `--config /path/to/prefs.json` 用非默认配置

### Collector 列表

| Collector | 默认 | 数据源 | 信号强度 |
|---|---|---|---|
| `ai_sessions` | 开 | Codex / Claude Code / Comate 会话 | ★★★★ |
| `git` | 开 | 配置目录下所有 git 仓库的当日 commit | ★★★★★ |
| `shell` | 开 | `~/.zsh_history` / `~/.bash_history` | ★★（untimed ★） |
| `files` | 开 | 配置目录下 mtime 落在当天的文件 | ★★★★ |
| `browser` | 开 | Chrome/Edge/Arc SQLite 历史库 | ★★★ |
| `icafe` | 关 | iCafe 导出目录（需配置） | ★★★★（若可用） |

### 输出 JSON 顶层结构

```json
{
  "date": "2026-07-26",
  "generated_at": "...",
  "collectors_run": ["ai_sessions", "git", "shell", "files", "browser"],
  "collectors_failed": [],
  "collectors_skipped": ["icafe"],
  "ai_sessions": { "sessions": [...] },
  "git": { "commits": [...] },
  "shell": { "commands": [...], "untimed": false, "total_recorded": 0 },
  "files": { "file_changes": [...], "total_files_changed": 0 },
  "browser": { "visits": [...], "total_visits": 0 },
  "icafe": { "cards": [], "note": "icafe_export_dir not configured" }
}
```

### 容错

单个 collector 报错不影响其他——失败的会进 `collectors_failed` 数组，LLM 在写作时跳过该源，并可在尾部数据源行标注 `（采集失败）`。

---

## Phase 2: 整理（LLM 工作）

读取 `references/report-template.md` 拿到模板、写作规则、信号强度表。

### 2.1 项目分组
- 主分组键：`files.file_changes[].project` + `git.commits[].repo`
- 跨源同项目数据合并
- 应用 `default_project_aliases` 做显示名替换
- 应用 `exclude_project_patterns` 过滤

### 2.2 内容提取（按信号强度取舍）
- **git commits**：每条 commit 一条 bullet，用 subject 做文案
- **files**：批量改动（>200 文件）只写一条概括；少则按文件主题归并
- **ai_sessions**：跨工具同项目合并；用首条 user message 提炼主题
- **browser**：仅作为辅助证据（"调研了 X" / "查阅了 Y"），不单独成 bullet
- **shell**：仅当其他源缺时作辅助；untimed 时不要时序下结论

### 2.3 写日报
按 `references/report-template.md` 渲染。注意：
- 每条 bullet ≤30 字，动词开头，含产出
- 项目数 2-5（少于 2 单组，多于 5 合并「其他」）
- 明日计划 2-4 条，基于今日未完成项 + 自然延续

---

## Phase 3: 输出

### 3.1 落盘
路径：`{output_dir}/YYYY-MM-DD.md`（默认 `~/Documents/daily-reports/YYYY-MM-DD.md`）

- 目录不存在则 `mkdir -p`
- 同日重跑直接覆盖，不询问
- 用 `write_file` 工具，不要 shell 重定向

### 3.2 控制台输出
完整 markdown 打印到终端，方便用户复制贴到飞书/如流/钉钉。

### 3.3 收尾提示（一行）
```
✓ 已写入 {path}（{session_n} 会话 / {commit_n} commits / {file_n} 文件 / {visit_n} 访问）
```
不解释、不总结、不问下一步。日报就是要快。

---

## 边界情形

| 情形 | 处理 |
|------|------|
| 用户指定日期是未来 | 仍然执行，所有源会返回 0，输出空日报 |
| 所有源都是 0 | 输出空日报，写 `_（无任何今日活动记录）_` |
| 想要周报/月报 | 不在本 skill 范围。明确告诉用户：「周报请用 ai-tool-history-audit」 |
| 某 collector 持续失败 | 在尾部数据源行标注；建议用户检查对应工具落盘路径 |

---

## 参考资料

| File | Contents |
|---|---|
| `references/report-template.md` | 输出模板、写作规则、信号强度表 |
| `references/config-spec.md` | `user-prefs.json` 全字段说明 |
| `scripts/collect_today.py` | 聚合器主入口 |
| `scripts/collectors/` | 各数据源采集器（ai_sessions / git_activity / shell_history / file_changes / browser_history / icafe_cards） |
| `README.md` | 工程化设计说明（给人看） |
