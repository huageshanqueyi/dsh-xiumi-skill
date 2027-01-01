"""秀米图文的后端读写命令行。

    python scripts/xiumi_cli.py login              配置 cookie 与 uid
    python scripts/xiumi_cli.py auth-check         只读验证会话是否有效
    python scripts/xiumi_cli.py auth-migrate       本地迁移旧凭据（不联网）
    python scripts/xiumi_cli.py list [--page N]     分页列出账号里的图文
    python scripts/xiumi_cli.py text   <id> [out]  导出文字块清单（改稿先看这个）
    python scripts/xiumi_cli.py pull   <id> [out]  下载完整文档 JSON
    python scripts/xiumi_cli.py push   <id> <doc> [--force]  校验基线后写回整份文档
    python scripts/xiumi_cli.py edit   <id> <json> [--baseline text.md]  按基线内块号编辑
    python scripts/xiumi_cli.py check  <id>        只读校验：字数、重复、截断
    python scripts/xiumi_cli.py meta   <id>        标题/摘要/封面/保存时间
    python scripts/xiumi_cli.py set-title <id> "…"
    python scripts/xiumi_cli.py set-desc  <id> "…"
    python scripts/xiumi_cli.py new    <模板id> "标题" ["摘要"]   以现有图文为模板另存一篇
    python scripts/xiumi_cli.py delete <id>        删除图文（谨慎）
    python scripts/xiumi_cli.py selftest           压缩算法与浏览器实现对拍

`edit` 是主入口。edits.json 形如：

    { "21": "闭幕式", "32": "▲……第十一次……" }

值是纯文本；只改无样式的简单段落，富文本请在浏览器编辑。
**空行 = 拆段**（写成 `<p>…</p><p>…</p>`），**单换行 = 段内 `<br>`**：

    { "34": "第一段……\n\n第二段……" }

`edit` 的行为保证：
  · 块号先全量校验，有一个越界就整体拒绝，不会改一半；
  · 从 text 导出文件验证版本、全文和文字块摘要，拒绝过期块号；
  · 保存前再次比对 saved_at 和路径，拒绝最后读取后的并发修改；
  · 未确认保存成功时以非零退出，并创建唯一的受保护恢复文件；先检查远端状态。
"""

from __future__ import annotations

import argparse
import base64
import json
import os
from getpass import getpass
import warnings
from getpass import GetPassWarning
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from xiumi_io import Paper, request, save_config, migrate_config, response_valid, validate_document  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


# ------------------------------------------------------------------ login

def cmd_login(_args):
    print("秀米登录后的 Cookie 由账号本人在本地获取：")
    print("  F12 → Network → 确认主机为 xiumi.us 的请求 → Request Headers → 复制 Cookie 整行")
    print("  不要将 Cookie 粘贴到对话、工具参数或日志。")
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
    print("Windows 使用当前用户 DPAPI 加密；macOS / Linux 使用 0600 权限的本地 JSON。")
    print("不要提交、分享或上传凭据文件。")
    if not uid:
        print("提示：没有 uid 仍可读取，但编辑前需补齐 uid。")


def _list_response_valid(r):
    return response_valid(r) and isinstance(r.get("data"), list)


def _check_auth(credentials=None):
    r = request("/api/shows/by/untag?show_type=paper&limit=1&page=0",
                credentials=credentials)
    if (not _list_response_valid(r) or len(r["data"]) > 1
            or any(not isinstance(row, dict) or not _valid_show_id(row.get("show_id")) for row in r["data"])):
        raise SystemExit("无法验证登录状态：API 未返回预期列表。请检查登录状态并运行 login。")


def cmd_auth_check(_args):
    _check_auth()
    print("秀米登录状态正常（只读验证，未修改稿件）。")


def cmd_auth_migrate(_args):
    source, destination, migrated = migrate_config()
    if migrated:
        print(f"本地凭据迁移成功：{destination}（未联网）")
        if source.absolute() != destination.absolute():
            print(f"旧文件仍保留：{source}。确认 auth-check 成功后由用户自行清理。")
    else:
        print(f"凭据已采用当前平台支持的格式和权限：{destination}（未联网）")
    if os.name == "nt":
        print("凭据使用当前 Windows 用户 DPAPI 保护；旧版插件无法读取加密文件。")
    else:
        print("凭据使用 0600 文件权限；未加密。")


# ------------------------------------------------------------------ 读取

def _bounded_int(low, high):
    def parse(value):
        try:
            number = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"需要 {low} 至 {high} 的整数") from None
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"需要 {low} 至 {high} 的整数")
        return number
    return parse


def _valid_show_id(value) -> bool:
    return (type(value) in (int, str) and bool(re.fullmatch(r"[1-9][0-9]{0,39}", str(value))))


def _list_page(page: int, limit: int) -> list:
    r = request(f"/api/shows/by/untag?show_type=paper&limit={limit}&page={page}&sort_by=created")
    # Do not conflate an authentication/business error or a changed response
    # envelope with an empty account or an end-of-pagination marker.
    if not _list_response_valid(r):
        raise SystemExit(f"第 {page} 页未返回预期图文列表；未完成查询，请运行 auth-check 后重试。")
    if len(r["data"]) > limit:
        raise SystemExit(f"第 {page} 页返回数量超过请求限制；未完成查询，请尝试单页。")
    rows = []
    for row in r["data"]:
        if not isinstance(row, dict):
            raise SystemExit(f"第 {page} 页图文数据格式异常；未完成查询。")
        show_id = row.get("show_id")
        if not _valid_show_id(show_id):
            raise SystemExit(f"第 {page} 页缺少有效图文编号；未完成查询。")
        # Keep each record to one terminal line; the server owns this text.
        def display(value):
            if not isinstance(value, str):
                return ""
            return "".join(ch if ch.isprintable() else " " for ch in value)
        rows.append((str(show_id), display(row.get("saved_at"))[:19], display(row.get("title"))))
    return rows


def cmd_list(args):
    parser = argparse.ArgumentParser(prog="xiumi_cli.py list",
        description="默认从第 0 页读取至空页；可指定单页；只读，不修改稿件。")
    parser.add_argument("--page", type=_bounded_int(0, 1_000_000), help="只读取指定的 0 起始页")
    parser.add_argument("--page-size", type=_bounded_int(1, 100), default=100, help="每页 1–100 条（默认 100）")
    parser.add_argument("--max-pages", type=_bounded_int(1, 1000), help="自动分页上限（默认 100）")
    opt = parser.parse_args(args)
    if opt.page is not None and opt.max_pages is not None:
        parser.error("--page 和 --max-pages 不能同时使用")
    rows = []
    seen = set()
    for page in [opt.page] if opt.page is not None else range(opt.max_pages or 100):
        batch = _list_page(page, opt.page_size)
        if not batch:
            break
        # Duplicates can indicate a service ignoring the page or simultaneous
        # changes to the collection. Fail instead of silently omitting drafts.
        for row in batch:
            if row[0] in seen:
                raise SystemExit(f"第 {page} 页出现重复图文编号；列表可能已变化，未完成查询，请重试或指定 --page。")
            seen.add(row[0])
            rows.append(row)
    else:
        if opt.page is None:
            raise SystemExit("已达到自动分页上限但未读到空页；未完成查询，可提高 --max-pages 或指定 --page。")
    if not rows:
        print("（没有图文）")
        return
    for show_id, saved_at, title in rows:
        print(f"{show_id}  {saved_at}  {title}")


def cmd_meta(args):
    m = Paper(args[0]).meta()
    keys = ("show_id", "title", "desc", "cover", "saved_at", "show_data_path")
    print(json.dumps({k: m.get(k) for k in keys}, ensure_ascii=False, indent=1))


_BACKUP_FORMAT = "xiumi-backup-v1"
_TEXT_HEADER = "<!-- xiumi-text-snapshot-v1: "


def _private_write(out: Path, text: str) -> None:
    """Atomic replacement, no symlink-following, and POSIX mode 0600."""
    fd, tmp = tempfile.mkstemp(prefix=".xiumi-export-", dir=out.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
            if os.name != "nt":
                os.fchmod(file.fileno(), 0o600)
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp, out)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _backup(p: Paper, doc: dict) -> dict:
    return {"format": _BACKUP_FORMAT, "baseline": p.snapshot(), "document": doc}


def _json_text(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def _baseline_line(p: Paper) -> str:
    encoded = base64.b64encode(json.dumps(p.snapshot(), ensure_ascii=True).encode()).decode("ascii")
    return _TEXT_HEADER + encoded + " -->"


def _read_text_baseline(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as file:
            first = file.readline(8 * 1024 * 1024).rstrip("\r\n")
        if not first.startswith(_TEXT_HEADER) or not first.endswith(" -->"):
            raise ValueError
        result = json.loads(base64.b64decode(first[len(_TEXT_HEADER):-4], validate=True))
        if not isinstance(result, dict):
            raise ValueError
        return result
    except (OSError, ValueError, UnicodeError):
        raise SystemExit("缺少有效的 text 导出基线；请重新运行 text，并使用 --baseline 指定导出文件。") from None


def _unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    except (OSError, ValueError, UnicodeError):
        raise SystemExit("无法读取合法 JSON（含重复键时也会拒绝）；请核对本地文件。") from None


def cmd_text(args):
    p = Paper(args[0])
    doc = p.load()
    rows = p.texts(doc)
    out = Path(args[1]) if len(args) > 1 else Path(f"text-{p.show_id}.md")
    _private_write(out, _baseline_line(p) + "\n\n" + "\n".join(str(t) for t in rows) + "\n")
    print(f"{len(rows)} 个文字块 → {out}（已含基线；edit 使用同一文件）")


def cmd_pull(args):
    p = Paper(args[0])
    doc = p.load()
    out = Path(args[1]) if len(args) > 1 else Path(f"doc-{p.show_id}.json")
    _private_write(out, _json_text(_backup(p, doc)))
    print(f"已保存 {out}（含图文身份与读取基线）")


# ------------------------------------------------------------------ 写入

def cmd_push(args):
    parser = argparse.ArgumentParser(prog="xiumi_cli.py push",
        description="默认核验读取基线。--force 仅在本人核对目标与最新内容、明确接受整篇覆盖时使用。")
    parser.add_argument("id")
    parser.add_argument("file", type=Path)
    parser.add_argument("--force", action="store_true")
    opt = parser.parse_args(args)
    obj = _read_json(opt.file)
    if isinstance(obj, dict) and obj.get("format") == _BACKUP_FORMAT:
        if set(obj) != {"format", "baseline", "document"}:
            raise SystemExit("备份格式错误；未写入。")
        baseline, doc = obj["baseline"], obj["document"]
    else:
        if not opt.force:
            raise SystemExit("旧版裸 JSON 没有可信基线；请确认目标与远端内容后显式使用 push --force。")
        baseline, doc = None, obj
    validate_document(doc)
    p = Paper(opt.id)
    p.load()  # Current identity and version; even forced restore rejects a subsequent race.
    if baseline is not None:
        p.verify_snapshot(baseline, force=opt.force)
    elif isinstance(obj, dict) and obj.get("format") == _BACKUP_FORMAT:
        raise SystemExit("新版备份缺少基线；拒绝恢复。")
    if opt.force:
        print("已显式允许整篇覆盖；仍会拒绝错误身份及最后读取后的并发修改。")
    p.save(doc)
    print("秀米返回明确写入成功；建议只读检查稿件。")


def _save_with_recovery(p: Paper, doc: dict):
    try:
        return p.save(doc)
    except (SystemExit, Exception) as failure:
        # A timed-out or rejected write may or may not have reached the
        # server. Preserve the attempted document, don't retry automatically.
        try:
            raw = _json_text(_backup(p, doc))
            fd, filename = tempfile.mkstemp(prefix=f"unsaved-{p.show_id}-", suffix=".json", dir=Path.cwd())
            rescue = Path(filename)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
                    if os.name != "nt":
                        os.fchmod(file.fileno(), 0o600)
                    file.write(raw)
                    file.flush()
                    os.fsync(file.fileno())
            except BaseException:
                rescue.unlink(missing_ok=True)
                raise
            print(f"未确认保存成功，尝试修改已保存在 {rescue}；先只读检查服务器，核对冲突后再恢复。")
        except Exception:
            print("未能保存恢复文件；请保留原 edits 文件并检查磁盘权限。", file=sys.stderr)
        if isinstance(failure, SystemExit):
            raise
        raise SystemExit("保存过程中出现异常；未确认服务器状态，请只读检查。") from None


def cmd_edit(args):
    parser = argparse.ArgumentParser(prog="xiumi_cli.py edit",
        description="编辑必须基于最近一次 text 导出。过期块号/富文本拒写，不支持强推。")
    parser.add_argument("id")
    parser.add_argument("file", type=Path)
    parser.add_argument("--baseline", type=Path)
    opt = parser.parse_args(args)
    edits = _read_json(opt.file)
    if not isinstance(edits, dict):
        raise SystemExit('edits 必须是「块号 → 新文字」对象，例如 {"21":"新文字"}。')
    for key, value in edits.items():
        if not isinstance(key, str) or not re.fullmatch(r"0|[1-9][0-9]{0,8}", key) or not isinstance(value, str):
            raise SystemExit("块号必须是规范的非负十进制整数，新文字必须是字符串。")
    p = Paper(opt.id)
    baseline = _read_text_baseline(opt.baseline or Path(f"text-{p.show_id}.md"))
    doc = p.load()
    p.verify_snapshot(baseline)
    total = len(p.texts(doc))
    if any(int(key) >= total for key in edits):
        raise SystemExit("存在超出范围的块号；请重新导出 text。")
    plan = []
    for key, new_text in edits.items():
        idx = int(key)
        old = p.set_text(doc, idx, new_text)  # rich-text changed -> abort before any PUT
        if old != new_text:
            plan.append((idx, old, new_text))
    if not plan:
        print("文字无变化，保留原 HTML，未发送保存请求。")
        return
    _save_with_recovery(p, doc)
    print(f"秀米返回明确写入成功：共改 {len(plan)} 块（文档原有 {total} 块）；建议只读复查。")


def _set_meta(args, key):
    p = Paper(args[0])
    doc = p.load()
    if doc.get(key) == args[1]:
        print("内容无变化，未发送保存请求。")
        return
    doc[key] = args[1]
    _save_with_recovery(p, doc)
    print("秀米返回明确写入成功；建议只读复查。")


def cmd_set_title(args):
    _set_meta(args, "title")


def cmd_set_desc(args):
    _set_meta(args, "desc")


def cmd_delete(args):
    Paper(args[0]).delete()
    print("秀米返回明确删除成功；请只读检查列表。")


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

    parser = argparse.ArgumentParser(prog="xiumi_cli.py new")
    parser.add_argument("template_id")
    parser.add_argument("title")
    parser.add_argument("desc", nargs="?", default="")
    opt = parser.parse_args(args)
    sid = create_from(opt.template_id, opt.title, opt.desc)
    print(f"已新建：{sid}\n用 `xiumi_cli.py text {sid}` 看内容，`list` 确认")


COMMANDS = {
    "login": cmd_login,
    "auth-check": cmd_auth_check,
    "auth-migrate": cmd_auth_migrate,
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
    "auth-migrate": (0, 0, "auth-migrate"),
    "list": (0, None, "list [--page N] [--page-size N] [--max-pages N]"),
    "meta": (1, 1, "meta <id>"),
    "text": (1, 2, "text <id> [输出文件]"),
    "pull": (1, 2, "pull <id> [输出文件]"),
    "push": (2, None, "push <id> <文档.json> [--force]"),
    "edit": (2, None, "edit <id> <edits.json> [--baseline text.md]"),
    "set-title": (2, 2, 'set-title <id> "新标题"'),
    "set-desc": (2, 2, 'set-desc <id> "新摘要"'),
    "new": (2, 3, 'new <模板id> "标题" ["摘要"]'),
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
    # argparse handles the options on its own, including either flag position.
    if name in {"list", "push", "edit", "new"}:
        COMMANDS[name](args)
        return
    if len(args) < lo or (hi is not None and len(args) > hi):
        raise SystemExit(f"参数不对。用法：xiumi_cli.py {usage}")
    COMMANDS[name](args)


if __name__ == "__main__":
    main()
