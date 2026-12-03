"""三段 store-and-forward 鏈路的 Modbus TCP 交易預算；純離線算例。"""
ETH_OVERHEAD = 14 + 4  # MAC 標頭與 FCS
PREAMBLE_SFD = 8       # 單幀傳畢時間不計後續 IFG
IP_TCP = 20 + 20       # IPv4、TCP 皆無選項
MBAP = 7


def frame_bytes(pdu_len):
    return max(64, ETH_OVERHEAD + IP_TCP + MBAP + pdu_len)


def serialization_us(frame, mbps):
    return (frame + PREAMBLE_SFD) * 8 / mbps


def transaction_us(registers, mbps, *, device_us=4000.0):
    request = frame_bytes(5)  # FC03：功能碼 1＋起始位址 2＋數量 2
    response = frame_bytes(2 + registers * 2)
    # PLC/輪詢端—交換器 A—交換器 B—電表：去回各三段。
    wire = 3 * (serialization_us(request, mbps) + serialization_us(response, mbps))
    # 只計收完該幀至開始轉送的額外處理，避免重複計入鏈路序列化。
    switch = 2 * 2 * {100: 5.0, 1000: 1.0}[mbps]
    return wire, switch, wire + switch + device_us


if __name__ == "__main__":
    for regs in (10, 125):
        print(f"讀 {regs} 個暫存器：請求幀 {frame_bytes(5)} B，回應幀 {frame_bytes(2 + 2 * regs)} B")
        for mbps in (100, 1000):
            wire, switch, total = transaction_us(regs, mbps)
            print(f"  {mbps:>4} Mbps：三段來回序列化 {wire:6.3f} µs＋交換器 {switch:4.1f} µs＋設備 4000 µs"
                  f" = {total / 1000:.3f} ms（序列化占 {wire / total:.2%}）")
    print(f"60 台 × 5 次依序交易：100M 的模型預算約 {60 * 5 * transaction_us(10, 100)[2] / 1e6:.2f} s")
    print("不含排隊、傳播、重送及額外 TCP 流量；現場用相同邊界的時間戳驗證。")
