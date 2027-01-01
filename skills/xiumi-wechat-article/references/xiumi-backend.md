# 秀米后端读写（改文字用这个，不要屏幕识别）

> **结论先行**：改文字、改标题摘要，走接口。只有**排版结构和图片**才需要开浏览器点。
> 屏幕识别逐块点文字的效率是接口的十分之一，而且会点错、会撤销连带回滚。

全部结论来自 2026-11 在真实账号（LV.1）上的实测，含失败路径。

## 1 为什么能这么做

秀米的图文文档就是一份**明文 JSON**，不存在私有二进制格式：

```
GET /api/shows/<show_id>/data/editing?path=<urlencode(show_data_path)>&origin_tag=xiumi_us_443
```

直接返回完整文档（约 270KB），结构：

```json
{
  "version": "2.0",
  "title": "标题", "desc": "摘要", "cover": "封面地址",
  "cubes": [{ "pages": [{ "layers": [{ "comps": { "items": [...] } }] }] }]
}
```

正文文字块长这样，递归遍历 `{"type":"text"}` 就能拿到全部段落：

```json
{ "_comp": { "tplId": "paper-cp:header/1-txt-normal" },
  "txt1": { "type": "text", "text": "<p>&nbsp; &nbsp; 段落正文…</p>" } }
```

**所以「改文字」= 改这个 JSON 里 text 字段，再 PUT 回去。** 组件外部结构保持不变，但 text HTML 也可能含样式、链接、图片；只有无属性的简单段落允许改写，复杂富文本去浏览器。

## 2 保存载荷（这是唯一有坑的地方）

```http
PUT /api/shows/<show_id>
{ "format": "...", "encodedData": "...", "signature": "...",
  "lastSavedAt": "...", "savingToken": "..." }
```

| 字段 | 怎么来 | 错了会怎样 |
|---|---|---|
| `format` | 固定 `c444c492de13eb854a687b3361bef8c4` | 解不出来 |
| `encodedData` | **`LZString.compressToBase64(JSON.stringify(文档))`** | 解不出来 |
| `signature` | `md5([now, uid, rnd].join("$$"))` | `-10 DataRejected` |
| `lastSavedAt` | **必须等于** `/api/shows/<id>` 返回的当前 `saved_at` | `-255 ShowSavedTimeNotMatch` |
| `savingToken` | 任意等长 md5 串（服务端只当并发标记） | 缺了也能存，但补上更稳 |

`encodedData` 之前的 `desc_appendix_1/2/3` 是防伪字段，算法是：

```
now = Date.now().toString()
rnd = Math.round(1e6 * Math.random()).toString()
a1  = md5([rnd, uid, now].join("$$"))        // 注意顺序：rnd 在前
a2  = md5([now, uid, rnd].join("$$"))
doc.desc_appendix_1 = now.slice(0,8) + a1.slice(8)
doc.desc_appendix_2 = a1.slice(0,8) + now.slice(8)
doc.desc_appendix_3 = rnd
encodedData = compressToBase64(JSON.stringify(doc))
signature   = a2
```

`uid` 是账号的 `unique_uid`，浏览器控制台里取：

```js
angular.element(document.body).injector()
  .get('authManager').authStatus().userInfo.unique_uid
```

> 注意 provider 名是 **`authManager`**，写成 `authStatus` 会报 `Unknown provider: authStatusProvider`。

## 3 两个必须知道的副作用

1. **写回后 `show_data_path` 会变**（换成新的时间戳文件名）。
   再读必须重新 `GET /api/shows/<id>` 拿新 path，拿旧 path 会 `-2 Failed_InvalidParam`。
2. **`saved_at` 会随每次保存更新**，所以连续改两次要每次都重新取，不能缓存。

## 4 用内置脚本

先按 SKILL.md Step 5 确认宿主返回的技能资源根目录，并设置变量 `$SKILL`。不要在任意工作目录中假设 scripts 文件夹存在。

```bash
# 一次性配置（cookie + uid）
python "$SKILL/scripts/xiumi_cli.py" login

# 仅检查登录态（不修改图文）
python "$SKILL/scripts/xiumi_cli.py" auth-check

# 看有哪些图文（自动从 0 页读到空页，可指定单页）
python "$SKILL/scripts/xiumi_cli.py" list
python "$SKILL/scripts/xiumi_cli.py" list --page 1 --page-size 100

# 本地迁移既有凭据；不联网
python "$SKILL/scripts/xiumi_cli.py" auth-migrate

# 导出文字块清单及身份/版本/内容指纹（改稿必须从这里开始）
python "$SKILL/scripts/xiumi_cli.py" text 734920835

# 只读体检：截断、粘连、超长段、半角标点
python "$SKILL/scripts/xiumi_cli.py" check 734920835

# 批量改（保留原 text-734920835.md 文件；把「块号 → 新文字」写成 json）
python "$SKILL/scripts/xiumi_cli.py" edit 734920835 edits.json

# 另存一篇（标题要写在文档里才生效，见下方注意）
python "$SKILL/scripts/xiumi_cli.py" new 734920835 "新推文标题" "摘要"
```

> **新建图文的坑**：`POST /api/shows/v5/paper` 会**忽略**请求体顶层的 `title`/`desc`，
> 真正生效的是文档 JSON 里的同名字段。所以 `new` 命令是先把标题写进 doc 再提交；
> 自己手搓 POST 的话，标题会变成模板稿的旧标题。

`edits.json`：

```json
{
  "21": "闭幕式",
  "32": "▲昆明理工大学化学工程学院第十一次学生代表大会合影留念"
}
```

值是**纯文本**：仅无属性的简单段落可改，保留一致的段首缩进；复杂富文本改用浏览器。没有文字变化时完全保留原 HTML，整个编辑无变化时不发送 PUT。段内换行写成 `\n`，会转成 `<br>`。
**空行 = 拆段**（生成新的 `<p>`），这是拆超长段最省事的做法，不需要新增块、也不需要开浏览器：

```json
{ "34": "第一段……\n\n第二段……" }
```

> 必须保留编辑决策所依据的 text 导出文件（默认 text-734920835.md），自定义导出文件时加 `edit --baseline 文件.md 734920835 edits.json`。如果图文身份、保存时间、数据路径、全文或块指纹发生变化，重新导出并重新核对要修改的块；不得强推旧块号。
> 格式不对会被明确拒绝：传列表 `[{"i":0,"t":"…"}]` 会提示改成 `{"0":"…"}`；
> 中文引号 “ ”、尾逗号也会被 `json.JSONDecodeError` 的位置信息指出来。

`login` 需要的 cookie 是 **httpOnly 的 `sid`**，`document.cookie` 里拿不到。取法：

- 浏览器 F12 → Network → 任一 xiumi.us 请求 → Request Headers → 整行 Cookie
- 或由用户在本地已登录且同源的浏览器获取（详见 `xiumi-workflow.md` 第 8 节）；不要在聊天或 Agent 日志里输出 Cookie。

凭据默认在 `~/.dsh/xiumi.json`（或 `$XIUMI_CONFIG`）。Windows 新写入采用当前用户 DPAPI 加密，不可用时拒绝写入、不降级为明文；macOS / Linux 使用当前用户所有、权限 0600 的本地 JSON（未加密）。
旧明文文件仍可读取；用户本地运行 `auth-migrate` 可升级格式，旧脚本目录的文件会保留，确认 `auth-check` 成功后再由用户自行清理。Windows 加密凭据不可直接复制给其他用户、设备或旧版插件；降级请重新登录。

> 这是登录态，**不要提交进 git、不要贴进对话**。仅在本地交互终端用 `login` 输入凭据。
> `sid` 过期时使用 `auth-check` 验证后重新登录。读取列表不能验证 uid 是否正确，不会自动写入稿件。
> 分页只列出该 API 的图文范围（by/untag）；列表变化可能造成重复，脚本会报错，不会假装已读完。
> 默认最多请求 100 页（包含结束空页），可提高 `--max-pages` 到 1000 或使用 `--page N` 单页查询。

## 5 什么时候还得开浏览器

接口只能改**已有**文字块。下面这些做不了，要切到 `xiumi-workflow.md` 的界面操作：

| 需求 | 为什么接口做不了 | 怎么做 |
|---|---|---|
| 新增一个小节（PART 标签 + 橙色标题 + 图片组） | 要复制模板组件，手拼 HTML 还原不了 | 界面里选块 → `收藏` → `图文收藏` 取用插入 |
| 插入/替换图片 | 图片要先上传到秀米图库拿资源 ID | `我的图库` 上传 → `图片 → 单图` |
| 调整分栏、间距、模板样式 | 这些是组件属性，不在 text 字段 | 界面点组件改 |
| 设置封面 | 封面是独立资源 | 首块左侧图 |

**拆段不需要开浏览器。** 一个 text 节点的值可以同时装多个 `<p>`，每个 `<p>` 渲染成一个独立段落：

```html
<p>&nbsp; &nbsp; 第一段…</p><p>&nbsp; &nbsp; 第二段…</p>
```

纯文本接口用空行表示段落边界、单换行表示段内 `<br>`，`html_to_plain` 与 `plain_to_html`
互为逆运算。所以 `edits.json` 里这样写就是拆成两段：

```json
{ "34": "第一段内容……\n\n第二段内容……" }
```

**推荐的混合流程**：接口读全文 → 整理文字 → 接口批量写回 → 需要动结构时再开浏览器 → 最后再 `check` 一遍确认文字没被界面操作破坏。

## 6 曾经踩过的坑（别重走）

| 做法 | 结果 |
|---|---|
| 直接改 DOM 文本再 dispatch `input` | 不落库，刷新就还原——秀米存的是 Angular model，不是 DOM |
| 用 `.tn-cell` 整块做 select-all 替换 | 一个 cell 里可能有 3–4 段，**整块被覆盖，兄弟段落全丢** |
| 依赖「撤销」回滚 | 撤销是 LIFO，会连带把之前改好的段落一起退回，造成新旧混合态 |
| 复制块时按 Ctrl+V | 剪贴板里若是截图，会把图片贴进正文，把模板组件劈成两半 |
| 手搓 `encodedData` 不校验 | 与浏览器实现差一个 bit 就 `DataRejected`，且没有可读错误 |
| 把文字直接拼进 `<p>` 不过滤 | 正文里的 `<` `>` 会被当成标签吃掉，`若 a<b 且 c>d` 保存后变成 `若 ad` |
| 读、改、写之间隔太久 | 别人（或另一个标签页）中途保存，你的整份文档会**静默覆盖**对方改动 |
| LZString 按码点压缩 | 😀（U+1F600）被 `put_value(code, 16)` 截成 U+F600，写回去 emoji 变方块字。JS 是按 UTF-16 code unit 迭代的（2026-12 实测） |
| 只把 stdout 设成 UTF-8 | Windows 控制台 stderr 仍是 GBK，所有报错变成乱码，等于没法排查 |
| 段落末尾带 `\ufeff` | 从 Word/网页粘来的正文常有零宽字符，末尾标点检查会误报「截断」 |

第三个坑最贵：秀米**自动保存**，损坏会立即落库，刷新不回滚。所以破坏性操作前先 `pull` 一份 JSON 备份。

早期实测补上的转义、并发保护仍保留；1.8.6 额外校验原始导出基线、最后读取后的 saved_at 和数据路径；HTTP 200 不等于业务成功，写入必须有明确成功状态。拒绝或异常时 CLI 非零退出，尽可能保存唯一的 `unsaved-*.json`，先检查远端是否已写入，不盲目重试。`lzstring.py` 的 `to_code_units()` 把字符串拆成 UTF-16 单元，`selftest` 有 emoji 用例守着；`xiumi_cli.py` 把 stdout 与 stderr 都设成 UTF-8；`html_to_plain()` 会剥掉 `\ufeff \u200b \u200c \u200d \u2060 \u00ad`。

## 7 兜底：全量备份与恢复

```bash
python "$SKILL/scripts/xiumi_cli.py" pull 734920835 backup.json   # 改之前存一份
python "$SKILL/scripts/xiumi_cli.py" push 734920835 backup.json   # 仅在版本仍匹配时恢复
# 若本人确认旧备份内容、目标图文及远端最新变化，明确接受覆盖后：
python "$SKILL/scripts/xiumi_cli.py" push --force 734920835 backup.json
```

1.8.6 的备份 JSON 结构为 `{"format":"xiumi-backup-v1","baseline":{...},"document":{...}}`；完整原稿保存在 document 内，含排版、图片与全部节点。基线含图文编号、原始版本和哈希；不包含 Cookie。旧裸 JSON 只有明确 `push --force` 才能使用，新版备份即使 force 也不能覆盖不同图文/账号。不得将备份、文字导出或恢复文件放在项目仓库、上传或分享。**动结构之前一定先 pull。**
