# 重訓 (不在測試折上挑模型)

協定見 `docs/retraining_plan.md` (已定案)。固定 80 epoch，取最後模型；seed 42 / 43 / 44；切分不變。

## 內容

| 檔案 | 作用 |
|---|---|
| `protocol.py` | 凍結的協定常數 |
| `train_core.py` | 單折訓練；只收訓練資料，不評估、不早停 |
| `run.py` | 執行入口；開跑前比對 fold fixture 與輸入檔 MD5 |
| `make_fold_fixture.py` | 由原始訓練的 fold log 產生 `tests/fixtures/stage2_fold_split_truth.json` |
| `vendored/` | 第一階段 repo (commit `a586de4`) 原樣複製的模型與資料模組，不要修改 |

## 已驗證 (本機 CPU，2026-11-29)

- 61 檔資料重切的五折，與原始訓練紀錄逐欄一致 (A、B 兩策略)。
- 同 seed 訓練 1 個 epoch，A_BiLSTM 與 A_Transformer 的權重與原始 `Trainer.train_epoch` **逐位相同**。
- checkpoint 可由原始模型類別 `strict=True` 載入，`run_inference.py` 可讀。
- Mamba 與 GPU 路徑**尚未驗證** (本機無 CUDA)。

## Colab 執行

**照 `retrain/colab_retrain.ipynb` 逐格執行即可** (由 `make_notebook.py` 產生)。只需兩個 zip:
`retrain_code.zip` (下方指令) 與 `retrain_data.zip` (資料與跨粒度測試集)。使用筆記本時
推論以 `run_inference.py --retrain` 執行，**不需要第一階段程式碼**；下列指令僅供手動操作參考。

本機打包 (程式碼版本寫入 zip)：

```powershell
git archive -o build/retrain_code.zip --add-virtual-file="retrain/CODE_VERSION:$(git rev-parse --short HEAD)" HEAD retrain scripts/run_inference.py tests/fixtures/stage2_fold_split_truth.json
```

把 `build/retrain_code.zip` 上傳到 Drive。資料沿用原訓練的 `/content/data_local`
(須含 `labels/label_mapping.json` 與 `strategy_{a,b}/{sequences.pkl,vocab.json}`；MD5 不符會拒絕開跑)。

```bash
# Cell 1
!mkdir -p /content/retrain_code && cd /content/retrain_code && unzip -oq /content/drive/MyDrive/retrain_code.zip
!pip install -q scikit-learn==1.6.0      # 安裝後重啟 runtime

# Cell 2: 先做 smoke (1 epoch，只看能不能跑，不是結果)
%cd /content/retrain_code
!python -m retrain.run --data-root /content/data_local --out-dir /content/drive/MyDrive/retrain_stage2 \
    --scenarios A_BiLSTM,B_Transformer --seeds 42 --folds 0 --smoke

# Cell 3: BiLSTM + Transformer，60 折次 (估計約 3 小時；中斷後重跑同一行會接續)
!python -m retrain.run --data-root /content/data_local --out-dir /content/drive/MyDrive/retrain_stage2 \
    --scenarios A_BiLSTM,A_Transformer,B_BiLSTM,B_Transformer 2>&1 | tee -a /content/drive/MyDrive/retrain_stage2/train.log

# Cell 4: Mamba (先依 requirements-mamba.txt 備好 mamba_ssm 環境)
!python -m retrain.run --data-root /content/data_local --out-dir /content/drive/MyDrive/retrain_stage2 \
    --scenarios A_Mamba,B_Mamba 2>&1 | tee -a /content/drive/MyDrive/retrain_stage2/train.log
```

輸出目錄必須是新的；不要指向任何舊的 `phase_4*` 目錄。已完成的折會顯示 `SKIP`；
若全部都被跳過，程式以錯誤結束 (避免 CAV-014 那種靜默空跑)。

## 之後

### 1. 推論 (Colab GPU，需第一階段程式碼)

一律指定 `--out-dir`，否則會覆蓋舊預測。`--scenarios` 預設只有四個，Mamba 要明列。

```bash
!for S in 42 43 44; do for E in 80 40 20 10; do \
  python scripts/run_inference.py --checkpoint-dir $OUT/seed$S/epoch$E --out-dir $PRED/seed$S/epoch$E \
    --scenarios A_BiLSTM,A_Transformer,B_BiLSTM,B_Transformer,A_Mamba,B_Mamba \
    --paper1-root $PAPER1 --data-root /content/data_local; done; done
```

`run_inference.py` 已含在 zip 內。跨粒度測試集 `sequences/apt3_test_sequences_{a,b}.pkl`
(本機在 `data/processed/sequences/`) 須另外放到 `--data-root` 下；`labels/tid2tactic.json` 由腳本自行寫出。

### 2. 彙整 (本機或 Colab)

```bash
python -m retrain.analyze --pred-root <pred> --epoch 80 --out results/retrain_stage2   # 主要結果
python -m retrain.analyze --pred-root <pred> --epoch 40 --out results/retrain_stage2   # 敏感度，僅描述
```

`analyze.py` 在任何重訓結果出現之前寫成並 commit。它用原始的 60 個預測檔重現了
表 5-1、ΔF1 統計、12 個架構檢定、技術層與鏈位置數值 (`tests/test_retrain_analyze.py`)。
判定規則寫在程式內，**看到重訓結果後不要修改**；若發現程式錯誤，另開 commit 說明原因。

### 3. 重現性

對新 checkpoint 重做逐位重現檢查；舊的「30/30」宣稱不適用於新 checkpoint。

2026-11-30 已完成 (epoch 80，`retrain/verify_reinference.py`，結果在 `results/retrain_stage2/reinference_*.json`)：

| 比對 | 範圍 | 結果 |
|---|---|---|
| Colab T4 新執行階段重推論 vs 原推論 | 6 情境 × 5 折 × 3 seed，180 個檔 | 180/180 logits 逐位相同，指標 \|Δ\| = 0 |
| 本機 CPU 推論 vs Colab 推論 | BiLSTM、Transformer，120 個檔 | 預測與 Top-5 120/120 相同，指標 \|Δ\| = 0；logits 非逐位相同，最大差 6.5e-5 |

Mamba 只在 GPU 上驗證 (mamba-ssm kernel 需 CUDA)。
