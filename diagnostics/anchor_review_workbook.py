"""Workbook for the author's review of all 61 anchor-table entries (docs/diagnostic_study_plan.md
section 7, item 24).

    <python with openpyxl> -m diagnostics.anchor_review_workbook --raw-dir <61 raw files>

One row per source file: the drafted anchors, the processes each anchor matches (host and
command line), the processes of the resulting attack tree, the sequences kept, the drafting
notes, and the survey listing to check against. Three empty columns take the review.
Output: build/label_refine/anchor_review.xlsx
"""
from __future__ import annotations

import argparse
import json
import pickle
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from experiments.refine_labels import anchor_guids, closure, guid, raw_index, short_host

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "label_refine" / "anchor_review.xlsx"
MAX_TREE = 20

GUIDE = [
    "錨定表核對說明",
    "",
    "目的：精煉標籤 (L1) 依這份錨定表決定哪些序列屬於攻擊程序樹。老師要求 61 筆全部由作者親自核對，核對完成前不以 L1 訓練任何模型。",
    "錨定表由生成式 AI (Claude Code) 依協定第 11、12 點起草，起草時只看各檔的程序清單 (survey)，不看任何稽核判讀。",
    "",
    "每一列是一個原始檔。請核對：",
    "1. 錨定是否找到「真正執行該技術」的程序 (F、G 欄是錨定實際比對到的程序與命令列)。",
    "2. 有沒有漏掉同一技術的其他執行程序 (例如另一台主機上的遠端執行、C2 代理程式本身)。",
    "3. 攻擊程序樹 (H 欄) 裡是否混入明顯與攻擊無關的程序。",
    "必要時打開 M 欄的 survey 檔 (該檔全部程序與命令列的清單) 對照。",
    "",
    "請填 N、O、P 三欄：",
    "N 核對結果：正確／需修改／無法判斷 (下拉選單)。",
    "O 修改內容：需修改時寫明要新增、刪除或改成哪個錨定。指令錨定寫「cmd: 命令列片段 (主機)」，程序錨定寫「guid: ProcessGuid 片段」。",
    "P 備註：判斷理由，或其他想說明的事。",
    "",
    "填完後存檔，直接把檔案路徑告訴 Claude，或放回 build/label_refine/ 並告知檔名。Claude 會依你的修改更新錨定表、重新精煉標籤，並把核對結果記入協定。",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", required=True, type=Path)
    ap.add_argument("--data-root", default=ROOT / "build" / "retrain_data_x", type=Path)
    a = ap.parse_args()
    published = {s: pickle.load(open(a.data_root / f"strategy_{s}" / "sequences.pkl", "rb")) for s in "ab"}
    anchors = json.loads((ROOT / "experiments" / "label_anchors.json").read_text(encoding="utf-8"))["files"]
    report = json.loads((ROOT / "results" / "diagnostics" / "label_refine_report.json").read_text(encoding="utf-8"))
    names = {x["label_technique_id"]: x.get("label_technique_name") or "" for x in published["a"]}
    files, _ = raw_index(a.raw_dir)

    wb = Workbook()
    ws0 = wb.active
    ws0.title = "核對說明"
    for i, line in enumerate(GUIDE, 1):
        ws0.cell(i, 1, line).alignment = Alignment(wrap_text=True)
    ws0.column_dimensions["A"].width = 120
    ws0["A1"].font = Font(bold=True, size=14)

    ws = wb.create_sheet("錨定核對")
    head = ["編號", "原始檔", "技術", "技術名稱", "AI 信心", "錨定 (類型: 值 @主機)", "錨定比對到的程序 (主機: 命令列)",
            f"攻擊程序樹內的程序 (最多 {MAX_TREE} 個)", "樹內程序數", "保留序列 A", "保留序列 B", "AI 起草說明", "survey 檔",
            "核對結果", "修改內容", "備註"]
    ws.append(head)
    for i, name in enumerate(sorted(anchors), 1):
        spec, fx = anchors[name], files[name]
        seq_guids = {guid(x["process_guid"]) for s in "ab" for x in published[s]
                     if x["source_file"] == name and x.get("process_guid")}
        seeds, _ = anchor_guids(spec, fx, seq_guids | set(fx.host))      # as in refine_labels.refine
        tree = closure(seeds, fx)
        assert len(tree) == report["files"][name]["n_tree_processes"], name

        def show(g):
            cmds = fx.cmd.get(g)
            return f"{fx.host.get(g, '?')}: {cmds[0][1][:200]}" if cmds else f"{fx.host.get(g, '?')}: (無程序建立事件) {g[:13]}"

        anc = "\n".join(f"{x['type']}: {x['value']}" + (f" @{short_host(x['host'])}" if x.get("host") else "")
                        for x in spec["anchors"]) or "(無錨定：全部視為背景)"
        rep = report["files"][name]
        ws.append([i, name, spec["technique"], names.get(spec["technique"], ""), spec["confidence"], anc,
                   "\n".join(show(g) for g in sorted(seeds)),
                   "\n".join(show(g) for g in sorted(tree)[:MAX_TREE]) + ("\n…" if len(tree) > MAX_TREE else ""),
                   len(tree), f"{rep['strategy_a']['kept']}/{rep['strategy_a']['total']}",
                   f"{rep['strategy_b']['kept']}/{rep['strategy_b']['total']}", spec.get("notes", ""),
                   str(ROOT / "build" / "label_refine" / "survey" / name.replace(".json", ".txt")), None, None, None])
    widths = [6, 40, 11, 24, 8, 40, 60, 60, 8, 9, 9, 50, 30, 12, 40, 30]
    for col, w in zip("ABCDEFGHIJKLMNOP", widths):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=1):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for c in ws[1]:
        c.font = Font(bold=True)
    fill = PatternFill("solid", fgColor="FFF2CC")
    for r in range(1, ws.max_row + 1):
        for col in "NOP":
            ws[f"{col}{r}"].fill = fill
    dv = DataValidation(type="list", formula1='"正確,需修改,無法判斷"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"N2:N{ws.max_row}")
    ws.freeze_panes = "C2"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print("written", OUT, "rows", ws.max_row - 1)


if __name__ == "__main__":
    main()
