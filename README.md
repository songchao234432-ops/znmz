# ZNMZ · 终南木作内容中枢（`znmz`）

给终南木作**文员**用的内容创作技能包：文员说一句大白话（「给主播写篇小红书笔记」「给主账号写篇小红书，再给个抖音拍视频思路」「今天发什么」），AI 最多只追问一句，之后自动把活干完，直接给能复制粘贴的成品。

**不挑目录、不挑 AI 工具、不挑 Agent。** 同一份内容，三种外壳任选：

| 产物 | 结构 | 用在哪 |
|---|---|---|
| [`dist/znmz-v0.2.0.zip`](dist/znmz-v0.2.0.zip) | 顶层 `znmz/`，内含 `SKILL.md` + `personas/ rules/ knowledge/ data/` | WorkBuddy 上传；Claude Code / Codex / Cursor 等支持 `SKILL.md` 的 Agent（放进它的技能目录即可）；任意文件夹型工具 |
| [`dist/znmz-v0.2.0-flat.zip`](dist/znmz-v0.2.0-flat.zip) | `SKILL.md` 直接在 ZIP 根目录 | 豆包技能 / 开放平台等要求「ZIP 根目录就是 SKILL.md」的平台 |
| [`dist/znmz-v0.2.0-single.md`](dist/znmz-v0.2.0-single.md) | 单文件，全部 90 个 md 合并 | 只收一个文档 / 一段提示词的 AI（豆包对话、知识库、网页版、任意聊天 Agent） |

- **当前版本**：v0.2.0（以 `znmz/SKILL.md` 的 `metadata.version` 为准）
- **固定直链（永远指向最新正式版，发新版不用改链接）**：
  - 文件夹版：`https://github.com/songchao234432-ops/znmz/releases/latest/download/znmz.zip`
  - 扁平版：`https://github.com/songchao234432-ops/znmz/releases/latest/download/znmz-flat.zip`
  - 单文件：`https://github.com/songchao234432-ops/znmz/releases/latest/download/znmz-single.md`
- **离线**：纯 Markdown 规则 + 本地知识库，无脚本、不联网也能干活；有网时按规则主动搜当天真热点。
- **旧版归档**：上一代仓库 `zhongnan-content-skill`（v0.1.0）已封存、不再更新，旧用户仍可从旧仓库/旧 Release 下载；本仓库是改名为 **ZNMZ** 后的新起点。
- **怎么更新、怎么发版**：[`docs/维护流程.md`](docs/维护流程.md)；**各平台 / 各 Agent 怎么装**：[`docs/多平台安装与迭代.md`](docs/多平台安装与迭代.md)

---

## 一、为什么不再有「固定文件夹」

- 技能本体是一个**自包含文件夹**：`SKILL.md` 与 `personas/ rules/ knowledge/ data/` 同层，**放哪个盘、哪级目录、文件夹叫什么都能用**。
- `SKILL.md` 里所有引用都是**相对它所在目录**的路径（`rules/…`、`knowledge/…`、`data/…`、`personas/…`）；**没有任何绝对路径，也没有“必须放到某目录”的要求**。
- `SKILL.md` 的 `name: znmz` 与目录名 `znmz` 一致，兼容「name 必须与目录名一致」的 Agent Skills 规范。
- 包里只有 `.md` 文本文件（90 个），无二进制、无脚本、无外链依赖；单文件版可脱离目录直接上传。

## 二、按工具 / Agent 怎么装

### WorkBuddy（桌面端）
1. 下载 `dist/znmz-v0.2.0.zip`，**不要解压**（或直接用 Release 固定直链 `znmz.zip`）。
2. WorkBuddy →「技能」→ 添加技能 → 上传技能 → 选中 zip。
3. **新开一个对话**（旧对话不会加载新技能），说「今天发什么？」或「给主播写篇小红书笔记」。

### Claude Code / Codex / Cursor 等支持 `SKILL.md` 的 Agent
- 把 `znmz/` 整个文件夹放进该工具的 skills 目录（例如 Claude Code：`~/.claude/skills/znmz/` 或项目内 `.claude/skills/znmz/`；其它工具照它的技能目录放），**保证该层直接看到 `SKILL.md`**。
- 或者放在**任意目录**，在对话/项目规则里把 `…/znmz/SKILL.md` 指给它，让它按其中的相对路径读同目录文件。
- 只吃一个文档 / 不能读目录的 Agent：直接喂 `znmz-v0.2.0-single.md`。

### 豆包 / 开放平台
- 上传 `znmz-v0.2.0-flat.zip`（ZIP 根目录就是 `SKILL.md`，`name=znmz`，纯文本）。

### 只收文档 / 提示词的 AI
- 上传 `znmz-v0.2.0-single.md`，一个文件装下全部规则、账号卡、知识库与痛点库。

## 三、这个技能能干什么

- **9 个素人小号**（个人号，零线下导流）：主播、小助手、叛逆导购、理性导购、适我导购、体系导购、库管、库房老犟、装柜阿正。
  - 每个号一套三卡：思想卡 `personas/0X-*.md`、写作风格卡 `knowledge/写作风格卡.md` §0X、底蕴卡 `knowledge/底蕴库/0X-*.md`；还有本号知识库 `knowledge/号知识库/` 与阅读库 `knowledge/阅读库/`。
  - 新来一个人，走 `rules/新号建档流程.md` 六步建档：问文员一句 → 四锚 → 蒸思想 → 蒸写作 → 起名/ID/简介 → 审核接入。
- **1 个蓝V 主账号「终南木作」**（视频号 / 抖音 / 小红书）：按 `rules/主账号蓝V规则.md` 走，可报品牌名、品牌事实与展厅口径；不套素人小号零导流/口头禅。老板说「主账号 / 蓝V / 官方号 / 主号」即走这条。
- **写稿全流程**：认账号/平台 → 读三卡 + 口吻 + 店铺知识库 → 选一个买家痛点（`data/买家痛点库.md`）→ 写稿/拍啥 → 机器自检与人工审核 → 出彩七条（含丝滑关）→ 交付。
- **审核有牙齿**：审核官（合规 + 事实口径）、出彩与活人感评审、红队；出彩七条含「丝滑」（念得顺、接得上、不碎句不喊口号）；写前查重、写后回写知识库。
- **每天开工**：文员说「今天发什么」→ 先给三平台开工单（3 条 + 当天热点 + 唯一一句确认）→ 回「行」一口气出 3 条。
- **主账号交付**：小红书图文笔记、抖音/视频号拍摄思路、品牌口径文案，均带固定提醒行「发出前请老板过目，并勾选平台 AI 生成声明。」

## 四、包内结构

```
znmz/
  SKILL.md                       入口：铁律、怎么读文件、路由、创作流程、自检
  personas/                      01–09 九个素人号思想卡
  rules/
    主账号蓝V规则.md             蓝V 主账号专用口径（品牌可露、地址电话本轮不开）
    素人号规则.md / 新号建档流程.md / 账号资料规则.md / 账号资料审核单.md
    验收关卡.md（G0–G17，含 G12-7 丝滑关）/ 出彩标准.md / 去AI味规则.md / 交付格式.md
    每日开工单.md / 热点搜索规则.md / 痛点选题规则.md / 默认补全规则.md / 排期表.md / 排班规则.md
    发布后复盘与互动规则.md / 封面与素材规则.md / 矩阵查重与产能规则.md
    主笔知识库迭代规则.md / 主笔阅读与知识储备规则.md / 资产状态与账号授权规则.md / 新手建档.md
  knowledge/
    店铺知识库.md / 写作风格卡.md / 口吻样例库.md / 标题钩子库.md / 文案打法库.md / 评论区话术库.md / 合规红线.md
    底蕴库/01–09 · 号知识库/01–09 · 阅读库/01–09
  data/
    账号资料定稿.md / 账号资料-这一角没垫.md / 账号资料-09-装柜师傅.md / 买家痛点库.md
    月度排班表.md / 备稿池清单.md / 发布复盘台账.md / 换稿顶班记录.md / 实拍素材与授权清单.md / 账号授权与资产状态表.md 等
tools/         build_release.py / check_repo.py / ship.py（仓库维护用，不进技能包）
docs/          多平台安装与迭代.md / 维护流程.md
```

## 五、版本与发版机制（维护者看）

- `main` 永远最新；`tag vX.Y.Z` 是不可变只读快照；`Releases` 挂三个产物 + `SHA256SUMS.txt` + 固定直链副本。
- 本版 **v0.2.0** 是改名为 ZNMZ 后的第一版；内容对应旧版 v0.1.0 之后内部迭代到 0.7.2 的全部成果（9 个小号 + 蓝V主账号、三库、痛点库、G12–G17、主账号规则）。
- 一个版本只升不改：发错不移动旧 tag，发更高版本覆盖。守门靠 `tools/check_repo.py`（版本 / README / 文档 / CHANGELOG / 哈希一致）；发版用 `tools/ship.py` 推 main+tag，再用 `gh release create` 挂三产物与固定直链副本。
- 维护机发版：`python tools/ship.py --from-master --bump minor --title "…" --changes "a|b|c"`，再按 `docs/维护流程.md` 建 Release 并挂资产。
