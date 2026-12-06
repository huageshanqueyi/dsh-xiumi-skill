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

import gzip
import hashlib
import json
import os
import random
import re
import time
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

def config_path() -> Path:
    """凭据位置：$XIUMI_CONFIG → ~/.dsh/xiumi.json → 脚本目录/.xiumi.json"""
    if os.environ.get("XIUMI_CONFIG"):
        return Path(os.environ["XIUMI_CONFIG"])
    home = Path.home() / ".dsh" / "xiumi.json"
    if home.exists():
        return home
    return Path(__file__).resolve().parent / ".xiumi.json"


def load_config() -> dict:
    p = config_path()
    if not p.exists():
        raise SystemExit(
            f"缺少凭据 {p}\n先运行：python scripts/xiumi_cli.py login"
        )
    cfg = json.loads(p.read_text(encoding="utf-8"))
    if not cfg.get("cookie"):
        raise SystemExit(f"{p} 里没有 cookie，先运行 xiumi_cli.py login")
    return cfg


def save_config(cookie: str, uid: str) -> Path:
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps({"cookie": cookie, "uid": uid}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    try:
        p.chmod(0o600)
    except OSError:
        pass
    return p


# ---------------------------------------------------------------- HTTP

def request(path: str, method: str = "GET", body: dict | None = None, timeout: int = 60):
    cfg = load_config()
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
        with urllib.request.urlopen(req, timeout=timeout) as r:
            buf = r.read()
            if r.headers.get("Content-Encoding", "").lower() == "gzip":
                buf = gzip.decompress(buf)
            raw = buf.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        # 错误响应也可能是 gzip，不解就是乱码，等于没法排查
        buf = e.read()
        if e.headers.get("Content-Encoding", "").lower() == "gzip":
            try:
                buf = gzip.decompress(buf)
            except OSError:
                pass
        raw = buf.decode("utf-8", "replace")
        raise SystemExit(_explain_http(e.code, raw, path)) from None
    except urllib.error.URLError as e:
        raise SystemExit(
            f"连不上秀米（{path}）：{e.reason}\n"
            "先确认网络能打开 https://xiumi.us，或者别人的代理/防火墙拦了。"
        ) from None
    except TimeoutError:
        raise SystemExit(f"请求秀米超时（{path}，{timeout}s）。网络慢的时候可以重试一次。") from None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


# 这些是实测撞过的状态码，直接把「怎么办」写进报错，省得再翻文档。
_HTTP_HINTS = {
    401: "登录已过期。重新从浏览器取一次 cookie：`xiumi_cli.py login`",
    403: "没有权限访问这篇图文（不是你的号，或者链接失效了）",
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
    head = f"秀米返回 HTTP {code}（{path}）"
    if hint:
        head += "\n" + hint
    body = (raw or "").strip()
    if body:
        head += "\n服务端原话：" + body[:300]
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
                "凭据里缺少 uid。浏览器控制台执行下面这行，把结果填进 "
                f"{config_path()} 的 uid 字段：\n"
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
