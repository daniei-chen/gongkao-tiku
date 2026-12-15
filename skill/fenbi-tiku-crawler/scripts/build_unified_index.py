#!/usr/bin/env python3
"""全库统一索引、跨卷指纹去重、考点 MOC 导航生成与可选 SQLite FTS5 编译器。

用法：
  # 生成/刷新 考点索引/ 目录（Markdown MOC + 去重报告）
  python -X utf8 skill/fenbi-tiku-crawler/scripts/build_unified_index.py

  # 同时导出离线全库 SQLite + FTS5 全文检索数据库（默认输出到 .gitignore 忽略的 data/gongkao-tiku.db）
  python -X utf8 skill/fenbi-tiku-crawler/scripts/build_unified_index.py --sqlite data/gongkao-tiku.db
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote


GENERIC_IMAGE_STEM_RE = re.compile(
    r"从所给的四个选项中选择最合适的一个填入问号处|把下面的六个图形分为两类|左边给定的是.*外表面|下边四个图形中只有一个是由上边的四个图形"
)


@dataclass(slots=True)
class QuestionRecord:
    partition: str
    rel_path: str
    paper: str
    year: str
    region: str
    module: str
    qnum: str
    qid: str
    keypoint: str
    stem: str
    options_text: str
    has_image: bool
    fp: str


def clean_text_for_fp(text: str) -> str:
    """提取用于去重比对的规范化中文/数字/字母文本。"""
    t = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", text)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"[A-Da-d][\.\、]\s*", "", t)
    t = re.sub(r"[\s\W_]+", "", t)
    return t.lower()


def make_fingerprint(stem: str, options_text: str, has_image: bool, fallback_key: str) -> str:
    """生成保守且零误合并的题目指纹：纯文字/带唯一文字选项按正文指纹；图推/资料通用提示语（即使原图已剥离）不跨题合并。"""
    norm_stem = clean_text_for_fp(stem)
    norm_opts = clean_text_for_fp(options_text)
    if (has_image or GENERIC_IMAGE_STEM_RE.search(norm_stem)) and (len(norm_opts) < 12 or GENERIC_IMAGE_STEM_RE.search(norm_stem)):
        # 含图形或通用图推引导语且无足够区分度文字选项的题，以独立 fallback_key 防止误合
        raw = f"IMG_UNIQUE::{fallback_key}::{norm_stem[:40]}"
    elif len(norm_stem) >= 22:
        raw = f"TXT::{norm_stem[:160]}||{norm_opts[:120]}"
    else:
        raw = f"SHORT::{fallback_key}::{norm_stem}::{norm_opts}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def infer_year_region(name: str, rel_path: str) -> tuple[str, str]:
    m_yr = re.search(r"(20[0-2]\d)", f"{rel_path}/{name}")
    yr = m_yr.group(1) if m_yr else "—"
    for reg in [
        "国考", "北京", "天津", "上海", "重庆", "河北", "山西", "辽宁", "吉林", "黑龙江",
        "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南", "广东",
        "广西", "海南", "四川", "贵州", "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "内蒙古",
        "新疆兵团", "新疆", "深圳", "广州", "公安", "政法干警", "选调", "联考",
    ]:
        if reg in name or reg in rel_path:
            return yr, reg
    return yr, "其他"


def parse_markdown_frontmatter(text: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    if text.startswith("---\n") or text.startswith("---\r\n"):
        end = text.find("\n---", 3)
        if end != -1:
            block = text[4:end]
            for ln in block.splitlines():
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta


def parse_special_module_file(path: Path, rel_path: str) -> list[QuestionRecord]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    meta = parse_markdown_frontmatter(text)
    paper = meta.get("试卷", path.stem)
    region = meta.get("地区", "")
    year = meta.get("年份", "")
    module = meta.get("模块", path.parent.name)
    if not year or not region:
        iy, ir = infer_year_region(paper, rel_path)
        year = year or iy
        region = region or ir

    parts = re.split(r"(?m)^#{2,3}\s+第\s*(\d+)\s*题([^\n]*)", text)
    records: list[QuestionRecord] = []
    # parts[0] header, then triples (qnum, tail, body)
    for i in range(1, len(parts), 3):
        qnum = parts[i].strip()
        tail = parts[i + 1].strip()
        body = parts[i + 2]
        qid_m = re.search(r"qid\s+(\d+)\s*·\s*([^<\n]+)", tail)
        qid = qid_m.group(1) if qid_m else ""
        kp = qid_m.group(2).strip() if qid_m else "未分类"
        has_img = bool(re.search(r"!\[|<img\b", body, re.I))
        opt_lines = re.findall(r"(?m)^-\s*\*\*[A-D]\*\*\.?\s*(.+)$", body)
        stem_block = re.split(r"(?m)^-\s*\*\*A\*\*", body, maxsplit=1)[0]
        opts_txt = " ".join(opt_lines)
        fp = make_fingerprint(stem_block, opts_txt, has_img, f"{rel_path}#q{qnum}")
        records.append(
            QuestionRecord(
                partition="2025-2026-专项题库",
                rel_path=rel_path,
                paper=paper,
                year=year,
                region=region,
                module=module,
                qnum=qnum,
                qid=qid,
                keypoint=kp,
                stem=stem_block.strip()[:500],
                options_text=opts_txt[:300],
                has_image=has_img,
                fp=fp,
            )
        )
    return records


def parse_bold_numbered_file(path: Path, rel_path: str, partition: str, default_module: str) -> list[QuestionRecord]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    paper = path.stem
    m_h1 = re.match(r"^#\s+(.+)", text)
    if m_h1:
        paper = m_h1.group(1).strip()
    year, region = infer_year_region(paper, rel_path)
    # Remove 答案速查 section before scanning **N.**
    scan_txt = re.split(r"(?m)^##\s+(?:答案速查|参考答案及解析)", text, maxsplit=1)
    target = scan_txt[1] if len(scan_txt) > 1 and "## 试题与解析" in text else text
    if "## 试题与解析" in text:
        target = text.split("## 试题与解析", 1)[1]

    # Split while capturing optional ## 模块 headings so 套卷 retains exact six-module names
    tokens = re.split(r"(?m)^##\s+([^\n]+)\n|^\*\*(\d+)\.\*\*\s*", target)
    if len(tokens) < 4:
        tokens = re.split(r"(?m)^##\s+([^\n]+)\n|^\*\*(\d+)\.\s*", target)

    records: list[QuestionRecord] = []
    cur_mod = default_module
    for i in range(1, len(tokens), 3):
        heading = tokens[i]
        qnum = tokens[i + 1]
        body = tokens[i + 2] if i + 2 < len(tokens) else ""
        if heading is not None:
            h = heading.strip()
            if any(k in h for k in ["政治理论", "常识判断", "言语理解", "数量关系", "判断推理", "资料分析"]):
                cur_mod = h
            continue
        if qnum is None:
            continue
        qnum = qnum.strip()
        has_img = bool(re.search(r"!\[|<img\b", body, re.I))
        opt_lines = re.findall(r"(?m)^\s*-\s*\*\*[A-D]\.?\*\*\s*(.+)$", body)
        stem_block = re.split(r"(?m)^\s*-\s*\*\*A\.?\*\*", body, maxsplit=1)[0]
        opts_txt = " ".join(opt_lines)
        fp = make_fingerprint(stem_block, opts_txt, has_img, f"{rel_path}#q{qnum}")
        records.append(
            QuestionRecord(
                partition=partition,
                rel_path=rel_path,
                paper=paper,
                year=year,
                region=region,
                module=cur_mod,
                qnum=qnum,
                qid="",
                keypoint="",
                stem=stem_block.strip()[:500],
                options_text=opts_txt[:300],
                has_image=has_img,
                fp=fp,
            )
        )
    return records


def parse_hash3_file(path: Path, rel_path: str, partition: str) -> list[QuestionRecord]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    meta = parse_markdown_frontmatter(text)
    paper = path.stem
    m_h1 = re.match(r"(?m)^#\s+(.+)", text)
    if m_h1:
        paper = m_h1.group(1).strip()
    year = meta.get("年份", "")
    region = meta.get("地区", "")
    subj = meta.get("科目", "行测")
    if not year or not region:
        iy, ir = infer_year_region(paper, rel_path)
        year = year or iy
        region = region or ir
    parts = re.split(r"(?m)^###\s+第\s*(\d+)\s*题[^\n]*", text)
    records: list[QuestionRecord] = []
    for i in range(1, len(parts), 2):
        qnum = parts[i].strip()
        body = parts[i + 1]
        has_img = bool(re.search(r"!\[|<img\b", body, re.I))
        opt_lines = re.findall(r"(?m)^-\s*(?:\*\*)?[A-D](?:\*\*)?[\.\、\s]+(.+)$", body)
        stem_block = re.split(r"(?m)^-\s*(?:\*\*)?A(?:\*\*)?[\.\、]", body, maxsplit=1)[0]
        opts_txt = " ".join(opt_lines)
        fp = make_fingerprint(stem_block, opts_txt, has_img, f"{rel_path}#q{qnum}")
        records.append(
            QuestionRecord(
                partition=partition,
                rel_path=rel_path,
                paper=paper,
                year=str(year),
                region=region,
                module=subj,
                qnum=qnum,
                qid="",
                keypoint="",
                stem=stem_block.strip()[:500],
                options_text=opts_txt[:300],
                has_image=has_img,
                fp=fp,
            )
        )
    return records


def parse_early_36hxqw_file(path: Path, rel_path: str) -> list[QuestionRecord]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    year, region = infer_year_region(path.name, rel_path)
    if "行测" in rel_path:
        parts = re.split(r"(?m)^\*\*【[^】]*第\s*(\d+)\s*题】([^｜\n]+)", text)
        records: list[QuestionRecord] = []
        for i in range(1, len(parts), 3):
            qnum = parts[i].strip()
            mod_kp = parts[i + 1].strip()
            body = parts[i + 2]
            mod = mod_kp.split("·")[0].strip() if "·" in mod_kp else "行测"
            kp = mod_kp.split("·", 1)[1].strip() if "·" in mod_kp else ""
            has_img = bool(re.search(r"!\[|<img\b", body, re.I))
            opt_lines = re.findall(r"(?m)^-\s*\*\*[A-D]\.\*\*\s*(.+)$", body)
            stem_block = re.split(r"(?m)^-\s*\*\*A\.\*\*", body, maxsplit=1)[0]
            opts_txt = " ".join(opt_lines)
            fp = make_fingerprint(stem_block, opts_txt, has_img, f"{rel_path}#q{qnum}")
            records.append(
                QuestionRecord(
                    partition="2000-2007-早年真题补充",
                    rel_path=rel_path,
                    paper=path.stem,
                    year=year,
                    region=region,
                    module=mod,
                    qnum=qnum,
                    qid="",
                    keypoint=kp,
                    stem=stem_block.strip()[:500],
                    options_text=opts_txt[:300],
                    has_image=has_img,
                    fp=fp,
                )
            )
        return records
    else:
        # 申论
        qs = re.findall(r"(?m)^\*\*[^｜]+｜([^｜]+)｜", text)
        return [
            QuestionRecord(
                partition="2000-2007-早年真题补充",
                rel_path=rel_path,
                paper=path.stem,
                year=year,
                region=region,
                module="申论",
                qnum=str(idx),
                qid="",
                keypoint=kp.strip(),
                stem=f"{path.stem} 第{idx}题（{kp.strip()}）",
                options_text="",
                has_image=False,
                fp=hashlib.sha1(f"{rel_path}#s{idx}".encode("utf-8")).hexdigest()[:12],
            )
            for idx, kp in enumerate(qs, 1)
        ]


def collect_all_questions(repo_root: Path) -> list[QuestionRecord]:
    records: list[QuestionRecord] = []

    # 1. 2025-2026-专项题库
    for f in sorted((repo_root / "2025-2026-专项题库").rglob("*.md")):
        if f.name == "README.md":
            continue
        records.extend(parse_special_module_file(f, f.relative_to(repo_root).as_posix()))

    # 2. 2020-2027-真题套卷 (仅扫试题原卷，排除 参考答案及解析)
    for yr in range(2020, 2028):
        yd = repo_root / f"{yr}-真题套卷"
        if not yd.exists():
            continue
        for f in sorted(yd.rglob("*.md")):
            if f.name == "README.md" or "参考答案" in f.name:
                continue
            rel = f.relative_to(repo_root).as_posix()
            recs = parse_bold_numbered_file(f, rel, f"{yr}-真题套卷", "行测")
            if not recs:
                recs = parse_hash3_file(f, rel, f"{yr}-真题套卷")
            records.extend(recs)

    # 3. 真题全集
    for f in sorted((repo_root / "真题全集").rglob("*.md")):
        if f.name == "README.md":
            continue
        rel = f.relative_to(repo_root).as_posix()
        recs = parse_hash3_file(f, rel, "真题全集")
        if recs:
            records.extend(recs)
        elif "申论" in f.name:
            # 申论整卷按文件计入
            yr, reg = infer_year_region(f.name, rel)
            records.append(
                QuestionRecord(
                    partition="真题全集",
                    rel_path=rel,
                    paper=f.stem,
                    year=yr,
                    region=reg,
                    module="申论",
                    qnum="1",
                    qid="",
                    keypoint="申论整卷",
                    stem=f.stem,
                    options_text="",
                    has_image=False,
                    fp=hashlib.sha1(rel.encode("utf-8")).hexdigest()[:12],
                )
            )

    # 4. 行测题库
    for f in sorted((repo_root / "行测题库").rglob("*.md")):
        if f.name == "README.md":
            continue
        records.extend(parse_bold_numbered_file(f, f.relative_to(repo_root).as_posix(), "行测题库", "行测"))

    # 5. 事业编
    for f in sorted((repo_root / "事业编").rglob("*.md")):
        if f.name == "README.md":
            continue
        rel = f.relative_to(repo_root).as_posix()
        if "/综应/" in rel:
            records.append(
                QuestionRecord(
                    partition="事业编",
                    rel_path=rel,
                    paper=f.stem,
                    year="专项",
                    region="联考/省考",
                    module="综应",
                    qnum="1",
                    qid="",
                    keypoint=f.parent.name,
                    stem=f.stem,
                    options_text="",
                    has_image=False,
                    fp=hashlib.sha1(f.stem.encode("utf-8")).hexdigest()[:12],
                )
            )
        else:
            if "/职测/" in rel:
                mod = "职测"
            elif re.search(r"行测|行政职业能力", f.name):
                mod = "行测（公基混编归档）"
            else:
                mod = "公基"
            records.extend(parse_bold_numbered_file(f, rel, "事业编", mod))

    # 6. 2000-2007-早年真题补充
    for f in sorted((repo_root / "2000-2007-早年真题补充").rglob("*.md")):
        if f.name == "README.md":
            continue
        records.extend(parse_early_36hxqw_file(f, f.relative_to(repo_root).as_posix()))

    # 7. 申论专项题库
    for f in sorted((repo_root / "申论专项题库").rglob("*.md")):
        if f.name == "README.md":
            continue
        rel = f.relative_to(repo_root).as_posix()
        records.append(
            QuestionRecord(
                partition="申论专项题库",
                rel_path=rel,
                paper=f.stem,
                year="专项",
                region="全国",
                module="申论",
                qnum="1",
                qid="",
                keypoint=f.parent.name,
                stem=f.stem,
                options_text="",
                has_image=False,
                fp=hashlib.sha1(f.stem.encode("utf-8")).hexdigest()[:12],
            )
        )

    # 8. 图形推理专项
    for f in sorted((repo_root / "图形推理专项").glob("*.md")):
        if f.name == "README.md":
            continue
        rel = f.relative_to(repo_root).as_posix()
        txt = f.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"(?m)^##\s+第\s*(\d+)\s*题\s*·\s*([^\n（]+)（([^）]+)）", txt):
            qnum, src, cat_fmt = m.group(1), m.group(2).strip(), m.group(3).strip()
            kp = cat_fmt.split("/")[0].strip()
            records.append(
                QuestionRecord(
                    partition="图形推理专项",
                    rel_path=rel,
                    paper=f.stem,
                    year=infer_year_region(src, rel)[0],
                    region=infer_year_region(src, rel)[1],
                    module="判断推理",
                    qnum=qnum,
                    qid="",
                    keypoint=kp or "图形推理",
                    stem=f"{src} 第{qnum}题（{cat_fmt}）",
                    options_text="",
                    has_image=True,
                    fp=hashlib.sha1(f"{rel}#q{qnum}".encode("utf-8")).hexdigest()[:12],
                )
            )

    # 9. 结构化面试
    for f in sorted((repo_root / "结构化面试").rglob("*.md")):
        if f.name == "README.md":
            continue
        rel = f.relative_to(repo_root).as_posix()
        txt = f.read_text(encoding="utf-8", errors="ignore")
        qs = re.findall(r"(?m)^##\s+(.+)$", txt)
        for idx, qtitle in enumerate(qs, 1):
            records.append(
                QuestionRecord(
                    partition="结构化面试",
                    rel_path=rel,
                    paper=f.stem,
                    year="专项",
                    region="全国",
                    module="面试",
                    qnum=str(idx),
                    qid="",
                    keypoint=f.parent.name,
                    stem=qtitle.strip()[:300],
                    options_text="",
                    has_image=False,
                    fp=hashlib.sha1(f"{rel}#m{idx}".encode("utf-8")).hexdigest()[:12],
                )
            )

    # 10. 政治理论专项
    zz_p = repo_root / "政治理论专项" / "知识点总表.md"
    if zz_p.exists():
        txt = zz_p.read_text(encoding="utf-8", errors="ignore")
        items = re.findall(r"(?m)^(?:\*\*Q?\d+[\.\]、]|###\s*第\d+题|\d+\.\s)(.+)$", txt)
        for idx, line in enumerate(items, 1):
            records.append(
                QuestionRecord(
                    partition="政治理论专项",
                    rel_path="政治理论专项/知识点总表.md",
                    paper="政治理论·常识判断知识体系与辨析题库",
                    year="2026",
                    region="全国",
                    module="政治理论",
                    qnum=str(idx),
                    qid="",
                    keypoint="政治理论与常识辨析",
                    stem=line.strip()[:300],
                    options_text="",
                    has_image=False,
                    fp=hashlib.sha1(clean_text_for_fp(line).encode("utf-8")).hexdigest()[:12],
                )
            )

    return propagate_keypoints(records)


def propagate_keypoints(records: list[QuestionRecord]) -> list[QuestionRecord]:
    """跨指纹反向回填：用高置信专项库（专项题库/图推/早年）的模块与考点标签补全套卷、行测题库与真题全集中的同指纹题目。"""
    priority_parts = {"2025-2026-专项题库", "图形推理专项", "2000-2007-早年真题补充", "政治理论专项"}
    fp_tags: dict[str, tuple[str, str]] = {}
    for r in records:
        if r.partition in priority_parts and r.keypoint and r.keypoint != "未分类":
            if r.fp not in fp_tags:
                fp_tags[r.fp] = (r.module, r.keypoint)
    for r in records:
        if not r.keypoint and r.fp in fp_tags:
            mod, kp = fp_tags[r.fp]
            r.keypoint = kp
            if r.module in {"行测", ""}:
                r.module = mod
    return records


def url_rel(path_from_moc: str) -> str:
    return path_from_moc.replace(" ", "%20")


def generate_moc(repo_root: Path, records: list[QuestionRecord]) -> None:
    moc_dir = repo_root / "考点索引"
    xc_dir = moc_dir / "行测六模块"
    xc_dir.mkdir(parents=True, exist_ok=True)

    # Stats by partition
    part_rows: dict[str, list[QuestionRecord]] = defaultdict(list)
    fp_to_recs: dict[str, list[QuestionRecord]] = defaultdict(list)
    for r in records:
        part_rows[r.partition].append(r)
        fp_to_recs[r.fp].append(r)

    # Cross-paper deduplication clusters (appearing >= 2 times across distinct files)
    dup_clusters = []
    for fp, grp in fp_to_recs.items():
        distinct_files = {g.rel_path for g in grp}
        if len(distinct_files) >= 2:
            dup_clusters.append((len(distinct_files), fp, grp))
    dup_clusters.sort(key=lambda x: -x[0])

    # Build 考点索引/行测六模块/*.md (以高置信标注源为主，避免多源同卷刷屏重复)
    primary_kp_parts = {"2025-2026-专项题库", "图形推理专项", "2000-2007-早年真题补充"}
    six_modules = [
        ("01-政治理论", "政治理论"),
        ("02-常识判断", "常识判断"),
        ("03-言语理解与表达", "言语理解"),
        ("04-数量关系", "数量关系"),
        ("05-判断推理", "判断推理"),
        ("06-资料分析", "资料分析"),
    ]
    mod_summaries = []
    for fn_prefix, match_kw in six_modules:
        by_kp: dict[str, list[QuestionRecord]] = defaultdict(list)
        for r in records:
            if not r.keypoint or r.partition not in primary_kp_parts:
                continue
            if match_kw in r.module:
                by_kp[r.keypoint].append(r)
        lines = [
            f"# 行测考点 MOC · {fn_prefix.split('-', 1)[1]}",
            "",
            f"> 共聚合 **{sum(len(v) for v in by_kp.values()):,}** 道带精确考点的真题，覆盖 **{len(by_kp)}** 个细分考点（含 `2025–2026 专项`、`2000–2007 早年` 及 `图形推理专项` 标注题）。",
            "",
            "## 考点目录",
            "",
            "| 细分考点 | 题量 | 快速跳转 |",
            "| :--- | :---: | :--- |",
        ]
        sorted_kps = sorted(by_kp.items(), key=lambda x: -len(x[1]))
        for kp, lst in sorted_kps:
            anchor = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", kp).strip("-").lower()
            lines.append(f"| **{kp}** | {len(lst)} 题 | [`#{kp}`](#{kp}) |")
        lines.append("")
        for kp, lst in sorted_kps:
            lines.append(f"### {kp}")
            lines.append("")
            # 按试卷聚合链接，避免同一文件重复列出 80 行
            by_paper: dict[tuple[str, str, str, str], list[str]] = defaultdict(list)
            for r in lst:
                by_paper[(r.rel_path, r.paper, r.year, r.region)].append(r.qnum)
            for idx_p, ((rel_p, paper_n, yr, reg), qnums) in enumerate(by_paper.items(), 1):
                if idx_p > 60:
                    lines.append(f"- *… 另有 {len(by_paper) - 60} 份试卷涵盖此考点（可用 SQLite 全文索引检索 `{kp}`）*")
                    break
                target = url_rel(f"../../{rel_p}")
                q_preview = "、".join(f"第{q}题" for q in qnums[:8])
                if len(qnums) > 8:
                    q_preview += f" 等共 {len(qnums)} 题"
                lines.append(f"- [{paper_n}]({target})（{yr} · {reg}）：{q_preview}")
            lines.append("")
        (xc_dir / f"{fn_prefix}.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        mod_summaries.append((fn_prefix, len(by_kp), sum(len(v) for v in by_kp.values())))

    # Write 跨卷重题与联考分析.md
    dup_lines = [
        "# 全库跨卷指纹去重与多省联考重题分析",
        "",
        f"> 基于题目归一化文本指纹统计：全库共解析 **{len(records):,}** 条试题记录，合并跨省/多源同题后对应 **{len(fp_to_recs):,}** 组独立指纹，其中发现 **{len(dup_clusters):,}** 组跨文件高频重题。",
        "",
        "## 高频跨卷同题示例（前 100 组）",
        "",
        "> 说明：由于同一套卷会在 `真题全集/`、`行测题库/`、`2020–2027套卷/` 与 `专项题库/` 中以不同形态收录，且多省联考存在同题复用，下表可辅助横向对照不同来源解析与考区分布。",
        "",
        "| 出现文件数 | 题干摘要 | 涉及考区与年份示例 | 入口示例 |",
        "| :---: | :--- | :--- | :--- |",
    ]
    for cnt, _fp, grp in dup_clusters[:100]:
        sample = grp[0]
        snip = re.sub(r"\s+", " ", sample.stem).replace("|", "｜")[:46]
        regs = " / ".join(sorted({f"{g.year}{g.region}" for g in grp})[:4])
        link = url_rel(f"../{sample.rel_path}")
        dup_lines.append(f"| **{cnt}** 处 | {snip}… | {regs} | [{sample.partition} · 第{sample.qnum}题]({link}) |")
    (moc_dir / "跨卷重题与联考分析.md").write_text("\n".join(dup_lines).rstrip() + "\n", encoding="utf-8")

    # Write 主观题与面试分类索引.md
    subj_groups: dict[tuple[str, str], int] = defaultdict(int)
    for r in records:
        if r.partition in {"申论专项题库", "事业编", "结构化面试"} and r.module in {"申论", "综应", "面试"}:
            subj_groups[(r.partition, r.keypoint)] += 1
    subj_lines = [
        "# 申论 · 综应 · 结构化面试 题型聚合索引",
        "",
        "> 统一汇总三大主观题与面试库的细分类别，便于按题型集中训练。",
        "",
        "| 所属分区 | 题型类别 | 题目数量 | 进入目录 |",
        "| :--- | :--- | :---: | :--- |",
    ]
    for (part, kp), cnt in sorted(subj_groups.items(), key=lambda x: (x[0][0], -x[1])):
        sub_path = f"../{part}/综应/{kp}/README.md" if part == "事业编" else f"../{part}/{kp}/README.md"
        subj_lines.append(f"| `{part}/` | **{kp}** | {cnt} 题 | [{kp}]({url_rel(sub_path)}) |")
    (moc_dir / "主观题与面试分类索引.md").write_text("\n".join(subj_lines).rstrip() + "\n", encoding="utf-8")

    # Write 考点索引/分省真题导航.md
    reg_stats: dict[str, dict[str, object]] = defaultdict(lambda: {"recs": 0, "fps": set(), "years": set(), "taojuan": []})
    for r in records:
        st = reg_stats[r.region]
        st["recs"] += 1
        st["fps"].add(r.fp)
        if re.fullmatch(r"20\d\d", str(r.year)):
            st["years"].add(r.year)
        if r.partition.endswith("真题套卷"):
            st["taojuan"].append((r.year, r.rel_path))

    analysis_dir = moc_dir / "分省考情分析"
    analysis_links = []
    if analysis_dir.exists():
        for af in sorted(analysis_dir.glob("*.md")):
            if af.name == "README.md":
                continue
            analysis_links.append((af.stem, af.relative_to(moc_dir).as_posix()))

    prov_order = [
        "国考", "安徽", "浙江", "江苏", "广东", "北京", "上海", "天津", "重庆",
        "山东", "河南", "河北", "湖北", "湖南", "四川", "江西", "福建", "山西",
        "辽宁", "吉林", "黑龙江", "陕西", "云南", "贵州", "广西", "海南",
        "内蒙古", "甘肃", "青海", "宁夏", "新疆", "新疆兵团", "西藏", "深圳", "广州",
        "选调", "公安", "联考", "全国", "联考/省考", "其他",
    ]
    seen_regs = [r for r in prov_order if r in reg_stats] + [r for r in sorted(reg_stats) if r not in prov_order]

    prov_lines = [
        "# 全国各考区（国考 + 31 省区市）历年真题导航总表",
        "",
        "> 自动汇总 `2020–2027 真题套卷/`、`真题全集/`、`行测题库/`、`2025–2026 专项题库/` 及 `事业编/` 的全部考区分布，方便按报考省份一站式直达历年真题。",
        "",
    ]
    if analysis_links:
        prov_lines.extend(["## 重点考区深度命题规律分析", ""])
        for stem, rel_a in analysis_links:
            prov_lines.append(f"- 📊 [**{stem}**](./{url_rel(rel_a)})")
        prov_lines.append("")

    prov_lines.extend([
        "## 各考区真题汇总与目录直达",
        "",
        "| 考区 | 去重独立题数 | 跨源总记录 | 覆盖年份区间 | 全集/专项直达 | 最新带图套卷入口 |",
        "| :--- | :---: | :---: | :---: | :--- | :--- |",
    ])
    for reg in seen_regs:
        st = reg_stats[reg]
        yrs = sorted(st["years"])
        yr_span = f"{yrs[0]}–{yrs[-1]}" if yrs else "专项/混合"
        if reg == "国考":
            gk_dir = repo_root / "真题全集" / "国考"
            qj_link = "[`真题全集/国考/`](../真题全集/国考/README.md)" if (gk_dir / "README.md").exists() else "[`真题全集/国考/`](../真题全集/国考/)"
        elif (repo_root / "真题全集" / "省考" / reg).exists():
            sd = repo_root / "真题全集" / "省考" / reg
            qj_link = f"[`真题全集/省考/{reg}/`](../真题全集/省考/{url_rel(reg)}/README.md)" if (sd / "README.md").exists() else f"[`真题全集/省考/{reg}/`](../真题全集/省考/{url_rel(reg)}/)"
        elif (repo_root / "真题全集" / "专项" / reg).exists():
            sd = repo_root / "真题全集" / "专项" / reg
            qj_link = f"[`真题全集/专项/{reg}/`](../真题全集/专项/{url_rel(reg)}/README.md)" if (sd / "README.md").exists() else f"[`真题全集/专项/{reg}/`](../真题全集/专项/{url_rel(reg)}/)"
        else:
            qj_link = "见 `行测题库/` · `事业编/`"

        tj_list = sorted(set(st["taojuan"]), key=lambda x: x[0], reverse=True)
        if tj_list:
            latest_yr, latest_rel = tj_list[0]
            safe_rel = url_rel(latest_rel).replace("(", "%28").replace(")", "%29")
            folder_label = Path(latest_rel).parent.name
            tj_link = f"[{latest_yr} · {folder_label}](../{safe_rel}) 等 {len(tj_list)} 卷"
        else:
            tj_link = "—"
        prov_lines.append(
            f"| **{reg}** | {len(st['fps']):,} 题 | {st['recs']:,} 条 | {yr_span} | {qj_link} | {tj_link} |"
        )
    (moc_dir / "分省真题导航.md").write_text("\n".join(prov_lines).rstrip() + "\n", encoding="utf-8")

    # Write 考点索引/README.md
    part_table = []
    for p_name, recs in sorted(part_rows.items(), key=lambda x: -len(x[1])):
        uniq_cnt = len({r.fp for r in recs})
        kp_cnt = sum(1 for r in recs if r.keypoint)
        part_table.append(f"| `{p_name}/` | {len(recs):,} 条 | {uniq_cnt:,} 组 | {kp_cnt:,} 条 |")

    moc_table = [f"| [{fn}](./行测六模块/{fn}.md) | {kps} 个细分考点 | {qcnt:,} 题 |" for fn, kps, qcnt in mod_summaries]

    readme = [
        "# 全库统一考点索引（MOC）与去重统计中心",
        "",
        f"> 由 [`build_unified_index.py`](../skill/fenbi-tiku-crawler/scripts/build_unified_index.py) 自动扫描全库生成：共索引 **{len(records):,}** 条可检索试题记录，跨卷指纹去重后涵盖 **{len(fp_to_recs):,}** 道独立题目（含跨指纹回填考点后共 **{sum(1 for r in records if r.keypoint):,}** 条带考点标签记录）。",
        "",
        "## 一、行测六大模块细分考点反查（MOC）",
        "",
        "| 模块索引 | 收录细分考点数 | 标注真题量 |",
        "| :--- | :---: | :---: |",
        *moc_table,
        "",
        "## 二、分省考情导航、跨卷去重与主观题汇总",
        "",
        "- [**全国 32 考区分省真题导航总表**](./分省真题导航.md)（按国考及各省区市一站式直达历年全集、带图套卷与解析）",
        *(f"- [**{stem}**](./{url_rel(rel_a)})" for stem, rel_a in analysis_links),
        "- [**跨卷重题与多省联考分析**](./跨卷重题与联考分析.md)（按指纹合并统计跨源/多省联考复用真题）",
        "- [**申论 · 综应 · 结构化面试分类索引**](./主观题与面试分类索引.md)",
        "",
        "## 三、各分区已解析试题与独立指纹分布",
        "",
        "| 分区 | 解析题条数 | 区内去重指纹数 | 已带考点标签 |",
        "| :--- | :---: | :---: | :---: |",
        *part_table,
        "",
        "## 四、本地一键构建 SQLite + FTS5 全文检索引擎",
        "",
        "```bash",
        "python -X utf8 skill/fenbi-tiku-crawler/scripts/build_unified_index.py --sqlite data/gongkao-tiku.db",
        "```",
    ]
    (moc_dir / "README.md").write_text("\n".join(readme).rstrip() + "\n", encoding="utf-8")
    print(f"Generated 考点索引/ MOC: records={len(records)}, unique_fps={len(fp_to_recs)}, dup_clusters={len(dup_clusters)}")


def build_sqlite(db_path: Path, records: list[QuestionRecord]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fp TEXT NOT NULL,
            partition TEXT NOT NULL,
            rel_path TEXT NOT NULL,
            paper TEXT NOT NULL,
            year TEXT,
            region TEXT,
            module TEXT,
            qnum TEXT,
            qid TEXT,
            keypoint TEXT,
            stem TEXT,
            options_text TEXT,
            has_image INTEGER
        )
        """
    )
    cur.execute(
        """
        CREATE VIRTUAL TABLE questions_fts USING fts5(
            paper, module, keypoint, stem, options_text, content='questions', content_rowid='id'
        )
        """
    )
    cur.executemany(
        """
        INSERT INTO questions (fp, partition, rel_path, paper, year, region, module, qnum, qid, keypoint, stem, options_text, has_image)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                r.fp, r.partition, r.rel_path, r.paper, r.year, r.region, r.module,
                r.qnum, r.qid, r.keypoint, r.stem, r.options_text, int(r.has_image),
            )
            for r in records
        ],
    )
    cur.execute(
        """
        INSERT INTO questions_fts (rowid, paper, module, keypoint, stem, options_text)
        SELECT id, paper, module, keypoint, stem, options_text FROM questions
        """
    )
    cur.execute("CREATE INDEX idx_q_fp ON questions(fp)")
    cur.execute("CREATE INDEX idx_q_yr_reg ON questions(year, region)")
    conn.commit()
    total = cur.execute("SELECT COUNT(*), COUNT(DISTINCT fp) FROM questions").fetchone()
    fts_sample = cur.execute("SELECT COUNT(*) FROM questions_fts WHERE questions_fts MATCH '三叶结 OR 比重'").fetchone()[0]
    conn.close()
    print(f"SQLite built at {db_path} ({db_path.stat().st_size/1024/1024:.2f} MB): rows={total[0]}, distinct_fp={total[1]}, sample_fts_hits={fts_sample}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build unified MOC index and optional SQLite FTS5 DB.")
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parents[3]), help="Repository root path")
    parser.add_argument("--sqlite", default="", help="Optional output SQLite DB path")
    args = parser.parse_args()

    repo_root = Path(args.repo).resolve()
    records = collect_all_questions(repo_root)
    generate_moc(repo_root, records)
    if args.sqlite:
        db_out = Path(args.sqlite)
        if not db_out.is_absolute():
            db_out = repo_root / db_out
        build_sqlite(db_out, records)


if __name__ == "__main__":
    main()
