#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""终南木作技能 · 一键发版（维护机用，不打进技能包）

把「同步母版 → 升版本 → 写 CHANGELOG → 改 README/文档版本引用 → 重建 dist → 提交 → 打 tag → 推送」
合成一条命令。推 tag 后由 GitHub Actions（.github/workflows/release.yml）自动建 Release 并挂上三个产物。

用法：
  python tools/ship.py --bump minor --title "写作风格卡细化（第 17 轮）" \\
      --changes "要点1|要点2" --from-master
  python tools/ship.py --version 0.2.0 --title "..." --from-master
  python tools/ship.py --bump patch --title "..." --dry-run

参数：
  --bump patch|minor|major   在当前版本上加一档（以 znmz/SKILL.md 的 metadata.version 为准）
  --version X.Y.Z            直接指定新版本（必须大于当前版本，且该 tag 不存在）
  --title TEXT               CHANGELOG 小节标题（同时用于 commit 与 tag 说明）
  --changes "a|b|c"          要点列表，用 | 或换行分隔；不给则只写标题
  --from-master [PATH]       先从维护机母版同步运行文件到 znmz/
                             （默认 ~/.workbuddy/skills/znmz；只同步运行必需的 32 个 md，
                              自动跳过 第N轮/实测/同题样稿 等测试样稿）
  --dry-run                  只打印计划，不写文件、不提交
  --no-push                  本地提交 + 打 tag，不推送

规则：
  - 版本号唯一来源：znmz/SKILL.md 的 metadata.version；tag 必须是 v<version>。
  - 0.x 起步阶段：修错字/格式升 patch；改内容（personas/rules/knowledge/data）或兼容性调整升 minor；
    到 1.0.0 之后，破坏性改动才升 major（0.x 的破坏性改动也至少升 minor 并在 CHANGELOG 标迁移）。
  - 已打出的 tag 不移动、不删除；出问题就再发一个更高版本。
  - 不要手改 dist/ 和 README 的哈希块：本脚本重跑 build_release.py 后自动回写。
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
DEFAULT_MASTER = Path.home() / ".workbuddy" / "skills" / "znmz"

ALLOWED_TOP = ("SKILL.md", "personas", "rules", "knowledge", "data")
TEST_SAMPLE_RE = re.compile(r"(第\d+轮|实测|同题样稿)")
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
    """母版 → {相对路径: 文件路径}，只收运行必需的 md；测试样稿跳过。"""
    if not src.is_dir():
        fail("母版目录不存在: %s" % src)
    files, skipped = {}, []
    for top in ALLOWED_TOP:
        p = src / top
        if not p.exists():
            fail("母版缺少: %s" % p)
        if p.is_file():
            files[top] = p
            continue
        for f in sorted(p.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(src).as_posix()
            if f.suffix.lower() != ".md":
                fail("母版运行文件里出现非 .md: " + rel)
            if TEST_SAMPLE_RE.search(f.name):
                skipped.append(rel)
                continue
            files[rel] = f
    return files, skipped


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
        for rel in removed:
            p = SRC / rel
            if p.exists():
                p.unlink()
        for d in sorted([p for p in SRC.rglob("*") if p.is_dir()], key=lambda x: -len(x.parts)):
            if not any(d.iterdir()):
                d.rmdir()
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
    run(["git", "add", "-A"])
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
    print("\n完成。查看自动发版: https://github.com/%s/actions" % repo)
    print("Release 页面: https://github.com/%s/releases/tag/%s" % (repo, tag))


if __name__ == "__main__":
    main()
