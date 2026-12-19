"""Build the Colab bundle and notebook for deep-model cells of the factorial design.

    python experiments/make_colab.py --name phase4 --cells eid-orig-12,eid-orig-38

Writes build/colab_upload/experiments_code.zip (experiments/, retrain/, fixtures,
CODE_VERSION) and experiments/colab_<name>.ipynb. On Colab the notebook reuses
MyDrive/retrain_stage2/retrain_data.zip and writes results to
MyDrive/diag_study/results, resuming interrupted runs.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = (ROOT / "retrain" / "make_notebook.py").read_text(encoding="utf-8")
ENV = ENV[ENV.index('("code", """import glob, os, subprocess, sys') + len('("code", """'):]
ENV = ENV[:ENV.index("print('環境 OK')") + len("print('環境 OK')")]
DRIVE = "/content/drive/MyDrive"


def cells_for(name: str, cell_list, dedup: bool = False):
    res = "results_dedup" if dedup else "results"
    flag = " --dedup" if dedup else ""
    cells = [
        ("md", f"""# 診斷研究：{name} (深度模型)
依序由上往下執行；出現紅色錯誤就停下，把完整訊息貼回給 Claude。
開始前：執行階段 → 變更執行階段類型 → **T4 GPU**，執行階段版本選 **Python 3.12**。
需要：`MyDrive/diag_study/experiments_code.zip` (這次上傳) 與重訓時已在 Drive 的 `MyDrive/retrain_stage2/retrain_data.zip`。
斷線後：重新連線，跑第 1–3 格，再重跑中斷的那一格；已完成的會自動略過。"""),
        ("md", "## 第 1 格：GPU 與 Drive"),
        ("code", f"""!nvidia-smi --query-gpu=name,memory.total --format=csv
from google.colab import drive
drive.mount('/content/drive')
!ls -l {DRIVE}/diag_study/experiments_code.zip {DRIVE}/retrain_stage2/retrain_data.zip"""),
        ("md", "## 第 2 格：解壓程式與資料"),
        ("code", f"""!rm -rf /content/exp_code && mkdir -p /content/exp_code /content/data_local {DRIVE}/diag_study/{res}
!unzip -oq {DRIVE}/diag_study/experiments_code.zip -d /content/exp_code
!unzip -oq {DRIVE}/retrain_stage2/retrain_data.zip -d /content/data_local
!cat /content/exp_code/experiments/CODE_VERSION"""),
        ("md", "## 第 3 格：安裝環境 (與重訓相同版本)，另裝 pytest。結尾要印出「環境 OK」"),
        ("code", ENV + "\npip('pytest')"),
        ("md", "## 第 4 格：框架自我檢查 (切分、詞彙表、truncation)。要看到 passed，且沒有 failed"),
        ("code", """%cd /content/exp_code
!RETRAIN_DATA=/content/data_local python -m pytest tests/test_experiments.py -q -p no:cacheprovider"""),
    ]
    for i, cell in enumerate(cell_list, start=5):
        feature, labels, classes = cell.split("-")
        cells += [
            ("md", f"## 第 {i} 格：{cell} 的 BiLSTM、Transformer、Mamba (兩策略 × 3 seed × 5 折 = 90 次訓練；約 3–4 小時)"),
            ("code", f"""%cd /content/exp_code
!python -W ignore -u -m experiments.run --data-root /content/data_local --feature {feature} --labels {labels} \\
  --classes {classes} --models BiLSTM,Transformer,Mamba{flag} --out {DRIVE}/diag_study/{res} 2>&1 | tee -a {DRIVE}/diag_study/{res}/{name}.log
!find {DRIVE}/diag_study/{res}/{cell} -name 'fold_*.json' -path '*seed*' | wc -l   # 完成時要是 90"""),
        ]
    cells += [
        ("md", f"## 最後一格：打包。下載 `MyDrive/diag_study/{name}_results.zip` 交給 Claude；**不要在 Colab 算指標**"),
        ("code", f"""%cd {DRIVE}/diag_study
!rm -f {name}_results.zip
!zip -qr {name}_results.zip {" ".join(f"{res}/{c}" for c in cell_list)} {res}/{name}.log
!ls -lh {name}_results.zip"""),
    ]
    return cells


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--cells", required=True)
    ap.add_argument("--dedup", action="store_true", help="leave out the duplicate raw-file copies (plan 7.19)")
    a = ap.parse_args()
    cell_list = a.cells.split(",")
    version = subprocess.check_output(["git", "-C", str(ROOT), "describe", "--always", "--dirty"], text=True).strip()
    zpath = ROOT / "build" / "colab_upload" / "experiments_code.zip"
    zpath.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for folder in ("experiments", "retrain"):
            for f in sorted((ROOT / folder).rglob("*.py")):
                if "__pycache__" not in f.parts:
                    z.write(f, f.relative_to(ROOT).as_posix())
        for f in ("tests/test_experiments.py", "tests/fixtures/stage2_fold_split_truth.json",
                  "tests/fixtures/stage2_file_folds.json"):
            z.write(ROOT / f, f)
        z.writestr("tests/__init__.py", "")
        if any(c.startswith("template-") for c in cell_list):
            for s in ("a", "b"):
                f = ROOT / "data" / "variants" / "template" / f"strategy_{s}.pkl"
                if not f.exists():
                    raise SystemExit(f"{f} missing: run experiments.build_template_variant first")
                z.write(f, f.relative_to(ROOT).as_posix())
            z.write(ROOT / "data" / "variants" / "template" / "build_report.json",
                    "data/variants/template/build_report.json")
        z.writestr("experiments/CODE_VERSION", version + "\n")
        z.writestr("retrain/CODE_VERSION", version + "\n")
    nb = []
    for kind, text in cells_for(a.name, cell_list, a.dedup):
        lines = text.split("\n")
        c = {"cell_type": "markdown" if kind == "md" else "code", "metadata": {},
             "source": [l + "\n" for l in lines[:-1]] + [lines[-1]]}
        if kind == "code":
            c.update(execution_count=None, outputs=[])
        nb.append(c)
    out = ROOT / "experiments" / f"colab_{a.name}.ipynb"
    out.write_text(json.dumps({"cells": nb, "nbformat": 4, "nbformat_minor": 0,
                               "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                                            "kernelspec": {"name": "python3", "display_name": "Python 3"}}},
                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("wrote", zpath, out.name, "version", version)


if __name__ == "__main__":
    main()
