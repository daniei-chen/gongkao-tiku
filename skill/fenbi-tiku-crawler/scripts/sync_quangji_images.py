#!/usr/bin/env python3
"""一键从上游 ProfessorZhi/gwy-zhenti 镜像补全 真题全集/ 缺失的本地配图与附件（约 894 MB）。"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

UPSTREAM_REPO = "https://github.com/ProfessorZhi/gwy-zhenti.git"


def extract_local_refs(text: str) -> list[str]:
    refs: list[str] = []
    for m in re.finditer(r"!?\[[^\]]*\]\(([^)\s]+)", text):
        refs.append(m.group(1))
    for m in re.finditer(r'<img\s+[^>]*src="([^"]+)"', text, re.I):
        refs.append(m.group(1))
    return refs


def sync_images(repo_root: Path, local_upstream: Path | None = None) -> None:
    zt_dir = repo_root / "真题全集"
    if not zt_dir.exists():
        raise FileNotFoundError(f"未找到目录: {zt_dir}")

    # 扫描仍缺失的相对配图与附件路径（含 Markdown 与 HTML <img> 引用）
    missing: list[tuple[Path, Path]] = []
    seen_dst: set[Path] = set()
    for md_file in zt_dir.rglob("*.md"):
        rel_dir = md_file.parent.relative_to(zt_dir)
        text = md_file.read_text(encoding="utf-8", errors="ignore")
        for raw in extract_local_refs(text):
            target = raw.split("#")[0].split("?")[0]
            if not target or target.startswith(("http://", "https://", "//", "mailto:", "#")):
                continue
            dst_path = (md_file.parent / target).resolve()
            if not dst_path.exists() and dst_path not in seen_dst:
                seen_dst.add(dst_path)
                missing.append((rel_dir / target, dst_path))

    if not missing:
        print("✅ 真题全集/ 全部配图与附件已在本地完整存在，无需重复下载。")
        return

    def copy_from_dir(src_root: Path) -> tuple[int, int]:
        copied, still_missing = 0, 0
        for rel_target, dst_path in missing:
            src_path = (src_root / rel_target).resolve()
            if src_path.exists() and not dst_path.exists():
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_path, dst_path)
                copied += 1
            elif not dst_path.exists():
                still_missing += 1
        return copied, still_missing

    if local_upstream and local_upstream.exists():
        copied, still_missing = copy_from_dir(local_upstream)
        print(f"✅ 从本地上游缓存补全：新增 {copied} 个文件，仍缺失 {still_missing} 个。")
        return

    print(f"发现 {len(missing)} 处缺失本地引用，正在浅克隆 {UPSTREAM_REPO} ...")
    with tempfile.TemporaryDirectory(prefix="gwy_zhenti_imgs_") as tmp:
        clone_dir = Path(tmp) / "gwy-zhenti"
        subprocess.run(
            ["git", "clone", "--depth", "1", UPSTREAM_REPO, str(clone_dir)],
            check=True,
        )
        copied, still_missing = copy_from_dir(clone_dir)
        print(f"✅ 补全完成：新增 {copied} 个本地文件，仍缺失 {still_missing} 个。")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[3]
    cache_arg = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    try:
        sync_images(root, local_upstream=cache_arg)
    except Exception as exc:
        print(f"❌ 同步失败: {exc}", file=sys.stderr)
        sys.exit(1)
