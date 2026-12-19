"""Consensus worksheet for the rows where the two lab members disagree
(docs/diagnostic_study_plan.md section 7, item 48).

    .venv/Scripts/python.exe -m diagnostics.consensus_workbook

Rows: audit ids where results/diagnostics/label_audit/second_rater_judgments.csv (lab
member 1) and third_rater_judgments.csv (lab member 2) differ. Event columns come from the
blank 40-row form; the AI-assisted first rating is NOT included. Yellow columns are for
the consensus label, its reason, and whether the author had to decide.
Output: build/label_audit/共識判讀_分歧條目.xlsx
"""
from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
LA = ROOT / "results" / "diagnostics" / "label_audit"
BLANK = ROOT / "build" / "label_audit" / "標籤判讀_40條_空白_第二位同學.xlsx"
OUT = ROOT / "build" / "label_audit" / "共識判讀_分歧條目.xlsx"
CATS = ["相關", "可能相關", "無關", "無法判斷"]


def read(name):
    return {int(r["audit_id"]): r for r in csv.DictReader(open(LA / name, encoding="utf-8"))}


def main() -> None:
    h1, h2 = read("second_rater_judgments.csv"), read("third_rater_judgments.csv")
    ids = sorted(i for i in h1 if h1[i]["judgment"] != h2[i]["judgment"])
    src = load_workbook(BLANK)
    audit = list(src["audit"].iter_rows(values_only=True))
    head, rows = list(audit[0][:11]), {int(r[0]): r for r in audit[1:]}
    files = {rows[i][4] for i in ids}

    wb = Workbook()
    ins = wb.active
    ins.title = "說明"
    for line in [
        "分歧條目的共識判讀 (分析計畫第 48 點)",
        "",
        f"兩位同學在 40 條中有 {len(ids)} 條判讀不同。請兩位一起重看這幾條的事件內容，討論後給出一個共識判讀。",
        "",
        "規則：",
        "1. 只看工作表中的事件內容 (「分歧條目」與「file_context」兩個工作表)，不使用 AI 工具，也不看任何模型結果。",
        "2. 判讀類別與上次相同，定義見「codebook」工作表：相關／可能相關／無關／無法判斷。",
        "3. 每條在黃色欄填寫：共識判讀 (下拉選單)、共識理由 (一兩句)。",
        "4. 討論後仍無法達成共識時，由作者裁定，並在「作者裁定」欄填「是」。",
        "5. 原本兩人的判讀與理由列在表中供參考，請不要修改。",
        "",
        "完成後存檔，交回作者。",
    ]:
        ins.append([line])
    ins.column_dimensions["A"].width = 110
    ins["A1"].font = Font(bold=True, size=13)

    ws = wb.create_sheet("分歧條目")
    cols = head + ["同學一判讀", "同學一理由", "同學二判讀", "同學二理由", "共識判讀", "共識理由", "作者裁定 (是／否)"]
    ws.append(cols)
    for i in ids:
        ws.append(list(rows[i][:11]) + [h1[i]["judgment"], h1[i]["reason"], h2[i]["judgment"], h2[i]["reason"], None, None, None])
    yellow = PatternFill("solid", fgColor="FFF2CC")
    for c in range(len(head) + 5, len(cols) + 1):
        for r in range(1, len(ids) + 2):
            ws.cell(r, c).fill = yellow
    for c in range(1, len(cols) + 1):
        ws.cell(1, c).font = Font(bold=True)
        for r in range(2, len(ids) + 2):
            ws.cell(r, c).alignment = Alignment(wrap_text=True, vertical="top")
    widths = {"event_details (up to 25)": 70, "process_and_parent (EID 1 of this process)": 45, "同學一理由": 40, "同學二理由": 40, "共識理由": 40}
    for c, name in enumerate(cols, 1):
        ws.column_dimensions[ws.cell(1, c).column_letter].width = next((w for k, w in widths.items() if str(name).startswith(k[:20])), 16)
    dv = DataValidation(type="list", formula1='"' + ",".join(CATS) + '"', allow_blank=True)
    dv2 = DataValidation(type="list", formula1='"是,否"', allow_blank=True)
    ws.add_data_validation(dv)
    ws.add_data_validation(dv2)
    letter = ws.cell(1, len(head) + 5).column_letter
    dv.add(f"{letter}2:{letter}{len(ids) + 1}")
    letter2 = ws.cell(1, len(cols)).column_letter
    dv2.add(f"{letter2}2:{letter2}{len(ids) + 1}")
    ws.freeze_panes = "B2"

    fc = wb.create_sheet("file_context")
    ctx = list(src["file_context"].iter_rows(values_only=True))
    fc.append(list(ctx[0]))
    for r in ctx[1:]:
        if r[0] in files:
            fc.append(list(r))
    cb = wb.create_sheet("codebook")
    for r in src["codebook"].iter_rows(values_only=True):
        cb.append(list(r))
    wb.save(OUT)
    print(OUT, len(ids), "rows; ids", ids)


if __name__ == "__main__":
    main()
