"""Generate retrain/colab_retrain.ipynb.   python retrain/make_notebook.py"""
from __future__ import annotations

import json
from pathlib import Path

CELLS = [
("md", """# 重訓 (固定 80 epoch, seed 42/43/44)
依序由上往下執行。每格成功才跑下一格；出現紅色錯誤就停下，把完整訊息貼回給 Claude。
開始前: 執行階段 → 變更執行階段類型 → **T4 GPU**。"""),

("md", "## 第 1 格: 確認拿到 GPU，掛載 Drive"),
("code", """!nvidia-smi --query-gpu=name,memory.total --format=csv
from google.colab import drive
drive.mount('/content/drive')
!ls -l /content/drive/MyDrive/retrain_stage2/*.zip"""),

("md", "## 第 2 格: 解壓程式與資料 (每次重新連線都要再跑)"),
("code", """!mkdir -p /content/retrain_code /content/data_local
!unzip -oq /content/drive/MyDrive/retrain_stage2/retrain_code.zip -d /content/retrain_code
!unzip -oq /content/drive/MyDrive/retrain_stage2/retrain_data.zip -d /content/data_local
!cat /content/retrain_code/retrain/CODE_VERSION
!find /content/data_local -type f | sort"""),

("md", """## 第 3 格: 看目前環境
原本的 Mamba 環境是 Python 3.12 / torch 2.11.0+cu128。把這格輸出記下來。
如果 Python 不是 3.12: 執行階段 → 變更執行階段類型 → 執行階段版本，選一個 Python 3.12 的版本
(Drive 上現成的 Mamba wheel 是 cp312)，再從第 1 格重來。"""),
("code", """!python --version
!python -c "import torch; print('torch', torch.__version__, 'cuda', torch.version.cuda)"
!find /content/drive/MyDrive -name '*.whl' \\( -name 'mamba_ssm*' -o -name 'causal_conv1d*' \\) 2>/dev/null"""),

("md", """## 第 4、5 格: 一次裝好環境 (每次換新執行階段都要跑；不需要重新啟動)
需要 T4 GPU、Python 3.12，且已跑過第 1 格 (Drive 已掛載)。結尾印出「環境 OK」才算成功。"""),
("code", """import glob, os, subprocess, sys
assert sys.version_info[:2] == (3, 12), '請改用 Python 3.12 的執行階段版本'
print(subprocess.run(['nvidia-smi', '-L'], capture_output=True, text=True, check=True).stdout)

def pip(*args):
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', *args])

pip('torch==2.11.0+cu128', '--extra-index-url', 'https://download.pytorch.org/whl/cu128')
wheels = []
for name in ('causal_conv1d-1.6.2.post1', 'mamba_ssm-2.3.2.post1'):
    found = sorted(glob.glob(f'/content/drive/MyDrive/**/{name}-cp312-*.whl', recursive=True))
    assert found, f'Drive 上找不到 {name} 的 cp312 wheel'
    wheels.append(found[-1])
print('wheels:', wheels)
pip('--no-deps', '--force-reinstall', *wheels)
pip('einops', 'triton')
pip('--no-deps', '--force-reinstall', 'scikit-learn==1.6.0')   # 放最後，避免被其他套件換掉

check = (
    "import torch, sklearn, pandas, pyarrow, scipy; from mamba_ssm import Mamba; "
    "print(torch.__version__, sklearn.__version__, torch.cuda.is_available(), pandas.__version__); "
    "assert sklearn.__version__ == '1.6.0' and torch.cuda.is_available(); "
    "m = Mamba(d_model=64).cuda(); print('mamba ok', m(torch.randn(2, 16, 64).cuda()).shape)"
)
r = subprocess.run(['python', '-c', check], capture_output=True, text=True)
print(r.stdout, r.stderr[-3000:])
assert r.returncode == 0, '環境檢查失敗'
print('環境 OK')"""),

("md", """## 第 7 格: smoke 測試 (每個情境 1 折 1 epoch，約幾分鐘)
只確認能跑，**不是結果**。最後要看到 `trained 6, skipped 0`。"""),
("code", """%cd /content/retrain_code
!python -m retrain.run --data-root /content/data_local --out-dir /content/smoke_out --seeds 42 --folds 0 --smoke"""),

("md", """## 第 8 格: 正式訓練 BiLSTM 與 Transformer (60 折次，估計約 3 小時)
斷線就重新連線，跑第 1、2 格，再跑這格；已完成的折會顯示 SKIP。
最後要看到 `trained N, skipped M` 且 N+M = 60。"""),
("code", """%cd /content/retrain_code
!mkdir -p /content/drive/MyDrive/retrain_stage2/out
!python -u -m retrain.run --data-root /content/data_local --out-dir /content/drive/MyDrive/retrain_stage2/out \\
  --scenarios A_BiLSTM,A_Transformer,B_BiLSTM,B_Transformer 2>&1 | tee -a /content/drive/MyDrive/retrain_stage2/out/train.log"""),

("md", "## 第 9 格: 正式訓練 Mamba (30 折次)。最後 N+M = 30"),
("code", """%cd /content/retrain_code
!python -u -m retrain.run --data-root /content/data_local --out-dir /content/drive/MyDrive/retrain_stage2/out \\
  --scenarios A_Mamba,B_Mamba 2>&1 | tee -a /content/drive/MyDrive/retrain_stage2/out/train.log"""),

("md", "## 第 10 格: 確認 90 折次都完成"),
("code", """!find /content/drive/MyDrive/retrain_stage2/out/seed*/runs -name 'fold_*.json' | wc -l   # 要是 90
!find /content/drive/MyDrive/retrain_stage2/out/seed* -name 'fold_*.pt' | wc -l            # 要是 360"""),

("md", "## 第 11 格: 推論 (同粒度 + 跨粒度)。中斷就整格重跑"),
("code", """%cd /content/retrain_code
import subprocess
ROOT = '/content/drive/MyDrive/retrain_stage2'
ALL = 'A_BiLSTM,A_Transformer,B_BiLSTM,B_Transformer,A_Mamba,B_Mamba'
for seed in (42, 43, 44):
    for epoch in (80, 40, 20, 10):
        tag = f'seed{seed}/epoch{epoch:02d}'
        r = subprocess.run(['python', 'scripts/run_inference.py', '--retrain',
                            '--checkpoint-dir', f'{ROOT}/out/{tag}', '--out-dir', f'{ROOT}/preds/{tag}',
                            '--data-root', '/content/data_local', '--scenarios', ALL],
                           capture_output=True, text=True)
        missing = [l for l in r.stdout.splitlines() if l.startswith(('[missing]', '[skip]'))]
        print(tag, 'exit', r.returncode, 'missing/skipped', len(missing))
        if r.returncode or missing:
            print(r.stdout[-2000:], r.stderr[-3000:]); raise SystemExit('stop')"""),

("md", """## 第 12 格: 打包給本機彙整
應有 720 個 parquet。下載 Drive 上的 `retrain_stage2/retrain_results.zip`。
**不要在 Colab 自己算指標**；下載後交給 Claude 用已定稿的 `retrain/analyze.py` 處理。"""),
("code", """!find /content/drive/MyDrive/retrain_stage2/preds -name 'preds_*.parquet' | wc -l
%cd /content/drive/MyDrive/retrain_stage2
!rm -f retrain_results.zip
!zip -qr retrain_results.zip preds out/seed*/runs out/train.log -x '*/_cross_infer_cache/*'
!ls -lh retrain_results.zip"""),

("md", """## 第 13 格: 重現檢查 — 在新的執行階段重做 epoch 80 推論
請先「執行階段 → 中斷連線並刪除執行階段」，重新連線後跑第 1 格、第 2 格、安裝格，再跑這格。
輸出到 `preds_rerun/`，不會覆蓋 `preds/`。12 行都要是 `exit 0 missing/skipped 0`。"""),
("code", """%cd /content/retrain_code
import subprocess
ROOT = '/content/drive/MyDrive/retrain_stage2'
ALL = 'A_BiLSTM,A_Transformer,B_BiLSTM,B_Transformer,A_Mamba,B_Mamba'
for seed in (42, 43, 44):
    tag = f'seed{seed}/epoch80'
    r = subprocess.run(['python', 'scripts/run_inference.py', '--retrain',
                        '--checkpoint-dir', f'{ROOT}/out/{tag}', '--out-dir', f'{ROOT}/preds_rerun/{tag}',
                        '--data-root', '/content/data_local', '--scenarios', ALL],
                       capture_output=True, text=True)
    missing = [l for l in r.stdout.splitlines() if l.startswith(('[missing]', '[skip]'))]
    print(tag, 'exit', r.returncode, 'missing/skipped', len(missing))
    if r.returncode or missing:
        print(r.stdout[-2000:], r.stderr[-3000:]); raise SystemExit('stop')"""),

("md", """## 第 14 格: 打包重現檢查用的檔案
應有 180 個 parquet 與 90 個 checkpoint。下載 `retrain_stage2/reinference_check.zip`。"""),
("code", """!find /content/drive/MyDrive/retrain_stage2/preds_rerun -name 'preds_*.parquet' | wc -l
!find /content/drive/MyDrive/retrain_stage2/out/seed*/epoch80 -name 'fold_*.pt' | wc -l
%cd /content/drive/MyDrive/retrain_stage2
!rm -f reinference_check.zip
!zip -qr reinference_check.zip preds_rerun out/seed*/epoch80 -x '*/_cross_infer_cache/*'
!ls -lh reinference_check.zip"""),
]


def main() -> None:
    cells = []
    for kind, text in CELLS:
        lines = text.split("\n")
        source = [line + "\n" for line in lines[:-1]] + [lines[-1]]
        cell = {"cell_type": "markdown" if kind == "md" else "code", "metadata": {}, "source": source}
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    notebook = {"cells": cells, "nbformat": 4, "nbformat_minor": 0,
                "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                             "kernelspec": {"name": "python3", "display_name": "Python 3"}}}
    target = Path(__file__).with_name("colab_retrain.ipynb")
    target.write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("wrote", target.name, len(cells), "cells")


if __name__ == "__main__":
    main()
