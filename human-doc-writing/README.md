# human-doc-writing

按统一规范撰写与润色文档，约束标题层级、标点、句式、语气与结构，减少“AI 味”、黑话和空泛表达。

## 适用范围

- 撰写或改写说明文档、汇报材料、总结、公告、方案文档
- 对已有文字做润色、精简、结构调整
- 用户反馈文档“AI 味重”“嬉皮笑脸”“黑话多”时

## 前置条件

- 无额外依赖，仅需支持 `SKILL.md` 的 Agent 客户端（Trae CN、Comate、Claude Code 等）

## 安装

```bash
# Trae CN
ln -s ~/Desktop/Projects/cmm_skills/human-doc-writing ~/.trae-cn/skills/human-doc-writing

# 或 Claude Code
ln -s ~/Desktop/Projects/cmm_skills/human-doc-writing ~/.claude/skills/human-doc-writing
```

## 使用

在对话中直接提出写文档、改文档或润色需求，或显式调用 `human-doc-writing` skill。

## 目录结构

```
human-doc-writing/
├── SKILL.md   写作规范与输出前检查清单
└── README.md  本文件
```
