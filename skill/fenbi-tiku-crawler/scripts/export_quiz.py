#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从仓库 Markdown 导出「纯题面」JSON（剔除答案与解析），供 AI 答题与组卷使用"""
import re, json, sys
from pathlib import Path

Q_HEAD = re.compile(r"^\*\*(\d+)\.\*\*\s*(.*)$")
OPT = re.compile(r"^\s*-\s\*\*([A-F])\.\*\*\s*(.*)$")
CHAP = re.compile(r"^##\s+(.+)$")
STOP = re.compile(r"^\*\*答案\*\*|^\*\*解析\*\*|^---$")


def parse(path: Path):
    lines = path.read_text(encoding="utf-8", errors="ignore").split("\n")
    # 先建立「章节行号 -> 名称」表
    chap_at = []
    for ln_no, ln in enumerate(lines):
        mc = CHAP.match(ln)
        if mc and not mc.group(1).startswith("答案") and "答案速查" not in mc.group(1):
            chap_at.append((ln_no, mc.group(1).strip()))

    def chap_of(ln_no):
        name = ""
        for pos, nm in chap_at:
            if pos <= ln_no:
                name = nm
            else:
                break
        return name

    qs = []
    cur = None
    material = ""
    pending_mat = []
    in_mat = False
    fresh_mat = False
    for ln_no, ln in enumerate(lines):
        if ln.startswith("### 综合材料"):
            in_mat = True
            pending_mat = []
            material = ""
            fresh_mat = False
            continue
        if in_mat:
            if Q_HEAD.match(ln):
                in_mat = False
                material = "\n".join(pending_mat).strip()
                fresh_mat = bool(material)
            else:
                if ln.strip() and not ln.startswith("#"):
                    pending_mat.append(ln)
                continue
        m = Q_HEAD.match(ln)
        if m:
            if cur:
                qs.append(cur)
            cur = dict(n=int(m.group(1)), stem=m.group(2).strip(), options=[],
                       chapter=chap_of(ln_no), material=material if fresh_mat else "")
            fresh_mat = False
            continue
        if cur is not None:
            mo = OPT.match(ln)
            if mo:
                cur["options"].append({"letter": mo.group(1), "text": mo.group(2).strip()})
                continue
            if ln.strip() and not cur["options"] and not STOP.match(ln):
                cur["stem"] += "\n" + ln.strip()
    if cur:
        qs.append(cur)
    return qs


def main():
    p = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else p.with_suffix(".quiz.json")
    qs = parse(p)
    data = dict(paper=p.stem, count=len(qs), questions=qs)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"exported {len(qs)} questions -> {out}")
    print(f"  with options: {sum(1 for q in qs if q['options'])}")
    print(f"  with material: {sum(1 for q in qs if q['material'])}")


if __name__ == "__main__":
    main()
