"""共享工具：时间窗口过滤、路径解码、安全 JSON 解析等。"""

from __future__ import annotations

import json
import os
from datetime import datetime, time, timedelta
from pathlib import Path


def target_window(date_str: str | None) -> tuple[datetime, datetime, str]:
    """返回 (start, end, date_str)。end = start + 1 天（开区间）。"""
    if date_str:
        try:
            d = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError as e:
            raise SystemExit(f"2|invalid --date: {e}")
    else:
        d = datetime.now().date()
    start = datetime.combine(d, time.min)
    end = start + timedelta(days=1)
    return start, end, d.strftime("%Y-%m-%d")


def mtime_in_window(path: str, start: datetime, end: datetime, slack_days: int = 0) -> bool:
    try:
        m = datetime.fromtimestamp(os.path.getmtime(path))
    except OSError:
        return False
    if slack_days:
        return m >= (start - timedelta(days=slack_days))
    return start <= m < end


def safe_json(line: str):
    try:
        return json.loads(line)
    except json.JSONDecodeError:
        return None


def decode_text_from_content(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
        return "\n".join(p for p in parts if p)
    return ""


def decode_project_dir(dir_name: str) -> str:
    """Claude 把工作区路径编码成 -sep。取最后 1-2 段。"""
    parts = [p for p in dir_name.split("-") if p]
    if not parts:
        return dir_name
    if len(parts) <= 2:
        return parts[-1]
    return "/".join(parts[-2:])


def truncate(s: str, n: int = 200) -> str:
    s = (s or "").strip().replace("\n", " ")
    return s[:n] + ("…" if len(s) > n else "")


def expand_path(p: str) -> str:
    return os.path.expanduser(os.path.expandvars(p))


def match_any_pattern(path: str, patterns: list[str]) -> bool:
    """简单子串匹配（不是 fnmatch，对日报场景够用且更可控）。"""
    return any(pat in path for pat in patterns if pat)
