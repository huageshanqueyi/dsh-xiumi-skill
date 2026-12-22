# 发布到 DSH 社区插件市场

市场（dshmarket）不读本仓库，它读 **[awesome-dsh-plugin](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin)** 目录；目录又只收**有真实代码、建满 1 天、声明 `dsh.bundle`** 的 GitHub 仓库。所以路径固定为三步，顺序不能颠倒。

## 第 0 步：先确认包名可用

```bash
curl -s https://registry.npmjs.org/dsh-xiumi-skill/latest
# 期望 {"error":"Not found"} 或 404
```

本仓库 2026-12-06 实测可用。若已被占用，改 `package.json` 的 `name`（连同 `lib/index.js` 里的 `plugin: 'dsh-xiumi-skill'`）。

## 第 1 步：建仓库

仓库名建议 `dsh-xiumi-skill`，与包名一致（目录收录按 `owner__repo.yml` 命名，名字对不上不会报错但读者会困惑）。

```bash
cd dsh-xiumi-skill
git remote add origin https://github.com/<你的账号>/dsh-xiumi-skill.git
git branch -M main
git push -u origin main
```

推完做三件事，缺一不可：

1. **公开仓库**（私有仓库 CI 抓不到 `package.json`）。
2. 加 topic **`dsh-plugin`**（投稿要求，CI 会看）。
3. **等满 24 小时**再投 PR。仓库年龄是自动检查项，提交前几分钟刚建好的会被拒。

## 1.8 发布流程

1. 同步 `package.json` 与 `skills/xiumi-wechat-article/SKILL.md` 的版本。
2. 执行 `npm test`、`npm run test:skill` 和真实 DSH host smoke test；用 `npm pack --dry-run` 核对发布文件，不打包凭据或私有稿件。
3. 推送正式代码，等待 GitHub Actions CI 通过，再用同名版本 tag（例如 `v1.8.0`）触发 GitHub Release 工作流，生成并上传 npm 格式的 `.tgz`。GitHub Release **不会自动往 npm 发布**。
4. 若使用 npm 公共分发，须由包维护者登录并确认账号/MFA、包名与权限后执行以下发布操作；不要把令牌提交到仓库或贴进聊天。验证 registry 中的真实版本后，才将 README 和市场安装说明切换到 npm。

## 第 2 步：发 npm

不发 npm 也能收录，但用户装的时候会走源码构建并触发 `allowBuilds` 授权；发了就免这一步。

```bash
npm login                       # 需要 npm 账号
npm publish --dry-run           # 先看清单，35 个文件
npm publish --access public
```

发完**不要立刻投稿**，先验产物（npm 新包经常先挂一个 `0.0.0-stage` 占位）：

```bash
curl -s https://registry.npmjs.org/dsh-xiumi-skill | \
  node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const j=JSON.parse(s);console.log('latest =',j['dist-tags'].latest);console.log('tarball =',j.versions[j['dist-tags'].latest].dist.tarball)})"
```

`latest` 必须等于本次发布的 `package.json` 版本，且 tarball 能下载。若镜像仍报 `0.0.0-stage`，让它重新抓：

```bash
curl -X PUT https://registry.npmmirror.com/dsh-xiumi-skill/sync
```

## 第 3 步：投 PR

**只改一个文件**，不要手工编辑 README（两个 README 由脚本从 `data/plugins/*.yml` 生成）：

`data/plugins/<owner>__dsh-xiumi-skill.yml`

```yaml
url: https://github.com/<owner>/dsh-xiumi-skill
name: <owner>/dsh-xiumi-skill
category: skill
description:
  en: Registers one WeChat article skill for Xiumi, covering the brief, department layout spec, cover and inline images, a single-file HTML that pastes into WeChat, and a pre-publish check.
  zh: 注册一个秀米公众号推文技能，覆盖简报、部门排版规范、封面与配图、可直接粘进微信的单文件 HTML 与发布前质检。
```

字段规则（来自 `contributing.md`）：

- 文件名必须等于 `url` 推出的 slug：`<owner>__<repo>.yml`（owner 与 repo 之间是**两个**下划线）。
- `category` 必须是 `agi ui usage theme model identity session memory tools wsl browser vision voice docs skill workflow git notify dev security remote market fun` 之一。本包是纯技能包，取 `skill`。
- `description.en` **必填**、单行、以句号结尾。`zh` 可选。
- **描述里有 `: `（冒号加空格）必须加引号**，否则 YAML 解析成嵌套键。上面没有，不用引号。
- 描述必须属实，评审会对着代码核。上面这两句只讲实现过的功能，没有形容词。

可选字段两个，本仓库都**不需要**：

- `icon:` 要 GitHub 图床上的**位图**（png/jpg/webp），不收矢量图。我们只有 `icon.svg`，市场卡片会回退到作者头像。
- `tarball:` 给无法从源码安装的插件用。本包 `dependencies` 为空，源码安装没问题。

PR 标题写 `Add <owner>/dsh-xiumi-skill` 即可；一个 PR 最多 3 条。

## CI 会检查什么

| 检查 | 本仓库状态 |
|---|---|
| 声明 `dsh.bundle` | ✅ `package.json` → `dsh.bundle.patch` |
| 仓库年龄 ≥ 1 天 | ⏳ 建仓后等一天 |
| 文件名 = slug | 待填 owner |
| `url` 是 `https://github.com/owner/repo` | 待填 owner |
| `category` 合法 | ✅ `skill` |
| `description.en` 单行非空 | ✅ |
| awesome-lint 与站点构建 | 条目双语一致即可 |

`dsh.client` 不声明是对的——本插件没有浏览器 UI；**只声明 `dsh.client` 不声明 `dsh.bundle` 才是最常见的被拒原因**，我们没有这个问题。

## 被打回的常见原因（对照自查）

1. **描述夸大**：写「46 个工具」就得真有 46 个。本包只注册 1 个技能 + 1 个自检工具，描述里就说一个技能。
2. **占位仓库**：仓库必须有能跑的代码。本包 `lib/skill-bundle.js` 是真实实现（frontmatter 解析、注册、健康检查、完整卸载），`test/` 有 45 条断言。
3. **动了别人的条目**：PR 里只能有你自己那一行。
4. **`held: author` 标签**：维护者要改东西时会打上，PR 会在合并队列里暂停——不是被拒。改完推同一分支，留**一条**评论说明改了什么，别反复推。

## 需要我做什么

上面第 1–3 步都要 GitHub / npm 账号。当前环境里：

- `gh` CLI 未安装，`~/.npmrc` 只有镜像地址没有 token，`npm whoami` 报 `ENEEDAUTH`
- `git` 可用（2.56.0），但全局 `user.name` / `user.email` 未设置
- 本机没有任何 GitHub remote 引用可推断账号

把 GitHub 账号名和 npm 账号给我，我可以：改好 `package.json` 的 `repository`/`homepage`、生成填好 owner 的条目 YAML、把推送和发布的命令按你的账号写好；如果允许我在浏览器里操作，也可以直接用浏览器登录 GitHub 建仓库、提 PR。
