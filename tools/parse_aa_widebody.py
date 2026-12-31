#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解析 American Airlines Cargo 官方宽体时刻表 PDF，产出航段周频次与班期。

输入：January2027_WidebodySchedule.pdf（aacargo.com 官方）
输出：aa-widebody-<month>.json

关键点：
  - PDF 里的 MTWThFSS 周频次不是文字，是**飞机图标**（矢量）。
    每个图标由 6 个子图形组成，以 3.2×2.0 的机头块作为锚点。
  - 页面是左右两大栏，每栏内含多个连续子表（LAS / LAX / MIA / ORD …）。
    各子表共用同一套 DOW 列位置（左栏 x≈136-218，右栏 x≈517-601），
    但行 y 与表头 y 互相交错，不能靠 y 找表头。
  - 所以：先按 x 把所有表头归到左右两栏并取该栏统一列位置，
    再用「行首 x 决定栏 + 图标 y 与行 y 匹配」判定每天是否有班。
"""

import json
import os
import re
import sys
from collections import Counter, defaultdict

DOW_DAYS = [1, 2, 3, 4, 5, 6, 7]  # 1=周一 ... 7=周日
DOW_TOKENS = ("M", "T", "W", "Th", "F", "S")

# 页码 → 网络分区。不同月份的 PDF 页数不同（12 月 11 页、1 月 12 页），
# 所以不写死页号，改由页面标题文字判断网络。
NETWORK_BY_TITLE = [
    ("Asia Pacific", "亚太"),
    ("Middle East", "中东与印次"),
    ("Europe Cargo Network", "欧洲"),
    ("Latin America", "拉美与墨西哥加勒比"),
    ("Domestic Cargo Network", "美国国内"),
]

RE_ROW_TEXT = re.compile(
    r"^(?P<od>[A-Z]{3}-[A-Z]{3})\s+(?P<flight>AA\d{1,4})\s+"
    r"(?P<dep>\d{2}:\d{2})\s+(?P<arr>\d{2}:\d{2}(?:[+-]\d)?)\s+"
    r"(?P<ac>777-200|777-300ER|787-9P|787-9|787-8|787-10|777-8F|777F|767-300|737-800|757-200)\s*"
    r"(?P<notes>.*)$"
)
RE_RANGE = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})(?:\s*-\s*(\d{1,2}))?")
MONS = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
        "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}

COL_GAP = 6.0       # 图标 x 与列中心的最大偏差
ICON_Y_TOL = 8.0   # 图标 y 与行 y 的最大偏差（图标比文字基线低约 3-4px）
OD_TO_DOW_OFFSET = 95.0  # O-D 列 x 到 DOW 首列 x 的典型偏移


def extract_icons(page):
    """该页所有飞机图标位置 [(x, y_center), ...]。

    图标由若干矢量件拼成，件尺寸随 PDF 缩放比例变化
    （1 月是 3.2×2.0，12 月是 3.3×2.2），不能硬编码尺寸。
    做法：先统计所有「小件」（宽<5 且 高<4）的尺寸分布，
    出现次数最多的那一档就是机头块尺寸（每页每种尺寸数量都相同），
    用它当锚点。
    """
    small = []
    for it in page.get_drawings():
        if not it.get("fill"):
            continue
        r, g, b = it["fill"]
        if not (b > 0.4 and r < 0.45 and g < 0.55):
            continue
        rct = it["rect"]
        if rct.width < 5 and rct.height < 4:
            small.append((rct.width, rct.height, rct.x0, rct.y0 + rct.height / 2))
    if not small:
        return []

    from collections import Counter
    size_count = Counter((round(w, 1), round(h, 1)) for w, h, _, _ in small)
    # 机头块：宽 > 2 且 高 > 1.5 的尺寸簇。
    # 同一页可能混用多种绘制尺寸（12 月有 3.3×2.2 与 3.1×2.2 两种），
    # 每种尺寸单独提取，再把锚点按 (x, y) 合并去重。
    cand_sizes = [sz for sz in size_count if sz[0] > 2 and sz[1] > 1.5]
    if not cand_sizes:
        cand_sizes = list(size_count)

    heads = []
    for sz in cand_sizes:
        for w, h, x, y in small:
            if (round(w, 1), round(h, 1)) != sz:
                continue
            # 与已有锚点重合则跳过（同一图标的两种尺寸件）
            if any(abs(hx - x) < 6 and abs(hy - y) < 3 for hx, hy in heads):
                continue
            heads.append((x, y))
    return heads


def find_header_groups(words):
    """找出所有表头组：[(y, [7 列中心])]。"""
    by_y = defaultdict(list)
    for w in words:
        if w[4] in DOW_TOKENS:
            by_y[round(w[1], 1)].append(w)
    groups = []
    for y in sorted(by_y):
        ws = sorted(by_y[y], key=lambda w: w[0])
        buckets = []
        for w in ws:
            if buckets and w[0] - buckets[-1][-1][0] < 60:
                buckets[-1].append(w)
            else:
                buckets.append([w])
        for b in buckets:
            if len(b) >= 7:
                groups.append((y, [(w[0] + w[2]) / 2 for w in b[:7]]))
    return groups


def build_columns(groups):
    """把表头组按 x 聚成「栏」，栏内保留每个表头组各自的列位置。

    返回 [(栏首列 x, [(表头 y, [7 列中心]), ...]), ...]。
    同一栏内各子表的 DOW 列位置会有 1-6px 漂移，不能取统一值，
    必须让每行用自己所属子表的表头列。
    """
    if not groups:
        return []
    first_cols = sorted(g[1][0] for g in groups)
    clusters = []
    for x in first_cols:
        if clusters and x - clusters[-1][-1] <= 80:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    out = []
    for cl in clusters:
        members = sorted(
            [g for g in groups if cl[0] - 80 <= g[1][0] <= cl[-1] + 80],
            key=lambda g: g[0],
        )
        out.append((members[0][1][0], members))
    return out


def parse_page(page, network):
    """解析一页。

    页面结构：左右两大栏，每栏内多个连续子表（如 LAS / LAX / MIA / ORD）。
    关键：**左右栏的行 y 会交错**（左栏某行与右栏某行可能只差 1px），
    所以必须先把行和图标都按 x 分区，再在区内按 y 匹配，
    否则会把右栏的图标算到左栏的行上。
    """
    icons = extract_icons(page)
    words = page.get_text("words")
    groups = find_header_groups(words)
    columns = build_columns(groups)
    if not columns:
        return []

    # 栏的 x 分界：两个栏首列的中点
    if len(columns) >= 2:
        split_x = (columns[0][0] + columns[1][0]) / 2
    else:
        split_x = 1e9

    # 每个栏一套统一列位置（各子表漂移仅数 px，最近邻归列可容忍）
    col_sets = []
    for col_first, members in columns:
        cols = []
        for i in range(7):
            vals = sorted(m[1][i] for m in members)
            cols.append(vals[len(vals) // 2])
        col_sets.append(cols)

    by_y = defaultdict(list)
    for w in words:
        by_y[round(w[1], 1)].append(w)

    rows = []
    for y, ws in by_y.items():
        ws = sorted(ws, key=lambda w: w[0])
        line = " ".join(w[4] for w in ws)
        m = RE_ROW_TEXT.match(line)
        if not m:
            continue
        d = m.groupdict()

        # 行归属栏：O-D 列 x 与「栏首列 - 偏移」最接近
        row_x = ws[0][0]
        ri, best_dist = 0, 1e9
        for ci, (col_first, _) in enumerate(columns):
            dist = abs((col_first - OD_TO_DOW_OFFSET) - row_x)
            if dist < best_dist:
                best_dist, ri = dist, ci
        if best_dist > 60:
            continue

        # 只取同栏的图标（同栏 = 表头首列在同一侧）
        col_first = columns[ri][0]
        lo_x = col_first - 130
        hi_x = col_first + 130
        row_icons = [(ix, iy) for ix, iy in icons
                     if lo_x <= ix <= hi_x and abs(iy - (y + 4.5)) <= 3.0]
        if not row_icons:
            continue

        row_cols = col_sets[ri]
        col_step = min(row_cols[i + 1] - row_cols[i] for i in range(6))
        days = set()
        for ix, iy in row_icons:
            bi, bd = None, 1e9
            for di, xc in enumerate(row_cols):
                dd = abs(ix - xc)
                if dd < bd:
                    bd, bi = dd, di
            if bi is not None and bd <= col_step * 0.6:
                days.add(DOW_DAYS[bi])

        mr = RE_RANGE.search(d["notes"] or "")
        rng = ""
        if mr:
            mm = MONS[mr.group(1)]
            rng = f"{mm:02d}-{int(mr.group(2)):02d}" + (f"-{int(mr.group(3)):02d}" if mr.group(3) else "")
        notes = RE_RANGE.sub("", d["notes"] or "").strip(" ,")

        rows.append({
            "network": network,
            "od": d["od"],
            "org": d["od"].split("-")[0],
            "dest": d["od"].split("-")[1],
            "flight": d["flight"],
            "dep": d["dep"],
            "arr": d["arr"],
            "ac": d["ac"],
            "days": sorted(days),
            "per_week": len(days),
            "range": rng,
            "notes": notes,
        })
    return rows


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "."
    month_key = sys.argv[2] if len(sys.argv) > 2 else "January2027"
    # 文件名不统一：December_2026_Widebody_Schedule.pdf / January2027_WidebodySchedule.pdf
    pdf = ""
    for name in os.listdir(src):
        if not name.lower().endswith(".pdf"):
            continue
        if "widebody" not in name.lower():
            continue
        key = month_key.lower()
        # December2026 → 需同时含 december 与 2026
        mm = re.match(r"([a-z]+)(\d{4})", key)
        if mm and mm.group(1) in name.lower() and mm.group(2) in name:
            pdf = os.path.join(src, name)
            break
    if not pdf:
        raise SystemExit("未找到 %s 对应的宽体 PDF（%s 下需含 Widebody 且月份/年份匹配）" % (month_key, src))

    import pymupdf
    doc = pymupdf.open(pdf)

    all_rows = []
    for pno in range(len(doc)):
        page = doc[pno]
        head = (page.get_text("text") or "")[:400].upper()
        network = None
        for title, name in NETWORK_BY_TITLE:
            if title.upper() in head:
                network = name
                break
        if not network:
            continue
        rows = parse_page(page, network)
        all_rows.extend(rows)
        z = sum(1 for r in rows if r["per_week"] == 0)
        print(f"  page {pno+1} [{network}] → {len(rows)} 行, DOW 缺失 {z}")

    od_agg = defaultdict(lambda: {"days": set(), "flights": set(), "ac": set(), "segments": []})
    for r in all_rows:
        v = od_agg[r["od"]]
        v["days"].update(r["days"])
        v["flights"].add(r["flight"])
        v["ac"].add(r["ac"])
        v["segments"].append({
            "flight": r["flight"], "days": r["days"], "per_week": r["per_week"],
            "range": r["range"], "ac": r["ac"], "dep": r["dep"], "arr": r["arr"],
        })

    od_list = []
    for od, v in sorted(od_agg.items()):
        od_list.append({
            "od": od,
            "days": sorted(v["days"]),
            "per_week": len(v["days"]),
            "flights": sorted(v["flights"]),
            "ac": sorted(v["ac"]),
            "segments": v["segments"],
        })

    summary = {
        "month": month_key,
        "source": "aacargo.com 官方宽体时刻表 PDF",
        "rows": len(all_rows),
        "od_pairs": len(od_list),
        "airports": len({r["org"] for r in all_rows} | {r["dest"] for r in all_rows}),
        "by_network": {},
        "per_week_hist": {},
        "rows_missing_dow": sum(1 for r in all_rows if r["per_week"] == 0),
    }
    net = defaultdict(int)
    for r in all_rows:
        net[r["network"]] += 1
    summary["by_network"] = dict(net)
    hist = Counter(o["per_week"] for o in od_list)
    summary["per_week_hist"] = {str(k): v for k, v in sorted(hist.items())}

    out = os.path.join(src, f"aa-widebody-{month_key}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "od": od_list, "rows": all_rows}, f, ensure_ascii=False, indent=1)

    print()
    print(f"=== {month_key} AA 宽体解析 ===")
    print("班表行:", summary["rows"], "| DOW 缺失:", summary["rows_missing_dow"])
    print("O-D 对:", summary["od_pairs"])
    print("覆盖航点:", summary["airports"])
    print("分区:", summary["by_network"])
    print("每周班次分布:", summary["per_week_hist"])
    print("→", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
