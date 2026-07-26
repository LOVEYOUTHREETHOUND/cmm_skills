# user-prefs.json 字段说明

## 文件位置

`~/.claude/skills/daily-report/user-prefs.json`

**该文件含个人信息，不进 git。** 第一次运行时由 skill 自动创建（带默认值）。

## 字段速查

```json
{
  "user_name": "陈淼",
  "output_dir": "~/Documents/daily-reports",

  "scan_dirs": ["~/Projects"],
  "default_project_aliases": {
    "triwrite_pi": "Triwrite 教学产品",
    "tools/daily-report": "daily-report skill"
  },
  "exclude_project_patterns": ["*/tmp/*"],

  "git_author": null,
  "shell_history_file": "~/.zsh_history",
  "shell_recent_n_if_untimed": 100,
  "exclude_command_patterns": ["ls", "cd", "pwd", "clear", "exit", "history"],

  "browser_profile": "Default",
  "browser_include_domains": [],
  "browser_exclude_domains": [],

  "icafe_export_dir": null,

  "collectors": {
    "ai_sessions": true,
    "git": true,
    "shell": true,
    "files": true,
    "browser": true,
    "icafe": false
  },

  "language": "zh"
}
```

## 字段分组

### 基础

- **`user_name`** (string, 必填)：日报标题与署名。
- **`output_dir`** (string, 默认 `~/Documents/daily-reports`)：落盘目录。文件名固定 `YYYY-MM-DD.md`，同日重跑覆盖。支持 `~` 展开。
- **`language`** (string, 默认 `zh`)：`zh` 或 `en`。

### 项目识别

- **`scan_dirs`** (array, 默认 `["~/Projects"]`)：扫描 git 仓库和文件改动的根目录列表。只扫一层（直接子目录 + 根本身）。如需扫嵌套深的目录，多配几个根。
- **`default_project_aliases`** (object, 默认 `{}`)：项目目录名 → 显示名映射。key 是子串匹配（任一包含即命中）。
- **`exclude_project_patterns`** (array, 默认 `[]`)：子串匹配，命中则跳过该 session/commit/file。用于排除临时调试目录。

### Git collector

- **`git_author`** (string, 默认 `null`)：commit 作者邮箱过滤。`null` 时从 `git config --global user.email` 自动取。设为空字符串 `""` 则不过滤（包含所有作者的 commit）。

### Shell collector

- **`shell_history_file`** (string, 默认 `~/.zsh_history`)：支持 zsh extended history（`: <ts>:0;cmd`）和 bash HISTTIMEFORMAT。
- **`shell_recent_n_if_untimed`** (int, 默认 `100`)：若历史文件无时间戳（未开 `setopt EXTENDED_HISTORY`），退化为取最近 N 条，输出会标 `untimed: true`，LLM 使用时会更谨慎。
- **`exclude_command_patterns`** (array)：默认排除 `ls/cd/pwd/clear/exit/history` 这类噪声命令。

**建议**：在 `~/.zshrc` 里加 `setopt EXTENDED_HISTORY INC_APPEND_HISTORY` 让 zsh 写时间戳，shell collector 才能精确按日过滤。

### Browser collector

- **`browser_profile`** (string, 默认 `"Default"`)：Chrome/Edge/Arc profile 名。
- **`browser_include_domains`** (array, 默认 `[]`)：白名单。空表示全部纳入（除黑名单外）。
- **`browser_exclude_domains`** (array, 默认内置视频/社交/购物网站)：黑名单子串匹配。

### iCafe collector

- **`icafe_export_dir`** (string, 默认 `null`)：iCafe 不像 git 那样有稳定的本地落盘格式。本 collector 采取「目录轮询」策略：如果你有定时同步 iCafe 卡片到本地的目录（比如自己写个 cron 拉），把这个目录配进来，按 mtime 提取当日卡片。
- 默认 `null` → collector 返回空，并在输出里有 `note` 字段说明。
- collector 默认在 `collectors.icafe: false` 关闭，要主动开启。

### Collectors 开关

- **`collectors`** (object)：每个 collector 的独立开关。覆盖默认 `COLLECTORS` 表里的 `default_on`。例如想临时禁用 browser：设 `"browser": false`。

## 写入时机

- 第一次运行时若文件不存在，用默认值创建
- 用户在请求里明确给出值时立即更新（如「把项目目录加上 ~/code」）
- 文件已存在时不主动改写
