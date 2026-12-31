#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解析 Delta Cargo 官方月度时刻表 PDF，产出宽体航段统计。

输入：
  - <dir>/January2027InternationalFlightSchedule.pdf
  - <dir>/January2027DomesticFlightSchedule.pdf
输出：
  - <dir>/dl-widebody-<month>.json

口径说明：
  - 只取 WIDEBODY 段（NARROWBODY 不计入宽体统计）。
  - 一行 = 一个「航班号 × 航段」的班表条目；周频次由 DOW 列折算（DAILY=7，其余按点位个数）。
  - 计划航段数 = Σ 每周班数 × 当月周数（用条目自身的 Start/End Date 折算生效周数）。
"""

import json
import os
import re
import sys
from collections import Counter, defaultdict

MONTH_DAYS = {
    "January2027": (31, "2027-01"),
}

RE_ROW = re.compile(
    r"^(?P<org>[A-Z]{3})\s+(?P<dst>[A-Z]{3})\s+"
    r"(?P<dep>\d{2}:\d{2})\s+(?P<arr>\d{2}:\d{2})\s+"
    r"(?P<fleet>A330|A350|B767|B777|B788|B779|A340|A330F|B763)\s+"
    r"(?P<flight>DL\d{3,4})\s+"
    r"(?P<dow>DAILY|[1-7.]{7})\s+"
    r"(?P<start>\d{2}[A-Z]{3}\d{4})\s+(?P<end>\d{2}[A-Z]{3}\d{4})\s*$"
)

MONTH_IDX = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
             "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}


def parse_date(s):
    """01JAN2027 → (2027, 1, 1)"""
    m = re.match(r"(\d{2})([A-Z]{3})(\d{4})", s)
    if not m:
        return None
    d, mon, y = int(m.group(1)), m.group(2), int(m.group(3))
    return (y, MONTH_IDX[mon], d)


def dow_to_per_week(dow):
    """DAILY→7；'1.3.567' → 4。"""
    if dow == "DAILY":
        return 7
    return sum(1 for ch in dow if ch != ".")


def weeks_active(start, end):
    """条目在当月实际生效的周数上限（31 天 ≈ 4.43 周）。"""
    if start is None or end is None:
        return 0
    s = (start[1], start[2])
    e = (end[1], end[2])
    # 用日期差估算周数
    import datetime
    sd = datetime.date(start[0], start[1], start[2])
    ed = datetime.date(end[0], end[1], end[2])
    days = (ed - sd).days + 1
    return max(1.0, days / 7.0)


def extract_sections(reader):
    """把 PDF 拆成 (章节标题, [行]) 列表。"""
    sections = []
    cur_title = None
    cur_rows = []
    header_pat = re.compile(r"^(WIDEBODY|NARROWBODY)[^\n]*$")
    for page in reader.pages:
        text = page.extract_text() or ""
        for raw in text.split("\n"):
            line = raw.strip()
            if not line:
                continue
            m = header_pat.match(line)
            if m:
                if cur_title is not None:
                    sections.append((cur_title, cur_rows))
                cur_title = line
                cur_rows = []
                continue
            if cur_title is not None:
                cur_rows.append(line)
    if cur_title is not None:
        sections.append((cur_title, cur_rows))
    return sections


def parse_file(path, scope):
    import pypdf
    reader = pypdf.PdfReader(path)
    sections = extract_sections(reader)
    out = []
    for title, rows in sections:
        if not title.startswith("WIDEBODY"):
            continue
        for line in rows:
            m = RE_ROW.match(line)
            if not m:
                continue
            d = m.groupdict()
            per_week = dow_to_per_week(d["dow"])
            start = parse_date(d["start"])
            end = parse_date(d["end"])
            wk = weeks_active(start, end)
            out.append({
                "scope": scope,
                "section": re.sub(r"\s+\d+$", "", title),
                "origin": d["org"],
                "dest": d["dst"],
                "dep": d["dep"],
                "arr": d["arr"],
                "fleet": d["fleet"],
                "flight": d["flight"],
                "dow": d["dow"],
                "per_week": per_week,
                "start": d["start"],
                "end": d["end"],
                "weeks": round(wk, 2),
                "sectors_est": round(per_week * wk),
            })
    return out


def main():
    src_dir = sys.argv[1] if len(sys.argv) > 1 else "."
    month_key = sys.argv[2] if len(sys.argv) > 2 else "January2027"

    files = [
        (os.path.join(src_dir, f"{month_key}InternationalFlightSchedule.pdf"), "INTL"),
        (os.path.join(src_dir, f"{month_key}DomesticFlightSchedule.pdf"), "DOM"),
    ]

    all_rows = []
    used = []
    for path, scope in files:
        if not os.path.exists(path):
            print("[skip] 不存在:", os.path.basename(path))
            continue
        rows = parse_file(path, scope)
        print("[ok] %s (%s) → %d 条宽体班表条目" % (os.path.basename(path), scope, len(rows)))
        all_rows.extend(rows)
        used.append(os.path.basename(path))

    if not all_rows:
        print("没有解析到任何宽体数据")
        return 1

    # 统计
    total_sectors = sum(r["sectors_est"] for r in all_rows)
    by_fleet = Counter()
    for r in all_rows:
        by_fleet[r["fleet"]] += r["sectors_est"]
    # O-D 对（去重）
    od_pairs = {(r["origin"], r["dest"]) for r in all_rows}
    # 去重航段（同 O-D 同航班号同机型算一条不同班表）
    distinct_flights = {(r["flight"], r["origin"], r["dest"], r["fleet"]) for r in all_rows}
    # 每个 O-D 的每周班数（用于找最忙航线）
    od_freq = defaultdict(float)
    for r in all_rows:
        od_freq[(r["origin"], r["dest"])] += r["per_week"]

    summary = {
        "month": month_key,
        "sources": used,
        "entries": len(all_rows),
        "distinct_flights": len(distinct_flights),
        "od_pairs": len(od_pairs),
        "est_sectors": int(round(total_sectors)),
        "by_fleet": {k: int(round(v)) for k, v in sorted(by_fleet.items(), key=lambda x: -x[1])},
        "by_scope": {},
        "top_od": [{"od": f"{o}-{d}", "per_week": round(v, 1)}
                   for (o, d), v in sorted(od_freq.items(), key=lambda x: -x[1])[:15]],
        "outstations": sorted({r["origin"] for r in all_rows} | {r["dest"] for r in all_rows}),
    }
    for scope in ("INTL", "DOM"):
        rows = [r for r in all_rows if r["scope"] == scope]
        summary["by_scope"][scope] = {
            "entries": len(rows),
            "est_sectors": int(round(sum(r["sectors_est"] for r in rows))),
            "od_pairs": len({(r["origin"], r["dest"]) for r in rows}),
        }

    out_path = os.path.join(src_dir, f"dl-widebody-{month_key}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "rows": all_rows}, f, ensure_ascii=False, indent=1)

    print()
    print("=== %s 宽体统计 ===" % month_key)
    print("班表条目:", summary["entries"])
    print("去重航班航段:", summary["distinct_flights"])
    print("O-D 对:", summary["od_pairs"])
    print("估算计划航段:", summary["est_sectors"])
    print("机型分布:", summary["by_fleet"])
    print("国际:", summary["by_scope"].get("INTL"))
    print("国内:", summary["by_scope"].get("DOM"))
    print("覆盖航点:", len(summary["outstations"]))
    print("→", out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
