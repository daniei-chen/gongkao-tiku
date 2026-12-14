#!/usr/bin/env python3
"""一键从上游 ProfessorZhi/gwy-zhenti 镜像补全 真题全集/ 缺失的 19,249 处本地配图（约 894 MB）。"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

UPSTREAM_REPO = "https://github.com/ProfessorZhi/gwy-zhenti.git"


def sync_images(repo_root: Path) -> None:
    zt_dir = repo_root / "真题全集"
    if not zt_dir.exists():
        raise FileNotFoundError(f"未找到目录: {zt_dir}")

    # 扫描仍缺失的相对配图路径
    missing: list[tuple[Path, Path]] = []
    for md_file in zt_dir.rglob("*.md"):
        rel_dir = md_file.parent.relative_to(zt_dir)
        text = md_file.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"!\[[^\]]*\]\(([^)\s]+)", text):
            target = m.group(1).split("#")[0]
            if target.startswith(("http://", "https://", "//")):
                continue
            dst_path = (md_file.parent / target).resolve()
            if not dst_path.exists():
                missing.append((rel_dir / target, dst_path))

    if not missing:
        print("✅ 真题全集/ 全部图片已在本地完整存在，无需重复下载。")
        return

    print(f"发现 {len(missing)} 处缺失图片引用，正在浅克隆 {UPSTREAM_REPO} ...")
    with tempfile.TemporaryDirectory(prefix="gwy_zhenti_imgs_") as tmp:
        clone_dir = Path(tmp) / "gwy-zhenti"
        subprocess.run(
            ["git", "clone", "--depth", "1", UPSTREAM_REPO, str(clone_dir)],
            check=True,
        )
        copied = 0
        still_missing = 0
        for rel_target, dst_path in missing:
            src_path = (clone_dir / rel_target).resolve()
            if src_path.exists() and not dst_path.exists():
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_path, dst_path)
                copied += 1
            elif not dst_path.exists():
                still_missing += 1
        print(f"✅ 补全完成：新增 {copied} 张本地配图，仍缺失 {still_missing} 张。")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[3]
    try:
        sync_images(root)
    except Exception as exc:
        print(f"❌ 同步失败: {exc}", file=sys.stderr)
        sys.exit(1)
