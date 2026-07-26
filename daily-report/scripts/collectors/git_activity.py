"""Git 活动采集：扫描配置的项目目录，提取当日 commit。

为什么这个最重要：commit 是「今天产出了什么」最硬的证据，
比 AI 工具会话更稳定（不依赖工具是否落盘）。

设计选择：
- 用 subprocess 调用 git，不引入第三方库（如 GitPython）
- author 默认从全局 git config 取，可在 prefs 中覆盖
- 只扫一层（每个 scan_dir 下的直接子目录 + scan_dir 本身），避免深扫整个 home
"""

from __future__ import annotations

import os
import subprocess
from datetime import datetime
from pathlib import Path

from ._common import expand_path, match_any_pattern


def collect(start: datetime, end: datetime, prefs: dict) -> dict:
    scan_dirs = [expand_path(d) for d in (prefs.get("scan_dirs") or ["~/Projects"])]
    author = prefs.get("git_author") or _global_git_email() or None
    exclude = prefs.get("exclude_project_patterns") or []

    since = start.strftime("%Y-%m-%d 00:00:00")
    until = end.strftime("%Y-%m-%d 00:00:00")

    commits = []
    repos_seen = set()
    for scan_dir in scan_dirs:
        if not os.path.isdir(scan_dir):
            continue
        candidates = _find_git_repos(scan_dir)
        for repo in candidates:
            if repo in repos_seen:
                continue
            repos_seen.add(repo)
            repo_name = os.path.basename(repo)
            if match_any_pattern(repo, exclude):
                continue
            commits.extend(_commits_in_repo(repo, repo_name, since, until, author))

    commits.sort(key=lambda c: c["ts"], reverse=True)
    return {"commits": commits}


def _global_git_email() -> str | None:
    try:
        r = subprocess.run(
            ["git", "config", "--global", "user.email"],
            capture_output=True, text=True, timeout=3,
        )
        if r.returncode == 0:
            return r.stdout.strip() or None
    except (subprocess.SubprocessError, OSError):
        pass
    return None


def _find_git_repos(scan_dir: str) -> list[str]:
    """返回 scan_dir 本身（若是 git 仓库）+ 其一级子目录中的 git 仓库。

    只扫一层是为了平衡覆盖度和性能。如果用户项目嵌套深，可以加多个 scan_dir。
    """
    repos = []
    if os.path.isdir(os.path.join(scan_dir, ".git")):
        repos.append(scan_dir)
    try:
        for entry in sorted(os.listdir(scan_dir)):
            sub = os.path.join(scan_dir, entry)
            if os.path.isdir(os.path.join(sub, ".git")):
                repos.append(sub)
    except OSError:
        pass
    return repos


def _commits_in_repo(repo: str, repo_name: str, since: str, until: str,
                     author: str | None) -> list[dict]:
    """用 git log 拉当日 commit。失败（非仓库、二进制冲突等）静默跳过。"""
    fmt = "%H%x1f%ad%x1f%s%x1f%an"
    cmd = [
        "git", "-C", repo, "log",
        "--since", since,
        "--until", until,
        f"--pretty=format:{fmt}",
        "--date=iso-strict",
    ]
    if author:
        cmd.extend(["--author", author])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
    except (subprocess.SubprocessError, OSError):
        return []
    if r.returncode != 0:
        return []

    results = []
    for line in r.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\x1f")
        if len(parts) < 4:
            continue
        sha, ts_str, subject, author_name = parts[0], parts[1], parts[2], parts[3]
        # 统计改动行数 + 提取 hunk headers（函数级变更信号）
        stats = _commit_stats(repo, sha)
        results.append({
            "repo": repo_name,
            "repo_path": repo,
            "sha": sha,
            "ts": ts_str,
            "subject": subject,
            "author": author_name,
            **stats,
        })
    return results


def _commit_stats(repo: str, sha: str) -> dict:
    """提取文件级统计 + 函数/段落级 hunk headers。

    hunk_headers 来自 `git show --unified=0` 的 `@@ ... @@` 行，
    能反映"哪些函数/类被改了"，但不包含具体 diff 内容（避免 token 爆炸 + 隐私）。
    """
    try:
        r = subprocess.run(
            ["git", "-C", repo, "show", "--stat", "--format=", "--unified=0", sha],
            capture_output=True, text=True, timeout=5,
        )
        if r.returncode != 0:
            return {}
        files_changed = []
        insertions = 0
        deletions = 0
        hunks_by_file = {}
        current_file = None

        for line in r.stdout.splitlines():
            # 文件统计行：`path.ts            | 12 +++++---`
            if "|" in line and not line.startswith(" "):
                fpath_part = line.rsplit("|", 1)[0].strip()
                if fpath_part and "/" in fpath_part or "." in fpath_part:
                    # 去掉 b/ a/ 前缀
                    for prefix in ("b/", "a/"):
                        if fpath_part.startswith(prefix):
                            fpath_part = fpath_part[2:]
                            break
                    current_file = fpath_part
                    files_changed.append(fpath_part)
                    counts = line.rsplit("|", 1)[1].strip()
                    for tok in counts.split():
                        if tok.endswith("+") and tok[:-1].isdigit():
                            insertions += int(tok[:-1])
                        elif tok.endswith("-") and tok[:-1].isdigit():
                            deletions += int(tok[:-1])
                continue
            # hunk header：`@@ -10,3 +12,5 @@ def function_name(...)`
            if line.startswith("@@"):
                # 提取 @@ 后的函数/上下文标识
                marker = line.split("@@", 2)
                if len(marker) >= 3:
                    ctx = marker[2].strip()
                    if ctx and current_file:
                        hunks_by_file.setdefault(current_file, []).append(ctx)

        # 只保留每个文件前 5 个 hunk context（够给 LLM 推断改了什么）
        hunks_summary = {
            f: ctxs[:5] for f, ctxs in hunks_by_file.items() if ctxs
        }

        return {
            "files_changed": files_changed[:20],  # 上限保护
            "files_changed_count": len(files_changed),
            "insertions": insertions,
            "deletions": deletions,
            "hunks": hunks_summary,
        }
    except (subprocess.SubprocessError, OSError):
        return {}
