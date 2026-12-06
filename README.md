**简体中文** · [English](README.en.md)

# dsh-xiumi-skill

> **把一篇文章变成能发的公众号图文。** 秀米 / 微信公众号推文流水线，作为 DSH 插件分发。

装上之后，模型侧多出一个技能 `xiumi-wechat-article`，覆盖从简报、标题摘要、正文、部门排版规范、封面配图，到生成可直接粘进微信或秀米的单文件 HTML、发布前质检的整条链路。改秀米里已有的稿件时走秀米接口按块改文字，排版不动；只有新增小节和新增配图才需要开浏览器。

本包不带运行时代码之外的依赖，`dependencies` 为空，`dsh plugin add` 从裸仓库装也能跑起来。

## 这个插件做什么

| 能力 | 说明 |
|---|---|
| 技能注册 | 把随包的 `skills/xiumi-wechat-article` 注册到宿主技能注册表（`ctx.skills.register`），卸载时完整撤销 |
| 前端解析 | 自带 frontmatter 解析器，`name` / `description` / `whenToUse` / `metadata` / `disable-model-invocation` / `user-invocable` 都按契约读取，无第三方依赖 |
| 自检工具 | `xiumi_skill_health`：重新校验技能文件与宿主注册状态，文件改动或损坏时明确告诉你「重载插件」而不是静默用旧版本 |

技能本体：

- **写稿**：标题 3 选 1（≤24 字）、摘要 ≤60 字、5 种正文骨架、金句与结尾引导
- **排版**：默认走部门规范（16px 纯黑、行距 1.8、字距 1px、段距 8、边距 15、首行缩进 2em、两端对齐、文字色 ≤3 种），另有 paper / ink / mint 三套主题
- **配图**：封面 2.35:1 与 1:1、正文图尺寸与压缩、AI 出图 prompt 模板
- **出 HTML**：内联样式单文件，微信兼容（无 `<style>`、无 JS、表格用内联 border），分预览版与粘贴版
- **质检**：`check_article.py` 自动查标题摘要字数、外链、禁用标签、段落超长、敏感词，`theme: dept` 时逐条核对部门规范
- **改已有推文**：`xiumi_cli.py list / check / pull / text / edit / push`，带三层保护（块号全量校验、`saved_at` 并发比对、保存失败落盘可 `push` 救回）

## 安装

```bash
dsh plugin add dsh-xiumi-skill
```

或者用本仓库的本地目录：

```bash
dsh plugin add /path/to/dsh-xiumi-skill
```

装完在「设置 → 插件」里能看到它，图标是米白纸面上的一页文档加一条朱红高亮。禁用插件会同时注销技能。

## 和 `~/.dsh/skills` 里那份的关系

本插件注册的是**运行时技能**（rank 250），优先级高于 `~/.dsh/skills` 下的同名文件技能（rank 400）。所以：

- 装了插件，生效的是包内这一份；
- 想改技能内容，改包内 `skills/xiumi-wechat-article/` 并重载插件；
- 不想用包内的，禁用插件，文件版自动接上。

两处都有、内容不同的时候，`xiumi_skill_health` 会告诉你当前注册的是哪一份、文件有没有被改过。

## 需求

- DSH `0.2.2-rc.1` 及以上
- Python 3.10+（技能里的排版与质检脚本）；配图脚本另需 Pillow 9+
- 改已有推文需要秀米账号的 cookie 与 uid，存在 `~/.dsh/xiumi.json`

## 许可

MIT
