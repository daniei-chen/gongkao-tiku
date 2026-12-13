#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 raw/*.json 批量生成到仓库的 {年份}-真题套卷/{地区}/ 结构"""
import json, re, os, sys, shutil, hashlib, threading, queue
import urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).parent))
from gen_md import render_paper, render_answers, parse_paper_name, img_local_name

REPO = Path(r"D:\AI\DeepSeek\DeepSeek 4\gongkao-tiku")
RAW = REPO / "raw"
CACHE = REPO / "_cache" / "images"
CACHE.mkdir(parents=True, exist_ok=True)

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
_dl_lock = threading.Lock()
_dl_stats = {"ok": 0, "fail": 0, "skip": 0}


def norm_url(u: str) -> str:
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("http://"):
        return "https://" + u[7:]
    return u


def download_one(url: str):
    url = norm_url(url)
    name = img_local_name(url)
    dst = CACHE / name
    if dst.exists() and dst.stat().st_size > 0:
        with _dl_lock:
            _dl_stats["skip"] += 1
        return name
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            if data:
                dst.write_bytes(data)
                with _dl_lock:
                    _dl_stats["ok"] += 1
                return name
        except Exception:
            pass
    with _dl_lock:
        _dl_stats["fail"] += 1
    return None


def safe_name(name: str) -> str:
    s = name.replace("/", "／").replace("\\", "＼")
    s = re.sub(r'[<>:"|?*]', "", s)
    return s.strip()


def main():
    files = sorted(RAW.glob("*.json"))
    only = sys.argv[1] if len(sys.argv) > 1 else None
    if only:
        files = [f for f in files if f.stem == only]

    # pass 1: load, render, collect all image urls
    rendered = []
    all_urls = set()
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            print("SKIP bad json", f.name, e)
            continue
        if not data.get("sheet") or not data.get("questions"):
            print("SKIP incomplete", f.name)
            continue
        sheet = data["sheet"]
        year, region, sub = parse_paper_name(sheet["name"])
        md_paper, imgs_p = render_paper(data)
        md_ans, imgs_a = render_answers(data)
        imgs = {}
        imgs.update(imgs_p)
        imgs.update(imgs_a)
        for name, url in imgs.items():
            all_urls.add(norm_url(url))
        rendered.append(dict(pid=f.stem, sheet=sheet, year=year, region=region, sub=sub,
                             md_paper=md_paper, md_ans=md_ans, images=imgs))
    print(f"rendered {len(rendered)} papers, {len(all_urls)} unique images")

    # pass 2: download images concurrently
    url_list = sorted(all_urls)
    with ThreadPoolExecutor(max_workers=12) as ex:
        list(ex.map(download_one, url_list))
    print("images:", _dl_stats)

    # pass 3: write files
    written = 0
    for r in rendered:
        year = r["year"] or 0
        base = REPO / f"{year}-真题套卷" / r["region"]
        if r["sub"]:
            base = base / r["sub"]
        base.mkdir(parents=True, exist_ok=True)
        fname = safe_name(r["sheet"]["name"])
        paper_path = base / f"{fname}.md"
        ans_path = base / "参考答案及解析.md"

        # images
        imgdir = base / "images"
        need_imgs = [n for n in r["images"] if (CACHE / n).exists()]
        if need_imgs:
            imgdir.mkdir(parents=True, exist_ok=True)
            for n in need_imgs:
                dst = imgdir / n
                if not dst.exists():
                    shutil.copyfile(CACHE / n, dst)

        # 原卷：内容更全则覆盖
        if (not paper_path.exists()) or paper_path.stat().st_size < len(r["md_paper"].encode("utf-8")):
            paper_path.write_text(r["md_paper"], encoding="utf-8")
            written += 1
        # 答案解析：保留含实测战绩的人工版，另存题库全量版
        if ans_path.exists():
            old = ans_path.read_text(encoding="utf-8", errors="ignore")
            if ("实测" in old or "粉笔报告" in old) and not (base / "参考答案及解析（实测复盘版）.md").exists():
                shutil.move(str(ans_path), str(base / "参考答案及解析（实测复盘版）.md"))
                ans_path.write_text(r["md_ans"], encoding="utf-8")
                written += 1
            elif "实测" not in old[:3000] and len(r["md_ans"].encode("utf-8")) > ans_path.stat().st_size:
                ans_path.write_text(r["md_ans"], encoding="utf-8")
                written += 1
        else:
            ans_path.write_text(r["md_ans"], encoding="utf-8")
            written += 1

    print(f"written {written} files")


if __name__ == "__main__":
    main()

