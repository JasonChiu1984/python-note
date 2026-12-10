"""流量計訊號換算：4–20 mA（線性與差壓開方）、小流量切除、脈衝累計器溢位處理（標準函式庫）。"""
import math
from fractions import Fraction


def check_ma(ma):
    """NAMUR NE43：3.8–20.5 mA 為量測範圍；≤3.6 或 ≥21 mA 為故障訊號；其間為超出量測範圍。"""
    if not math.isfinite(ma):
        raise ValueError("電流須為有限值；遺失或無效讀值不得當作零流量")
    if ma <= 3.6 or ma >= 21.0:
        raise ValueError(f"{ma} mA 為故障訊號（斷線、短路或變送器自診斷告警）")
    if ma < 3.8 or ma > 20.5:
        raise ValueError(f"{ma} mA 超出量測範圍（飽和），數值不可信")


def ma_to_flow_linear(ma, span):
    check_ma(ma)
    check_span(span)
    pct = max(0.0, (ma - 4) / 16)
    return pct * span


def check_span(span):
    if not math.isfinite(span) or span <= 0:
        raise ValueError("滿量程須為有限值且大於零")


def ma_to_flow_dp(ma, span, cutoff_pct=0.05):
    """差壓式未線性化：流量 ∝ √差壓。等於或低於切除點時歸零，避免零點雜訊被開方放大。"""
    check_ma(ma)
    check_span(span)
    if not 0 <= cutoff_pct <= 1:
        raise ValueError("切除比例須介於 0 與 1（含端點）")
    # Compare decimal readings exactly in the DP domain, before taking sqrt.
    dp_pct = max(Fraction(0), (Fraction(str(ma)) - 4) / 16)
    cutoff = Fraction(str(cutoff_pct))
    if dp_pct <= cutoff**2:
        return 0.0
    return math.sqrt(dp_pct) * span


def pulse_delta(prev, curr, rollover=65_536):
    """同一未重置計數器、實際增量小於 rollover 時，回傳脈衝增量。"""
    if not isinstance(rollover, int) or isinstance(rollover, bool) or rollover <= 0:
        raise ValueError("計數器模數必須為正整數")
    if any(not isinstance(v, int) or isinstance(v, bool) or not 0 <= v < rollover
           for v in (prev, curr)):
        raise ValueError("計數器讀值必須為介於 0 與模數減 1 之間的整數")
    if curr >= prev:
        return curr - prev
    return curr + rollover - prev


if __name__ == "__main__":
    span = 100.0                                   # m3/h
    print(" mA    線性 m3/h   開方未切除   開方含 5% 切除")
    for ma in (4.0, 4.04, 4.16, 8.0, 12.0, 20.0):
        print(f"{ma:5.2f} {ma_to_flow_linear(ma, span):9.2f} "
              f"{ma_to_flow_dp(ma, span, 0):12.2f} {ma_to_flow_dp(ma, span):14.2f}")
    for bad in (2.1, 20.8):
        try:
            ma_to_flow_linear(bad, span)
        except ValueError as e:
            print(f"{bad} mA：", e)

    k_factor = 10.0                                # 脈衝／m3
    readings = [65_210, 65_480, 65_530, 120, 410]  # 每 5 分鐘讀一次，第 4 筆溢位
    total = 0
    for a, b in zip(readings, readings[1:]):
        d = pulse_delta(a, b)
        total += d
        print(f"{a:>6} → {b:>6}：+{d:>4} 脈衝 = {d / k_factor:5.1f} m3")
    print(f"20 分鐘累計 {total} 脈衝 = {total / k_factor:.1f} m3，平均 {total / k_factor * 3:.1f} m3/h")
