# 日报输出模板与写作规则

LLM 拿到 `collect_today.py` 的 JSON 输出后，按本文件渲染。

## 数据源信号强度（整理时按可信度取舍）

| 源 | 信号强度 | 用途 |
|---|---|---|
| `git.commits` | ★★★★★ | 直接列出；diff hunks 给出函数级改动证据 |
| `files.file_changes` | ★★★★ | 用 `preview.markdown_headers` / `code_definitions` 写"改了什么" |
| `ai_sessions.sessions` | ★★★★ | 补充 LLM 协作；跨工具同项目合并 |
| `browser.visits` | ★★★ | 单独成段（调研主题）；按域名主题归类 |
| `shell.commands` | ★★（untimed 时 ★） | 辅助；untimed 时不要时序下结论 |

---

## 输出格式

```markdown
# 日报 · {date} · {user_name}

## 今日工作

### {项目1}
- **{做了什么}**：{具体改动}；目的是 {为什么}
- **{做了什么}**：...

### {项目2}
- ...

## 调研主题
- {域名/主题}：{N 次访问}，{推测目的}
- ...

## 明日计划
- {基于今日未完成项 + 自然延续，给出 2-4 条建议}

---
*由 daily-report skill 自动生成于 {generated_at}*
*数据源：ai_sessions {N1} · git {N2} · shell {N3}{ (untimed)} · files {N4} · browser {N5}*{ · icafe {N6}}*
```

---

## 写作规则（核心）

### 1. 每条 bullet 必须含「**做了什么** + **为什么**」

格式：`**动词+对象**：具体改动；目的是 XXX`

LLM 整理时，**做了什么**来自数据源证据，**为什么**来自推断（基于改动模式、commit message、文档标题）。如果实在推断不出目的，宁可写「目的待补充」，不要硬编。

#### 示例

✅ **好的 bullet**：
- **重构 Pi 服务端入口**：把场景路由从单体 `server.ts` 拆分到新建的 `server-new.ts`，提取 `Scene` 接口；目的是为后续多场景并行（写作 / 阅读 / 出题）做架构准备
- **新增场景目录 `scenes/`**：定义统一场景协议，迁移 `writing_base.yaml` 作为首个场景实例；目的是配合 server-new 完成场景化改造的第一步
- **更新教学文档《Auto-Research 教师 Prompt 自动研究闭环》**：补充第 3 节"研究闭环触发条件"；目的是把抽象设计落地为可执行 prompt

❌ **不好的 bullet**（被禁止）：
- 调整了 server-new.ts（没说改了什么、为什么）
- 修改了若干文件（信息量为零）
- 重构服务端（空洞的动词）

### 2. 项目分组优先

主分组键：`files.file_changes[].project` + `git.commits[].repo`。
跨源同项目数据合并。组数 2-5；少于 2 单组；多于 5 把小的合并「其他」。

### 3. 如何使用各源的「证据」

| 源字段 | 用法 |
|---|---|
| `git.commits[].subject` | 直接作为该 commit 的 "做了什么" 主语 |
| `git.commits[].hunks` | 每个 file 的 hunk contexts（如 `def train_loop`）作为 "改了什么" 的具体证据 |
| `git.commits[].files_changed` | 列出影响范围 |
| `files[].preview.markdown_headers` | 文档类工作：从新增/改动的 H1/H2 推断主题 |
| `files[].preview.code_definitions` | 代码类工作：从 `function X` `class Y` 列表推断模块边界 |
| `files[].preview.yaml_top_keys` / `json_top_keys` | 配置类：从 key 名推断配置维度 |
| `ai_sessions.sessions[].first_user_messages[0]` | 任务首条 prompt 是最强的"目的"信号 |
| `browser.visits[].domain` + `samples[].title` | 推断调研主题，不单独成工作 bullet |

### 4. 「调研主题」段（独立成段）

不要把浏览器访问塞进项目段。单独写一段：

```markdown
## 调研主题
- GitHub（12 次）：浏览了 triwrite、cursorpool 等仓库——配合 Triwrite 开发的依赖调研
- 内部知识库 ku.baidu-int.com（12 次）：查阅教学 Prompt 上下文工程相关文档
- bing（4 次）：搜索 TypeScript 场景化框架设计资料
```

写法：
- 按 visit_count 倒序，top 3-5 个域名各一条
- 每条含：域名（次数）+ 推测主题（从 `samples[].title` 提炼）
- 内部平台（*.baidu-int.com）一律给出业务名（iCafe/iCode/iPipe/知识库）

### 5. 一条 bullet 的长度

≤60 字（之前是 30，现在允许更长以容纳"为什么"）。但仍要紧凑。
**做了什么** ≤25 字，**目的** ≤25 字。

### 6. 明日计划的依据

- 某项目今日工作明显未完成（debug 中、待验证），优先列入
- 周期性工作自然延续
- 不超过 4 条，动词开头：`完成` / `验证` / `推进` / `对接`
- 让用户能直接照做

### 7. 数据源署名

尾部「数据源」行必须列出每个 collector 的有效计数（包括 0）。
`shell.untimed == true` 时加注 `（untimed）`。

### 8. 边界情形

| 情形 | 处理 |
|------|------|
| 所有源都为 0 | 输出空日报，`今日工作` 下写 `_（无任何今日活动记录）_` |
| 只有 browser 有数据 | 写「今日以调研/阅读为主」，详细展开调研主题段，工作段写 `_（无代码或文档改动）_` |
| 只有 shell untimed 有数据 | 写「检测到近期命令活动（无法精确归到本日）」，列前 5 条命令，标注不确定性 |
| `files.file_count` > 200 的项目 | 视为「批量改动」（如生成代码、依赖更新），用一条 bullet 概括范围，**不要逐文件列**，挑 3-5 个有代表性的文件写预览 |
| `git.commits` 中 author 不是用户本人 | 仍然列出，但标注 `（与他人协作的仓库）` |
| 文件 preview 为空（无 headers/definitions） | 不要硬编内容；只描述路径与大小 |

### 9. 不要做的事

- 不写踩坑分析、改进建议、风险评估（那是周报的活）
- 不写感悟、不 emoji、不加分点
- 不为了让日报「丰满」把同件事拆成多条 bullet
- 不暴露原始文件绝对路径或 commit message 中的内部代号（除非用户已配置 alias）
- **不编造改动细节**：如果 preview 里只有 `function auth_login`，可以写「调整 `auth_login` 函数」，但不能写「修复了 token 校验的越界 bug」（除非 commit message 明说）
