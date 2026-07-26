"""Chrome 浏览器历史采集。

Chrome 把历史存在 SQLite 文件的 'urls' 表里。文件被 Chrome 进程锁住，
所以必须先复制到临时文件再打开。

只读 url / title / last_visit_time，不读 cookies 等敏感表。
按域名聚类，过滤明显非工作的域名（视频/社交），减少噪声。
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from ._common import expand_path


# Chrome 时间戳是 microseconds since 1601-01-01（Windows epoch）
CHROME_EPOCH_OFFSET = 11644473600  # seconds between 1601-01-01 and 1970-01-01

# 默认过滤掉的非工作域名子串
DEFAULT_EXCLUDE_DOMAINS = [
    "youtube.com", "bilibili.com", "douyin.com", "tiktok.com",
    "weibo.com", "twitter.com", "x.com", "instagram.com",
    "facebook.com", "reddit.com", "netflix.com", "baidu.com",  # 搜索结果噪声大
    "taobao.com", "jd.com", "pinduoduo.com",
]


def collect(start: datetime, end: datetime, prefs: dict) -> dict:
    profile = prefs.get("browser_profile") or "Default"
    history_path = _find_history_path(profile)
    if not history_path or not os.path.isfile(history_path):
        return {"visits": [], "total_visits": 0}

    exclude_domains = prefs.get("browser_exclude_domains") or DEFAULT_EXCLUDE_DOMAINS
    include_domains = prefs.get("browser_include_domains") or []

    # 复制到临时文件（Chrome 锁定原文件）
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    try:
        shutil.copy2(history_path, tmp.name)
        rows = _query_visits(tmp.name, start, end)
    except (sqlite3.Error, OSError):
        return {"visits": [], "total_visits": 0}
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass

    by_domain = defaultdict(list)
    domain_counter = Counter()
    for row in rows:
        domain = _domain_of(row["url"])
        if any(d in domain for d in exclude_domains):
            continue
        if include_domains and not any(d in domain for d in include_domains):
            continue
        by_domain[domain].append(row)
        domain_counter[domain] += 1

    # 每个域名只取最近 5 条
    out = []
    for domain, count in domain_counter.most_common(20):
        rows_for_domain = sorted(by_domain[domain], key=lambda r: r["ts"], reverse=True)[:5]
        out.append({
            "domain": domain,
            "visit_count": count,
            "samples": [
                {"url": r["url"][:200], "title": (r["title"] or "")[:100], "ts": r["ts"]}
                for r in rows_for_domain
            ],
        })

    return {"visits": out, "total_visits": sum(domain_counter.values())}


def _find_history_path(profile: str) -> str | None:
    home = Path.home()
    candidates = [
        home / "Library" / "Application Support" / "Google" / "Chrome" / profile / "History",
        home / ".config" / "google-chrome" / profile / "History",
        home / "Library" / "Application Support" / "Microsoft Edge" / profile / "History",
        home / ".config" / "chromium" / profile / "History",
        # macOS Arc
        home / "Library" / "Application Support" / "Arc" / profile / "History",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def _query_visits(db_path: str, start: datetime, end: datetime) -> list[dict]:
    """联合 urls + visits 表，按 visit_time 过滤。"""
    start_chrome = int(start.timestamp() + CHROME_EPOCH_OFFSET) * 1_000_000
    end_chrome = int(end.timestamp() + CHROME_EPOCH_OFFSET) * 1_000_000

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(
            """
            SELECT u.url, u.title, v.visit_time
            FROM visits v JOIN urls u ON v.url = u.id
            WHERE v.visit_time >= ? AND v.visit_time < ?
            ORDER BY v.visit_time DESC
            LIMIT 2000
            """,
            (start_chrome, end_chrome),
        )
        rows = []
        for r in cur.fetchall():
            ts_unix = (r["visit_time"] / 1_000_000) - CHROME_EPOCH_OFFSET
            rows.append({
                "url": r["url"],
                "title": r["title"],
                "ts": datetime.fromtimestamp(ts_unix).isoformat(),
            })
        return rows
    finally:
        conn.close()


def _domain_of(url: str) -> str:
    from urllib.parse import urlparse
    try:
        net = urlparse(url).netloc
        # 去掉 www. 前缀和端口
        if "@" in net:
            net = net.split("@", 1)[1]
        if ":" in net:
            net = net.split(":", 1)[0]
        if net.startswith("www."):
            net = net[4:]
        return net or "(unknown)"
    except Exception:
        return "(unknown)"
