#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZNMZ 维护端：升版、构建、校验和推送。Release 另行创建。
默认使用仓库的 znmz/。如指定 --from-master PATH，只读公开分发清单。
先用 --dry-run 预览。--no-push 只提交并打本地标签。
"""

import argparse
import datetime
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "znmz"
DIST = ROOT / "dist"
README = ROOT / "README.md"
CHANGELOG = ROOT / "CHANGELOG.md"
DOCS = ROOT / "docs"
from build_release import ALLOWED, load_files
DEFAULT_MASTER = SRC

VER_RE = re.compile(r'(?m)^(\s*version:\s*")(\d+\.\d+\.\d+)(")\s*$')
HASH_BLOCK_RE = re.compile(
    r"(?m)^[0-9a-f]{64}  znmz-.*\n(?:[0-9a-f]{64}  znmz-.*\n)*"
)


def fail(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def run(cmd, cwd=ROOT, check=True):
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        fail("命令失败: %s\n%s\n%s" % (" ".join(cmd), p.stdout, p.stderr))
    return p


def norm(raw_bytes):
    text = raw_bytes.decode("utf-8")
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.endswith("\n"):
        text += "\n"
    return text


def get_version(text):
    m = VER_RE.search(text)
    if not m:
        fail("SKILL.md 里找不到 metadata.version")
    return m.group(2)


def set_version(text, ver):
    return VER_RE.sub(lambda m: m.group(1) + ver + m.group(3), text, count=1)


def bump_version(cur, kind):
    a, b, c = (int(x) for x in cur.split("."))
    if kind == "major":
        return "%d.0.0" % (a + 1)
    if kind == "minor":
        return "%d.%d.0" % (a, b + 1)
    return "%d.%d.%d" % (a, b, c + 1)


def collect_master(src):
    """只同步公开分发清单，禁止从旧版目录推断新包或搬运资料库。"""
    if not src.is_dir() or src.is_symlink():
        fail("无效母版")
    files = {n: src / n for n in ALLOWED}
    for name, path in files.items():
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(src.resolve()):
            fail("母版缺失或链接无效：" + name)
    if any(p.is_file() and p.relative_to(SRC).as_posix() not in ALLOWED for p in SRC.rglob("*")):
        fail("仓库技能目录含清单外文件，禁止覆盖")
    return files, []


def changed_files():
    """会随本次发版变动的说明类文件（验收摘要.md 是 v0.1.0 初始交付版快照，不参与滚动）。"""
    out = [README]
    if DOCS.is_dir():
        for p in sorted(DOCS.glob("*.md")):
            if p.name == "验收摘要.md":
                continue
            out.append(p)
    return out


def main():
    global SRC, DIST, README, CHANGELOG
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description="终南木作技能一键发版")
    ap.add_argument("--bump", choices=["patch", "minor", "major"], default=None)
    ap.add_argument("--version", default=None)
    ap.add_argument("--title", required=True)
    ap.add_argument("--changes", default="")
    ap.add_argument("--from-master", nargs="?", const=str(DEFAULT_MASTER), default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-push", action="store_true")
    args = ap.parse_args()

    # ---------- 0. 前置检查 ----------
    load_files()
    if run(["git", "status", "--porcelain"]).stdout.strip():
        fail("工作区不干净，先提交或清理再发版")
    for key in ("user.name", "user.email"):
        if not run(["git", "config", key], check=False).stdout.strip():
            fail("git 未配置提交身份，先执行: git config %s \"<你的名字/邮箱>\"" % key)
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    if branch != "main":
        fail("必须在 main 分支发版，当前: " + branch)
    run(["git", "fetch", "origin", "main"])
    behind = run(["git", "rev-list", "--count", "HEAD..origin/main"]).stdout.strip()
    if behind != "0":
        fail("本地落后 origin/main %s 个提交，先 git pull" % behind)

    skill_path = SRC / "SKILL.md"
    cur_ver = get_version(norm(skill_path.read_bytes()))
    new_ver = args.version or (bump_version(cur_ver, args.bump) if args.bump else None)
    if not new_ver:
        fail("必须给 --bump patch|minor|major 或 --version X.Y.Z")
    if not re.fullmatch(r"\d+\.\d+\.\d+", new_ver):
        fail("版本号必须形如 X.Y.Z: " + new_ver)
    if tuple(int(x) for x in new_ver.split(".")) <= tuple(int(x) for x in cur_ver.split(".")):
        fail("新版本 %s 必须大于当前版本 %s" % (new_ver, cur_ver))
    tag = "v" + new_ver
    if run(["git", "rev-parse", "-q", "--verify", "refs/tags/" + tag], check=False).returncode == 0:
        fail("tag %s 已存在；已公开的 tag 不能覆盖，换个更高版本" % tag)
    changelog_text = norm(CHANGELOG.read_bytes())
    if re.search(r"(?m)^## v%s(?: |$|·)" % re.escape(new_ver), changelog_text):
        fail("CHANGELOG.md 里已有 v%s 小节，先检查版本号" % new_ver)

    # ---------- 1. 同步母版（可选） ----------
    master = Path(args.from_master).expanduser() if args.from_master else None
    sync_plan = None
    if master is not None:
        files, skipped = collect_master(master)
        new_texts = {rel: norm(p.read_bytes()) for rel, p in files.items()}
        old = {p.relative_to(SRC).as_posix() for p in SRC.rglob("*") if p.is_file()}
        added = sorted(set(new_texts) - old)
        removed = sorted(old - set(new_texts))
        modified = sorted(
            rel for rel in set(new_texts) & old
            if norm((SRC / rel).read_bytes()) != new_texts[rel]
        )
        sync_plan = (new_texts, added, removed, modified, skipped)
        print("母版同步: %d 个运行文件；新增 %d、修改 %d、删除 %d；跳过测试样稿 %d"
              % (len(new_texts), len(added), len(modified), len(removed), len(skipped)))
        for label, items in (("+", added), ("~", modified), ("-", removed)):
            for it in items:
                print("   %s %s" % (label, it))
    else:
        print("未指定 --from-master：只发版仓库里现有的 znmz/ 内容")

    # ---------- 2. 组装变更 ----------
    changes = [c.strip() for c in re.split(r"[|\n]", args.changes) if c.strip()] or [args.title]
    date_str = datetime.date.today().isoformat()
    section = "## v%s · %s（%s）\n\n%s\n\n" % (
        new_ver, args.title, date_str, "\n".join("- " + c for c in changes)
    )

    print("\n=== 发版计划 ===")
    print("版本: v%s → %s" % (cur_ver, new_ver))
    print("标题: %s" % args.title)
    print("tag : %s" % tag)
    print("要点:")
    for c in changes:
        print("  - " + c)
    if args.dry_run:
        print("\n(dry-run：未写任何文件)")
        return

    # ---------- 3. 写内容 ----------
    if sync_plan is not None:
        new_texts, added, removed, modified, _ = sync_plan
        if removed:
            fail("禁止自动删除文件，请单独核对")
        for rel, text in new_texts.items():
            p = SRC / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text.encode("utf-8"))

    # 升 SKILL.md 版本（只写仓库里的发布副本；母版内部版本号单独维护，不回写，避免把母版降级）
    stext = norm(skill_path.read_bytes())
    skill_path.write_bytes(set_version(stext, new_ver).encode("utf-8"))

    # CHANGELOG 顶部插入新小节
    anchor = "# 版本记录\n\n"
    if not changelog_text.startswith(anchor):
        fail("CHANGELOG.md 开头应是「# 版本记录」+ 空行")
    CHANGELOG.write_bytes((anchor + section + changelog_text[len(anchor):]).encode("utf-8"))

    # README / docs 的版本号引用整体替换（单次、不链式）
    for p in changed_files():
        raw = p.read_bytes()
        text = norm(raw)
        if cur_ver in text:
            p.write_bytes(text.replace(cur_ver, new_ver).encode("utf-8"))
            print("更新版本引用: %s" % p.relative_to(ROOT).as_posix())

    # ---------- 4. 重建 dist 并回写哈希块 ----------
    print("\n重建 dist ...")
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "build_release.py")],
                       cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        fail("build_release.py 失败:\n" + p.stdout + p.stderr)
    print(p.stdout.rstrip())
    sums_lines = [ln for ln in norm((DIST / "SHA256SUMS.txt").read_bytes()).splitlines() if ln.strip()]
    rtext = norm(README.read_bytes())
    if HASH_BLOCK_RE.search(rtext):
        README.write_bytes(HASH_BLOCK_RE.sub("\n".join(sums_lines) + "\n", rtext).encode("utf-8"))
        print("已回写 README 哈希块（%d 行）" % len(sums_lines))

    # ---------- 5. 校验（与 CI 同一套） ----------
    print("\n一致性校验 ...")
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "check_repo.py")],
                       cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    print((p.stdout + p.stderr).rstrip())
    if p.returncode != 0:
        fail("check_repo.py 未通过，已中止（改动留在工作区，未提交）")

    # ---------- 6. 提交、打 tag、推送 ----------
    run(["git", "add", "-A", "--", "znmz", "docs", "README.md", "CHANGELOG.md", "dist/SHA256SUMS.txt", "dist/znmz-v*.zip", "dist/znmz-v*-single.md"])
    msg = "release: v%s %s" % (new_ver, args.title)
    run(["git", "commit", "-m", msg])
    run(["git", "tag", "-a", tag, "-m", msg])
    print("\n已提交并打标签: %s" % tag)
    if args.no_push:
        print("--no-push：未推送。需要时执行: git push --atomic origin main refs/tags/%s" % tag)
        return
    run(["git", "push", "--atomic", "origin", "main", "refs/tags/" + tag])
    print("已推送 main + %s（原子推送）" % tag)
    url = run(["git", "remote", "get-url", "origin"]).stdout.strip()
    m = re.search(r"github\.com[:/](.+?)(?:\.git)?$", url)
    repo = m.group(1) if m else "<owner>/<repo>"
    print("\n推送完成。请另行创建 Release: https://github.com/%s/releases" % repo)
    print("Release 页面: https://github.com/%s/releases/tag/%s" % (repo, tag))


if __name__ == "__main__":
    main()
