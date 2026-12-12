"""不需 openpyxl 也能讀 .xlsx：xlsx 是 zip 包著 XML。產生一個只含工作表 XML 的教學 ZIP 再讀回，並區分數值、字串與公式（標準函式庫）。

正式處理請用 openpyxl（本範例只是讓你理解檔案結構，以及「公式儲存格沒有快取值」的意義）。
"""
import io
import zipfile
import xml.etree.ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

SHEET = """<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>
<row r="1"><c r="A1" t="inlineStr"><is><t>點位</t></is></c><c r="B1" t="inlineStr"><is><t>位址</t></is></c><c r="C1" t="inlineStr"><is><t>讀值</t></is></c><c r="D1" t="inlineStr"><is><t>超溫</t></is></c></row>
<row r="2"><c r="A2" t="inlineStr"><is><t>AHU1_SAT</t></is></c><c r="B2" t="inlineStr"><is><t>001</t></is></c><c r="C2"><v>22.5</v></c><c r="D2" t="b"><f>C2&gt;24</f><v>0</v></c></row>
<row r="3"><c r="A3" t="inlineStr"><is><t>AHU2_SAT</t></is></c><c r="B3" t="inlineStr"><is><t>002</t></is></c><c r="C3"><v>25.2</v></c><c r="D3"><f>C3&gt;24</f></c></row>
</sheetData></worksheet>"""


def make_xlsx():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", SHEET)
    return buf.getvalue()


def read_cells(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    for c in root.iterfind(".//m:c", NS):
        ref, typ = c.get("r"), c.get("t")
        f, v = c.find("m:f", NS), c.find("m:v", NS)
        cache = v.text if v is not None and v.text else None   # 沒有 <v>、<v/>、<v></v> 都視為無結果
        if typ == "inlineStr":
            inline = c.find("m:is", NS)
            if inline is None:
                raise ValueError(f"{ref}: inlineStr 缺少 <is>")
            # 只讀直接文字或文字片段，排除 rPh 內的注音／讀音。
            chunks = []
            for child in inline:
                if child.tag == f"{{{NS['m']}}}t":
                    chunks.append(child.text or "")
                elif child.tag == f"{{{NS['m']}}}r":
                    run_text = child.find("m:t", NS)
                    if run_text is None:
                        raise ValueError(f"{ref}: 文字片段缺少 <t>")
                    chunks.append(run_text.text or "")
            yield ref, "字串", "".join(chunks)
        elif f is not None:
            if cache is None:
                yield ref, "公式", f"={f.text}，無已儲存的公式結果"
            else:
                yield ref, "公式", f"={f.text}，快取值 {cache}"
        elif typ == "s":
            yield ref, "共用字串索引", int(cache)             # 要再查 xl/sharedStrings.xml，不能當數值
        elif typ in (None, "n"):
            yield ref, "數值", float(cache)
        else:
            yield ref, f"其他型別 t={typ}", cache            # b 布林、e 錯誤、str 公式字串


if __name__ == "__main__":
    data = make_xlsx()
    print(f"xlsx 大小 {len(data)} bytes，內含：", zipfile.ZipFile(io.BytesIO(data)).namelist())
    for ref, kind, value in read_cells(data):
        print(f"{ref:<3} {kind}：{value}")
    print("注意 B2 是字串 '001'，不是數字 1；D3 無已儲存的公式結果。對完整 XLSX，data_only=True 可讀取已儲存結果，並不執行公式。")
