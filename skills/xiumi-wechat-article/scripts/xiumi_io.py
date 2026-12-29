"""秀米图文的读写内核（不依赖浏览器）。

核心事实（2026-11 实测）：
  · 图文数据是一份明文 JSON，GET /api/shows/<id>/data/editing 直接拿得到；
  · 保存是 PUT /api/shows/<id>，载荷 {format, encodedData, signature, lastSavedAt, savingToken}
    其中 encodedData = LZString.compressToBase64(JSON)，signature 与 desc_appendix_* 是防伪字段；
  · lastSavedAt 必须等于服务端当前的 saved_at，否则 -255 ShowSavedTimeNotMatch。

因此改文字不需要屏幕识别：读 JSON → 改文字节点 → 压回去 → PUT。
排版、图片、模板组件全部原样保留，因为我们只碰 {"type":"text","text":"<p>…</p>"} 节点。
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import random
import re
import time
import tempfile
import stat
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from lzstring import compress_to_base64

BASE = "https://xiumi.us"
ORIGIN_TAG = "xiumi_us_443"
FORMAT = "c444c492de13eb854a687b3361bef8c4"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 Edg/140.0.0.0"
)


# ---------------------------------------------------------------- 凭据

def _default_config_path() -> Path:
    return Path(os.environ.get("XIUMI_CONFIG") or (Path.home() / ".dsh" / "xiumi.json")).expanduser()


def config_path() -> Path:
    """显式配置、历史配置兼容；首次保存默认 ~/.dsh/xiumi.json。"""
    home = _default_config_path()
    legacy = Path(__file__).resolve().parent / ".xiumi.json"
    # Dangling links are still existing directory entries: fail closed instead of
    # silently selecting a different account.
    if os.environ.get("XIUMI_CONFIG") or os.path.lexists(home) or not os.path.lexists(legacy):
        return home
    return legacy


_LOGIN_HINT = "请重新获取秀米浏览器登录后的 cookie，并运行 xiumi_cli.py login"
_DPAPI_FORMAT = "xiumi-windows-dpapi-v1"
_MAX_CONFIG = 1024 * 1024


def _validate_config(cfg) -> dict:
    if not isinstance(cfg, dict):
        raise SystemExit("秀米凭据格式错误。" + _LOGIN_HINT)
    cookie = cfg.get("cookie")
    uid = cfg.get("uid", "")
    if (not isinstance(cookie, str) or not cookie.strip()
            or any(ord(ch) < 32 or ord(ch) == 127 for ch in cookie)
            or not (isinstance(uid, str) or (isinstance(uid, int) and not isinstance(uid, bool)))):
        raise SystemExit("秀米凭据格式错误或缺少 cookie。" + _LOGIN_HINT)
    return {**cfg, "uid": str(uid)}


def _windows_dpapi(data: bytes, *, protect: bool) -> bytes:
    """Current-user Windows DPAPI without prompts or optional dependencies."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    # Both APIs use a DATA_BLOB pointer and allocate the output with LocalAlloc.
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob),
                   ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    source = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    input_blob = Blob(len(data), source)
    output_blob = Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN; deliberately NOT LOCAL_MACHINE.
        if not fn(ctypes.byref(input_blob), None, None, None, None, 1, ctypes.byref(output_blob)):
            raise OSError("Windows DPAPI failed")
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        ctypes.memset(source, 0, len(data))
        if output_blob.pbData:
            ctypes.memset(output_blob.pbData, 0, output_blob.cbData)
            kernel.LocalFree(output_blob.pbData)


def _encode_config(cfg: dict) -> bytes:
    raw = json.dumps(cfg, ensure_ascii=False, indent=1).encode("utf-8")
    if os.name == "nt":
        try:
            sealed = _windows_dpapi(raw, protect=True)
            # Do not replace a working credential unless the new blob round-trips.
            if _windows_dpapi(sealed, protect=False) != raw:
                raise OSError("Windows DPAPI round-trip failed")
        except Exception:
            raise SystemExit("无法使用当前 Windows 用户加密秀米凭据，原配置未覆盖。") from None
        raw = json.dumps({"format": _DPAPI_FORMAT, "blob": base64.b64encode(sealed).decode("ascii")},
                         indent=1).encode("utf-8")
    if len(raw) > _MAX_CONFIG:
        raise SystemExit("秀米凭据文件超出大小限制。")
    return raw


def _decode_config(raw: bytes) -> tuple[dict, bool]:
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise SystemExit("无法读取秀米凭据文件。" + _LOGIN_HINT) from None
    if isinstance(obj, dict) and obj.get("format") == _DPAPI_FORMAT:
        if os.name != "nt":
            raise SystemExit("该凭据受 Windows DPAPI 保护，只能在原 Windows 用户下打开。" + _LOGIN_HINT)
        try:
            if set(obj) != {"format", "blob"} or not isinstance(obj["blob"], str):
                raise ValueError("invalid envelope")
            sealed = base64.b64decode(obj["blob"], validate=True)
            decoded = json.loads(_windows_dpapi(sealed, protect=False).decode("utf-8"))
        except Exception:
            raise SystemExit("当前 Windows 用户无法解密秀米凭据；原文件保持不变。" + _LOGIN_HINT) from None
        return _validate_config(decoded), True
    # Old configurations remain usable; encryption migration requires an explicit
    # local command (or a successful login) rather than silently overwriting data.
    return _validate_config(obj), False


def _check_file(st) -> None:
    # Reparse points, symlinks and shared hardlinks are never valid credential
    # targets. Ensure a regular file before opening (e.g. avoid blocking on FIFO).
    if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1
            or getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise SystemExit("秀米凭据必须是非链接的普通文件。")
    if os.name != "nt" and st.st_uid != os.getuid():
        raise SystemExit("秀米凭据必须归当前用户所有。")


def _check_parent(p: Path) -> None:
    # POSIX ACL/chmod cannot defend against another user replacing an entry in
    # an untrusted writable directory. Read-only or user-owned parents work.
    if os.name != "nt":
        st = p.parent.stat()
        if st.st_uid != os.getuid() or st.st_mode & 0o022:
            raise SystemExit("秀米凭据目录必须归当前用户所有，且组/其他用户不得写入。")


def _read_config(p: Path) -> tuple[dict, bool, os.stat_result]:
    if not os.path.lexists(p):
        raise SystemExit(f"缺少凭据 {p}\n{_LOGIN_HINT}")
    try:
        _check_parent(p)
        initial = p.lstat()
        _check_file(initial)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(p, flags)
        with os.fdopen(fd, "rb") as fp:
            current = os.fstat(fp.fileno())
            _check_file(current)
            if not os.path.samestat(initial, current) or not os.path.samestat(p.lstat(), current):
                raise SystemExit("读取秀米凭据时文件发生变化；请重试。")
            if os.name != "nt":
                # chmod the open descriptor, not an attacker-replaceable path.
                os.fchmod(fp.fileno(), 0o600)
                if stat.S_IMODE(os.fstat(fp.fileno()).st_mode) & 0o077:
                    raise OSError("permissions too broad")
            raw = fp.read(_MAX_CONFIG + 1)
            if len(raw) > _MAX_CONFIG:
                raise SystemExit("秀米凭据文件超出大小限制。")
            finished = os.fstat(fp.fileno())
            if current.st_size != finished.st_size or current.st_mtime_ns != finished.st_mtime_ns:
                raise SystemExit("读取秀米凭据时文件发生变化；请重试。")
    except OSError:
        raise SystemExit("无法安全读取秀米凭据文件；请检查文件与目录权限。" + _LOGIN_HINT) from None
    cfg, sealed = _decode_config(raw)
    return cfg, sealed, finished


def load_config() -> dict:
    return _read_config(config_path())[0]


def _write_config(p: Path, cfg: dict, *, expected=None, no_overwrite=False) -> Path:
    raw = _encode_config(cfg)
    t = None
    try:
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        _check_parent(p)
        if os.path.lexists(p):
            _check_file(p.lstat())
        fd, tmp = tempfile.mkstemp(prefix=".xiumi-", dir=p.parent)
        t = Path(tmp)
        with os.fdopen(fd, "wb") as fp:
            if os.name != "nt":
                os.fchmod(fp.fileno(), 0o600)
            fp.write(raw)
            fp.flush()
            os.fsync(fp.fileno())
        if no_overwrite:
            # An existing destination may have a different account; no silent overwrite.
            os.link(t, p)
        else:
            if os.path.lexists(p):
                current = p.lstat()
                _check_file(current)
                if expected is not None and (not os.path.samestat(expected, current)
                        or expected.st_mtime_ns != current.st_mtime_ns or expected.st_size != current.st_size):
                    raise SystemExit("迁移前凭据已改变；未覆盖，请重新执行。")
            elif expected is not None:
                raise SystemExit("迁移前凭据已移动；未覆盖，请重新执行。")
            os.replace(t, p)
    except OSError:
        raise SystemExit("无法安全写入秀米凭据文件；请检查权限或现有配置，原配置未覆盖。") from None
    finally:
        if t is not None:
            t.unlink(missing_ok=True)
    return p


def save_config(cookie: str, uid: str) -> Path:
    cfg = _validate_config({"cookie": cookie, "uid": uid})
    return _write_config(_default_config_path(), cfg)


def migrate_config() -> tuple[Path, Path, bool]:
    """Explicit local migration, no requests, preserve any legacy source file."""
    source = config_path()
    destination = _default_config_path()
    cfg, sealed, original = _read_config(source)
    same_path = source.absolute() == destination.absolute()
    if same_path and (os.name != "nt" or sealed):
        return source, destination, False
    _write_config(destination, cfg, expected=original if same_path else None,
                  no_overwrite=not same_path)
    return source, destination, True


# ---------------------------------------------------------------- HTTP

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """不要将固定域 Cookie 通过 API 重定向发送到别的站点。"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _api_open(req, timeout):
    return urllib.request.build_opener(_NoRedirect()).open(req, timeout=timeout)


def _auth_error(response) -> bool:
    # API 的具体业务错误码不假设；只处理明确的登录/鉴权失败语义。
    if not isinstance(response, dict):
        return False
    code = response.get("code", response.get("status"))
    if str(code) in {"401", "419"}:
        return True
    msg = response.get("message")
    if not isinstance(msg, str):
        return False
    return bool(re.search(
        r"(?i)not[ _:-]*logged[ _:-]*in|unauthenticated|unauthorized|"
        r"login[ _:-]*(required|expired)|token[ _:-]*expired|"
        r"session[ _:-]*expired|未登录|登录已?过期|登录失效|请先登录", msg))


def request(path: str, method: str = "GET", body: dict | None = None, timeout: int = 60,
            *, credentials: dict | None = None):
    if not path.startswith("/api/"):
        raise SystemExit("仅允许请求秀米 API。")
    cfg = load_config() if credentials is None else _validate_config(credentials)
    headers = {
        "Cookie": cfg["cookie"],
        "User-Agent": UA,
        "Origin": BASE,
        "Referer": f"{BASE}/studio/v5",
        "Accept": "application/json, text/plain, */*",
        "Accept-Encoding": "gzip",
    }
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with _api_open(req, timeout) as r:
            buf = r.read()
            if r.headers.get("Content-Encoding", "").lower() == "gzip":
                buf = gzip.decompress(buf)
            raw = buf.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        # 原始响应可能含账户、Cookie 或文章内容，不写进工具日志。
        if 300 <= e.code < 400:
            location = e.headers.get("Location", "")
            dest = urllib.parse.urlsplit(urllib.parse.urljoin(BASE, location))
            if dest.hostname == "xiumi.us" and re.match(r"/(?:auth|login|signin)(?:/|$)", dest.path, re.I):
                raise SystemExit("秀米 API 跳转到登录页。" + _LOGIN_HINT) from None
            raise SystemExit(f"秀米 API 返回重定向 HTTP {e.code}；为避免泄露 Cookie 已停止请求。") from None
        raise SystemExit(_explain_http(e.code, "", path)) from None
    except urllib.error.URLError as e:
        raise SystemExit(
            f"连不上秀米（{path.split(chr(63), 1)[0]}）。\n"
            "先确认网络能打开 https://xiumi.us，或者别人的代理/防火墙拦了。"
        ) from None
    except TimeoutError:
        raise SystemExit(f"请求秀米超时（{path}，{timeout}s）。网络慢的时候可以重试一次。") from None
    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        if re.search(r"(?i)<html|<!doctype\s+html", raw) and re.search(r"(?i)login|登录|/auth", raw):
            raise SystemExit("秀米 API 返回疑似登录页面。" + _LOGIN_HINT) from None
        raise SystemExit("秀米 API 返回非 JSON 响应（可能是网络错误或登录状态异常）。"
                         + _LOGIN_HINT) from None
    if _auth_error(result):
        raise SystemExit("秀米返回登录或鉴权失败。" + _LOGIN_HINT)
    return result


# 这些是实测撞过的状态码，直接把「怎么办」写进报错，省得再翻文档。
_HTTP_HINTS = {
    401: "登录已过期。" + _LOGIN_HINT,
    403: "可能没有图文访问权限，也可能是登录状态失效。先运行 xiumi_cli.py auth-check；若会话失效再 login。",
    419: "会话可能已失效。" + _LOGIN_HINT,
    404: "这篇图文不存在，或者已经被删了。用 `xiumi_cli.py list` 看现有编号",
    429: "请求太频繁被限流，等几十秒再试",
    500: "秀米服务端出错，通常等一会儿重试就好",
    502: "秀米服务端网关错误，稍后重试",
    503: "秀米服务暂时不可用，稍后重试",
}


def _explain_http(code: int, raw: str, path: str) -> str:
    hint = _HTTP_HINTS.get(code)
    if hint is None and 500 <= code < 600:
        hint = "服务端错误，稍后重试"
    head = f"秀米返回 HTTP {code}（{path.split(chr(63), 1)[0]}）"
    if hint:
        head += "\n" + hint
    return head


# ---------------------------------------------------------------- 载荷

def md5hex(s: str) -> str:
    return hashlib.md5(s.encode("utf-8")).hexdigest()


def wrap_data(doc: dict, uid: str) -> dict:
    """复刻编辑器里的 compressUtil.wrapData。

    desc_appendix_1/2/3 是服务端防伪字段，顺序错了返回
    {"code":-10,"message":"Common:Failed_DataRejected"}。
    """
    clone = json.loads(json.dumps(doc))
    now = str(int(time.time() * 1000))
    rnd = str(random.randint(0, 999_999))
    a1 = md5hex(f"{rnd}$${uid}$${now}")
    a2 = md5hex(f"{now}$${uid}$${rnd}")
    clone["desc_appendix_1"] = now[:8] + a1[8:]
    clone["desc_appendix_2"] = a1[:8] + now[8:]
    clone["desc_appendix_3"] = rnd
    payload = json.dumps(clone, ensure_ascii=False, separators=(",", ":"))
    return {"format": FORMAT, "encodedData": compress_to_base64(payload), "signature": a2}


def new_saving_token() -> str:
    """服务端只把 savingToken 当并发标记，任意等长 md5 串即可。"""
    def t() -> str:
        return format(int(65536 * (1 + random.random())) & 0xFFFF, "x")[1:]

    uuid = f"{t()}{t()}-{t()}-{t()}-{t()}-{t()}{t()}{t()}"
    return md5hex(f"{uuid}.{int(time.time() * 1000)}")


# ---------------------------------------------------------------- 文本块

_TAG_RE = re.compile(r"<[^>]+>")
_BR_RE = re.compile(r"<br\s*/?>", re.I)
_BLOCK_END_RE = re.compile(r"</(p|div|section|li|h[1-6])>", re.I)
# 零宽与排版控制字符：秀米里从 Word/网页粘来的正文常带 U+FEFF/ZWSP，
# 留在末尾会让「末尾标点检查」误判成截断（实测 3 段被误报）。
_INVISIBLE = "\ufeff\u200b\u200c\u200d\u2060\u00ad"
_LEAD_ENTITY_RE = re.compile(r"^(?:&nbsp;|\s)+")


def html_to_plain(html: str) -> str:
    """HTML → 纯文本。与 plain_to_html 互为逆运算。

    块级结束标签换成空行（= 段分隔），<br> 换成单换行（= 段内软换行）。
    这样「读出来 → 原样写回去」能保持段落数不变。
    """
    s = _BR_RE.sub("\n", html)
    # 跨块分隔用双换行，后续再把 2+ 个折叠成恰好两个
    s = _BLOCK_END_RE.sub("\n\n", s)
    s = _TAG_RE.sub("", s)
    s = (
        s.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
    )
    s = re.sub(r"[ \t]*\n[ \t]*", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip(_INVISIBLE + " \t\n")


def escape_text(s: str) -> str:
    """把纯文本转义成 HTML 安全的文本。

    必须转义：用户写「若 a<b 且 c>d」时，不转义会被当成标签吞掉（实测丢字）。
    """
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def plain_to_html(text: str, indent: str = "&nbsp; &nbsp; ") -> str:
    """把纯文本包成秀米惯用的段落 HTML。

    段首缩进沿用原文的 indent（indent 是原始 HTML，不转义）；
    正文做 HTML 转义，避免 <b> 之类被当标签；空文本给 <p><br></p>。

    换行分两种（这个区分很要紧，否则会把多段压回一段）：
      · 空行（连续两个 \\n）      → 另起一个 <p>，这是真·拆段
      · 单换行                    → <br>，同一段内的软换行
    `html_to_plain` 正好是它的逆运算：块级结束标签产出空行，<br> 产出单换行。
    """
    blocks = re.split(r"\n[ \t]*\n", text.strip())
    blocks = [b for b in blocks if b.strip()]
    if not blocks:
        return "<p><br></p>"
    out = []
    for b in blocks:
        lines = [ln.strip() for ln in b.split("\n") if ln.strip()]
        body = "<br>".join(escape_text(ln) for ln in lines)
        out.append(f"<p>{indent}{body}</p>")
    return "".join(out)


def detect_indent(html: str) -> str:
    """从原文里提取段首缩进（秀米正文普遍是 "&nbsp; &nbsp; "）。"""
    inner = html.split(">", 1)[-1] if ">" in html else html
    m = _LEAD_ENTITY_RE.match(inner)
    return m.group(0) if m else "&nbsp; &nbsp; "


@dataclass
class TextBlock:
    index: int
    plain: str
    node: dict

    def __str__(self) -> str:
        head = self.plain.replace("\n", " ⏎ ") if self.plain else "（空）"
        return f"[{self.index:02d}] {head}"


def _walk_texts(node, _seen=None):
    """按文档顺序产出所有 {"type":"text","text":…} 节点。"""
    if _seen is None:
        _seen = set()
    if not isinstance(node, (dict, list)):
        return
    if id(node) in _seen:
        return
    _seen.add(id(node))
    if isinstance(node, list):
        for v in node:
            yield from _walk_texts(v, _seen)
        return
    if node.get("type") == "text" and isinstance(node.get("text"), str):
        yield node
        return
    for v in node.values():
        yield from _walk_texts(v, _seen)


# ---------------------------------------------------------------- 主体

class Paper:
    def __init__(self, show_id: int, force: bool = False):
        try:
            self.show_id = int(str(show_id).strip())
        except (TypeError, ValueError):
            raise SystemExit(
                f"show_id 必须是纯数字（形如 734920835），给的是 {show_id!r}。\n"
                "编号在文末列表里：`xiumi_cli.py list`"
            ) from None
        self._meta: dict | None = None
        self._force = force
        self._snapshot_at: str | None = None

    def meta(self, refresh: bool = False) -> dict:
        if self._meta is None or refresh:
            self._meta = request(f"/api/shows/{self.show_id}")["data"]
        return self._meta

    # -- 读 --
    def load(self) -> dict:
        m = self.meta(refresh=True)
        # 记住这份快照对应的 saved_at，save 时用来发现「读完之后别人改过」
        self._snapshot_at = m.get("saved_at")
        p = urllib.parse.quote(m["show_data_path"], safe="")
        return request(
            f"/api/shows/{self.show_id}/data/editing"
            f"?path={p}&origin_tag={ORIGIN_TAG}&_t={int(time.time() * 1000)}"
        )

    def texts(self, doc: dict) -> list[TextBlock]:
        return [TextBlock(i, html_to_plain(n["text"]), n) for i, n in enumerate(_walk_texts(doc))]

    # -- 改 --
    def set_text(self, doc: dict, index: int, new_plain: str) -> str:
        """替换第 index 个文字块，返回旧文本。索引见 `text` 命令的输出。"""
        nodes = list(_walk_texts(doc))
        if not 0 <= index < len(nodes):
            raise SystemExit(
                f"块号 {index} 超出范围：这篇只有 0–{len(nodes) - 1} 块。\n"
                f"先跑 `xiumi_cli.py text {self.show_id}` 看一眼实际块号。"
            )
        node = nodes[index]
        old = html_to_plain(node["text"])
        node["text"] = plain_to_html(new_plain, detect_indent(node["text"]))
        return old

    # -- 写 --
    def save(self, doc: dict) -> dict:
        cfg = load_config()
        if not cfg.get("uid"):
            raise SystemExit(
                "凭据里缺少 uid。浏览器控制台执行下面这行，重新运行 login 并输入 uid：\n"
                "angular.element(document.body).injector()"
                ".get('authManager').authStatus().userInfo.unique_uid"
            )
        meta = self.meta(refresh=True)
        remote_at = meta.get("saved_at")
        snap_at = getattr(self, "_snapshot_at", None)
        if snap_at and remote_at and remote_at != snap_at and not self._force:
            raise SystemExit(
                f"拒绝保存：这篇在你读取之后被改过。\n"
                f"  你读到的是 {snap_at}\n"
                f"  服务端当前是 {remote_at}\n"
                "直接保存会把对方的改动整体覆盖掉（实测：两次保存，第一次静默丢失）。\n"
                "重新 load 一次再改；确认要覆盖就加 force=True。"
            )
        payload = wrap_data(doc, cfg["uid"])
        payload["lastSavedAt"] = remote_at
        payload["savingToken"] = new_saving_token()
        return request(f"/api/shows/{self.show_id}", method="PUT", body=payload)

    def save_meta(self, title=None, desc=None, cover=None) -> dict:
        doc = self.load()
        if title is not None:
            doc["title"] = title
        if desc is not None:
            doc["desc"] = desc
        if cover is not None:
            doc["cover"] = cover
        return self.save(doc)

    def delete(self) -> dict:
        return request(f"/api/shows/{self.show_id}", method="DELETE")


def create_from(template_id: int, title: str, desc: str = "") -> int:
    """以现有图文为模板新建一篇（秀米的「另存一个图文」）。

    注意：`POST /api/shows/v5/paper` 会**忽略**请求体顶层的 title/desc，
    真正生效的是文档 JSON 里的 title/desc，所以必须改在 doc 上。
    返回新的 show_id。
    """
    cfg = load_config()
    doc = Paper(template_id).load()
    doc["title"] = title
    if desc:
        doc["desc"] = desc
    payload = wrap_data(doc, cfg["uid"])
    payload["savingToken"] = new_saving_token()
    r = request("/api/shows/v5/paper", method="POST", body={"format": "paper", **payload})
    sid = (r.get("data") or {}).get("show_id")
    if not sid:
        raise SystemExit(f"新建失败：{r}")
    return int(sid)
