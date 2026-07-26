#!/usr/bin/env python3
"""
确定性数据采集主入口（聚合器）。

按 prefs 配置跑各 collector，合并输出 JSON。
每个 collector 独立，单个失败不影响其他。

退出码：
  0 = 正常
  2 = 参数错误
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from datetime import datetime
from pathlib import Path

# 让脚本无论从哪里调用都能 import collectors 包
sys.path.insert(0, str(Path(__file__).resolve().parent))

from collectors._common import target_window, expand_path  # noqa: E402
from collectors import (  # noqa: E402
    ai_sessions,
    git_activity,
    shell_history,
    file_changes,
    browser_history,
    icafe_cards,
)


# collector 名称 → (模块, 是否默认启用)
COLLECTORS = [
    ("ai_sessions", ai_sessions, True),
    ("git", git_activity, True),
    ("shell", shell_history, True),
    ("files", file_changes, True),
    ("browser", browser_history, True),
    ("icafe", icafe_cards, False),  # 默认关，需要配置 export_dir
]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Collect today's activity from multiple sources.")
    p.add_argument("--date", default=None, help="YYYY-MM-DD，默认今天")
    p.add_argument("--config", default="~/.claude/skills/daily-report/user-prefs.json",
                   help="user-prefs.json 路径")
    p.add_argument("--only", default=None,
                   help="只跑指定 collector，逗号分隔（如 git,shell）")
    p.add_argument("--skip", default=None,
                   help="跳过指定 collector，逗号分隔")
    p.add_argument("--pretty", action="store_true")
    return p.parse_args()


def load_prefs(path: str) -> dict:
    path = expand_path(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def select_collectors(only: str | None, skip: str | None) -> list[tuple[str, object, bool]]:
    selected = list(COLLECTORS)
    if only:
        names = {n.strip() for n in only.split(",") if n.strip()}
        selected = [(n, m, d) for (n, m, d) in selected if n in names]
    if skip:
        names = {n.strip() for n in skip.split(",") if n.strip()}
        selected = [(n, m, d) for (n, m, d) in selected if n not in names]
    return selected


def main() -> int:
    args = parse_args()
    start, end, date_str = target_window(args.date)
    prefs = load_prefs(args.config)
    prefs.setdefault("home", str(Path.home()))

    selected = select_collectors(args.only, args.skip)

    output = {
        "date": date_str,
        "generated_at": datetime.now().isoformat(),
        "home": prefs["home"],
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "collectors_run": [],
        "collectors_failed": [],
    }

    for name, module, default_on in selected:
        # 单 collector 的开关：prefs 里 collectors.{name} = false 可关掉
        enabled = prefs.get("collectors", {}).get(name, default_on)
        if not enabled:
            output.setdefault("collectors_skipped", []).append(name)
            continue
        try:
            result = module.collect(start, end, prefs)
            output[name] = result
            output["collectors_run"].append(name)
        except Exception as e:
            # 单个失败不影响其他
            output["collectors_failed"].append({
                "name": name,
                "error": str(e),
                "traceback": traceback.format_exc(),
            })

    indent = 2 if args.pretty else None
    print(json.dumps(output, ensure_ascii=False, indent=indent))
    return 0


if __name__ == "__main__":
    sys.exit(main())
