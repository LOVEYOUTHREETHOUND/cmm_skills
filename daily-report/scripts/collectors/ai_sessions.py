"""AI 工具会话采集：Codex / Claude Code / Comate。

从原来 collect_today.py 抽出，逻辑不变。
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from ._common import (
    decode_project_dir,
    decode_text_from_content,
    expand_path,
    mtime_in_window,
    safe_json,
    truncate,
)


def collect(start: datetime, end: datetime, prefs: dict) -> dict:
    home = expand_path(prefs.get("home") or "~")
    exclude = prefs.get("exclude_project_patterns") or []

    sessions = []
    sessions.extend(_codex(home, start, end, exclude))
    sessions.extend(_claude_like(home, "claude_code", ".claude", start, end, exclude))
    sessions.extend(_claude_like(home, "comate", ".comate", start, end, exclude))

    return {"sessions": sessions}


def _codex(home: str, start, end, exclude) -> list[dict]:
    sessions_dir = Path(home) / ".codex" / "sessions"
    if not sessions_dir.exists():
        return []

    day_dir = sessions_dir / f"{start.year:04d}" / f"{start.month:02d}" / f"{start.day:02d}"
    results = []
    if not day_dir.exists():
        return results

    for f in sorted(day_dir.glob("rollout-*.jsonl")):
        title = None
        first_user_msg = None
        with open(f, "r", encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh):
                if i >= 30:
                    break
                obj = safe_json(line)
                if not obj:
                    continue
                t = obj.get("type")
                payload = obj.get("payload", {})
                if t == "session_meta" and not title:
                    title = payload.get("title")
                elif t == "response_item" and payload.get("role") == "user":
                    content = payload.get("content", [])
                    if isinstance(content, list):
                        for c in content:
                            if isinstance(c, dict) and c.get("type") == "input_text":
                                first_user_msg = first_user_msg or c.get("text", "")
                if title and first_user_msg:
                    break
        results.append({
            "tool": "codex",
            "file": str(f),
            "title": title,
            "first_user_message": truncate(first_user_msg or title or ""),
        })
    return results


def _claude_like(home: str, tool_name: str, subdir: str,
                 start, end, exclude) -> list[dict]:
    projects_dir = Path(home) / subdir / "projects"
    if not projects_dir.exists():
        return []

    results = []
    for jsonl in projects_dir.glob("*/*.jsonl"):
        parent = jsonl.parent.name
        if parent.startswith("subagents"):
            continue
        if "-tmp-" in parent:
            continue
        if not mtime_in_window(str(jsonl), start, end, slack_days=3):
            continue

        user_msgs = []
        earliest_ts = None
        latest_ts = None
        try:
            with open(jsonl, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    obj = safe_json(line)
                    if not obj or obj.get("type") != "user":
                        continue
                    msg = obj.get("message", {})
                    if msg.get("role") != "user":
                        continue
                    text = decode_text_from_content(msg.get("content"))
                    if text and not text.startswith("<"):
                        user_msgs.append(text)
                    ts_str = obj.get("timestamp")
                    if ts_str:
                        try:
                            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                            ts = ts.replace(tzinfo=None)
                            earliest_ts = ts if earliest_ts is None or ts < earliest_ts else earliest_ts
                            latest_ts = ts if latest_ts is None or ts > latest_ts else latest_ts
                        except ValueError:
                            pass
                    if len(user_msgs) >= 5:
                        break
        except OSError:
            continue

        if not user_msgs:
            continue

        # 二次硬过滤（mtime 不可靠）
        if earliest_ts is not None and not (start <= earliest_ts < end):
            if latest_ts is None or not (start <= latest_ts < end):
                continue

        project_name = decode_project_dir(parent)
        if any(p in parent or p in project_name for p in exclude):
            continue

        results.append({
            "tool": tool_name,
            "project_dir": parent,
            "project_name": project_name,
            "file": str(jsonl),
            "first_user_messages": [truncate(m) for m in user_msgs[:3]],
            "all_user_message_count": len(user_msgs),
            "first_ts": earliest_ts.isoformat() if earliest_ts else None,
            "last_ts": latest_ts.isoformat() if latest_ts else None,
        })
    return results
