"""秀米图文的后端读写命令行。

    python scripts/xiumi_cli.py login              配置 cookie 与 uid
    python scripts/xiumi_cli.py auth-check         只读验证会话是否有效
    python scripts/xiumi_cli.py list               列出账号里的图文
    python scripts/xiumi_cli.py text   <id> [out]  导出文字块清单（改稿先看这个）
    python scripts/xiumi_cli.py pull   <id> [out]  下载完整文档 JSON
    python scripts/xiumi_cli.py push   <id> <doc>  写回整份文档
    python scripts/xiumi_cli.py edit   <id> <json> 按「块号 → 新文字」批量改并保存
    python scripts/xiumi_cli.py check  <id>        只读校验：字数、重复、截断
    python scripts/xiumi_cli.py meta   <id>        标题/摘要/封面/保存时间
    python scripts/xiumi_cli.py set-title <id> "…"
    python scripts/xiumi_cli.py set-desc  <id> "…"
    python scripts/xiumi_cli.py new    <模板id> "标题" ["摘要"]   以现有图文为模板另存一篇
    python scripts/xiumi_cli.py delete <id>        删除图文（谨慎）
    python scripts/xiumi_cli.py selftest           压缩算法与浏览器实现对拍

`edit` 是主入口。edits.json 形如：

    { "21": "闭幕式", "32": "▲……第十一次……" }

值是纯文本；段首缩进与段落 HTML 自动沿用原文样式。
**空行 = 拆段**（写成 `<p>…</p><p>…</p>`），**单换行 = 段内 `<br>`**：

    { "34": "第一段……\n\n第二段……" }

`edit` 的行为保证：
  · 块号先全量校验，有一个越界就整体拒绝，不会改一半；
  · 保存前比对服务端 saved_at，别人改过就拒绝（`--force` 强行覆盖）；
  · 保存失败时把改好的文档落盘成 unsaved-<id>-<时间戳>.json，可用 push 救回。
"""

from __future__ import annotations

import json
from getpass import getpass
import warnings
from getpass import GetPassWarning
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from xiumi_io import Paper, request, save_config  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


# ------------------------------------------------------------------ login

def cmd_login(_args):
    print("秀米登录后的 cookie 拿法（二选一）：")
    print("  A) F12 → Network → 任一 xiumi.us 请求 → Request Headers → 复制 Cookie 整行")
    print("  B) 用 CDP 导出已登录浏览器的 httpOnly cookie（见 references/xiumi-workflow.md）")
    # 不回显 Cookie；无法关闭回显时失败，不降级到 input。
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            cookie = getpass("\n粘贴 cookie（不回显）：").strip()
    except GetPassWarning:
        raise SystemExit("当前终端无法隐藏凭据，请在本地交互终端重新执行 login。") from None
    if not cookie:
        raise SystemExit("cookie 为空")

    uid = input("账号 uid（可留空，之后再填）：").strip()
    _check_auth({"cookie": cookie, "uid": uid})
    p = save_config(cookie, uid)
    print(f"连接正常，已写入 {p}")
    print("凭据仍为本地 JSON，请不要提交、分享或上传；Windows 由文件夹 ACL 控制访问权限。")
    if not uid:
        print("提示：没有 uid 仍可读取，但编辑前需补齐 uid。")


def _check_auth(credentials=None):
    r = request("/api/shows/by/untag?show_type=paper&limit=1&page=0",
                credentials=credentials)
    if not isinstance(r, dict) or not isinstance(r.get("data"), list):
        raise SystemExit("无法验证登录状态：API 未返回预期列表。请检查登录状态并运行 login。")


def cmd_auth_check(_args):
    _check_auth()
    print("秀米登录状态正常（只读验证，未修改稿件）。")


# ------------------------------------------------------------------ 读取

def cmd_list(_args):
    r = request("/api/shows/by/untag?show_type=paper&limit=100&page=0&sort_by=created")
    rows = r.get("data", [])
    if not rows:
        print("（没有图文）")
        return
    for p in rows:
        print(f"{p['show_id']}  {p.get('saved_at', '')[:19]}  {p.get('title', '')}")


def cmd_meta(args):
    m = Paper(args[0]).meta()
    keys = ("show_id", "title", "desc", "cover", "saved_at", "show_data_path")
    print(json.dumps({k: m.get(k) for k in keys}, ensure_ascii=False, indent=1))


def cmd_text(args):
    p = Paper(args[0])
    rows = p.texts(p.load())
    out = Path(args[1]) if len(args) > 1 else Path(f"text-{args[0]}.md")
    out.write_text("\n".join(str(t) for t in rows) + "\n", encoding="utf-8")
    print(f"{len(rows)} 个文字块 → {out}")


def cmd_pull(args):
    p = Paper(args[0])
    doc = p.load()
    out = Path(args[1]) if len(args) > 1 else Path(f"doc-{args[0]}.json")
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已保存 {out}")


# ------------------------------------------------------------------ 写入

def cmd_push(args):
    doc = json.loads(Path(args[1]).read_text(encoding="utf-8"))
    r = Paper(args[0]).save(doc)
    print(f"code={r.get('code')} message={r.get('message')}")


def cmd_edit(args):
    show_id, edits_file = args[0], args[1]
    force = "--force" in args
    src = Path(edits_file)
    if not src.exists():
        raise SystemExit(
            f"找不到 edits 文件：{edits_file}\n"
            "edits 是一个 JSON 文件，形如 {\"21\": \"新文字\"}。"
        )
    try:
        edits = json.loads(src.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(
            f"{edits_file} 不是合法 JSON：{exc}\n"
            "常见原因：中文引号“”当成了 JSON 引号、末尾多了逗号、用了单引号。"
        ) from None
    if not isinstance(edits, dict):
        _hint = (
            "edits 必须是一个「块号 → 新文字」的对象，不是列表。例如：\n"
            '    { "21": "闭幕式", "32": "▲……第十一次……" }\n'
            "要一次改多篇或想带说明，请把说明放进文字里，键只能是块号。"
        )
        if isinstance(edits, list):
            _hint += (
                "\n你给的是列表。如果每项形如 {\"i\": 0, \"t\": \"…\"}，改成："
                '\n    { "0": "…" }'
            )
        raise SystemExit(_hint)
    for k, v in edits.items():
        if not isinstance(v, str):
            raise SystemExit(
                f"块 {k} 的新文字必须是字符串，给的是 {type(v).__name__}。"
            )
    p = Paper(show_id, force=force)
    doc = p.load()
    total = len(p.texts(doc))

    # 先全部校验一遍块号，避免改到一半才炸
    bad = [k for k in edits if not str(k).isdigit() or not 0 <= int(k) < total]
    if bad:
        raise SystemExit(
            f"这些块号不合法：{', '.join(map(str, bad))}（这篇是 0–{total - 1}）\n"
            f"先跑 `xiumi_cli.py text {show_id}` 看看实际块号。"
        )

    plan = []
    for key, new_text in edits.items():
        idx = int(key)
        old = p.set_text(doc, idx, new_text)
        plan.append((idx, old, new_text))

    try:
        r = p.save(doc)
    except SystemExit:
        # 保存被拒时，把改好的整份文档落盘，别让用户的编辑白做
        rescue = Path(f"unsaved-{show_id}-{int(time.time())}.json")
        rescue.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        print(f"\n编辑没有丢失，已存到 {rescue}")
        print(f"处理完冲突后可以：xiumi_cli.py push {show_id} {rescue}")
        raise

    code = r.get("code")
    print(f"保存 code={code} message={r.get('message')}\n")
    for idx, old, new in plan:
        print(f"[{idx:02d}] 旧 {old[:50]}{'…' if len(old) > 50 else ''}")
        print(f"      新 {new[:50]}{'…' if len(new) > 50 else ''}")
    print(f"\n共改 {len(plan)} 块（文档原有 {total} 块）")


def cmd_set_title(args):
    r = Paper(args[0]).save_meta(title=args[1])
    print(f"code={r.get('code')} message={r.get('message')}")


def cmd_set_desc(args):
    r = Paper(args[0]).save_meta(desc=args[1])
    print(f"code={r.get('code')} message={r.get('message')}")


def cmd_delete(args):
    r = Paper(args[0]).delete()
    print(f"code={r.get('code')} message={r.get('message')}")


# ------------------------------------------------------------------ 检查

# 只报「几乎肯定是错的」问题，不猜。标题、PART 标签、图注本来就不以句号结尾，
# 「学生会委员会委员」这种正常词组也不能当成重复词——误报会让整个检查失去意义。
_TAIL_OK = "。！？…”』）】!?.：:；;、，,]】"


def cmd_check(args):
    p = Paper(args[0])
    doc = p.load()
    rows = p.texts(doc)
    title = (doc.get("title") or "").strip()
    filled = [t for t in rows if t.plain]
    problems = []

    for t in filled:
        s = t.plain
        is_caption = s.lstrip().startswith("▲")
        # 一个文字块里可以有多个 <p>（真·多段），html_to_plain 用空行分隔。
        # 所有长度/标点检查都必须按「段」而不是按「块」来算，否则
        # 拆好的段会被当成一整块继续报超长。
        paras = [p.strip() for p in s.split("\n\n") if p.strip()]
        for para in paras:
            lines = [ln for ln in para.split("\n") if ln.strip()]
            # 1) 段落被截断：正文长到该有句号了却没有收尾标点。
            #    图注（▲ 开头）、标题、小标题、PART 标签本来就不带句号。
            #    正文段落的特征是「够长 + 中间有逗号」，用这个把标题类块排除掉。
            looks_like_body = len(para) >= 20 and "，" in para and para != title
            if (
                not is_caption
                and looks_like_body
                and len(lines) == 1
                and para[-1] not in _TAIL_OK
            ):
                problems.append((t.index, f"段落没有收尾标点，疑似被截断：…{para[-18:]}"))
            # 2) 同一行内整句重复（≥8 字片段重复出现）
            n = 8
            for ln in lines:
                dup = next(
                    (ln[i : i + n] for i in range(max(0, len(ln) - n) + 1) if ln.find(ln[i : i + n], i + n) != -1),
                    None,
                )
                if dup:
                    problems.append((t.index, f"同一行里重复出现「{dup}」，疑似标题与正文粘连"))
                    break
            # 3) 段落过长：677px 手机宽一行约 17–19 字，200 字≈11 行，该拆了
            if len(para) > 200:
                problems.append((t.index, f"段落 {len(para)} 字（约 {round(len(para) / 18)} 行），手机上会成一整块，建议拆"))
            # 4) 半角标点混排（中文稿里应当用全角）
            if re.search(r"[\u4e00-\u9fa5][,;:!?]", para):
                problems.append((t.index, "中文后跟半角标点"))

    print(f"{len(rows)} 个文字块，{len(filled)} 个有内容，{len(rows) - len(filled)} 个空块")
    print(f"正文合计 {sum(len(t.plain) for t in filled)} 字（含标题与图注）")
    if problems:
        print(f"\n{len(problems)} 处需要看一眼：")
        for idx, msg in problems:
            print(f"  [{idx:02d}] {msg}")
    else:
        print("\n没发现明显问题")


# ------------------------------------------------------------------ 自检

def cmd_selftest(_args):
    from lzstring import compress_to_base64

    cases = [
        "a",
        "ab",
        "hello world",
        "中文测试",
        "x" * 1000,
        # emoji / 生僻字：JS 按 UTF-16 code unit 迭代，😀 是两个单元。
        # 这组用例抓的是 put_value(ord(c), 16) 把 0x1F600 截成 0xF600 的老 bug。
        "\U0001F600",
        "a\U0001F600b",
        "emoji \U0001F600 与中文混排。",
        "\U0001F600\U0001F601\U0001F602 连排",
    ]
    # 基准值来自浏览器里的 LZString.compressToBase64（2026-12 取）。
    # 对不上说明压缩实现被改坏了，秀米会解不出来。
    expect = [
        "IZA=",
        "IYIyA===",
        "BYUwNmD2AEDukCcwBMg=",
        "rRynDTTStoq9FA==",
        "B418ZXTt/DFOS1b0c17Pd/wYUcSaWeRZVdTbXTEA",
        "rwbgA9o=",
        "IaXg3AB7BGQ=",
        "KYWw9gVglgBIvBuAA9mg4OULRyhw00O+2gk40EAMQ===",
        "rwbgA96QD3kID2AJD34wScZA",
    ]
    ok = 0
    for s, want in zip(cases, expect):
        if compress_to_base64(s) == want:
            ok += 1
        else:
            print(f"  不符：len={len(s)} 期望 {want} 实得 {compress_to_base64(s)}")
    print(f"压缩自检：{ok}/{len(cases)} 通过")
    if ok < len(cases):
        raise SystemExit(1)


def cmd_new(args):
    """以现有图文为模板新建一篇：new <模板id> "标题" ["摘要"]"""
    from xiumi_io import create_from

    sid = create_from(int(args[0]), args[1], args[2] if len(args) > 2 else "")
    print(f"已新建：{sid}\n用 `xiumi_cli.py text {sid}` 看内容，`list` 确认")


COMMANDS = {
    "login": cmd_login,
    "auth-check": cmd_auth_check,
    "list": cmd_list,
    "meta": cmd_meta,
    "text": cmd_text,
    "pull": cmd_pull,
    "push": cmd_push,
    "edit": cmd_edit,
    "set-title": cmd_set_title,
    "set-desc": cmd_set_desc,
    "new": cmd_new,
    "delete": cmd_delete,
    "check": cmd_check,
    "selftest": cmd_selftest,
}


# 每个命令的参数个数与用法。少了参数就给人话提示，别抛 IndexError。
SPEC: dict[str, tuple[int, int | None, str]] = {
    # 命令: (最少参数, 最多参数, 用法)
    "login": (0, 0, "login"),
    "auth-check": (0, 0, "auth-check"),
    "list": (0, 0, "list"),
    "meta": (1, 1, "meta <id>"),
    "text": (1, 2, "text <id> [输出文件]"),
    "pull": (1, 2, "pull <id> [输出文件]"),
    "push": (2, 2, "push <id> <文档.json>"),
    "edit": (2, 2, "edit <id> <edits.json>"),
    "set-title": (2, 2, 'set-title <id> "新标题"'),
    "set-desc": (2, 2, 'set-desc <id> "新摘要"'),
    "new": (1, 3, 'new <模板id> ["标题"] ["摘要"]'),
    "delete": (1, 1, "delete <id>"),
    "check": (1, 1, "check <id>"),
    "selftest": (0, 0, "selftest"),
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        raise SystemExit(1)
    name = sys.argv[1]
    args = sys.argv[2:]
    lo, hi, usage = SPEC[name]
    # --force 之类的开关不算位置参数
    pos = [a for a in args if a != "--force"]
    if len(pos) < lo or (hi is not None and len(pos) > hi):
        raise SystemExit(f"参数不对。用法：xiumi_cli.py {usage}")
    COMMANDS[name](args)


if __name__ == "__main__":
    main()
