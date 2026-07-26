"""文件改动采集：扫配置目录下 mtime 落在窗口内的文件。

只看文件名、路径和**结构化预览**（不读完整内容，避免 token 爆炸和敏感泄露）。
按目录聚类，给 LLM 一个「今天在哪里改东西」的信号。

预览策略（按文件类型）：
- markdown / mdx: 提取所有 H1/H2 标题（结构信号强）
- ts/tsx/js/jsx/py/go/rs: 提取 function/class/export/def 等定义行
- yaml/yml/json/toml: 提取顶层 key
- 其他文本: 不预览，只给路径和大小
- 二进制 / >10KB / 敏感模式（.env, secrets, keys）: 跳过预览
"""

from __future__ import annotations

import os
import re
from collections import defaultdict
from datetime import datetime

from ._common import expand_path, match_any_pattern


# 跳过这些目录（性能 + 噪声）
SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__",
    ".next", ".cache", "dist", "build", ".idea", ".vscode",
    "target", ".DS_Store", ".turbo", ".parcel-cache",
}
SKIP_EXT = {".pyc", ".pyo", ".log", ".lock", ".cache", ".map"}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB（统计层）
MAX_PREVIEW_FILE_SIZE = 1024 * 1024  # 1MB；超过则不预览（避免读超大文件）
MAX_PREVIEW_READ = 10 * 1024     # 10KB；单次预览最多读这么多
MAX_FILES_PER_PROJECT = 30       # 每个项目最多保留 N 个文件给 LLM
MAX_PREVIEWS_PER_PROJECT = 8     # 其中最多 N 个带预览（控制 token）

# 敏感文件模式（不预览）
SENSITIVE_PATTERNS = re.compile(
    r"(^|/)(\.env|secrets?|credentials?|id_rsa|id_ed25519|\.npmrc|\.pypirc|"
    r"\.aws|\.ssh|cookie|token|apikey)",
    re.IGNORECASE,
)

# 各类文件的「定义行」正则
CODE_DEF_PATTERNS = {
    ".ts": re.compile(r"^\s*(export\s+)?(async\s+)?(function|class|const|interface|type|enum)\s+\w+"),
    ".tsx": re.compile(r"^\s*(export\s+)?(async\s+)?(function|class|const|interface|type|enum)\s+\w+"),
    ".js": re.compile(r"^\s*(export\s+)?(async\s+)?(function|class|const)\s+\w+"),
    ".jsx": re.compile(r"^\s*(export\s+)?(async\s+)?(function|class|const)\s+\w+"),
    ".py": re.compile(r"^\s*(async\s+)?def\s+\w+|^\s*class\s+\w+"),
    ".go": re.compile(r"^\s*func\s+\w+|^\s*type\s+\w+"),
    ".rs": re.compile(r"^\s*(pub\s+)?(fn|struct|enum|trait|impl)\s+\w+"),
    ".java": re.compile(r"^\s*(public|private|protected)?\s*(static)?\s*(class|void|interface)\s+\w+"),
}
MD_HEADER = re.compile(r"^#{1,3}\s+\S")
YAML_TOP_KEY = re.compile(r"^([A-Za-z_][\w\-]*):")


def collect(start: datetime, end: datetime, prefs: dict) -> dict:
    scan_dirs = [expand_path(d) for d in (prefs.get("scan_dirs") or ["~/Projects"])]
    exclude = prefs.get("exclude_project_patterns") or []
    include_hidden = bool(prefs.get("include_hidden_files"))

    by_dir = defaultdict(list)
    total = 0

    for scan_dir in scan_dirs:
        if not os.path.isdir(scan_dir):
            continue
        for root, dirs, files in os.walk(scan_dir):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            dirs.sort()
            rel_depth = root[len(scan_dir):].count(os.sep)
            if rel_depth > 3:
                dirs[:] = []
                continue
            if match_any_pattern(root, exclude):
                dirs[:] = []
                continue

            for fname in files:
                if not include_hidden and fname.startswith("."):
                    continue
                ext = os.path.splitext(fname)[1].lower()
                if ext in SKIP_EXT:
                    continue
                fpath = os.path.join(root, fname)
                try:
                    st = os.stat(fpath)
                except OSError:
                    continue
                if st.st_size > MAX_FILE_SIZE:
                    continue
                m = datetime.fromtimestamp(st.st_mtime)
                if not (start <= m < end):
                    continue
                rel_root = os.path.relpath(root, scan_dir)
                if rel_root == ".":
                    project = os.path.basename(scan_dir)
                else:
                    project = f"{os.path.basename(scan_dir)}/{rel_root.split(os.sep)[0]}"
                by_dir[project].append({
                    "path": os.path.relpath(fpath, scan_dir),
                    "mtime": m.isoformat(),
                    "size": st.st_size,
                    "ext": ext,
                    "abs_path": fpath,
                })
                total += 1

    out = []
    for project, files in by_dir.items():
        files.sort(key=lambda x: x["mtime"], reverse=True)
        top = files[:MAX_FILES_PER_PROJECT]
        # 对最前面的 N 个尝试预览（优先小文件、代码/文档）
        preview_candidates = _select_preview_candidates(top)
        for f in preview_candidates:
            f["preview"] = _preview_file(f)
        # 清理 abs_path（不出现在最终 JSON，避免泄露完整路径给 LLM）
        for f in top:
            f.pop("abs_path", None)
        out.append({
            "project": project,
            "file_count": len(files),
            "files": top,
        })
    out.sort(key=lambda x: x["file_count"], reverse=True)

    return {"file_changes": out, "total_files_changed": total}


def _select_preview_candidates(files: list[dict]) -> list[dict]:
    """挑出适合做预览的文件：小 + 可识别类型 + 非敏感。"""
    previewable_ext = set(CODE_DEF_PATTERNS.keys()) | {".md", ".mdx", ".yaml", ".yml", ".json", ".toml"}
    candidates = []
    for f in files:
        if f["ext"] not in previewable_ext:
            continue
        if f["size"] > MAX_PREVIEW_FILE_SIZE:
            continue
        if SENSITIVE_PATTERNS.search(f["path"]):
            continue
        candidates.append(f)
        if len(candidates) >= MAX_PREVIEWS_PER_PROJECT:
            break
    return candidates


def _preview_file(f: dict) -> dict:
    ext = f["ext"]
    try:
        with open(f["abs_path"], "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read(MAX_PREVIEW_READ)
    except OSError:
        return {}

    if ext in (".md", ".mdx"):
        headers = [line.strip().lstrip("#").strip()
                   for line in content.splitlines() if MD_HEADER.match(line)]
        return {"kind": "markdown_headers", "headers": headers[:15]}
    if ext in CODE_DEF_PATTERNS:
        pat = CODE_DEF_PATTERNS[ext]
        defs = []
        for line in content.splitlines():
            m = pat.match(line)
            if m:
                # 取定义行的标识部分
                defs.append(line.strip()[:120])
        return {"kind": "code_definitions", "definitions": defs[:20]}
    if ext in (".yaml", ".yml"):
        keys = []
        for line in content.splitlines():
            m = YAML_TOP_KEY.match(line)
            if m and not line.startswith(" "):
                keys.append(m.group(1))
        return {"kind": "yaml_top_keys", "keys": keys[:20]}
    if ext == ".json":
        try:
            import json
            data = json.loads(content)
            if isinstance(data, dict):
                return {"kind": "json_top_keys", "keys": list(data.keys())[:20]}
            if isinstance(data, list):
                return {"kind": "json_array", "length": len(data)}
        except json.JSONDecodeError:
            return {}
    return {}
