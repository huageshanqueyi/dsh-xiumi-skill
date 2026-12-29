# 发布到 DSH 社区插件市场

市场（dshmarket）不读本仓库，它读 **[awesome-dsh-plugin](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin)** 目录；目录又只收**有真实代码、建满 1 天、声明 `dsh.bundle`** 的 GitHub 仓库。所以路径固定为三步，顺序不能颠倒。

## 第 0 步：确认当前 npm 版本和维护者

```bash
curl -s https://registry.npmjs.org/dsh-xiumi-skill/latest
# 已发布正式包：应返回版本和维护者信息
```

本包已正式发布到 npm。升级时核对维护者与最新版本，切勿重复发布同一版本。

## 第 1 步：核对现有仓库与统一介绍

- 仓库：[huageshanqueyi/dsh-xiumi-skill](https://github.com/huageshanqueyi/dsh-xiumi-skill)，公开、含 `dsh-plugin` topic。
- npm：[dsh-xiumi-skill](https://www.npmjs.com/package/dsh-xiumi-skill)。
- DSH Market：[秀米插件](https://dshmarket.com/p/huageshanqueyi/dsh-xiumi-skill/)。
- 中文 README 为主，英文和日文 README 与之保持一致。

统一定位：秀米 / 微信公众号文章创作、排版与改稿助手（DSH 插件）。宣传不承诺自动发布、无损还原、实时 UI 自动化或未经测试的宿主版本；新版兼容性只报告实际证据。GitHub About 采用短句，npm `description` 采用功能摘要，市场采用双语摘要。

## 1.8 发布流程

1. 同步 `package.json` 与 `skills/xiumi-wechat-article/SKILL.md` 的版本。
2. 执行 `npm test`、`npm run test:skill`、真实 DSH host smoke test 及隔离 profile tarball 安装、自检与卸载测试；用 `npm pack --dry-run` 核对发布文件，不打包凭据或私有稿件。
3. 推送正式代码，等待 GitHub Actions CI 通过，再用同名版本 tag（例如 `v1.8.0`）触发 GitHub Release 工作流，生成并上传 npm 格式的 `.tgz`。GitHub Release **不会自动往 npm 发布**。
4. npm 公共分发须由包维护者登录并确认账号/MFA、包名与权限后执行以下发布操作；不要把令牌提交到仓库或贴进聊天。验证 registry 中的真实版本后，再确认 README 和市场搜索目录已同步。

## 第 2 步：发 npm

不发 npm 也能收录，但用户装的时候会走源码构建并触发 `allowBuilds` 授权；发了就免这一步。

```bash
npm login                       # 需要 npm 账号
npm publish --dry-run           # 先核对实际文件清单
npm publish --access public
```

发布后先核验 registry 和 tarball 再更新市场：

```bash
curl -s https://registry.npmjs.org/dsh-xiumi-skill | \
  node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const j=JSON.parse(s);console.log('latest =',j['dist-tags'].latest);console.log('tarball =',j.versions[j['dist-tags'].latest].dist.tarball)})"
```

`latest` 必须等于本次发布的 `package.json` 版本，且 tarball 能下载。市场更新后还要核对 `dsh-plugin-catalog` 下载目录，网页与客户端索引可能不同步。npm 已发布版本不可覆盖；仅更新文案时，可先更新仓库文档，将 npm 文案随下一次版本发布同步。

## 第 3 步：投 PR

**只改一个文件**，不要手工编辑 README（两个 README 由脚本从 `data/plugins/*.yml` 生成）：

`data/plugins/huageshanqueyi__dsh-xiumi-skill.yml`

v1.8.5 的统一条目示例（发布、实测并核验通过后同步；以市场实际合并结果为准）：

```yaml
url: https://github.com/huageshanqueyi/dsh-xiumi-skill
name: huageshanqueyi/dsh-xiumi-skill
category: skill
icon: https://raw.githubusercontent.com/huageshanqueyi/dsh-xiumi-skill/main/assets/icon.png
description:
  en: 'Xiumi / WeChat Official Account writing, formatting and guarded draft editing. Export paste-ready HTML, prepare images, check layouts and compare revisions offline. Edit text block by block while preserving layout, with concurrent-edit checks and local recovery. v1.8.5: verified DSH 0.3.0-rc.4/rc.5 and 0.4.0-alpha.1/alpha.2/alpha.3/rc.1/rc.2 and 0.4.1-alpha.1; forward installation allowed from 0.4.0-alpha.1 to below 0.5.0-0, not future runtime certification; Python 3.10+ for layout and checks.'
  zh: '秀米 / 微信公众号文章创作、排版与改稿助手：部门排版、封面配图、可粘贴 HTML、离线质检与原稿对比；按块改文字并保留排版，带并发校验和保存失败恢复。v1.8.5 实测 DSH 0.3.0-rc.4、rc.5 和 0.4.0-alpha.1/alpha.2/alpha.3/rc.1/rc.2、0.4.1-alpha.1；允许 0.4.0-alpha.1 起至 0.5.0-0 以下的向前安装，不承诺未实测版运行；排版和质检需 Python 3.10+。'
```

字段规则（来自 `contributing.md`）：

- 文件名必须等于 `url` 推出的 slug：`<owner>__<repo>.yml`（owner 与 repo 之间是**两个**下划线）。
- `category` 必须是 `agi ui usage theme model identity session memory tools wsl browser vision voice docs skill workflow git notify dev security remote market fun` 之一。本包是纯技能包，取 `skill`。
- `description.en` **必填**、单行、以句号结尾。`zh` 可选。
- **描述里有 `: `（冒号加空格）必须加引号**，否则 YAML 解析成嵌套键。推荐统一使用引号。
- 描述必须属实，评审会对着代码核。上面这两句只讲实现过的功能，没有形容词。

可选字段：

- `icon:` 要 GitHub 图床上的**位图**（png/jpg/webp），不收矢量图。当前市场条目已使用 `assets/icon.png`。
- `tarball:` 给无法从源码安装的插件用。本包 `dependencies` 为空，源码安装没问题。

已经收录时使用更新标题，不重复新建条目；只提交自己的 YAML 文件。

## CI 会检查什么

| 检查 | 本仓库状态 |
|---|---|
| 声明 `dsh.bundle` | ✅ `package.json` → `dsh.bundle.patch` |
| 仓库年龄 ≥ 1 天 | ✅ 已收录 |
| 文件名 = slug | ✅ 已核对 |
| `url` 是 `https://github.com/owner/repo` | ✅ 已核对 |
| `category` 合法 | ✅ `skill` |
| `description.en` 单行非空 | ✅ |
| awesome-lint 与站点构建 | 条目双语一致即可 |

`dsh.client` 不声明是对的——本插件没有 DSH 客户端 UI；**只声明 `dsh.client` 不声明 `dsh.bundle` 才是最常见的被拒原因**，我们没有这个问题。

## 被打回的常见原因（对照自查）

1. **描述夸大**：写「46 个工具」就得真有 46 个。本包只注册 1 个技能 + 1 个自检工具，描述里就说一个技能。
2. **占位仓库**：仓库必须有能跑的代码。本包 `lib/skill-bundle.js` 是真实实现（frontmatter 解析、注册、健康检查、完整卸载），`test/` 有 45 条断言。
3. **动了别人的条目**：PR 里只能有你自己那一行。
4. **`held: author` 标签**：维护者要改东西时会打上，PR 会在合并队列里暂停——不是被拒。改完推同一分支，留**一条**评论说明改了什么，别反复推。

## 发布完毕后的核对

- GitHub README、About 和 Release 的产品定位、功能与真实兼容性一致。
- npm 最新包的版本、维护者、元数据和实际 tarball 与正式发布对应。
- DSH Market 双语页面与客户端目录均更新；如果仅网页更新，记录目录仍在等待同步。
- 不在文档或 PR 中展示本地凭据、私人稿件、账户密钥或 MFA 信息。
