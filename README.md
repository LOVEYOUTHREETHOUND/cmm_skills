# cmm_skills

个人提效工具集（Comate / Claude Code skills）。

每个子目录是一个独立 skill，可单独 symlink 到 `~/.comate/skills/`、`~/.claude/skills/` 或 `~/.trae-cn/skills/` 启用。

## Skills

| Skill | 简介 | 状态 |
|-------|------|------|
| [daily-report](./daily-report/) | 每日日报自动生成：聚合本地多源工作活动（AI 会话、Git commit、Shell 历史、文件改动、浏览器历史），按项目归类输出「今日工作 + 调研主题 + 明日计划」 | 可用 |
| [human-doc-writing](./human-doc-writing/) | 文档写作规范：约束标题层级、标点、句式、语气与结构，减少 AI 味、黑话和空泛表达，适用于说明文档、汇报材料、总结、公告、方案文档 | 可用 |

## 通用安装方式

```bash
# 1. Clone
git clone git@github.com:LOVEYOUTHREETHOUND/cmm_skills.git ~/tools/cmm_skills

# 2. 启用某个 skill（以 daily-report 为例）
ln -s ~/tools/cmm_skills/daily-report ~/.comate/skills/daily-report
# 或 Claude Code
ln -s ~/tools/cmm_skills/daily-report ~/.claude/skills/daily-report

# 3. 配置（首次运行会自动创建默认 user-prefs.json）
#    路径：~/.claude/skills/daily-report/user-prefs.json
```

## 设计原则（跨 skill 共享）

- **零交互默认**：高频任务不应每次问问题；配置一次走 JSON 落盘
- **确定性采集 + LLM 判断分离**：能用脚本干的事不用 LLM，避免幻觉
- **职责边界清晰**：一个 skill 只做一件事，不越界到相邻场景
- **个人信息不进 git**：所有 `user-prefs.json` / 输出报告 / token 缓存都在 `~/.claude/skills/` 或 `~/Documents/`，不在仓库里

## 共同约定

- OS：仅 macOS（路径假设 `~/Library/...`）
- Python：3.10+
- 各 skill 有独立 README，描述其前置条件与使用方式
- 个人配置文件名固定为 `user-prefs.json`，统一存在 `~/.claude/skills/<skill-name>/`

## License

仅供个人使用。
