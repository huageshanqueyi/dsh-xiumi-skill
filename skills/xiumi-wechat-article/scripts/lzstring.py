"""lz-string 压缩的最小实现（只需 compress 路径），用于生成秀米的 encodedData。

秀米把图文文档 JSON 用 LZString.compressToBase64 压进 encodedData，
服务端用同名算法解压——输出对不上就会 DataRejected。
本实现与 lz-string 1.4.4 逐字节等价，用 `xiumi_cli.py selftest` 可与浏览器实现对拍。
"""

KEY_STR_BASE64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="


def to_code_units(string: str) -> str:
    """把字符串拆成 UTF-16 code unit 序列。

    JS 的 lz-string 用 `for (var i = 0; i < s.length; i++)` 迭代，
    `String.length` 数的是 **UTF-16 code unit**，不是字符。
    所以 😀（U+1F600）在 JS 里是 0xD83D 和 0xDE00 两个「字符」，
    而 Python 按码点迭代只得到一个 ord=0x1F600——put_value(code, 16) 会把它截断成
    0xF600，写回去 emoji 就被毁掉了（实测 😀 → \uf600）。

    这里还原成等长的 unit 序列：每个 unit 用一个 chr()，代理对就是两个孤立代理字符。
    Python 的 str 允许孤立代理，字符串拼接与 in 判断的行为和 JS 完全一致。
    """
    raw = string.encode("utf-16-le", "surrogatepass")
    return "".join(
        chr(int.from_bytes(raw[i:i + 2], "little")) for i in range(0, len(raw), 2)
    )


def compress_to_base64(string: str) -> str:
    if string is None:
        return ""
    res = _compress(to_code_units(string), 6, KEY_STR_BASE64.__getitem__)
    mod = len(res) % 4
    if mod == 0:
        return res
    if mod == 1:
        return res + "==="
    if mod == 2:
        return res + "=="
    return res + "="


def _compress(uncompressed: str, bits_per_char: int, get_char) -> str:
    if uncompressed is None:
        return ""
    dictionary: dict[str, int] = {}
    dict_to_create: dict[str, bool] = {}
    w = ""
    enlarge_in = 2
    dict_size = 3
    num_bits = 2
    data: list[str] = []
    val = 0
    position = 0

    def push_bits(count: int) -> None:
        nonlocal val, position
        for _ in range(count):
            val <<= 1
            if position == bits_per_char - 1:
                position = 0
                data.append(get_char(val))
                val = 0
            else:
                position += 1

    def put_value(value: int, count: int) -> None:
        nonlocal val, position
        for _ in range(count):
            val = (val << 1) | (value & 1)
            if position == bits_per_char - 1:
                position = 0
                data.append(get_char(val))
                val = 0
            else:
                position += 1
            value >>= 1

    def enlarge() -> None:
        nonlocal enlarge_in, num_bits
        enlarge_in -= 1
        if enlarge_in == 0:
            enlarge_in = 1 << num_bits
            num_bits += 1

    for c in uncompressed:
        if c not in dictionary:
            dictionary[c] = dict_size
            dict_size += 1
            dict_to_create[c] = True
        wc = w + c
        if wc in dictionary:
            w = wc
        else:
            if w in dict_to_create:
                code = ord(w)
                if code < 256:
                    push_bits(num_bits)
                    put_value(code, 8)
                else:
                    put_value(1, num_bits)
                    put_value(code, 16)
                enlarge()
                del dict_to_create[w]
            else:
                put_value(dictionary[w], num_bits)
            enlarge()
            dictionary[wc] = dict_size
            dict_size += 1
            w = c

    if w != "":
        if w in dict_to_create:
            code = ord(w)
            if code < 256:
                push_bits(num_bits)
                put_value(code, 8)
            else:
                put_value(1, num_bits)
                put_value(code, 16)
            enlarge()
            del dict_to_create[w]
        else:
            put_value(dictionary[w], num_bits)
        enlarge()

    put_value(2, num_bits)  # 结束标记

    while True:
        val <<= 1
        if position == bits_per_char - 1:
            data.append(get_char(val))
            break
        position += 1

    return "".join(data)
