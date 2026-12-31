#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 AA 官方宽体时刻表回填我司签约路线的二程班期。

背景：
  own-routes-data.js / own-routes-hnd-data.js 里的 legDays 几乎都写成全周 7 天，
  legFreq 也有明显错值（MIA-EZE 写成 28/W）。这些是当初手填、没核官方班表留下的。

口径：
  - 只回填「能在 AA 官方宽体表中查到对应 O-D」的航段；查不到的（窄体支线、
    非 AA 自营段）保持签约口径不动。
  - 官方表只覆盖 AA 自营宽体，签约口径是「我司可售运力」，两者独立，
    因此回填时额外写 legDaysSrc 标注来源。

用法：
  python3 tools/backfill_aa_schedule.py <aa-widebody.json>            # 干跑
  python3 tools/backfill_aa_schedule.py <aa-widebody.json> --apply    # 写入
"""

import json
import os
import re
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_js(path, var):
    s = open(path, encoding="utf-8").read()
    i = s.index(var)
    j = s.index("=", i)
    raw = s[j + 1:].strip()
    depth = 0
    end = 0
    instr = False
    esc = False
    for k, ch in enumerate(raw):
        if instr:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                instr = False
            continue
        if ch == '"':
            instr = True
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
            if depth == 0:
                end = k + 1
                break
    return json.loads(raw[:end])


def dump_js(var, obj, indent=1):
    body = json.dumps(obj, ensure_ascii=False, indent=indent)
    return "window.%s = %s;\n" % (var, body)


# 官方表文件 → 签约数据的 month 字段
AA_TABLE_BY_MONTH = {
    "2026-12": "December2026",
    "2027-01": "January2027",
}


def load_aa_tables(dirpath):
    """载入各月份官方宽体表：{month: {od: entry}}。"""
    tables = {}
    for month, key in AA_TABLE_BY_MONTH.items():
        f = os.path.join(dirpath, "aa-widebody-%s.json" % key)
        if not os.path.exists(f):
            continue
        data = json.load(open(f, encoding="utf-8"))
        tables[month] = {o["od"]: o for o in data["od"]}
    return tables


def main():
    aa_dir = sys.argv[1]
    apply_changes = "--apply" in sys.argv
    tables = load_aa_tables(aa_dir)
    if not tables:
        raise SystemExit("在 %s 下没找到 aa-widebody-*.json" % aa_dir)

    targets = [
        ("own-routes-data.js", "OWN_ROUTES", "经 HNL"),
        ("own-routes-hnd-data.js", "OWN_ROUTES_HND", "经 HND"),
    ]

    for fname, var, label in targets:
        path = os.path.join(ROOT, fname)
        D = load_js(path, var)
        routes = D["routes"]

        changed = 0
        filled = 0
        detail = []
        for r in routes:
            p = r.get("path") or []
            if len(p) < 3:
                continue
            month = r.get("month")
            aaod = tables.get(month)
            if not aaod:
                continue
            # 二程段 = 门户 → 目的港（取路径最后两跳）
            hub, dest = p[-2], p[-1]
            key = hub + "-" + dest
            hit = aaod.get(key)
            if not hit:
                continue
            new_days = hit["days"]
            new_freq = hit["per_week"]
            old_days = r.get("legDays")
            old_freq = r.get("legFreq")
            if old_days == new_days and old_freq == new_freq:
                continue
            detail.append((r["path"], key, old_days, old_freq, new_days, new_freq))
            r["legDays"] = new_days
            r["legFreq"] = new_freq
            r["legDaysSrc"] = "AA官方宽体时刻表 %s" % month
            changed += 1
            if old_days is None or old_freq is None:
                filled += 1

        print("=== %s（%s）===" % (label, fname))
        print("  路线 %d 条，可与官方宽体表对应 %d 条，实际改动 %d 条（原为空补上 %d 条）"
              % (len(routes), len(detail) + sum(1 for r in routes if r.get("legDaysSrc")), changed, filled))
        for path_, key, od, of, nd, nf in detail[:20]:
            print("    %-42s %-9s  %s/%s → %s/%s" % (
                "→".join(path_), key, od, of, nd, nf))
        if len(detail) > 20:
            print("    …另有 %d 条" % (len(detail) - 20))
        print()

        if apply_changes and changed:
            D["scheduleSource"] = {
                "widebody": "AA官方宽体时刻表 PDF（aacargo.com）",
                "months": sorted(tables.keys()),
                "applied": changed,
                "note": "legDays/legFreq 仅在能对上同月官方宽体表对应 O-D 时覆盖；其余保持我司签约口径。",
            }
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(dump_js(var, D))
            print("  → 已写入", fname)
            print()


if __name__ == "__main__":
    main()
