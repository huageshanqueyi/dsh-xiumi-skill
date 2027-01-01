---
name: xiumi-wechat-article
description: 用秀米（xiumi.us）做微信公众号推文的完整流水线：读已有文章并改稿、简报→标题/摘要/正文→排版蓝图与主题 token→封面与配图→生成可直接粘贴进微信或秀米的单文件 HTML→发布前质检。改已有推文走秀米接口（读全文、按基线编辑简单文字块，复杂富文本改用浏览器），新增小节、配图与复杂富文本改用浏览器。【触发条件】仅当用户在本轮对话中明确提出秀米或公众号推文相关需求时才加载：用户说出「秀米」「公众号推文」「公众号文章」「图文排版」「推文封面」「推文摘要」等词，或给出要发公众号的文稿并明确要求排版/发布。不要因为话题只是沾边（讨论写作技巧、问公众号怎么注册、聊排版原理）就加载。
whenToUse: 用户在本轮明确要求用秀米或做公众号推文时：说了「秀米」「公众号推文」「公众号文章」「图文排版」「推文封面」「推文摘要」，或给了文稿要求排成公众号版式、要求改一篇秀米里已有的推文。仅聊写作/排版话题而未提出上述要求时不要加载。
metadata:
  version: 1.8.6
  license: MIT
  requires: python>=3.10；Pillow>=9 仅配图脚本需要；秀米接口需要账号 cookie 与 uid
---

# 秀米公众号推文流水线

把「一篇文章 → 可发布的公众号图文」拆成 7 步，每步都有默认值和验收标准。默认假设先做、再让用户改，不要用问题清单盘问用户。

典型触发：用户说「用秀米帮我写一篇公众号推文，主题是 XXX，配封面」→ 直接走 Step 1–7，最后交付 article.md + 预览版 HTML + 粘贴版 HTML + 图片 + QA。

## 交付物（默认全给，用户只要其中几件时按需裁剪）

1. `article.md` — 标题 3 选 1、摘要、正文（含小标题/高亮/引用/图注/结尾引导）
2. `article.html` — 微信兼容单文件 HTML（内联样式、≤677px、无外链、无 JS）
3. `images/` — 封面 2.35:1 与 1:1、正文图；无图源时给「配图 prompt 清单」代替
4. `QA.md` — `check_article.py` 结果 + 人工检查项结论
5. 一句话说明：用了哪套主题、假设了哪些简报项

## 工作流

### Step 1 简报（默认值优先）

| 项 | 默认 |
|---|---|
| 账号类型 | 个人知识/职场类 |
| 读者 | 25–35 岁上班族 |
| 篇幅 | 1200–1800 字 |
| 语气 | 克制、具体、少形容词 |
| 目的 | 收藏（其次转发，再次涨粉） |
| 主题 | `dept`（部门规范，默认；见 references/dept-spec.md） |
| 图源 | 用户提供 → 否则 AI 生成 → 否则纯排版无图 |

只问两件缺了就没法开工的事：**素材**、**目的**。主题默认就是部门规范，不用问。其余用默认，开头一行写明「我按 X 假设来做，要改告诉我」。

### Step 2 文案

先读 `references/copywriting.md`，按里面的骨架产出。硬规则：

- 标题 3 个候选，**≤ 24 字**（平台上限 64，但列表页约 20 字就截断），每个标注所用公式。
- 摘要 **≤ 60 字**（上限 120），能独立成句，不复述标题，不写「点击查看」。
- 开头 3 行内必须让读者知道「能得到什么」。
- 小标题 ≤ 15 字，连起来能当目录被扫读。
- 每段 ≤ 4 行（手机 3–4 行），单句 ≤ 40 字。
- 至少 2 处 `==高亮==`、1 处引用块、1 处列表或卡片。
- 结尾 = 一句总结 + **一个**具体动作（在看 / 转发给某人 / 留言一个具体问题），不要「点赞关注在看」三连口号。

正文支持的标记（全部由脚本转成内联 style，不要手写 HTML）：

| 写法 | 效果 |
|---|---|
| `**加粗**` | 加粗（去掉默认色偏，跟随正文色） |
| `*斜体*` | 斜体。中文紧贴也能识别；`a * b * c` 这种星号两侧带空格的公式不会误判 |
| `==高亮==` | 浅色底 + 圆角，正文里的重点 |
| `~~删除线~~` | 删除线 + 灰字 |
| `` `行内代码` `` | 等宽字体 + 浅底 + 描边，内容里的 `*` `~` `=` 不会被当成标记 |
| `[文字](链接)` | 链接（微信只放行公众号/视频号/小程序域名） |
| GFM 管道表格 | 斑马纹表头 + 单元格描边，列数不齐自动补空 |
| ` ``` ` 或 `~~~` 围栏 | 代码块，内容整体转义，横向滚动 |

### Step 3 排版

**默认走部门规范**（`dept` 主题），不要问用户要什么风格、不要提「主题」这个词，直接出稿。
规范原文的工程对照见 `references/dept-spec.md`，落地值是：

| 项 | 值 |
|---|---|
| 正文 | 16px 纯黑 `#000000`，两端对齐 |
| 行距 / 字距 / 段距 | `1.8` / `1px` / `8px` |
| 左右边距 | `15px`（规范区间 10–20） |
| 首行缩进 | `text-indent:2em` |
| 标题 | 加粗；一级 20px、小标题 18px |
| 图注 | 14px |
| 颜色 | 正文文字色 ≤3 种：黑 `#000000`、红 `#C0000A`、灰 `#595959` |
| 加粗 | 只给重点和获奖情况，正文不加粗 |

节奏与区块（每 300 字一个视觉锚点）读 `references/layout-blueprint.md`，用指令块标注，样式交给脚本，**不要手写 style**：

```
:::lead  导语（浅底大字）
:::card 小标题     卡片（白底描边）
:::quote           金句引用
:::notice          提示条（重点色左边线）
:::end             结尾签名/引导
```

要换风格才提「主题」：`--theme paper|ink|mint`。不传就是 `dept`。

### Step 4 封面与配图

读 `references/image-brief.md`：

- 封面：主用 **2.35:1**（900×383 或 1080×460），同时出一张 **1:1**（1080×1080）；封面上的中文标题用 HTML/秀米叠加，**不要让 AI 画中文字**。
- 正文图：宽 ≥ 900px，16:9 或 4:3，单图建议 ≤ 500KB（上限 2MB）。
- 每图必须有 ≤ 15 字图注，图注写信息（「2024 年打开率变化」），不写「如上图所示」。
- AI 出图用 `generate_image`，prompt 模板见 image-brief；同一篇只用一种图类型（插画 or 摄影 or 图表），色温统一。
- 来源不明就用 AI 生成或纯排版无图，不要塞网图。

### Step 5 出 HTML

脚本在**当前已加载的技能目录**中，不在用户文章工作目录中。DSH 加载技能时会给出 `Base directory for this skill: <path>`（资源根目录），以它为唯一依据；如果可用，也可执行 `xiumi_skill_health` 获取当前注册目录和版本。不要假定安装在 `~/.dsh/skills`，也不要复制旧版本掩盖包内文件。

以下将资源根目录赋给变量，文章仍在当前工作目录：

```powershell
# Windows / PowerShell：用宿主实际返回的绝对路径替换占位符
$SKILL = "<当前技能的资源根目录>"
Test-Path -LiteralPath "$SKILL/scripts/build_wechat.py"
```
```bash
# macOS / Linux：用实际路径替换占位符
export SKILL="<当前技能的资源根目录>"
test -f "$SKILL/scripts/build_wechat.py"
```

如果无法确认实际目录，先加载技能或查看健康检查；仅手动安装文件技能时，资源根目录才可能是项目 .dsh/skills 或用户 .dsh/skills 下的 xiumi-wechat-article。

```bash
# 本地预览版：默认 dept（部门规范）。图片转成 file:// 绝对路径，浏览器打开就能看整体节奏
python "$SKILL/scripts/build_wechat.py" article.md -o article.html

# 要换风格才加 --theme（paper 米白 / ink 黑白 / mint 薄荷）
python "$SKILL/scripts/build_wechat.py" article.md --theme paper -o article.html

# 粘贴版：图片位置变成带图注的虚线占位块，避免粘进微信后一片破图
python "$SKILL/scripts/build_wechat.py" article.md -o article-paste.html --placeholder-images

# 质检：theme: dept 时会逐条核对部门规范（行距/字距/缩进/边距/颜色数）
python "$SKILL/scripts/check_article.py" article.md --html article.html -o QA.md
```

下列终端命令中 `$SKILL` 是上面确认的同一个实际资源根目录。

脚本只依赖标准库 + Pillow（`prep_images.py` 才需要 Pillow），没有第三方包、没有绝对路径，整个目录可以原样拷走。

`python` 不在 PATH 时，用 `load_workspace_dependencies` 返回的 python 绝对路径。产物必须是**片段**（`<section>` 开头），不能有 `<html>/<head>/<style>/<script>`。

为什么分两版：微信/秀米取不到 `file://` 的图，直接粘预览版一般会破图；`--placeholder-images` 版粘贴后文字版式完整，再在编辑器里逐张插图，最稳。想保留 `<img>` 就用 `--keep-relative`，并把图片放到与 HTML 同目录的 `images/`。

### Step 6 送进秀米或公众号

**先判断任务类型**，这两类做法完全不同：

| 任务 | 怎么做 |
|---|---|
| 从零写一篇 | 读 `references/xiumi-workflow.md`，四选一（见下） |
| **改已有的一篇** | 读 `references/xiumi-backend.md`，走接口改文字，**不要开浏览器逐块点** |

改已有文章的默认流程（实测比屏幕识别快一个数量级，且不会点错）：

```bash
python "$SKILL/scripts/xiumi_cli.py" auth-check                # 先确认登录态，只读
python "$SKILL/scripts/xiumi_cli.py" list                      # 找到 show_id
python "$SKILL/scripts/xiumi_cli.py" check  <id>               # 先体检：截断/粘连/超长段
python "$SKILL/scripts/xiumi_cli.py" pull   <id> backup.json   # 完整文档及身份、版本基线
python "$SKILL/scripts/xiumi_cli.py" text   <id>               # 导出 text-<id>.md，保留其基线头
python "$SKILL/scripts/xiumi_cli.py" edit   <id> edits.json    # 核验 text-<id>.md 后写回简单文字块
python "$SKILL/scripts/xiumi_cli.py" check  <id>               # 复查
```

`edit` 必须使用实际做改稿决策时的 `text` 导出文件；若自定义文件名，添加 `--baseline 文件.md`。
导出后图文、文本块、版本变化或缺失基线均拒写，不能强推旧块号。复杂富文本（含样式、链接、图片等）
只允许无变化操作，否则切换浏览器，不压平格式。保存还要验证业务成功；失败时用唯一的
`unsaved-<id>-*.json` 保存尝试修改的文档，先只读核对服务器是否已改变，再选择恢复。
`push` 默认验证备份身份与原始版本；旧裸 JSON 或过期备份只能在用户本人核对当前稿件、明确接受整篇覆盖后使用 `push --force <id> <file>`。
即使强制恢复也不能覆盖身份不符的新版备份或最后读取后发生的变化。

几个容易踩的点（都已在脚本里处理，出问题时按这些方向排查）：

- **emoji / 生僻字**：秀米的 `encodedData` 用 LZString，而 JS 按 UTF-16 code unit 迭代。Python 若按码点迭代，
  😀（U+1F600）会被 `put_value(…, 16)` 截成 U+F600，写回去就毁了。`lzstring.py` 里 `to_code_units()`
  先把字符串拆成 UTF-16 单元，`selftest` 有 4 条 emoji 用例守着这条线。
- **报错全乱码**：Windows 控制台默认 GBK，脚本已把 stdout **和 stderr** 都设成 UTF-8。自己写新脚本时别只改 stdout。
- **段落末尾多出 `\ufeff`**：从 Word/网页粘进秀米的正文常带零宽字符，会让「末尾标点检查」误报截断。
  `html_to_plain()` 会把 `\ufeff \u200b \u200c \u200d \u2060 \u00ad` 一起剥掉。
- **edits.json 格式**：必须是 `{"块号": "新文字"}` 的对象。写成 `[{"i":0,"t":"…"}]` 会被明确拒绝，
  不会静默当成「块号不合法」。中文引号 “ ” 和尾逗号也会被单独指出来。

**新增小节、换图、调分栏、设封面及复杂富文本修改**接口做不了，只有这些才回落到界面操作。运行 `python "$SKILL/scripts/xiumi_browser.py image`（可换成 section / columns / cover）可生成对应浏览器操作计划；加 `--open` 只打开秀米首页。它不登录、不点击、不保存稿件，实际页面操作须依照 references/browser-assist.md 和当前可见界面核对。要另存一篇用
`xiumi_cli.py new <模板id> "标题" ["摘要"]`（顶层 `title` 参数会被服务端忽略，必须写进文档）。

从零写一篇的四个选项：

- **A 秀米原生（最稳）**：照 layout-blueprint 当施工图，在秀米里搭：`布局 → 基础布局 / 左右图文`、`图片 → 单图 / 双图`、`组件 → 分割线 / 二维码 / 引导关注`。适合长期维护、要模板库风格的号。
- **B 复制粘贴（最快）**：浏览器打开 `article-paste.html` → 全选复制 → 公众号后台粘贴 → 再插图。本地图片地址微信抓不到，所以用占位版。
- **C 导入 HTML 代码（保留我们的版式，需 VIP）**：`更多 → 导入HTML代码` → 贴片段 → 右侧预览无损 → 导入。实测 LV.1 账号点导入无反应，没会员走 B。
- **D 同步到公众号**：`授权设置 → 点击开始微信公众授权`，**必须公众号管理员本人扫码**，运营者只能把二维码截图发管理员。
- **兜底**：都不通就 `更多 → 生成长图`，发图片版。

### Step 7 质检（必须做，输出结论）

`check_article.py` 自动查：标题/摘要字数、正文外链、禁用标签、图片路径是否存在、段落超长、全角空格、敏感词、emoji 数量。
`theme: dept` 时**额外逐条核对部门规范**：16 号字 / 1.8 行距 / 1 字距 / 段距 8 / 边距 10–20 / 首行缩进 / 正文纯黑 / 两端对齐 / 文字色 ≤3 种 / 图注 14 号。不合规直接报 warn，改完再跑一次。
字数统计会**跳过代码块内容**（那不算正文），表格只算单元格里的文字、不把 `|` 和分隔行算进去。

离线 HTML 工具：将 `$SKILL/assets/offline/xiumi-preflight.html` 在本地浏览器打开，对导出的 HTML 检查部分部门正文规则；需要改前/改后对照时打开 `$SKILL/assets/offline/xiumi-compare.html`，导入两份 HTML 比较文字、格式、图片与段落变化。这些是预览工具，不访问秀米也不上传稿件；不替代完整 Python 质检。不要把这些工具页面本身粘进公众号，只导入脚本生成的文章 HTML。

人工项（逐条给结论，不要写「看起来没问题」）：

1. 封面在 2.35:1 裁切后主标题是否还在安全区
2. 首屏是否有「标题 + 一句价值 + 一张图」
3. 摘要脱离标题能否独立成立
4. 每屏是否至少一个视觉锚点（小标题/图/引用/卡片）
5. 手机预览三处断行是否难看（长英文、长数字、括号换行）
6. 引导（二维码/往期/关注）是否有效、是否过期

不合格就回去改，不要交付「差不多」。

## 铁律：微信兼容

- 只用**内联 style**；不要 `<style>` 标签、class、id、CSS 变量、`:hover`、`@media`（会被剥离）。
- 不要 `<script>`、`<iframe>`、`<video>`、外链字体、`position:fixed`。
- 不要 grid、flex + gap、负 margin（部分 Android WebView 会错位）。分栏用 `<table role="presentation">` 或 inline-block + 定宽。
- 图片块级用 `style="width:100%;display:block;"`，段落内的图用 `width:100%;vertical-align:middle;`，不要写死 px 宽。
- 列表不要用 `<ul>/<li>`（符号会被吃），用带符号的 `<section>/<p>`。
- **表格**保留（`<table>` 是双栏/对照最稳的实现），但只用内联 style：`border-collapse:collapse` +
  每格 `border`，不要 `class`、不要 `colspan` 之外的合并技巧；外层包一层 `overflow-x:auto` 防宽表溢出。
- **代码块**用 `<pre>` + 等宽字体 + 浅底；内容必须整体转义，否则代码里的 `<div>` 会被当标签吞掉。
- 颜色写 hex；阴影只用 `box-shadow:0 2px 8px rgba(0,0,0,.06)`。
- 浅底卡片要给**不透明**背景色，透明底在深色模式下会反色错乱。

## 文件索引

- `references/copywriting.md` — 标题公式、摘要、开头钩子、5 种正文骨架、金句、结尾
- `references/dept-spec.md` — **默认排版规范**：部门《推文排版格式要求》逐条落地对照
- `references/layout-blueprint.md` — 设计 token、各主题、12 个区块规格（含秀米对应组件）
- `references/xiumi-backend.md` — **改已有文章用这个**：接口读写、保存载荷、备份恢复
- `references/xiumi-workflow.md` — 秀米界面操作、四种落地路线、常见坑
- `references/wechat-spec.md` — 平台限制与合规
- `references/image-brief.md` — 配图决策、尺寸、prompt 模板、版权
- `assets/themes.json` — 主题 token（脚本读取）；`dept` 是部门规范，默认用它
- `assets/template.html` — 双栏/二维码/分割线等手拼片段参考
- `assets/sample-article.md` — 可直接跑的示例输入（常规稿）
- `assets/sample-richtext.md` — 表格 / 代码块 / 行内标记各用一遍，验证渲染用
- `assets/images/` — 示例图（已按 900×383 / 1080×608 预裁好）
- `scripts/build_wechat.py` — md → 微信兼容 HTML
- `scripts/check_article.py` — 出稿前质检（本地 md/html）
- `scripts/prep_images.py` — 封面/正文图裁切压缩
- `scripts/xiumi_cli.py` — **秀米接口命令行**（list/text/edit/check/pull/push）
- `scripts/xiumi_io.py` — 秀米接口内核（Paper 类、wrapData、LZString 载荷）
- `scripts/lzstring.py` — LZString 压缩（秀米 encodedData 要用，已与浏览器对拍）

## 反模式

- 不要用「赋能/闭环/抓手/底层逻辑/颗粒度」，除非用户就要这种行话。
- 不要三个排比句堆成金句；一篇最多一个金句块。
- 不要每段加 emoji，全篇 ≤ 3 个。
- 不要交付「标题和正文气质不匹配」的组合（如标题党 + 学术正文）。
- 不要在没读 references 的情况下凭感觉排版——tokens 和区块规格都在里面。
- 不要把 `article.md` 直接丢进秀米「导入 Markdown」：实测整篇会变成一个纯文本块，`#`、`**`、`:::` 全变字面量。要进秀米就用导出的 HTML。
- **改已有文章不要用屏幕识别逐块点文字**：接口一次能改完，屏幕点会点错、撤销是 LIFO 会连带回滚已改好的段落，而且秀米会自动保存，错了就落库。
- **动秀米结构前先 `pull` 备份**：文档是纯 JSON，一份备份就是完整还原点，成本几乎为零。
- 不要用 `.tn-cell` 整块做选择范围：一个 cell 里常有多段，整块替换会把兄弟段落一起覆盖掉。
