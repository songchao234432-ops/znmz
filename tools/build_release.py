#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""终南木作文员技能 · 发布打包脚本（仓库维护用，不打进技能包）

用法：
  python tools/build_release.py                       # 按 znmz/SKILL.md 的 version 打包
  python tools/build_release.py --print-version       # 只打印当前版本号
  python tools/build_release.py --expect-version 0.1.0   # 版本不一致直接失败（CI 用）

产物（dist/）：
  znmz-v<ver>.zip         顶层目录 znmz/（WorkBuddy 上传 / 文件夹型客户端）
  znmz-v<ver>-flat.zip    SKILL.md 直接在 ZIP 根目录（豆包等要求根目录 SKILL.md 的平台）
  znmz-v<ver>-single.md   单文件只读参考（不含程序，不能记账）
  SHA256SUMS.txt
"""
import argparse
import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "znmz"
DIST = ROOT / "dist"
PACKAGE_NAME = "znmz"
ZIP_DATE = (2026, 1, 1, 0, 0, 0)

TOP_ORDER = {
    "SKILL.md": 0,
    "rules": 1,
    "knowledge": 2,
    "personas": 3,
    "data": 4,
}


def fail(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def sort_key(rel):
    if rel == "SKILL.md":
        return (0, "")
    top = rel.split("/", 1)[0]
    return (TOP_ORDER.get(top, 9), rel)


ALLOWED = {
    "SKILL.md",
    "knowledge/店铺知识库.md",
    "rules/主笔.md",
    "rules/交付.md",
    "rules/岗位观察.md",
    "rules/当班.md",
    "rules/接班与复核.md",
    "rules/素材与答疑.md",
    "rules/记录与成长.md",
    "rules/运营实务.md",
    "rules/验稿.md",
    "scripts/desk.py",
}


def load_files():
    if not SRC.is_dir():
        fail("找不到技能目录: %s" % SRC)
    entries = []
    for p in sorted(SRC.rglob("*")):
        if p.is_symlink() or not p.resolve().is_relative_to(SRC.resolve()):
            fail("不接收链接：" + str(p))
        if not p.is_file():
            continue
        rel = p.relative_to(SRC).as_posix()
        if rel not in ALLOWED:
            fail("文件不在分发清单内：" + rel)
        raw = p.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            fail("含 BOM（应为无 BOM UTF-8）: " + rel)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            fail("不是 UTF-8: " + rel)
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if not text.endswith("\n"):
            text += "\n"
        entries.append((rel, text))
    if {n for n, _ in entries} != ALLOWED:
        fail("缺少分发文件：" + str(sorted(ALLOWED - {n for n, _ in entries})))
    entries.sort(key=lambda x: sort_key(x[0]))
    if not entries or entries[0][0] != "SKILL.md":
        fail("技能根目录缺少 SKILL.md")
    return entries


def parse_frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        fail("SKILL.md 缺少 YAML frontmatter")
    fm = m.group(1)
    body = text[m.end():]
    name_m = re.search(r"^name:\s*([^\s#]+)\s*$", fm, re.M)
    ver_m = re.search(r'^\s*version:\s*"([^"]+)"\s*$', fm, re.M)
    if not name_m:
        fail("frontmatter 缺少 name")
    if not ver_m:
        fail('frontmatter 缺少 metadata.version（形如 version: "0.1.0"）')
    if name_m.group(1) != PACKAGE_NAME:
        fail("frontmatter name=%r 必须等于目录名 %r" % (name_m.group(1), PACKAGE_NAME))
    return fm, body, name_m.group(1), ver_m.group(1)


def validate(entries, version):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        fail("版本号必须形如 0.1.0: %r" % version)
    ref_re = re.compile(r"`((?:rules|knowledge|scripts)/[^`\s]+\.(?:md|py))`")
    abs_re = re.compile(r"(?:^|[\s(（\"'`])[A-Za-z]:[/\\]|/Users/|/home/|\.workbuddy")
    have = {rel for rel, _ in entries}
    missing, refs, abs_hits = [], 0, []
    for rel, text in entries:
        for ref in ref_re.findall(text):
            # 0X / 通配符是模板占位路径（如 0X-*.md），不是实际缺文件，跳过不计数
            if "0X" in ref or "*" in ref:
                continue
            refs += 1
            if ref not in have:
                missing.append("%s -> %s" % (rel, ref))
        for i, line in enumerate(text.splitlines(), 1):
            if abs_re.search(line):
                abs_hits.append("%s:%d" % (rel, i))
    if missing:
        fail("引用的文件不存在: " + "; ".join(missing[:10]))
    if abs_hits:
        fail("出现绝对路径/个人目录写法: " + "; ".join(abs_hits[:10]))
    print("校验通过：%d 个分发文件，%d 处文件引用全部存在，0 处绝对路径" % (len(entries), refs))


def zip_write(path, entries, arc_prefix=""):
    # ZIP_STORED（不压缩）：不依赖各平台 zlib 版本，Windows / Linux / macOS 构建出的 zip 逐字节一致，
    # 这样本地打包与 GitHub Actions 构建的 SHA256 完全相同。
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as zf:
        for rel, text in entries:
            arc = arc_prefix + rel
            zi = zipfile.ZipInfo(arc, date_time=ZIP_DATE)
            zi.compress_type = zipfile.ZIP_STORED
            zi.create_system = 3  # Unix：Windows(0)/Linux(3) 统一，否则 zip 头不同、跨平台哈希不一致
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, text.encode("utf-8"), compress_type=zipfile.ZIP_STORED)


def build_single(entries, version):
    skill_text = entries[0][1]
    fm, body, _, _ = parse_frontmatter(skill_text)
    others = [(k, v) for k, v in entries[1:] if k.endswith(".md")]
    lines = []
    lines.append("---")
    lines.append(fm)
    lines.append("---")
    lines.append("")
    lines.append(f"> **单文件参考版 · v{version}**：含公司知识库和写作规则，不含本地程序。")
    lines.append("> 本文档仅供选题、草稿和人工核对。以下涉及本地程序的步骤仅说明完整包功能；禁止声称已查账、已保存、已独审或已发布。请按章节名查阅引用的规则。")
    lines.append("## 文件索引（原路径 → 本文件章节）")
    lines.append("")
    lines.append("| 节 | 原路径 | 行数 |")
    lines.append("|---|---|---|")
    lines.append("| §00 | SKILL.md | %d |" % len(body.splitlines()))
    for i, (rel, text) in enumerate(others, 1):
        lines.append("| §%02d | %s | %d |" % (i, rel, len(text.splitlines())))
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("# §00 · SKILL.md")
    lines.append("")
    lines.append(body.rstrip("\n"))
    lines.append("")
    for i, (rel, text) in enumerate(others, 1):
        lines.append("")
        lines.append("---")
        lines.append("")
        lines.append("# §%02d · %s" % (i, rel))
        lines.append("")
        lines.append(text.rstrip("\n"))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--print-version", action="store_true")
    ap.add_argument("--expect-version", default=None)
    args = ap.parse_args()

    entries = load_files()
    skill_text = entries[0][1]
    _, body, _, version = parse_frontmatter(skill_text)

    if args.print_version:
        print(version)
        return
    if args.expect_version and args.expect_version != version:
        fail("版本不一致：SKILL.md=%s，期望=%s" % (version, args.expect_version))
    if not body.strip():
        fail("SKILL.md 正文为空")

    validate(entries, version)

    DIST.mkdir(parents=True, exist_ok=True)
    for old in DIST.glob("znmz-v*"):
        if old.is_file() and re.fullmatch(r"znmz-v[0-9]+\.[0-9]+\.[0-9]+(?:(?:-flat)?\.zip|-single\.md)", old.name):
            old.unlink()
    sums = DIST / "SHA256SUMS.txt"
    if sums.exists():
        sums.unlink()

    folder_zip = DIST / ("%s-v%s.zip" % (PACKAGE_NAME, version))
    flat_zip = DIST / ("%s-v%s-flat.zip" % (PACKAGE_NAME, version))
    single_md = DIST / ("%s-v%s-single.md" % (PACKAGE_NAME, version))

    zip_write(folder_zip, entries, arc_prefix=PACKAGE_NAME + "/")
    zip_write(flat_zip, entries, arc_prefix="")
    single_text = build_single(entries, version)
    single_md.write_bytes(single_text.encode("utf-8"))

    # ---- 回环自检 ----
    src_map = {rel: text.encode("utf-8") for rel, text in entries}

    with zipfile.ZipFile(folder_zip) as zf:
        if zf.testzip() is not None:
            fail("folder zip 损坏")
        names = zf.namelist()
        want = [PACKAGE_NAME + "/" + rel for rel, _ in entries]
        if names != want:
            fail("folder zip 条目顺序/清单不符")
        for rel, data in src_map.items():
            if zf.read(PACKAGE_NAME + "/" + rel) != data:
                fail("folder zip 回环不一致: " + rel)

    with zipfile.ZipFile(flat_zip) as zf:
        if zf.testzip() is not None:
            fail("flat zip 损坏")
        names = zf.namelist()
        if names[0] != "SKILL.md":
            fail("flat zip 根目录不是 SKILL.md")
        if names != [rel for rel, _ in entries]:
            fail("flat zip 条目清单不符")
        for rel, data in src_map.items():
            if zf.read(rel) != data:
                fail("flat zip 回环不一致: " + rel)

    for rel, text in entries:
        if not rel.endswith(".md"):
            continue
        probe = text.rstrip("\n")
        if rel == "SKILL.md":
            probe = body.rstrip("\n")
        if probe not in single_text:
            fail("单文件版缺少内容: " + rel)
    if not single_text.startswith("---\n"):
        fail("单文件版开头应为 frontmatter")

    files = [folder_zip, flat_zip, single_md]
    sum_lines = []
    for f in files:
        h = sha256_bytes(f.read_bytes())
        sum_lines.append("%s  %s" % (h, f.name))
    sums.write_bytes(("\n".join(sum_lines) + "\n").encode("utf-8"))

    print("版本：v%s" % version)
    for f in files + [sums]:
        print("  %-38s %9d B" % (f.name, f.stat().st_size))
    print("回环自检通过（folder/flat 逐文件一致；单文件含 %d 份 Markdown）" % sum(n.endswith(".md") for n, _ in entries))


if __name__ == "__main__":
    main()
