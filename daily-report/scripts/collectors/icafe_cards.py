"""iCafe 当日动过的卡片采集（best-effort）。

设计权衡：
- 直接调 iCafe API 需要内部 token + 知道 space 列表 + 字段映射，
  这些会随企业内部系统演进失效，写在 skill 里维护成本高。
- 我们已经在 ~/.comate/skills/ 有专门的 icafe skill，让用户自己去查更靠谱。
- 本采集器采取「读历史目录」策略：
  - 如果用户配置了 icafe_export_dir（一个每天导出卡片的目录），从里面按 mtime 读
  - 否则返回空，并在 stderr 输出提示
"""

from __future__ import annotations

import os
from datetime import datetime

from ._common import expand_path


def collect(start: datetime, end: datetime, prefs: dict) -> dict:
    export_dir = prefs.get("icafe_export_dir")
    if not export_dir:
        return {
            "cards": [],
            "note": "icafe_export_dir not configured; pass --include-icafe or edit user-prefs.json",
        }
    export_dir = expand_path(export_dir)
    if not os.path.isdir(export_dir):
        return {"cards": [], "note": f"icafe_export_dir not found: {export_dir}"}

    cards = []
    for fname in sorted(os.listdir(export_dir)):
        fpath = os.path.join(export_dir, fname)
        if not os.path.isfile(fpath):
            continue
        m = datetime.fromtimestamp(os.path.getmtime(fpath))
        if not (start <= m < end):
            continue
        cards.append({
            "source_file": fname,
            "mtime": m.isoformat(),
        })
    return {"cards": cards}
