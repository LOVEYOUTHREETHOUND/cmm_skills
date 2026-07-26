# daily-report

每天自动生成一份结构化日报。覆盖多个工作数据源，按项目归类，输出「今日工作 + 明日计划」两段式 Markdown。

## 适用范围与前置条件

### OS / 环境

- **仅 macOS**。Chrome/Edge/Arc 历史路径假设 `~/Library/Application Support/...`。Linux 改 `browser_history._find_history_path` 即可；Windows 暂不支持（路径分隔符、Chrome 锁机制差异较大）。
- **Python 3.10+**（脚本用了 PEP 604 类型语法 `str | None`）。
- **Shell 默认 zsh**；bash 兼容但需 HISTTIMEFORMAT 才能按日过滤。

### 必需依赖

- `python3` ≥ 3.10
- `git`（命令行）

### 可选依赖

| 依赖 | 启用的 collector | 备注 |
|------|------------------|------|
| Chrome / Edge / Arc | `browser_history` | 自动识别 profile 路径 |
| Codex CLI | `ai_sessions` 的 codex 部分 | 需 `~/.codex/sessions/` 落盘 |
| Claude Code | `ai_sessions` 的 claude_code 部分 | 需 `~/.claude/projects/` 落盘 |
| zsh `EXTENDED_HISTORY` | `shell_history` 精确按日过滤 | 加到 `~/.zshrc`：`setopt EXTENDED_HISTORY INC_APPEND_HISTORY` |
| iCafe 导出目录 | `icafe_cards` | 需用户定时同步卡片到本地，配 `icafe_export_dir` |

### 安装

```bash
# 1. 把 daily-report 放到任意位置（推荐 ~/tools/daily-report）
# 2. 注册到 Comate（推荐）
ln -s ~/tools/daily-report ~/.comate/skills/daily-report

# 或注册到 Claude Code
ln -s ~/tools/daily-report ~/.claude/skills/daily-report

# 3. 配置 user-prefs.json（首次运行会自动创建默认配置）
#    路径：~/.claude/skills/daily-report/user-prefs.json
```

注册后，对 Comate 说「写日报」「daily report」「今天做了什么」即可触发。

## 为什么造这个轮子

已有的 `ai-tool-history-audit` 解决的是**周报/审计**场景：低频、需要深挖、可以接受多次问答。
日报是高频任务（一年 200+ 次），需求完全不同：

| 维度 | 周报 (audit) | 日报 (本 skill) |
|------|--------------|-----------------|
| 频率 | 每周 1 次 | 每天可能 1+ 次 |
| 时长 | 几分钟可接受 | 必须秒级出 |
| 交互 | 多轮问答 OK | 零交互 |
| 数据源 | AI 工具记录为主 | 所有工作活动 |
| 输出 | 完整报告（含踩坑、风险） | 两段式 markdown |

所以 daily-report 是**独立的工程**，不是 ai-tool-history-audit 的简化版。

## 设计原则

### 1. 多源采集 + 模块化 collector

```
collect_today.py (aggregator)
       │
       ├── collectors/ai_sessions.py     Codex / Claude Code / Comate
       ├── collectors/git_activity.py    git log --since --until
       ├── collectors/shell_history.py   ~/.zsh_history / ~/.bash_history
       ├── collectors/file_changes.py    os.walk + mtime filter
       ├── collectors/browser_history.py Chrome SQLite (read-only)
       └── collectors/icafe_cards.py     目录轮询（best-effort）
```

每个 collector：
- 独立模块，单文件，导出 `collect(start, end, prefs) -> dict`
- 单个失败不影响其他（aggregator 捕获异常进 `collectors_failed`）
- 可在 `user-prefs.json` 的 `collectors` 字段单独开关
- 命令行可用 `--only` / `--skip` 临时控制

### 2. 确定性采集 + LLM 判断分离

```
collect_today.py  →  JSON  →  LLM 整理  →  Markdown
   (脚本)          (结构化)   (语义)       (输出)
```

**为什么这么分**：
- 扫文件、查 SQLite、跑 git log —— 脚本干 100% 稳定，LLM 干会幻觉
- 项目分组、措辞、明日计划推断 —— LLM 干得好，脚本干不了
- 分离后每个 collector 可独立测试，LLM 行为可单独评估

### 3. 信号强度透明

不同源可信度不同。`references/report-template.md` 显式标了信号强度表，让 LLM 在组织时有取舍依据（如 `shell untimed` 数据不能据此时序下结论）。这是工程上诚实的设计——不假装所有数据同等可靠。

### 4. 零交互

`user-prefs.json` 落盘一次，之后每天 0 交互。所有可参数化的东西都在配置里，不在 prompt 里问。

### 5. 职责边界清晰

只做单日 + 表层 + 两段输出。不写踩坑、风险、改进建议——那是周报的活。
不读原始 jsonl 深挖——日报只要表层信息够用。

## 目录结构

```
daily-report/
├── SKILL.md                       主流程（LLM 入口）
├── README.md                      本文件
├── scripts/
│   ├── collect_today.py           聚合器主入口
│   └── collectors/
│       ├── __init__.py
│       ├── _common.py             时间窗口、路径解码等共享工具
│       ├── ai_sessions.py         AI 工具会话采集
│       ├── git_activity.py        Git commit 采集
│       ├── shell_history.py       Shell 历史采集
│       ├── file_changes.py        文件改动采集
│       ├── browser_history.py     浏览器历史采集
│       └── icafe_cards.py         iCafe 卡片采集（best-effort）
└── references/
    ├── report-template.md         输出模板 + 写作规则 + 信号强度表
    └── config-spec.md             user-prefs.json 字段说明
```

## 安装

把本目录放到任意位置（推荐 `~/tools/daily-report/`），通过 symlink 或 Comate skill 加载机制暴露给 Comate 即可。
个人配置文件 `~/.claude/skills/daily-report/user-prefs.json` 第一次运行时自动创建。

## 使用

直接对 Comate 说：

- 「写今天的日报」
- 「补 7 月 20 号的日报」
- 「daily report」
- 「今天做了什么」

输出：
1. 写入 `~/Documents/daily-reports/YYYY-MM-DD.md`
2. 同时打印到终端

## 依赖

- Python 3.8+（标准库，无第三方依赖）
- git（用于 git_activity collector）
- 至少一个 collector 有当日数据（否则输出空日报）

## 单独测试 collectors

```bash
# 跑全部
python3 scripts/collect_today.py --date $(date +%Y-%m-%d) --pretty

# 只跑 git + files
python3 scripts/collect_today.py --only git,files --pretty

# 跳过 browser
python3 scripts/collect_today.py --skip browser
```

## 信号强度说明

| 源 | 信号强度 | 说明 |
|---|---|---|
| git commit | ★★★★★ | 最硬证据：今天产出了代码 |
| 文件改动 | ★★★★ | 大范围改动可能含生成代码（噪声），需结合 commit 看 |
| AI 工具会话 | ★★★★ | 与 LLM 协作的内容，但未必有产出 |
| 浏览器历史 | ★★★ | 调研/查 issue 的信号，需过滤视频/社交 |
| Shell 历史 | ★★ | untimed 时只能取最近 N 条，不可据此时序推断 |
| iCafe 卡片 | ★★★★ | 若有导出目录配置则强；否则不可用 |

## 不进 git 的东西

- `~/.claude/skills/daily-report/user-prefs.json` — 个人信息
- `~/Documents/daily-reports/*.md` — 日报产出（含工作内容）
- 浏览器 SQLite 副本（运行时临时文件，自动清理）

## 设计取舍

| 取舍 | 选择 | 理由 |
|------|------|------|
| 单文件 vs 多文件 collectors | 多文件 | 每个源独立演进，新增源不影响老的 |
| 配置在 prompt 还是文件 | 文件 | 高频任务不能每次问 |
| 同日重跑覆盖 vs 加版本 | 覆盖 | 日报是「当天的事实」，重跑就是修正 |
| 用现成 audit skill vs 新写 | 新写 | 需求差异太大，复用反而别扭 |
| shell 无时间戳时怎么办 | 退化为最近 N 条 + 标注 untimed | 既利用数据又不假装可信 |
| Chrome 锁文件怎么办 | 复制到临时文件再只读打开 | 标准做法，不污染用户环境 |
| iCafe 不直接调 API | 目录轮询 | 内部 API 会变；让用户用专门 skill 同步 |

## 已知限制

- **iCafe collector 弱**：不直接调 API。要靠用户自己定时同步卡片到本地目录。未来可加内置同步逻辑。
- **Shell history 默认无时间戳**：除非用户在 `~/.zshrc` 加 `setopt EXTENDED_HISTORY`，shell 信号不可靠。
- **scan_dirs 只扫一层**：嵌套深的代码 monorepo 可能要配多个根。
- **不支持 Windows**：路径和 Chrome history 路径都是 POSIX / macOS 假设。
