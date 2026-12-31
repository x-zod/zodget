#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从原站拉取最新数据文件，合并本地专属数据后写回站点。

本地专属数据（不能被原站覆盖）：
  - routes-data.js 的 DL 航司条目
  - routes-data.js 的 my_own_products / my_own_routes / my_own_routes_hnd
  - my-products-data.js / own-routes-data.js / own-routes-hnd-data.js

用法：
  python3 tools/update_data.py            # 拉取并更新
  python3 tools/update_data.py --dry-run  # 只对比不写入
  python3 tools/update_data.py --backup   # 更新前额外留一份带时间戳的快照
"""

import argparse
import json
import os
import re
import shutil
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIGIN = "https://fengruizhi.cc"

# 原站有的快照数据文件：整文件替换
SNAPSHOT_FILES = [
    "daily-news-data.js",
    "bot-news-data.js",
    "dual-use-data.js",
    "freighter-weekly-data.js",
    "airports-data.js",
]

# 本地专属、原站没有的文件：原站不存在时保留本地
LOCAL_ONLY_FILES = [
    "my-products-data.js",
    "own-routes-data.js",
    "own-routes-hnd-data.js",
]

# 合并型文件：取原站新数据 + 本地专属集合
MERGE_FILES = ["routes-data.js"]

# 本地必须保留的航司代码
LOCAL_ONLY_CARRIERS = {"DL"}

# 本地必须保留的顶层集合
LOCAL_ONLY_ROUTES_KEYS = ["my_own_products", "my_own_routes", "my_own_routes_hnd"]

# 本地在原站字段尾部追加的「我司」内容：原站更新时保留本地后缀
LOCAL_SUFFIX_MARK = "｜我司签约"
LOCAL_SNAPSHOT_SUFFIX = " + 我司签约产品"


def log(msg):
    print(msg, flush=True)


def fetch(url, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


def parse_js_json(text, var_name):
    """从 `window.X = {...};` 中抠出 JSON 字面量。"""
    i = text.index(var_name)
    j = text.index("=", i)
    raw = text[j + 1:].strip()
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


def dump_js_json(var_name, obj, indent=None):
    body = json.dumps(obj, ensure_ascii=False, indent=indent, separators=(",", ":") if indent is None else None)
    return "window.%s = %s;\n" % (var_name, body)


def md5(path):
    import hashlib
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def snapshot_backup(files):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bak_dir = os.path.join(ROOT, ".backup", stamp)
    os.makedirs(bak_dir, exist_ok=True)
    for f in files:
        src = os.path.join(ROOT, f)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(bak_dir, f))
    return bak_dir


def merge_carrier_fields(local_c, remote_c):
    """单个航司条目合并：原站更新主体字段，本地保留「我司」追加内容。"""
    merged = dict(remote_c)
    for field in ("scope_note", "snapshot"):
        lc = local_c.get(field)
        rc = remote_c.get(field)
        if not isinstance(lc, str) or not isinstance(rc, str):
            continue
        if field == "scope_note" and LOCAL_SUFFIX_MARK in lc and LOCAL_SUFFIX_MARK not in rc:
            idx = lc.index(LOCAL_SUFFIX_MARK)
            merged[field] = rc + lc[idx:]
        elif field == "snapshot" and lc.endswith(LOCAL_SNAPSHOT_SUFFIX) and not str(rc).endswith(LOCAL_SNAPSHOT_SUFFIX):
            merged[field] = rc + LOCAL_SNAPSHOT_SUFFIX
    return merged


def merge_routes(local, remote):
    """用原站新数据覆盖，保留本地专属航司与集合。"""
    merged = remote
    merged.setdefault("carriers", {})
    for code in LOCAL_ONLY_CARRIERS:
        if code in local.get("carriers", {}):
            merged["carriers"][code] = local["carriers"][code]
    for code, rc in list(merged["carriers"].items()):
        lc = local.get("carriers", {}).get(code)
        if lc:
            merged["carriers"][code] = merge_carrier_fields(lc, rc)
    for key in LOCAL_ONLY_ROUTES_KEYS:
        if key in local:
            merged[key] = local[key]
    # meta.carrier_count 同步为实际航司数
    if isinstance(merged.get("meta"), dict):
        merged["meta"]["carrier_count"] = len(merged.get("carriers", {}))
    return merged


def update_archives(dry_run, changed, unchanged):
    """同步每日新闻月度归档 JSON。"""
    local_dir = os.path.join(ROOT, "data", "daily-news")
    os.makedirs(local_dir, exist_ok=True)
    # 从主数据里读出归档月清单
    dn_path = os.path.join(ROOT, "daily-news-data.js")
    if not os.path.exists(dn_path):
        return
    try:
        dn = parse_js_json(open(dn_path, encoding="utf-8").read(), "DAILY_CARGO_NEWS")
    except Exception:
        return
    for m in dn.get("archiveMonths", []):
        month = m.get("month")
        if not month:
            continue
        try:
            text = fetch("%s/data/daily-news/%s.json" % (ORIGIN, month))
            payload = json.loads(text)
        except Exception as e:
            log("  [跳过] 归档 %s 拉取失败: %s" % (month, e))
            continue
        dst = os.path.join(local_dir, "%s.json" % month)
        if os.path.exists(dst):
            old = json.loads(open(dst, encoding="utf-8").read())
            if json.dumps(old, sort_keys=True, ensure_ascii=False) == json.dumps(payload, sort_keys=True, ensure_ascii=False):
                unchanged.append("data/daily-news/%s.json" % month)
                log("  [相同] 归档 %s" % month)
                continue
        rel = "data/daily-news/%s.json" % month
        changed.append(rel)
        log("  [更新] 归档 %s（%d 条）" % (month, len(payload.get("items", []))))
        if not dry_run:
            with open(dst, "w", encoding="utf-8", newline="") as f:
                json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--backup", action="store_true")
    args = ap.parse_args()

    changed, unchanged, missing = [], [], []

    # 1) 快照文件：整文件替换
    for name in SNAPSHOT_FILES:
        try:
            text = fetch("%s/%s" % (ORIGIN, name))
        except Exception as e:
            log("  [跳过] %s 拉取失败: %s" % (name, e))
            continue
        local_path = os.path.join(ROOT, name)
        old = open(local_path, encoding="utf-8").read() if os.path.exists(local_path) else ""
        if old.strip() == text.strip():
            unchanged.append(name)
            log("  [相同] %s" % name)
        else:
            changed.append(name)
            log("  [更新] %s" % name)
            if not args.dry_run:
                with open(local_path, "w", encoding="utf-8", newline="") as f:
                    f.write(text)

    # 2) 合并型文件
    for name in MERGE_FILES:
        try:
            text = fetch("%s/%s" % (ORIGIN, name))
        except Exception as e:
            log("  [跳过] %s 拉取失败: %s" % (name, e))
            continue
        local_path = os.path.join(ROOT, name)
        if not os.path.exists(local_path):
            missing.append(name)
            log("  [缺失] %s 本地不存在" % name)
            continue
        local = parse_js_json(open(local_path, encoding="utf-8").read(), "ROUTES_INDEX")
        remote = parse_js_json(text, "ROUTES_INDEX")
        merged = merge_routes(local, remote)
        # 若合并结果与本地一致则不写
        cur = parse_js_json(open(local_path, encoding="utf-8").read(), "ROUTES_INDEX")
        if json.dumps(cur, sort_keys=True, ensure_ascii=False) == json.dumps(merged, sort_keys=True, ensure_ascii=False):
            unchanged.append(name)
            log("  [相同] %s（合并后无变化）" % name)
            continue
        changed.append(name)
        log("  [更新] %s（合并本地专属集合后）" % name)
        if not args.dry_run:
            with open(local_path, "w", encoding="utf-8", newline="") as f:
                f.write(dump_js_json("ROUTES_INDEX", merged))

    # 3) 本地专属文件：确认原站没有对应版本
    for name in LOCAL_ONLY_FILES:
        try:
            fetch("%s/%s" % (ORIGIN, name), timeout=20)
            log("  [警告] %s 原站已存在同名文件，可能冲突，请人工核对" % name)
        except Exception:
            log("  [保留] %s（原站无同名文件）" % name)

    # 4) 每日新闻月度归档
    update_archives(args.dry_run, changed, unchanged)

    if args.dry_run:
        log("\n=== DRY RUN，未写入 ===")
    else:
        if changed and args.backup:
            bak = snapshot_backup(changed)
            log("\n备份目录: %s" % os.path.relpath(bak, ROOT))
        log("\n=== 完成 ===")
    log("更新 %d 个 / 相同 %d 个" % (len(changed), len(unchanged)))
    for c in changed:
        log("  更新: %s" % c)
    for c in unchanged:
        log("  相同: %s" % c)


if __name__ == "__main__":
    main()
