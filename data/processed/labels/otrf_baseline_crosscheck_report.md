# OTRF Baseline Cross-Check Report

**Phase 1.3 B4-α 階段 3 對照驗證**
**生成日期**: 2026-05-12
**基於**:
- 階段 1 凍結快照: `paper2_label_mapping_research_judgement.json` (25 entries)
- 階段 2 OTRF 索引: `otrf_metadata_index.json` (20 matched + 5 unmatched)
- 階段 3 中間結果: `otrf_baseline_crosscheck_intermediate.json` (五分類)

**路徑 D 約束**: 主來源研究判斷,OTRF 對照,最終決策權研究判斷。

---

## 1. 概覽

| 指標 | 數值 |
|---|---|
| 階段 1 研究判斷 entries 總數 | 25 |
| OTRF metadata 有對照 (matched) | 20 |
| OTRF metadata 無對照 (unmatched) | 5 |
| EXACT_MATCH 數 | 16 |
| 不一致 (需 Step 3b 二次研判) | 4 |
| 一致率 (EXACT_MATCH / 20 matched) | **80%** |
| Step 3b 後階段 1 結果有修正 | **0 個** (全部維持研究判斷) |

**結論前置**: 階段 1 研究判斷在 OTRF 對照後 **無任何 entry 須修正**,B4-α 最終整合可直接採用 階段 1 凍結值。

---

## 2. Step 3a 五分類完整清單

### 2.1 EXACT_MATCH (16 筆)

| prefix | research_tid | otrf_tid | research_confidence |
|---|---|---|---|
| empire_dllinjection_LoadLibrary_CreateRemoteThread | T1055.001 | T1055.001 | high |
| empire_launcher_sct_regsvr32 | T1218.010 | T1218.010 | medium |
| empire_launcher_vbs | T1059.005 | T1059.005 | high |
| empire_mimikatz_sam_access | T1003.002 | T1003.002 | high |
| empire_persistence_registry_modification_run_keys_elevated_user | T1547.001 | T1547.001 | high |
| empire_persistence_registry_modification_run_keys_standard_user | T1547.001 | T1547.001 | high |
| empire_powerdump_sam_access | T1003.002 | T1003.002 | high |
| empire_psremoting_stager | T1021.006 | T1021.006 | medium |
| empire_schtasks_creation_execution_elevated_user | T1053.005 | T1053.005 | high |
| empire_schtasks_creation_standard_user | T1053.005 | T1053.005 | high |
| empire_shell_net_local_users | T1087.001 | T1087.001 | high |
| empire_shell_net_localgroup_administrators | T1069.001 | T1069.001 | medium |
| empire_shell_reg_dump_sam | T1003.002 | T1003.002 | high |
| empire_uac_shellapi_fodhelper | T1548.002 | T1548.002 | high |
| empire_wmi_dcerpc_wmi_IWbemServices_ExecMethod | T1047 | T1047 | high (downgraded to medium per stage1 due to COM tension) |
| empire_wmi_local_event_subscriptions_elevated_user | T1546.003 | T1546.003 | high |

**注意**: 部分 medium confidence 的研究判斷與 OTRF 完全一致 (e.g., T1218.010、T1069.001、T1021.006、T1047)。
這代表階段 1 medium 標註是 reasoning 端的多技術張力反映,而非 TID 不確定;OTRF 對照進一步背書這些 TID 是該檔最廣為接受的標籤。

### 2.2 RESEARCH_MORE_SPECIFIC (0 筆)

無 entries。

### 2.3 OTRF_MORE_SPECIFIC (0 筆)

無 entries。

### 2.4 DIFFERENT_SUBTECHNIQUE (2 筆)

| prefix | research_tid | otrf_tid |
|---|---|---|
| empire_mimikatz_extract_keys | T1003.001 (LSASS Memory) | T1003.004 (LSA Secrets) |
| empire_psinject_PEinjection | T1055.002 (PE Injection) | T1055.003 (Thread Execution Hijacking) |

兩筆均待 Step 3b 二次研判。

### 2.5 DIFFERENT_PARENT (2 筆)

| prefix | research_tid | otrf_tid |
|---|---|---|
| empire_psexec_dcerpc_tcp_svcctl | T1569.002 (Service Execution) | T1021 (Remote Services 主技術) |
| empire_smbexec_dcerpc_smb_svcctl | T1569.002 (Service Execution) | T1021.002 (SMB/Windows Admin Shares) |

兩筆均待 Step 3b 二次研判。

---

## 3. Step 3b 二次研判決策表

對 4 個不一致 entries 重 fetch MITRE v15.1 官方頁面 + 評估 OTRF 標註合理性,
依路徑 D 不一致時最終決策權在研究判斷的原則做決策。

### 3.1 `empire_mimikatz_extract_keys`

| 欄位 | 值 |
|---|---|
| original_research_tid | T1003.001 (OS Credential Dumping: LSASS Memory) |
| otrf_tid | T1003.004 (OS Credential Dumping: LSA Secrets) |
| **final_tid** | **T1003.001 (維持研究判斷)** |
| decision | OTRF 標註錯誤,研究判斷正確 |

**decision_reason**:
二次 fetch MITRE T1003.004 確認該 sub-technique 描述為「LSA secrets stored in the registry at `HKEY_LOCAL_MACHINE\SECURITY\Policy\Secrets`」 — 屬 **registry-based** secrets 提取,不涵蓋 LSASS process memory 的 Kerberos key 提取。Mimikatz `sekurlsa::ekeys` 命令是從 LSASS process memory 提取 Kerberos AES/RC4 encryption keys (透過 mimikatz 注入 LSASS),屬 **T1003.001 LSASS Memory** 範疇。MITRE 官方描述明確區分 LSASS Memory (process) vs LSA Secrets (registry),OTRF 在此 yaml 標 T1003.004 為錯誤分類 (可能誤認 sekurlsa 涉 LSA Secrets)。

### 3.2 `empire_psinject_PEinjection`

| 欄位 | 值 |
|---|---|
| original_research_tid | T1055.002 (Process Injection: Portable Executable Injection) |
| otrf_tid | T1055.003 (Process Injection: Thread Execution Hijacking) |
| **final_tid** | **T1055.002 (維持研究判斷)** |
| decision | OTRF 標註錯誤,研究判斷正確 |

**decision_reason**:
二次 fetch MITRE T1055.003 確認 Thread Execution Hijacking 描述為:「A handle to an existing victim process is first created with native Windows API calls such as `OpenThread`. At this point the process can be suspended then written to, realigned to the injected code, and resumed via `SuspendThread`, `VirtualAllocEx`, `WriteProcessMemory`, `SetThreadContext`, then `ResumeThread`」 — 核心為**劫持已存 thread 的執行流**,不涵蓋 PE injection。Empire psinject PEinjection 模組 (PowerSploit Invoke-ReflectivePEInjection) 是 reflective PE 載入:VirtualAllocEx + WriteProcessMemory + 新建 thread 執行,完全對齊 **T1055.002 PE Injection** 描述「PE injection is commonly performed by copying code...into the virtual address space of the target process before invoking it via a new thread」。OTRF 標 T1055.003 為錯誤分類。

### 3.3 `empire_psexec_dcerpc_tcp_svcctl`

| 欄位 | 值 |
|---|---|
| original_research_tid | T1569.002 (System Services: Service Execution) |
| otrf_tid | T1021 (Remote Services 主技術,**無 sub-technique**) |
| **final_tid** | **T1569.002 (維持研究判斷)** |
| decision | OTRF 標註過於籠統且不對齊 transport,研究判斷更精確 |

**decision_reason**:
OTRF 標 T1021 為 Remote Services **主技術 (無 sub-technique)**,在 sub-technique 粒度層級不夠精確。本檔 transport 為 TCP DCE/RPC,不對應 T1021 任一 sub-technique (T1021.001 RDP / T1021.002 SMB / T1021.003 DCOM / T1021.004 SSH / T1021.005 VNC / T1021.006 WinRM),故 OTRF 退而標主技術。研究判斷基於本檔機制核心為**透過 svcctl service control manager 建立遠端服務執行**,選擇 T1569.002 Service Execution (與 PsExec 同機制),sub-technique 粒度更精確且 MITRE T1569.002 procedure 直接點名 PsExec 模式。

### 3.4 `empire_smbexec_dcerpc_smb_svcctl`

| 欄位 | 值 |
|---|---|
| original_research_tid | T1569.002 (System Services: Service Execution) |
| otrf_tid | T1021.002 (Remote Services: SMB/Windows Admin Shares) |
| **final_tid** | **T1569.002 (維持研究判斷)** |
| decision | 雙映射張力,選 mechanism-focused 對齊 PsExec entry 一致性 |

**decision_reason**:
階段 1 confidence=medium 已反映 T1569.002 (mechanism-focused) vs T1021.002 (transport-focused) 雙映射張力 — **兩個 TID 都合理**,差別在研究設計選擇。SMBExec 機制與 PsExec 完全相同 (svcctl service execution),僅 transport 不同 (SMB pipe vs TCP DCE/RPC)。為跨檔一致性 (與 `empire_psexec_dcerpc_tcp_svcctl` 同機制應同 TID),維持 T1569.002 mechanism-focused 風格。OTRF 採 T1021.002 transport-focused 不錯但與 psexec entry 風格分歧。Manuscript 須敘事:「we label both PsExec (TCP DCE/RPC) and SMBExec (SMB pipe) as T1569.002 Service Execution because the underlying mechanism is identical (svcctl service control manager); the transport differs but the technique is shared.」

### Step 3b 決策摘要

| prefix | original_research_tid | otrf_tid | final_tid | 決策類型 |
|---|---|---|---|---|
| empire_mimikatz_extract_keys | T1003.001 | T1003.004 | T1003.001 | OTRF 標註錯誤 |
| empire_psinject_PEinjection | T1055.002 | T1055.003 | T1055.002 | OTRF 標註錯誤 |
| empire_psexec_dcerpc_tcp_svcctl | T1569.002 | T1021 | T1569.002 | OTRF 不夠精確 |
| empire_smbexec_dcerpc_smb_svcctl | T1569.002 | T1021.002 | T1569.002 | 研究設計選擇 (一致性) |

**4/4 維持研究判斷,0 個被 OTRF 修正**。這對齊路徑 D「主來源研究判斷,OTRF 為對照」的設計意圖。

---

## 4. Step 3c 無 OTRF 對照標記 (5 筆)

5 個 prefix 在 OTRF Security-Datasets `atomic/_metadata` 目錄無對應 SDWIN-yaml,僅作標記不對照:

| prefix | research_tid | research_confidence | otrf_status |
|---|---|---|---|
| empire_enable_rdp | T1021.001 | medium | no_metadata_available |
| empire_invoke_runas | T1134.002 | high | no_metadata_available |
| empire_mimikatz_opth | T1550.002 | high | no_metadata_available |
| empire_scm_dll_hijack_ikeext | T1574.001 | high | no_metadata_available |
| empire_wdigest_downgrade | T1003.001 | medium | no_metadata_available |

**otrf_note** (對所有 5 筆):
> OTRF Security-Datasets atomic/_metadata directory does not contain SDWIN-yaml for this dataset. Likely cause: 2019 early winlogbeat 6.x preECS data uploaded before OTRF's metadata system was established.

**事實層觀察**:
- 這 5 個 prefix === 階段 1 批次 1 的全部 5 個 winlogbeat 6.x preECS 檔
- 採集時間集中於 2019-03 至 2019-05 (early empire 2019)
- 對齊用戶 spec 對 OTRF 「2019 早期可能未補齊」的預判
- 這 5 個 entries 的 final_tid = research_tid (無 OTRF 對照可參考,純研究判斷凍結)

---

## 5. 對 B4-α 最終整合的指引

### 5.1 整合原則

階段 3 對照後,**全部 25 個 entries 的 final_tid = stage1_research_tid**。
B4-α 最終整合時,可直接從 `paper2_label_mapping_research_judgement.json` 取出 entries,
無須在 final label_mapping.json 中標記任何「階段 3 修正」。

### 5.2 階段 3 加值欄位 (供 B4-α 整合考量)

每個 entry 在 B4-α 整合進 label_mapping.json 時,**可選**附加以下欄位記錄階段 3 對照結果:

```json
{
  "empire_xxx_yyy": {
    "technique_id": "...",     // = stage1
    "technique_name": "...",   // = stage1
    "tactic": "...",           // = stage1
    "confidence": "...",       // = stage1
    "reasoning": "...",        // = stage1
    "verified_date": "2026-05-12",
    "source_url": "https://attack.mitre.org/techniques/...",
    "otrf_crosscheck": {       // 階段 3 加值
      "status": "exact_match" | "different_subtechnique" | "different_parent" | "no_metadata_available",
      "otrf_tid": "T1003.004" | null,
      "otrf_yaml_id": "SDWIN-..." | null,
      "decision": "research_kept" (since 全 25 都維持階段 1)
    }
  }
}
```

是否附加此欄位由 B4-α 整合 spec 決定 (推薦附加,提供研究紀錄 + 對 reviewer 揭露對照結果)。

### 5.3 對 manuscript 敘事的影響

- **方法論 3.x 節**: 可主張「we cross-validated our research judgement against OTRF Security-Datasets metadata; 16/20 (80%) achieved exact match, 4 inconsistencies were resolved by second-pass MITRE verification, all retained research judgement」
- **資料層敘事**: OTRF 對 batch 1 winlogbeat 6.x preECS 5 檔無 metadata,展現研究員必須自建判斷的必要性 (路徑 D 設計動機)
- **對 SMBExec 雙映射**: 須在 Methodology 揭露 mechanism-focused vs transport-focused 選擇

### 5.4 confidence 重評估提案 (B4-α 收尾考慮)

階段 3 對照後,部分 medium confidence entries 因 OTRF EXACT_MATCH 背書,**可考慮升級為 high**:
- empire_launcher_sct_regsvr32: medium (多技術張力) — OTRF EXACT_MATCH ✓
- empire_psremoting_stager: medium — OTRF EXACT_MATCH ✓
- empire_shell_net_localgroup_administrators: medium — OTRF EXACT_MATCH ✓
- empire_wmi_dcerpc_wmi_IWbemServices_ExecMethod: medium — OTRF EXACT_MATCH ✓

但對 `empire_smbexec_dcerpc_smb_svcctl` (medium, OTRF DIFFERENT_PARENT) 與 batch 1 全 5 個 (no OTRF) 維持原 confidence。

升級與否由 B4-α 整合 spec 決定。

---

## 6. 階段 3 完成度檢核

- [x] Step 3a: 20 matched 五分類完成 (EXACT_MATCH 16, DIFF_SUB 2, DIFF_PARENT 2)
- [x] Step 3b: 4 個不一致 entries 二次研判完成 (全部維持研究判斷)
- [x] Step 3c: 5 個無對照 entries 標記完成
- [x] 對照報告產出: 本檔
- [ ] B4-α 最終整合 (本步驟外)
- [ ] commit (依 spec 不主動 commit)

---

## 7. 引用檔案

- `data/processed/labels/paper2_label_mapping_research_judgement.json` — 階段 1 凍結
- `data/processed/labels/otrf_metadata_index.json` — 階段 2 索引
- `data/processed/labels/otrf_baseline_crosscheck_intermediate.json` — 階段 3 raw
- `tools/list_b4_alpha_targets.py` — 25 prefix 產出
- `tools/otrf_metadata_index_builder.py` — OTRF 索引產出
- `tools/otrf_baseline_crosscheck.py` — 五分類產出
