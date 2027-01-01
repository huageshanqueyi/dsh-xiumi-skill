**简体中文** · [English](README.en.md) · [日本語](README.ja.md)

# dsh-xiumi-skill

[npm 正式包](https://www.npmjs.com/package/dsh-xiumi-skill) · [DSH Market](https://dshmarket.com/p/huageshanqueyi/dsh-xiumi-skill/) · [GitHub Releases](https://github.com/huageshanqueyi/dsh-xiumi-skill/releases)

> **秀米 / 微信公众号文章创作、排版与改稿助手（DSH 插件）。**

面向校园新媒体、公众号运营者和需要统一排版规范的团队。内置 `xiumi-wechat-article` 技能，支持从标题摘要、正文创作、部门排版、封面配图，到可粘贴 HTML、发布前检查与改稿对比的完整流程。

- **新稿制作**：按部门规范或三套备选主题生成微信兼容 HTML；预览版与粘贴版分开，图片可按需处理。
- **已有稿件修改**：通过秀米接口按块编辑文字，保留原有排版；提供备份、并发修改校验和保存失败恢复。
- **离线质检与对比**：本地浏览器即可进行部分排版检查和前后版本对照，无需登录秀米或上传稿件。

这是独立开源插件，不是秀米或微信官方产品。它不提供自动发布保障：涉及新增结构、换图、分栏及封面时需借助浏览器操作，正式发布由用户确认。

本包不带运行时代码之外的依赖，`dependencies` 为空，`dsh plugin add` 从裸仓库装也能跑起来。

## 这个插件做什么

| 能力 | 说明 |
|---|---|
| 技能注册 | 把随包的 `skills/xiumi-wechat-article` 注册到宿主技能注册表（`ctx.skills.register`），卸载时完整撤销 |
| 前端解析 | 自带 frontmatter 解析器，`name` / `description` / `whenToUse` / `metadata` / `disable-model-invocation` / `user-invocable` 都按契约读取，无第三方依赖 |
| 自检工具 | `xiumi_skill_health`：重新校验技能文件与宿主注册状态，文件改动或损坏时明确告诉你「重载插件」而不是静默用旧版本 |

`inject` 只声明 `skills`。`tools` 是可选依赖——宿主没挂工具服务时技能照样注册，挂得晚也没关系（自检工具会等它出现再注册）。早期版本把 `tools` 写成硬依赖，结果在没有工具注册表的宿主上整个插件激活失败、连技能一起丢掉，测试里专门守着这条。

技能本体：

- **写稿**：标题 3 选 1（≤24 字）、摘要 ≤60 字、5 种正文骨架、金句与结尾引导
- **排版**：默认走部门规范（16px 纯黑、行距 1.8、字距 1px、段距 8、边距 15、首行缩进 2em、两端对齐、文字色 ≤3 种），另有 paper / ink / mint 三套主题
- **配图**：封面 2.35:1 与 1:1、正文图尺寸与压缩、AI 出图 prompt 模板
- **出 HTML**：内联样式单文件，微信兼容（无 `<style>`、无 JS、表格用内联 border），分预览版与粘贴版
- **质检**：`check_article.py` 自动查标题摘要字数、外链、禁用标签、段落超长、敏感词，`theme: dept` 时逐条核对部门规范
- **改已有推文**（`list` 自动分页，可用 `--page` 指定页）：`xiumi_cli.py list / check / pull / text / edit / push`，基于 text 导出身份、版本及内容指纹编辑简单段落；复杂富文本拒写、保存业务失败非零退出并保存恢复文件。旧备份恢复须用户确认后显式 force。

## 1.8 新增：离线质检与改稿对比

随包内置两个独立 HTML 工具，在浏览器中直接打开即可，无需登录秀米、无需 Python、也不会向服务器上传稿件：

- [离线排版质检](skills/xiumi-wechat-article/assets/offline/xiumi-preflight.html)：输入 HTML，查看手机预览并点击问题定位；覆盖部分部门正文排版规则，不替代完整的 Python 质检。
- [改稿前后对比](skills/xiumi-wechat-article/assets/offline/xiumi-compare.html)：导入修改前后两个 HTML，双栏预览，区分文本、排版、图片和插入/删除变化。

从 GitHub 下载 HTML 或安装插件后，从宿主返回的 `Base directory for this skill` 下的 `assets/offline/` 打开对应文件。GitHub 源码预览页本身不会运行工具。外链图片仅占位，预览并不保证与实际微信客户端完全一致。

## 安装

推荐使用 npm 正式包（也可以将 `@latest` 改为明确版本）：

```bash
dsh plugin --profile desktop add dsh-xiumi-skill@latest
# Web profile
dsh plugin --profile web add dsh-xiumi-skill@latest
```

也可以从 GitHub 安装：

```bash
dsh plugin --profile web add github:huageshanqueyi/dsh-xiumi-skill
```

或者用本仓库的本地目录：

```bash
dsh plugin --profile web add /path/to/dsh-xiumi-skill
```

命令中的 `web` 是 Web 配置集；桌面版改用 `desktop`，自定义配置集则填它的名称。已安装的用户升级时，运行 `dsh plugin --profile web update dsh-xiumi-skill`（使用实际配置集名称，适用于从此 GitHub 仓库安装的版本），再重载或重启 DSH。

装完在「设置 → 插件」里能看到它，图标是米白纸面上的一页文档加一条朱红高亮。禁用插件会同时注销技能。

在 DSH 0.3 的 Web / 桌面版中，请开一个「标准」会话，再用 `/xiumi-wechat-article` 加载技能。内置「聊天」模式限制了可用工具，不适合需要本地脚本的秀米工作流，也不会提供 `xiumi_skill_health`。

## 和 `~/.dsh/skills` 里那份的关系

本插件注册的是**运行时技能**（rank 250），优先级高于 `~/.dsh/skills` 下的同名文件技能（rank 400）。所以：

- 装了插件，生效的是包内这一份；
- 想改技能内容，改包内 `skills/xiumi-wechat-article/` 并重载插件；
- 不想用包内的，禁用插件，文件版自动接上。

两处都有、内容不同的时候，`xiumi_skill_health` 会告诉你当前注册的是哪一份、文件有没有被改过。

## 需求

- DSH：保留原有 0.2.2 / 0.3 系列兼容声明；1.8.6 采用有边界的向前安装兼容范围 `>=0.4.0-alpha.1 <0.5.0-0`，允许 0.4 系列后续预发布版和正式版安装，不放行 0.5.0（包括其预发布版）或更高版本。对尚未实测的版本，这只是安装许可，不是运行保证。Linux Node 24 的真实宿主 CI 验收矩阵为 0.3.0-rc.4、0.3.0-rc.5、0.4.0-alpha.1、0.4.0-alpha.2、0.4.0-alpha.3、0.4.0-rc.1、0.4.0-rc.2、0.4.1-alpha.1，覆盖技能注册、资源读取、只读健康检查、卸载重载及实际 tgz 的隔离 profile 安装/卸载。使用真实 DSH 版本判定器验证未来版本号的安装边界（并非运行实测）。升级后请执行 `xiumi_skill_health`；若宿主 API 不兼容，插件会报告异常或安全停止激活，可回退已验证版本。日常推荐 latest。测试不包含秀米登录、真实稿件修改、模型请求或桌面 UI。
- Node.js：`^22.19.0 || >=24.0.0`（与插件包声明一致）
- Python 3.10+（技能里的排版与质检脚本）；配图脚本另需 Pillow 9+
- 改已有推文需要秀米账号的 Cookie 与 uid。新登录时 Windows 使用当前用户 DPAPI 加密，macOS / Linux 使用 0600 权限的本地 JSON（未加密）。旧文件仍可读取；在本地执行 `xiumi_cli.py auth-migrate` 可迁移，不联网、不删除旧位置文件。详见 [凭据迁移与分页](docs/CREDENTIALS.md)。

`xiumi_skill_health` 现在还会显示当前注册资源根目录、插件与技能的版本，检查已知的 DSH profile、旧插件目录和用户/项目文件技能副本。它只读诊断，不自动覆盖或删除副本。不同 profile 可以有意安装不同版本，发现提示后按需升级。

## 测试

```bash
npm test
npm run test:skill
```

45 条断言，覆盖 frontmatter 解析（引号、冒号、块标量、非法 name）、技能注册与重复注册、健康检查的六种状态（`ready` / `changed` / `invalid` / `unreadable` / `disposed` / `not_registered`）、完整卸载，以及「读取 `tools` 抛错时技能仍要注册」这一条。

另可用官方 DSH npm 包运行真实宿主测试，无需 API 密钥或秀米账号：

```bash
npm install --prefix /path/to/dsh-test @deepseek-ai/dsh@0.4.0-rc.2
npm run test:dsh -- /path/to/dsh-test
# 需要 PATH 中的 pnpm 12；使用实际打包文件验证隔离 profile
npm pack
npm run test:dsh-profile -- /path/to/dsh-test ./dsh-xiumi-skill-1.8.6.tgz
```

## 发布到社区市场

见 [PUBLISHING.md](PUBLISHING.md)：市场读 awesome-dsh-plugin 目录，目录只收有真实代码、建满一天、声明 `dsh.bundle` 的 GitHub 仓库。

## 许可

MIT
