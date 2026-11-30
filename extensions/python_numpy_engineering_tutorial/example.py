"""NumPy 向量化：一次計算 24 小時 × 6 台冰機的冷量、kW/RT，並用遮罩排除無效資料（需 numpy）。"""
import numpy as np

rng = np.random.default_rng(42)                 # 固定種子，輸出可重現
hours, chillers = 24, 6
flow = rng.uniform(30, 50, (hours, chillers))                 # L/s
t_ret = rng.uniform(11.5, 13.0, (hours, chillers))
t_sup = rng.uniform(6.8, 7.2, (hours, chillers))
kw = rng.uniform(120, 190, (hours, chillers))
kw[3:5, 2] = 0.0                               # 第 3 台在 03:00–05:00 停機
t_ret[10, 4] = np.nan                          # 感測器缺值

def valid_samples(kw, rt, delta_t):
    return np.isfinite(kw) & (kw > 5) & np.isfinite(rt) & (rt > 0) & (delta_t > 1.0)


def weighted_efficiency(kw, rt, valid, axis=None):
    power = np.sum(np.where(valid, kw, 0.0), axis=axis)
    cooling = np.sum(np.where(valid, rt, 0.0), axis=axis)
    return np.divide(power, cooling, out=np.full_like(cooling, np.nan, dtype=float),
                     where=cooling > 0)


if __name__ == "__main__":
    print("numpy", np.__version__.split(".")[0] + ".x")
    rt = flow * 4.186 * (t_ret - t_sup) / 3.517              # 廣播運算：整個 24×6 陣列一次算完
    valid = valid_samples(kw, rt, t_ret - t_sup)
    kw_per_rt = np.divide(kw, rt, out=np.full_like(rt, np.nan), where=valid)
    print("無效筆數：", int((~valid).sum()), "（停機 2 筆 + 缺值 1 筆）")
    daily = weighted_efficiency(kw, rt, valid, axis=0)
    for i, v in enumerate(daily, 1):
        print(f"冰機 {i}：日平均 {v:.3f} kW/RT" if np.isfinite(v) else f"冰機 {i}：無有效冷量，不列排名")
    if np.isfinite(daily).any():
        best = int(np.nanargmin(daily)) + 1
        plant = weighted_efficiency(kw, rt, valid)
        print(f"最有效率：冰機 {best}；全廠加權 {plant:.3f} kW/RT")
        print(f"錯誤示範：直接平均每小時 kW/RT = {np.nanmean(kw_per_rt):.3f}（未以冷量加權）")
    else:
        print("沒有足夠資料計算全廠 kW/RT，也不列排名。")
