#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""粉笔行测原始 JSON -> 仓库 Markdown 格式生成器"""
import json, re, hashlib, html as htmlmod
from pathlib import Path
from urllib.parse import urlparse, parse_qs

IMG_RE = re.compile(r'<img[^>]*?\bsrc\s*=\s*"([^"]+)"[^>]*>', re.I)
TAG_RE = re.compile(r'<[^>]+>')

# 粉笔 correctAnswer.choice 为 0 基下标：0=A 1=B 2=C 3=D；多选题为逗号分隔（如 "0,1,2,3"）
CHOICE_MAP = {"0": "A", "1": "B", "2": "C", "3": "D", "4": "E", "5": "F", "6": "G"}


def choice_to_letters(ca) -> str:
    """把粉笔的 choice 字段转成 A/B/C/D（支持多选）"""
    if ca is None or ca == "":
        return "—"
    parts = [p.strip() for p in str(ca).split(",") if p.strip() != ""]
    out = "".join(CHOICE_MAP.get(p, "?") for p in parts)
    return out or "—"


def img_local_name(url: str) -> str:
    """给图片 URL 生成稳定、可读的本地文件名"""
    p = urlparse(url)
    q = parse_qs(p.query)
    if "latex" in q:
        h = hashlib.md5(q["latex"][0].encode()).hexdigest()[:16]
        return f"formula_{h}.png"
    base = Path(p.path).name
    if base and re.match(r"^[0-9a-zA-Z_.-]+\.(png|jpg|jpeg|gif|webp)$", base, re.I):
        return base
    h = hashlib.md5(url.encode()).hexdigest()[:16]
    return f"img_{h}.png"


def html_to_md(raw: str, images: dict, img_prefix: str = "images/") -> str:
    """把粉笔题目 HTML 转成 Markdown；图片登记进 images 并改写为本地相对路径"""
    if not raw:
        return ""
    s = raw
    # 图片 -> markdown
    def repl_img(m):
        url = m.group(1)
        name = img_local_name(url)
        images[name] = url
        return f"![图]({img_prefix}{name})"
    s = IMG_RE.sub(repl_img, s)
    # 表格：保留为 HTML（Markdown 表格难表达合并单元格）
    # 段落/换行
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</p>\s*<p[^>]*>", "\n", s, flags=re.I)
    s = re.sub(r"<p[^>]*>", "", s, flags=re.I)
    s = re.sub(r"</p>", "\n", s, flags=re.I)
    # 下划线（填空）-> 保持可见
    s = re.sub(r"<u>(.*?)</u>", r"<u>\1</u>", s, flags=re.I | re.S)
    # 上下标
    s = re.sub(r"<sup>(.*?)</sup>", r"^\1^", s, flags=re.I | re.S)
    s = re.sub(r"<sub>(.*?)</sub>", r"~\1~", s, flags=re.I | re.S)
    # 粗体斜体
    s = re.sub(r"</?(strong|b)>", "**", s, flags=re.I)
    s = re.sub(r"</?(em|i)>", "*", s, flags=re.I)
    # 其余标签去掉
    s = TAG_RE.sub("", s)
    s = htmlmod.unescape(s)
    # 清理空白
    s = s.replace("\u3000", "　")
    lines = [ln.strip() for ln in s.split("\n")]
    out = []
    for ln in lines:
        if ln == "" and (not out or out[-1] == ""):
            continue
        out.append(ln)
    return "\n".join(out).strip()


def parse_paper_name(name: str):
    """卷名 -> (year, region_dir, sub_dir)"""
    y = None
    m = re.search(r"(20\d\d)\s*年", name)
    if m:
        y = int(m.group(1))

    region = "其他"
    sub = ""
    if "国家公务员" in name:
        region = "国考"
        if "副省级" in name:
            sub = "01-副省级"
        elif "地市级" in name:
            sub = "02-地市级"
        elif "行政执法" in name:
            sub = "03-行政执法卷"
    else:
        m2 = re.search(r"(北京|天津|上海|重庆|河北|山西|辽宁|吉林|黑龙江|江苏|浙江|安徽|福建|江西|山东|河南|湖北|湖南|广东|广西|海南|四川|贵州|云南|西藏|陕西|甘肃|青海|宁夏|新疆|内蒙古)", name)
        if m2:
            region = m2.group(1) + "省考"
        elif "联考" in name:
            region = "联考"
        if "A类" in name or "A卷" in name:
            sub = "01-A类"
        elif "B类" in name or "B卷" in name:
            sub = "02-B类"
        elif "C类" in name or "C卷" in name:
            sub = "03-C类"
    return y, region, sub


def chapter_of(q, chapters):
    """按 sheet.chapters 的题量区间定位题目所属模块"""
    if not chapters:
        return ""
    return ""


def build_chapter_index(sheet):
    """返回 [(chapter_name, start_idx, end_idx)] 0-based inclusive"""
    out = []
    pos = 0
    for c in sheet.get("chapters") or []:
        n = c.get("questionCount") or 0
        if n <= 0:
            continue
        out.append((c.get("name", ""), pos, pos + n - 1))
        pos += n
    return out


def render_paper(data):
    """生成原卷 Markdown"""
    sheet = data["sheet"]
    qs = data["questions"]
    images = {}
    parts = [f"# {sheet['name']}", ""]
    parts.append(f"> 共收录 **{len(qs)}** 道试题（自动解析自粉笔题库结构，含题干、选项与全部配图）。")
    parts.append("")

    chap_idx = build_chapter_index(sheet)
    last_chapter = None
    cur_material = None

    for i, q in enumerate(qs):
        num = i + 1
        # 模块分节
        cname = ""
        for cn, s, e in chap_idx:
            if s <= i <= e:
                cname = cn
                break
        if cname and cname != last_chapter:
            parts.append("---")
            parts.append("")
            parts.append(f"## {cname}")
            parts.append("")
            last_chapter = cname

        # 材料
        mat = q.get("material") or {}
        mat_content = html_to_md(mat.get("content") or "", images)
        mat_id = mat.get("id")
        if mat_content and mat_id != cur_material:
            parts.append("### 综合材料")
            parts.append("")
            parts.append(mat_content)
            parts.append("")
            cur_material = mat_id
        elif not mat_content:
            cur_material = None

        # 题干
        stem = html_to_md(q.get("content") or "", images)
        parts.append(f"**{num}.** {stem}")
        parts.append("")

        # 选项
        acc = q.get("accessories") or []
        opts = acc[0].get("options") if acc else None
        if opts:
            for oi, o in enumerate(opts):
                letter = CHOICE_MAP.get(str(oi + 1), chr(65 + oi))
                otext = html_to_md(o, images) if isinstance(o, str) else str(o)
                parts.append(f"  - **{letter}.** {otext}")
            parts.append("")

    return "\n".join(parts).rstrip() + "\n", images


def render_answers(data):
    """生成参考答案及解析 Markdown"""
    sheet = data["sheet"]
    qs = data["questions"]
    images = {}
    parts = [f"# {sheet['name']} · 参考答案及解析", ""]
    parts.append(f"> 题量 **{len(qs)}** 题｜建议用时 **{sheet.get('time', 0) // 60}** 分钟｜数据来源：粉笔题库官方解析")
    parts.append("")

    # 答案速查
    parts.append("## 一、答案速查")
    parts.append("")
    parts.append("| 题号 | 答案 | 题号 | 答案 | 题号 | 答案 | 题号 | 答案 | 题号 | 答案 |")
    parts.append("| :--: | :--: | :--: | :--: | :--: | :--: | :--: | :--: | :--: | :--: |")
    ans = []
    for i, q in enumerate(qs):
        ca = (q.get("correctAnswer") or {}).get("choice")
        ans.append(choice_to_letters(ca))
    rows = []
    n = len(ans)
    for r in range((n + 4) // 5):
        cells = []
        for c in range(5):
            k = r + c * ((n + 4) // 5)
            if k < n:
                cells += [str(k + 1), ans[k]]
            else:
                cells += ["", ""]
        rows.append("| " + " | ".join(cells) + " |")
    parts.extend(rows)
    parts.append("")

    # 逐题解析
    parts.append("## 二、逐题解析")
    parts.append("")
    for i, q in enumerate(qs):
        num = i + 1
        ca = (q.get("correctAnswer") or {}).get("choice")
        letter = choice_to_letters(ca)
        meta = q.get("questionMeta") or {}
        ratio = meta.get("correctRatio")
        diff = q.get("difficulty")
        kps = "、".join(k.get("name", "") for k in (q.get("keypoints") or [])[:3])
        tagbits = [f"答案 **{letter}**"]
        if diff is not None:
            tagbits.append(f"难度 {diff}")
        if ratio is not None:
            tagbits.append(f"全站正确率 {ratio:.1f}%")
        if kps:
            tagbits.append(f"考点 {kps}")
        parts.append(f"### 第 {num} 题")
        parts.append("")
        parts.append("｜".join(tagbits))
        parts.append("")
        sol = html_to_md(q.get("solution") or "", images)
        if sol:
            parts.append(sol)
        else:
            parts.append("*（题库未提供解析）*")
        parts.append("")

    return "\n".join(parts).rstrip() + "\n", images


if __name__ == "__main__":
    import sys
    src = Path(sys.argv[1])
    data = json.loads(src.read_text(encoding="utf-8"))
    md, imgs = render_paper(data)
    print(md[:3000])
    print("\n\n=== IMAGES ===", len(imgs))
    for k, v in list(imgs.items())[:5]:
        print(" ", k, "<-", v[:90])

