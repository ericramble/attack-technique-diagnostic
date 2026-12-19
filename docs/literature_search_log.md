# 系統性文獻搜尋紀錄 (Google Scholar 與 Scopus)

搜尋日期：2026-12-17。執行：Claude Code 透過作者的 Chrome 瀏覽器 (Google Scholar 未登入；Scopus 經作者以學校帳號登入，代理網域 ntust.idm.oclc.org)。只讀取搜尋結果頁與摘要，未下載任何檔案。

## Google Scholar (年份 ≥ 2018，除另註；每組讀第 1 頁 10 筆)

| # | 查詢 | 第 1 頁中與本研究相關的新候選 |
|---|---|---|
| G1 | `"Sysmon" "ATT&CK" technique classification machine learning` | Dubey et al. (OTRF)；Smiliotopoulos & Kambourakis 2026 (IJIS)；Maniyat & BR 2025；Talpur et al. 2025；Rodríguez et al. 2024 |
| G2 | `"Mordor" dataset "ATT&CK" machine learning` | Imanimehr & Ebrahimi 2025 (Mordor)；Mukhanov et al. 2026 (OTRF)；Kriaa & Chaabane 2021；Soliman et al. (RANK) |
| G3 | `"Windows event logs" "ATT&CK" technique classification deep learning` | Sherif 2026 (IJCIC，HIDS 警示)；Esposito 2025 (學位論文)；Haque et al. 2026；Pavlychev et al. 2025 |
| G4 | `"Atomic Red Team" telemetry dataset technique classification` | Lupinacci et al. 2026 (即 Trace2ATT&CK)；Danho 2026 (學位論文)；Yuwono et al. 2026 |
| G5 | `"Security Datasets" OTRF "ATT&CK"` | SCOPE (Lee et al. 2026)；DiagChain 2026；Petrov 2026 (學位論文)；Dubey et al. |
| G6 | `"ATT&CK" technique logs "data leakage" cross-validation` | 無直接相關的新候選 (Sherif 2026 已列) |
| G7 | `"ATT&CK" "label noise" OR "noisy labels" host logs` (≥ 2018) | PROWL (Krishna et al.，提到擷取錄製的標籤雜訊)；Yang et al. 2024 (USENIX Security，網路警示) |
| G8 | `"Sysmon" "ATT&CK" technique "large language model" OR transformer classification` (≥ 2022) | Briffa et al. 2026；Katani 2026 |

## Scopus (TITLE-ABS-KEY；不限年份)

| # | 查詢 | 筆數 | 與本研究相關者 |
|---|---|---|---|
| S1 | `"ATT&CK" AND (sysmon OR "event log*" OR "host log*" OR mordor) AND (classif* OR "machine learning" OR "deep learning")` | 13 | Windows-APT 2025 (已列)；Maniyat & BR 2025；其餘為 APT 偵測、威脅獵捕，非技術分類 |
| S2 | `(mordor OR "security datasets" OR "atomic red team") AND ("machine learning" OR "deep learning" OR classif* OR "language model*")` | 355 | 太廣 ("security datasets" 為一般用語)，改為 S3 |
| S3 | `(mordor OR OTRF OR "atomic red team") AND ("machine learning" OR "deep learning" OR classif* OR "language model*")` | 18 | Chang & Chen 2027 (CCIS)；Yuwono et al. 2026；RANK；其餘多為同名詞誤中 (例如地名 Mordor) |
| S4 | `"ATT&CK" AND technique* AND (identif* OR classif* OR mapping) AND (log* OR telemetry) AND (leak* OR "cross-validation" OR split*)` | 8 | Chang & Chen 2027 (CCIS)：Wazuh 警示，Atomic Red Team 標註，21% 事件帶有 Atomic 測試痕跡 (artifact leakage) |

## 納入條件 (與草稿稽核表相同)

主機日誌、Windows 事件日誌、Sysmon、EDR 遙測、稽核日誌或 SIEM 警示對應到 ATT&CK 技術或戰術的機器學習、深度學習或 LLM 研究；安全領域機器學習的評估洩漏研究；以 Mordor／OTRF、Splunk Attack Data 或 Atomic Red Team 遙測做監督式學習的研究。只做網路流量、只做 APT 偵測而無技術分類、或只做威脅情報文字的研究不納入。
