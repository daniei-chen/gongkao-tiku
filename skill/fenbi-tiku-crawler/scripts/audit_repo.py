#!/usr/bin/env python3
"""全库质量门禁巡检脚本：校验 SVG、目录洁净度、H1 标题、HTML 残留、外链图与相对路径断链。

用法：
  # 本机完整巡检（含 真题全集/ 同步后的 19,061 张原图）
  python -X utf8 skill/fenbi-tiku-crawler/scripts/audit_repo.py

  # CI 环境巡检（跳过 .gitignore 排除的 真题全集/**/图片/）
  python -X utf8 skill/fenbi-tiku-crawler/scripts/audit_repo.py --ci
"""
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote


FORBIDDEN_AI_RE = re.compile(r"AI实战|AI实测|Gemini|ChatGPT|Claude", re.I)


def run_audit(repo_root: Path, ci_mode: bool = False) -> int:
    errors: list[str] = []

    # 1. Validate SVGs
    for svg_name in ["corpus-overview.svg", "corpus-breakdown.svg"]:
        svg_path = repo_root / "assets" / svg_name
        if not svg_path.exists():
            errors.append(f"Missing SVG: {svg_path}")
        else:
            try:
                ET.parse(svg_path)
            except ET.ParseError as exc:
                errors.append(f"Invalid SVG XML {svg_name}: {exc}")

    # 2. Check clean structure (no AI实战, no *实测*, no .gitkeep)
    if (repo_root / "AI实战").exists():
        errors.append("Forbidden directory exists: AI实战/")
    for leftover in list(repo_root.rglob("*实测*")) + list(repo_root.rglob("*.gitkeep")):
        if ".git" not in leftover.parts:
            errors.append(f"Forbidden leftover file: {leftover.relative_to(repo_root)}")

    # 3. Check zero AI terms in key READMEs & SVGs & 备考速查与规范库 & 考点索引
    clean_docs = [
        repo_root / "README.md",
        repo_root / "assets" / "corpus-overview.svg",
        repo_root / "assets" / "corpus-breakdown.svg",
    ]
    for sub in [
        "真题全集", "行测题库", "事业编", "2026-真题套卷", "2027-真题套卷",
        "申论专项题库", "2000-2007-早年真题补充", "政治理论专项", "结构化面试",
        "国考申论PDF真题册", "图形推理专项", "江苏申论精讲", "备考速查与规范库", "考点索引",
    ]:
        rm = repo_root / sub / "README.md"
        if rm.exists():
            clean_docs.append(rm)
    for d in clean_docs:
        txt = d.read_text(encoding="utf-8", errors="ignore")
        hits = FORBIDDEN_AI_RE.findall(txt)
        if hits:
            errors.append(f"Forbidden AI terms {hits[:3]} in {d.relative_to(repo_root)}")

    # 4. Scan all Markdown files
    md_cnt = 0
    missing_h1 = 0
    raw_p_non_skill = 0
    ext_imgs = 0
    proto_imgs = 0
    broken_local = 0
    broken_samples: list[str] = []

    for f in repo_root.rglob("*.md"):
        if any(part.startswith(".") for part in f.parts):
            continue
        md_cnt += 1
        rel_f = f.relative_to(repo_root).as_posix()
        txt = f.read_text(encoding="utf-8", errors="ignore")

        if not re.search(r"^#\s+\S", txt, re.M):
            missing_h1 += 1
            errors.append(f"Missing H1 header: {rel_f}")

        if not rel_f.startswith("skill/") and re.search(r"</?p(?:\s[^>]*)?>", txt, re.I):
            raw_p_non_skill += 1
            errors.append(f"Raw <p> HTML tag outside skill/: {rel_f}")

        # Markdown links/images
        targets: list[tuple[bool, str]] = []
        for m in re.finditer(r"(!?)\[[^\]]*\]\(([^)\s]+)", txt):
            targets.append((m.group(1) == "!", m.group(2)))
        # HTML <img src="...">
        for m in re.finditer(r'<img\s+[^>]*src="([^"]+)"', txt, re.I):
            targets.append((True, m.group(1)))

        for is_img, raw_target in targets:
            t = raw_target.strip()
            if t.startswith(("http://", "https://")):
                if is_img and "img.shields.io" not in t:
                    ext_imgs += 1
            elif t.startswith("//"):
                if is_img:
                    proto_imgs += 1
            elif not t.startswith(("mailto:", "#")):
                clean_rel = unquote(t.split("#")[0].split("?")[0])
                if not clean_rel:
                    continue
                if ci_mode and rel_f.startswith("真题全集/") and "图片/" in clean_rel:
                    continue
                if not (f.parent / clean_rel).exists():
                    broken_local += 1
                    if len(broken_samples) < 15:
                        broken_samples.append(f"{rel_f} -> {t}")

    print(
        f"REPO AUDIT ({'CI' if ci_mode else 'FULL'}, {md_cnt} md): "
        f"ext_imgs={ext_imgs}, proto_imgs={proto_imgs}, broken_local={broken_local}, "
        f"missing_h1={missing_h1}, raw_p_non_skill={raw_p_non_skill}"
    )

    if ext_imgs or proto_imgs or broken_local:
        errors.append(f"Link/image check failed: ext={ext_imgs}, proto={proto_imgs}, broken={broken_local}")
        for s in broken_samples:
            errors.append(f"  broken: {s}")

    if errors:
        print("\nAUDIT ERRORS:")
        for e in errors[:25]:
            print(" -", e)
        return 1

    print("ALL CHECKS PASSED CLEANLY.")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit gongkao-tiku Markdown integrity.")
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parents[3]), help="Repo root")
    parser.add_argument("--ci", action="store_true", help="Skip gitignored 真题全集/**/图片/ checks")
    args = parser.parse_args()
    sys.exit(run_audit(Path(args.repo).resolve(), ci_mode=args.ci))


if __name__ == "__main__":
    main()
