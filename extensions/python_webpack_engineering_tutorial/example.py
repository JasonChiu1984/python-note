"""發布演練的 Python 模型：用內容雜湊推出 A／B 兩版檔名、比對差異，並模擬舊分頁在兩種部署方式下抓趨勢 chunk 的結果。

只用標準函式庫，不需要 Node.js；檔案內容是合成字串，用來說明正文第 07、09 節的發布順序，不是 webpack 的實際輸出。
"""
import hashlib
import json

PUBLIC_PATH = "/field/"


def contenthash(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def build(trend_title, css=".panel{color:#123}"):
    """回傳 {檔名: 內容}。runtime 內含按需 chunk 的檔名對照，所以趨勢 chunk 改名時 runtime 也會變。"""
    sources = {
        "dashboard.js": "mount(() => import('trend'))",
        "dashboard.css": css,
        "droplet.svg": "<svg viewBox='0 0 8 8'/>",
        "trend.js": f"export const summarize = v => '{trend_title}：' + v.join('、')",
    }
    hashed = {}
    for name, text in sources.items():
        stem, ext = name.rsplit(".", 1)
        hashed[name] = f"assets/{stem}.{contenthash(text)}.{ext}"
    runtime = "chunkMap=" + json.dumps({"trend": hashed["trend.js"]})
    hashed["runtime.js"] = f"assets/runtime.{contenthash(runtime)}.js"
    files = {hashed[n]: t for n, t in sources.items()}
    files[hashed["runtime.js"]] = runtime
    files["index.html"] = " ".join(PUBLIC_PATH + hashed[n] for n in ("runtime.js", "dashboard.js", "dashboard.css"))
    return files, hashed


def short(name):
    """assets/trend.<雜湊>.js → trend.js，方便閱讀。"""
    parts = name.removeprefix("assets/").split(".")
    return parts[0] + "." + parts[-1]


def diff(a, b):
    same = sorted(n for n in a.keys() & b.keys() if a[n] == b[n])
    changed = sorted(n for n in a.keys() & b.keys() if a[n] != b[n])
    return same, changed, sorted(a.keys() - b.keys()), sorted(b.keys() - a.keys())


def route(path, served):
    """仿 serve.py：只服務 /field/ 與 /field/assets/，雜湊資產長期快取，入口 HTML 每次驗證。"""
    if path == "/api/reading":
        return 200, "no-store"
    if path == "/field/":
        return 200, "no-cache"
    if path.startswith("/field/assets/") and not path.endswith(".map"):
        name = path.removeprefix("/field/")
        return (200, "public, max-age=31536000, immutable") if name in served else (404, "-")
    return 404, "-"


if __name__ == "__main__":
    files_a, map_a = build("合成趨勢")
    files_b, map_b = build("新版趨勢")
    same, changed, only_a, only_b = diff(files_a, files_b)
    print("同名同內容：", [short(n) for n in same])
    print("同名但內容更新：", changed)
    print("只在 A：", [short(n) for n in only_a])
    print("只在 B：", [short(n) for n in only_b])

    old_tab_trend = PUBLIC_PATH + map_a["trend.js"]   # 舊分頁的 runtime 仍指向 A 的趨勢檔
    for label, served in (("保留 A 資產再加入 B", files_a.keys() | files_b.keys()),
                          ("清空後只放 B", files_b.keys())):
        status, _ = route(old_tab_trend, served)
        print(f"{label}：舊分頁點趨勢 → {status}；讀點 /api/reading → {route('/api/reading', served)[0]}")

    for path in ("/field/", PUBLIC_PATH + map_b["runtime.js"], "/" + map_b["trend.js"], "/field/assets/x.js.map"):
        status, cache = route(path, files_b.keys())
        print(f"{path} → {status} {cache}")
