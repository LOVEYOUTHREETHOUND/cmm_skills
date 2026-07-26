"""Shell 历史采集：解析 ~/.zsh_history 或 ~/.bash_history。

zsh 扩展格式: ": <timestamp>:0;<command>"
bash 格式: 直接是命令（无时间戳），需要 HISTTIMEFORMAT 才有时间戳；
           这种情况下我们只能根据文件 mtime 兜底，不做精确过滤。
"""

from __future__ import annotations

import os
import re
from collections import Counter
from datetime import datetime

from ._common import expand_path, match_any_pattern


def collect(start: datetime, end: datetime, prefs: dict) -> dict:
    history_file = expand_path(prefs.get("shell_history_file") or "~/.zsh_history")
    if not os.path.isfile(history_file):
        return {"commands": [], "note": f"history file not found: {history_file}"}

    exclude = prefs.get("exclude_project_patterns") or []
    exclude_cmds = prefs.get("exclude_command_patterns") or [
        "ls", "cd", "pwd", "clear", "exit", "history",
    ]

    parsed, has_timestamps = _parse(history_file, start, end)

    if not has_timestamps:
        # 历史文件无时间戳（未开 EXTENDED_HISTORY）。
        # 退化为「最近 N 条」，让 LLM 谨慎使用。
        recent_n = int(prefs.get("shell_recent_n_if_untimed") or 100)
        recent = parsed[-recent_n:]
        filtered = [c for c in recent
                    if not (c["command"].strip().split()[:1] and
                            c["command"].strip().split()[0] in exclude_cmds)
                    and not match_any_pattern(c["command"], exclude)]
        return {
            "commands": [{"command": c["command"][:200], "count": 1, "first_ts": c["ts"]}
                         for c in filtered[:50]],
            "total_recorded": len(filtered),
            "untimed": True,
            "note": "history file has no timestamps; returning most recent commands without date filter",
        }

    filtered = []
    for cmd in parsed:
        first = cmd["command"].strip().split()[:1]
        if first and first[0] in exclude_cmds:
            continue
        if match_any_pattern(cmd["command"], exclude):
            continue
        filtered.append(cmd)

    counter = Counter()
    samples = {}
    for cmd in filtered:
        key = _cmd_key(cmd["command"])
        counter[key] += 1
        samples.setdefault(key, cmd)

    top = []
    for key, count in counter.most_common(30):
        s = samples[key]
        top.append({
            "command": s["command"][:200],
            "command_key": key,
            "count": count,
            "first_ts": s["ts"],
        })

    return {
        "commands": top,
        "total_recorded": len(filtered),
        "untimed": False,
    }


ZSH_LINE = re.compile(r"^: (\d+):\d+;(.*)$")
BASH_TS_LINE = re.compile(r"^#(\d+)$")


def _parse(history_file: str, start: datetime, end: datetime) -> tuple[list[dict], bool]:
    """返回 (commands, has_timestamps)。

    若文件中 0 行匹配 zsh/bash 时间戳格式，has_timestamps=False，
    commands 是全部历史（不按时间过滤），交给上层退化处理。
    """
    out = []
    has_ts = False
    pending_ts = None
    try:
        with open(history_file, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.rstrip("\n")
                m = ZSH_LINE.match(line)
                if m:
                    has_ts = True
                    ts = int(m.group(1))
                    cmd = m.group(2)
                    if _in_window(ts, start, end):
                        out.append({"ts": datetime.fromtimestamp(ts).isoformat(), "command": cmd})
                    continue
                mb = BASH_TS_LINE.match(line)
                if mb:
                    has_ts = True
                    pending_ts = int(mb.group(1))
                    continue
                if pending_ts is not None and _in_window(pending_ts, start, end):
                    out.append({"ts": datetime.fromtimestamp(pending_ts).isoformat(), "command": line})
                elif not has_ts:
                    # 无时间戳格式：直接收集，不按窗口过滤
                    out.append({"ts": None, "command": line})
                pending_ts = None
    except OSError:
        pass
    return out, has_ts


def _in_window(ts: int, start: datetime, end: datetime) -> bool:
    return start.timestamp() <= ts < end.timestamp()


def _cmd_key(cmd: str) -> str:
    """把命令归一化为可统计的 key。取前 2 个有意义 token。"""
    tokens = cmd.strip().split()
    if not tokens:
        return ""
    # 跳过 sudo / env 前缀
    while tokens and tokens[0] in ("sudo", "env", "time"):
        tokens = tokens[1:]
    key_tokens = []
    for t in tokens[:3]:
        # 去掉明显参数（以 - 开头）
        if t.startswith("-"):
            continue
        # 截断路径，只取 basename
        if "/" in t:
            t = t.rsplit("/", 1)[-1]
        key_tokens.append(t)
    return " ".join(key_tokens) if key_tokens else tokens[0]
