"""Build the Colab bundle for the Mamba part of Phase 1 (training-set metrics).

    python diagnostics/make_colab_phase1.py

Writes build/colab_upload/diagnostics_code.zip (retrain/, diagnostics/, the fold
fixture and CODE_VERSION) and diagnostics/colab_phase1_mamba.ipynb. On Colab the
notebook reuses retrain_data.zip and the epoch-80 checkpoints already on Drive
under MyDrive/retrain_stage2 from the retraining run.
"""
from __future__ import annotations

import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "build" / "colab_upload" / "diagnostics_code.zip"
NB = ROOT / "diagnostics" / "colab_phase1_mamba.ipynb"

# The environment cell is copied from retrain/make_notebook.py (the setup that
# trained the Mamba checkpoints), so inference runs on the same versions.
ENV_CELL = (ROOT / "retrain" / "make_notebook.py").read_text(encoding="utf-8")
ENV_CELL = ENV_CELL[ENV_CELL.index('("code", """import glob, os, subprocess, sys') + len('("code", """'):]
ENV_CELL = ENV_CELL[:ENV_CELL.index('print(\'環境 OK\')"""') + len("print('環境 OK')")]

CELLS = [
    ("md", """# 第 1 階段：Mamba 的訓練集表現 (30 個 checkpoint)
依序由上往下執行；出現紅色錯誤就停下，把完整訊息貼回給 Claude。
開始前：執行階段 → 變更執行階段類型 → **T4 GPU**，執行階段版本選 **Python 3.12**。
需要的檔案：`MyDrive/retrain_stage2/diagnostics_code.zip` (這次新上傳)，以及重訓時已在 Drive 上的
`retrain_data.zip` 和 `out/seed*/epoch80/` checkpoint。"""),
    ("md", "## 第 1 格：確認 GPU、掛載 Drive"),
    ("code", """!nvidia-smi --query-gpu=name,memory.total --format=csv
from google.colab import drive
drive.mount('/content/drive')
!ls -l /content/drive/MyDrive/retrain_stage2/*.zip
!find /content/drive/MyDrive/retrain_stage2/out/seed*/epoch80 -path '*Mamba*' -name 'fold_*.pt' | wc -l   # 要是 30"""),
    ("md", "## 第 2 格：解壓程式與資料"),
    ("code", """!rm -rf /content/diag_code && mkdir -p /content/diag_code /content/data_local
!unzip -oq /content/drive/MyDrive/retrain_stage2/diagnostics_code.zip -d /content/diag_code
!unzip -oq /content/drive/MyDrive/retrain_stage2/retrain_data.zip -d /content/data_local
!cat /content/diag_code/retrain/CODE_VERSION"""),
    ("md", "## 第 3 格：安裝環境 (與重訓相同的版本)。結尾要印出「環境 OK」"),
    ("code", ENV_CELL),
    ("md", """## 第 4 格：對訓練集推論 (30 個 checkpoint，約 10 分鐘)
中斷就重跑這格；已完成的會自動略過。最後要看到 30 行結果。"""),
    ("code", """%cd /content/diag_code
!python -W ignore -u -m diagnostics.train_set_eval --data-root /content/data_local \\
  --ckpt-root /content/drive/MyDrive/retrain_stage2/out --scenarios A_Mamba,B_Mamba \\
  --out-dir /content/drive/MyDrive/retrain_stage2/phase1_train"""),
    ("md", """## 第 5 格：打包
應有 30 個 json 與 30 個 parquet。下載 Drive 上的 `retrain_stage2/phase1_train_mamba.zip` 交給 Claude。
**不要在 Colab 自己算彙整指標。**"""),
    ("code", """!find /content/drive/MyDrive/retrain_stage2/phase1_train -name 'fold_*.json' | wc -l
%cd /content/drive/MyDrive/retrain_stage2
!rm -f phase1_train_mamba.zip
!zip -qr phase1_train_mamba.zip phase1_train
!ls -lh phase1_train_mamba.zip"""),
]


def main() -> None:
    version = subprocess.check_output(["git", "-C", str(ROOT), "describe", "--always", "--dirty"], text=True).strip()
    ZIP.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for folder in ("retrain", "diagnostics"):
            for f in sorted((ROOT / folder).rglob("*.py")):
                if "__pycache__" not in f.parts:
                    z.write(f, f.relative_to(ROOT).as_posix())
        z.write(ROOT / "tests" / "fixtures" / "stage2_fold_split_truth.json", "tests/fixtures/stage2_fold_split_truth.json")
        z.writestr("retrain/CODE_VERSION", version + "\n")
    cells = []
    for kind, text in CELLS:
        lines = text.split("\n")
        cell = {"cell_type": "markdown" if kind == "md" else "code", "metadata": {},
                "source": [line + "\n" for line in lines[:-1]] + [lines[-1]]}
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    NB.write_text(json.dumps({"cells": cells, "nbformat": 4, "nbformat_minor": 0,
                              "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                                           "kernelspec": {"name": "python3", "display_name": "Python 3"}}},
                             ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("wrote", ZIP, "and", NB.name, "code version", version)


if __name__ == "__main__":
    main()
