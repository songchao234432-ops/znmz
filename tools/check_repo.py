#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""终南木作技能 · 仓库一致性守门（本地 / GitHub Actions 通用）

校验（任何一条不过 → 退出码 1）：
  1. znmz/SKILL.md：frontmatter 的 name == znmz，metadata.version 为 X.Y.Z；
     仅分发明确列出的规则、公司资料和本地助手。
  2. README.md 里的「**当前版本**：vX.Y.Z」== SKILL.md 的 version。
  3. README.md / docs/（验收摘要.md 除外）里出现过的
     znmz-vX.Y.Z*.zip / -single.md 全是当前版本，不能残留旧版本名。
     docs/多平台安装与迭代.md 标题里的（vX.Y.Z）也必须是当前版本。
  4. CHANGELOG.md 有「## vX.Y.Z」小节。
  5. dist/SHA256SUMS.txt 存在、文件名是当前版本、哈希与实际文件一致；
     README 的哈希代码块（若有）与 SHA256SUMS.txt 完全一致。

用法：
  python tools/check_repo.py
"""
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "znmz"
README = ROOT / "README.md"
CHANGELOG = ROOT / "CHANGELOG.md"
DOCS = ROOT / "docs"
DIST = ROOT / "dist"
from build_release import ALLOWED, build_single, load_files, validate
import zipfile


def read(p):
    raw = p.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError("含 BOM: " + p.name)
    text = raw.decode("utf-8").replace("\r\n", "\n")
    return text if text.endswith("\n") else text + "\n"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    errors = []

    # ---- 1. 技能目录结构 & 版本 ----
    files = sorted(p.relative_to(SRC).as_posix() for p in SRC.rglob("*") if p.is_file())
    if "SKILL.md" not in files:
        raise SystemExit("ERROR: 缺少 znmz/SKILL.md")
    if set(files) != ALLOWED:
        errors.append("分发清单不符：" + str(sorted(set(files) ^ ALLOWED)))

    skill = read(SRC / "SKILL.md")
    fm = re.match(r"^---\n(.*?)\n---\n", skill, re.S)
    if not fm:
        errors.append("SKILL.md 缺少 YAML frontmatter")
        raise SystemExit("ERROR: " + errors[0])
    head = fm.group(1)
    if not re.search(r"(?m)^name:\s*znmz\s*$", head):
        errors.append("SKILL.md frontmatter 的 name 必须是 znmz")
    m = re.search(r'(?m)^\s*version:\s*"(\d+\.\d+\.\d+)"\s*$', head)
    if not m:
        errors.append('SKILL.md metadata.version 必须是 "X.Y.Z" 格式')
        raise SystemExit("ERROR: " + errors[0])
    ver = m.group(1)

    # ---- 2. README 当前版本 ----
    readme = read(README)
    m = re.search(r"\*\*当前版本\*\*：v(\d+\.\d+\.\d+)", readme)
    if not m:
        errors.append("README.md 缺少「**当前版本**：vX.Y.Z」")
    elif m.group(1) != ver:
        errors.append("README 当前版本 v%s ≠ SKILL.md v%s" % (m.group(1), ver))

    # ---- 3. README / docs 不得残留旧版本文件名 ----
    doc_files = [README]
    if DOCS.is_dir():
        doc_files += [p for p in sorted(DOCS.glob("*.md")) if p.name != "验收摘要.md"]
    for p in doc_files:
        text = read(p)
        for found in sorted(set(re.findall(r"znmz-v(\d+\.\d+\.\d+)", text))):
            if found != ver:
                errors.append("%s 残留旧版本号 v%s（当前 v%s）" % (p.relative_to(ROOT).as_posix(), found, ver))
        mm = re.search(r"# .*?（v(\d+\.\d+\.\d+)）", text)
        if mm and mm.group(1) != ver:
            errors.append("%s 标题版本 v%s ≠ v%s" % (p.relative_to(ROOT).as_posix(), mm.group(1), ver))

    # ---- 4. CHANGELOG 有当前版本小节 ----
    cl = read(CHANGELOG)
    if not re.search(r"(?m)^## v%s(?: ·|（|\s|$)" % re.escape(ver), cl):
        errors.append("CHANGELOG.md 缺少「## v%s」小节" % ver)

    # ---- 5. dist 与哈希 ----
    sums_path = DIST / "SHA256SUMS.txt"
    if not sums_path.is_file():
        errors.append("缺少 dist/SHA256SUMS.txt（先跑 python tools/build_release.py）")
    else:
        sum_lines = [ln for ln in read(sums_path).splitlines() if ln.strip()]
        expect_names = {
            "znmz-v%s.zip" % ver,
            "znmz-v%s-flat.zip" % ver,
            "znmz-v%s-single.md" % ver,
        }
        got_names = set()
        for ln in sum_lines:
            mm = re.match(r"^([0-9a-f]{64})  (.+)$", ln)
            if not mm:
                errors.append("SHA256SUMS.txt 行格式不对: " + ln)
                continue
            h, name = mm.groups()
            got_names.add(name)
            fp = DIST / name
            if not fp.is_file():
                errors.append("dist 缺少文件: " + name)
            elif hashlib.sha256(fp.read_bytes()).hexdigest() != h:
                errors.append("dist 哈希不符（请重跑 build_release.py）: " + name)
        if got_names != expect_names:
            errors.append("SHA256SUMS.txt 文件名不是当前版本 v%s: %s" % (ver, sorted(got_names)))
        # README 哈希块（若存在）必须与 SHA256SUMS.txt 一致
        block = re.findall(r"(?m)^([0-9a-f]{64})  (znmz-\S+)$", readme)
        if block:
            if ["%s  %s" % (h, n) for h, n in block] != sum_lines:
                errors.append("README 的哈希块与 dist/SHA256SUMS.txt 不一致（应由 tools/ship.py 回写）")

    entries = load_files()
    validate(entries, ver)
    for suffix, prefix in ((".zip", "znmz/"), ("-flat.zip", "")):
        with zipfile.ZipFile(DIST / ("znmz-v" + ver + suffix)) as z:
            if z.testzip() or z.namelist() != [prefix + n for n, _ in entries]:
                errors.append("压缩包清单不符：" + suffix)
            elif any(z.read(prefix + n) != text.encode("utf-8") for n, text in entries):
                errors.append("压缩包与源文件不同：" + suffix)
    if read(DIST / ("znmz-v" + ver + "-single.md")) != build_single(entries, ver):
        errors.append("单文件参考版与源文件不同")
    if errors:
        print("FAIL（v%s）：" % ver)
        for e in errors:
            print("  - " + e)
        sys.exit(1)
    print("OK  v%s  文件=%d  sources=OK  README=OK  docs=OK  CHANGELOG=OK  dist=OK"
          % (ver, len(files)))


if __name__ == "__main__":
    main()
