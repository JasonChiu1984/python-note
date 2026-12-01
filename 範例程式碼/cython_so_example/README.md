# Cython `.so` 打包範例

這是一個最小可跑的 Cython extension 範例，展示 `.pyx -> .c -> .so` 的本機開發流程。

## 專案結構

```text
cython_so_example/
  pyproject.toml
  setup.py
  MANIFEST.in
  src/fastmath/__init__.py
  src/fastmath/_core.pyx
  demo.py
  check_boundaries.py
```

## 建置

```bash
python -m pip install -U Cython setuptools wheel
python setup.py build_ext --inplace
```

macOS / Linux 會在 `src/fastmath/` 產生類似：

```text
_core.cpython-311-darwin.so
_core.cpython-311-x86_64-linux-gnu.so
```

Windows 對應副檔名通常是 `.pyd`。

## 驗收

```bash
PYTHONPATH=src python demo.py
PYTHONPATH=src python check_boundaries.py
PYTHONPATH=src python -c "from fastmath import add_range; print(add_range(100))"
ls src/fastmath/*_core*.so
```

預期輸出：

```text
add_range(100) = 5050
weighted_sum([1, 2, 3], 0.5) = 3.0
5050
src/fastmath/_core.cpython-311-darwin.so
```

## 整數邊界

`add_range(n)` 回傳 0 到 n 的總和，但輸出型別是 C 的 `long long`，不像 Python `int` 會隨結果擴大。先把連續兩數中為偶數的因數除以 2，再用 `LLONG_MAX // a` 檢查 `b`，確認相乘安全後才計算。這是 O(1) 算法，不用為了測邊界跑數十億次迴圈。以 64 位元有號 `long long` 為例，最大有效 n 是 4,294,967,295，下一個值必須拋出 `OverflowError`。

`weighted_sum` 仍保留 `with nogil` 的逐項迴圈，用來觀察原生擴充處理連續或具步幅的緩衝區。

## 工程提醒

- `.so` 是平台相關 binary，不應假設可跨 OS 或 CPU 架構共用。
- 發佈給其他人時，用 `python -m build` 從 sdist 建 wheel；`MANIFEST.in` 保留建置所需的 `_core.pyx` 和邊界驗證腳本。再把 wheel 安裝到乾淨環境並執行 `python check_boundaries.py`。
- `build_ext --inplace` 適合本機開發，不等於正式 release。
