"""發行前檢查：版本號是否為 PEP 440 標準寫法、版本遞增、wheel 檔名解析與 SHA256SUMS 產生（標準函式庫）。"""
import hashlib
import re

# 規格附錄的標準（canonical）寫法，另加 local 版本；不符合不代表無效，可能只是工具會再正規化
CANONICAL = re.compile(r"^([1-9][0-9]*!)?(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))*((a|b|rc)(0|[1-9][0-9]*))?"
                       r"(\.post(0|[1-9][0-9]*))?(\.dev(0|[1-9][0-9]*))?(\+[a-z0-9]+(\.[a-z0-9]+)*)?$")
LOOSE = re.compile(r"^v?(?P<rel>\d+(?:\.\d+)*)(?:[-_.]?(?P<tag>alpha|a|beta|b|preview|pre|c|rc)[-_.]?(?P<n>\d*))?$")
TAGS = {"alpha": "a", "a": "a", "beta": "b", "b": "b", "preview": "rc", "pre": "rc", "c": "rc", "rc": "rc"}


def normalize(v):
    """只處理常見寫法：前導 v、大寫、分隔符號、alpha／beta 拼法、省略的預發行序號。"""
    m = LOOSE.fullmatch(v.strip().lower())
    if not m:
        return None
    rel = ".".join(str(int(x)) for x in m["rel"].split("."))
    return rel + (f"{TAGS[m['tag']]}{int(m['n'] or 0)}" if m["tag"] else "")


def parse(v):
    """教學排序鍵：只比較三段版號和可選的 a/b/rc，其他格式明確拒絕。"""
    m = re.fullmatch(r"([0-9]+)\.([0-9]+)\.([0-9]+)(?:(a|b|rc)([0-9]+))?", v)
    if m is None or CANONICAL.fullmatch(v) is None:
        raise ValueError(f"{v!r} 不在本範例排序範圍；請使用 packaging.version.Version")
    nums = tuple(int(x) for x in m.groups()[:3])
    pre = {"a": 0, "b": 1, "rc": 2, None: 3}[m.group(4)]
    return nums + (pre, int(m.group(5) or 0))


def wheel_info(name):
    parts = name[:-4].split("-")
    dist, ver, *rest = parts
    py, abi, plat = rest[-3:]
    return {"套件": dist, "版本": ver, "Python": py, "ABI": abi, "平台": plat}


if __name__ == "__main__":
    for v in ("2.4.1", "2.5.0rc1", "2.5", "v2.5.0", "2.5.0-beta", "2.5.0.post1", "1!2.0", "release-2.5"):
        if CANONICAL.fullmatch(v):
            print(f"{v:<12} 標準寫法")
        elif (n := normalize(v)) is not None:
            print(f"{v:<12} 非標準寫法：工具會正規化為 {n}，發行前請直接改寫")
        else:
            print(f"{v:<12} 無法辨識（完整規則請用 packaging.version）")
    released = ["2.4.0", "2.4.1"]
    for cand in ("2.4.1", "2.4.0", "2.5.0rc1", "2.5.0"):
        ok = parse(cand) > parse(released[-1])
        print(f"候選 {cand}：{'可發行' if ok else '拒絕（未大於已發行的 ' + released[-1] + '）'}")
    print("2.5.0rc1 < 2.5.0：", parse("2.5.0rc1") < parse("2.5.0"))
    for w in ("bmsgateway-2.5.0-py3-none-any.whl", "bmsfast-2.5.0-cp313-cp313-manylinux_2_28_x86_64.whl"):
        print(wheel_info(w))
    artifacts = {"bmsgateway-2.5.0-py3-none-any.whl": b"wheel bytes", "bmsgateway-2.5.0.tar.gz": b"sdist bytes"}
    print("SHA256SUMS：")
    for n, data in sorted(artifacts.items()):
        print(f"{hashlib.sha256(data).hexdigest()}  {n}")
