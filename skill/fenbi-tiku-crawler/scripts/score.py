#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评分：把模型作答与题库答案逐题比对，输出得分报告"""
import re, json, sys, argparse
from pathlib import Path

Q_HEAD = re.compile(r"^\*\*(\d+)\.\*\*")
OPT = re.compile(r"^\s*-\s\*\*([A-F])\.\*\*\s*(.*)$")
ANS = re.compile(r"^\*\*答案\*\*：([A-F,、 ]+)")
MARK = re.compile(r"^\s*-\s\*\*([A-F])\.\*\*\s*(.*?)✅")
CHAP = re.compile(r"^##\s+(.+)$")


def extract_answers(path: Path):
    """从三种格式提取正确答案：① 答案速查表格 ② 选项后 ✅ ③ **答案**：X"""
    lines = path.read_text(encoding="utf-8", errors="ignore").split("\n")
    ans = {}
    chapter = ""
    cur = None
    for ln in lines:
        mc = CHAP.match(ln)
        if mc and not ln.startswith("## 答案"):
            chapter = mc.group(1).strip()
        # 格式①：答案速查表格 | 1 | D | 25 | B | ...
        if ln.startswith("|") and re.search(r"\|\s*\d+\s*\|", ln) and "题号" not in ln:
            for m in re.finditer(r"\|\s*(\d{1,3})\s*\|\s*([A-F]{1,6})\s*(?=\|)", ln):
                ans[int(m.group(1))] = {"answer": m.group(2), "chapter": ""}
            continue
        m = Q_HEAD.match(ln)
        if m:
            cur = int(m.group(1))
            ans.setdefault(cur, {"answer": None, "chapter": chapter})
            continue
        if cur is None:
            continue
        mm = MARK.match(ln)
        if mm:
            ans[cur]["answer"] = mm.group(1)
            continue
        ma = ANS.match(ln)
        if ma:
            ans[cur]["answer"] = re.sub(r"[^A-F]", "", ma.group(1))
    return ans


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper", required=True, help="含答案的 Markdown 路径")
    ap.add_argument("--answers", required=True, help="模型作答 JSON：{题号: 'A'} 或 [{'n':1,'answer':'A'}]")
    ap.add_argument("--quiz", default=None, help="原卷 Markdown 或 quiz JSON，用于补充章节归属")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    truth = extract_answers(Path(a.paper))

    # 章节归属：优先用 quiz JSON，其次原卷 md
    if a.quiz:
        qp = Path(a.quiz)
        if qp.suffix == ".json":
            qd = json.loads(qp.read_text(encoding="utf-8"))
            for q in qd.get("questions", []):
                n = int(q["n"])
                if n in truth and q.get("chapter"):
                    truth[n]["chapter"] = q["chapter"]
        else:
            lines = qp.read_text(encoding="utf-8", errors="ignore").split("\n")
            chap_at = []
            for i, ln in enumerate(lines):
                mc = re.match(r"^##\s+(.+)$", ln)
                if mc and "答案" not in mc.group(1):
                    chap_at.append((i, mc.group(1).strip()))
            for i, ln in enumerate(lines):
                mq = Q_HEAD.match(ln)
                if not mq:
                    continue
                n = int(mq.group(1))
                if n not in truth:
                    continue
                nm = ""
                for pos, cn in chap_at:
                    if pos <= i:
                        nm = cn
                if nm:
                    truth[n]["chapter"] = nm

    raw = json.loads(Path(a.answers).read_text(encoding="utf-8"))
    if isinstance(raw, list):
        pred = {int(x["n"]): str(x.get("answer") or "").strip().upper() for x in raw}
    else:
        pred = {int(k): str(v).strip().upper() for k, v in raw.items()}

    rows = []
    correct = 0
    by_chap = {}
    for n in sorted(truth):
        t = truth[n]["answer"]
        p = pred.get(n, "")
        ok = bool(t) and p == t
        if ok:
            correct += 1
        c = truth[n]["chapter"] or "未分章"
        d = by_chap.setdefault(c, {"total": 0, "correct": 0, "wrong": []})
        d["total"] += 1
        if ok:
            d["correct"] += 1
        else:
            d["wrong"].append(n)
        rows.append(dict(n=n, truth=t, pred=p, ok=ok, chapter=c))

    total = len([1 for n in truth if truth[n]["answer"]])
    rate = correct / total * 100 if total else 0
    report = dict(paper=Path(a.paper).stem, total=total, correct=correct,
                  wrong=total - correct, score=round(rate, 1), detail=rows, by_chapter=by_chap)

    print(f"=== {report['paper']} ===")
    print(f"有效题数 {total} ｜ 答对 {correct} ｜ 答错 {total-correct} ｜ 得分 {rate:.1f}")
    print("\n模块表现：")
    for c, d in by_chap.items():
        print(f"  {c}: {d['correct']}/{d['total']} ({d['correct']/d['total']*100:.0f}%)  错题 {d['wrong']}")
    if total - correct:
        print("\n错题：")
        for r in rows:
            if not r["ok"]:
                print(f"  Q{r['n']}: 模型 {r['pred'] or '—'} / 正确 {r['truth']}  [{r['chapter']}]")

    out = Path(a.out) if a.out else Path(a.paper).with_suffix(".score.json")
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()

