"""
Pre-subtechnique to v15.1 subtechnique TID mapping builder

Phase 1.3 Step 1.3.7a (B3 主體第一步)
目的:對 APT3 playbook 38 個 unique pre-sub TID,建立 v15.1 對應映射表

規範:
- 每個 TID 的對應必須從 MITRE 官方頁面驗證
- 1 → many 映射須註明選擇理由 (deprecation_note 欄位)
- 1 → 1 不變 TID (主技術仍存在於 v15.1) 仍須明確記錄
"""

import json
import sys
from pathlib import Path

if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


# 38 個 unique TID 來源:Step 1.3.6 盤點結果 (sorted)
# 每個 entry 由 CLI 從 MITRE 官方 (https://attack.mitre.org/techniques/T<NNNN>/) 驗證後填入
PRE_SUB_TO_SUB_MAPPING = {
    "schema_version": "1.0",
    "source_attck_version": "v6 (2019 pre-subtechnique)",
    "target_attck_version": "v15.1",
    "created_date": "2026-05-10",
    "purpose": "APT3 playbook (apt3_mordor_playbook.xlsx) pre-subtechnique TID → v15.1 mapping",
    "playbook_source": "OTRF Security-Datasets/datasets/compound/windows/apt3/scope/apt3_mordor_playbook.xlsx",
    "total_unique_pre_sub_tids": 38,
    "mappings": {
        "T1002": {
            "v15_tid": "T1560",
            "v15_name": "Archive Collected Data",
            "deprecation_status": "deprecated_to_parent",
            "deprecation_note": "Deprecated; meta-refresh redirect to /techniques/T1560/ (parent with 3 sub-techniques). Per-step resolution to specific sub-technique deferred to B4 based on Empire Commands evidence.",
            "source_url": "https://attack.mitre.org/techniques/T1002/",
            "source_method": "meta-refresh redirect",
            "verified_date": "2026-05-10",
            "needs_per_step_resolution": True,
            "v15_subs_available": ["T1560.001", "T1560.002", "T1560.003"]
        },
        "T1007": {
            "v15_tid": "T1007",
            "v15_name": "System Service Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1007/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1010": {
            "v15_tid": "T1010",
            "v15_name": "Application Window Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1010/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1012": {
            "v15_tid": "T1012",
            "v15_name": "Query Registry",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1012/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1015": {
            "v15_tid": "T1546.008",
            "v15_name": "Event Triggered Execution: Accessibility Features",
            "deprecation_status": "deprecated_to_subtechnique",
            "deprecation_note": "Deprecated; meta-refresh redirect to /techniques/T1546/008 (1:1 to sub-technique).",
            "source_url": "https://attack.mitre.org/techniques/T1015/",
            "source_method": "meta-refresh redirect",
            "verified_date": "2026-05-10"
        },
        "T1016": {
            "v15_tid": "T1016",
            "v15_name": "System Network Configuration Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1016/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1018": {
            "v15_tid": "T1018",
            "v15_name": "Remote System Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1018/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1032": {
            "v15_tid": "T1573",
            "v15_name": "Encrypted Channel",
            "deprecation_status": "deprecated_to_parent",
            "deprecation_note": "Deprecated; meta-refresh redirect to /techniques/T1573/ (parent with 2 sub-techniques). Per-step resolution to specific sub-technique deferred to B4 based on Empire Commands evidence.",
            "source_url": "https://attack.mitre.org/techniques/T1032/",
            "source_method": "meta-refresh redirect",
            "verified_date": "2026-05-10",
            "needs_per_step_resolution": True,
            "v15_subs_available": ["T1573.001", "T1573.002"]
        },
        "T1033": {
            "v15_tid": "T1033",
            "v15_name": "System Owner/User Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1033/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1035": {
            "v15_tid": "T1569.002",
            "v15_name": "System Services: Service Execution",
            "deprecation_status": "deprecated_to_subtechnique",
            "deprecation_note": "Deprecated; meta-refresh redirect to /techniques/T1569/002 (1:1 to sub-technique).",
            "source_url": "https://attack.mitre.org/techniques/T1035/",
            "source_method": "meta-refresh redirect",
            "verified_date": "2026-05-10"
        },
        "T1043": {
            "v15_tid": "T1571",
            "v15_name": "Non-Standard Port",
            "deprecation_status": "deprecated_to_leaf",
            "deprecation_note": "Deprecated; inline banner: 'This technique has been deprecated. Please use Non-Standard Port where appropriate.' (T1571 is leaf, no sub-techniques — clean 1:1)",
            "source_url": "https://attack.mitre.org/techniques/T1043/",
            "source_method": "inline banner",
            "verified_date": "2026-05-10"
        },
        "T1048": {
            "v15_tid": "T1048",
            "v15_name": "Exfiltration Over Alternative Protocol",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1048/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1049": {
            "v15_tid": "T1049",
            "v15_name": "System Network Connections Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1049/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1050": {
            "v15_tid": "T1543.003",
            "v15_name": "Create or Modify System Process: Windows Service",
            "deprecation_status": "deprecated_to_subtechnique",
            "deprecation_note": "Deprecated; meta-refresh redirect to /techniques/T1543/003 (1:1 to sub-technique).",
            "source_url": "https://attack.mitre.org/techniques/T1050/",
            "source_method": "meta-refresh redirect",
            "verified_date": "2026-05-10"
        },
        "T1056": {
            "v15_tid": "T1056",
            "v15_name": "Input Capture",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1056/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1057": {
            "v15_tid": "T1057",
            "v15_name": "Process Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1057/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1059": {
            "v15_tid": "T1059",
            "v15_name": "Command and Scripting Interpreter",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 13 個 sub-techniques: T1059.001-T1059.013)",
            "source_url": "https://attack.mitre.org/techniques/T1059/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1063": {
            "v15_tid": "T1518.001",
            "v15_name": "Software Discovery: Security Software Discovery",
            "deprecation_status": "deprecated_to_subtechnique",
            "deprecation_note": "Deprecated; meta-refresh redirect to /techniques/T1518/001 (1:1 to sub-technique).",
            "source_url": "https://attack.mitre.org/techniques/T1063/",
            "source_method": "meta-refresh redirect",
            "verified_date": "2026-05-10"
        },
        "T1064": {
            "v15_tid": "T1059",
            "v15_name": "Command and Scripting Interpreter",
            "deprecation_status": "deprecated_to_parent",
            "deprecation_note": "Deprecated; inline banner: 'This technique has been deprecated. Please use Command and Scripting Interpreter where appropriate.' (T1059 is parent with 13 sub-techniques: T1059.001-T1059.013). Per-step resolution to specific sub-technique deferred to B4 based on Empire Commands evidence.",
            "source_url": "https://attack.mitre.org/techniques/T1064/",
            "source_method": "inline banner",
            "verified_date": "2026-05-10",
            "needs_per_step_resolution": True,
            "v15_subs_available": ["T1059.001", "T1059.002", "T1059.003", "T1059.004", "T1059.005", "T1059.006", "T1059.007", "T1059.008", "T1059.009", "T1059.010", "T1059.011", "T1059.012", "T1059.013"]
        },
        "T1069": {
            "v15_tid": "T1069",
            "v15_name": "Permission Groups Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1069/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1071": {
            "v15_tid": "T1071",
            "v15_name": "Application Layer Protocol",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1071/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1074": {
            "v15_tid": "T1074",
            "v15_name": "Data Staged",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1074/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1077": {
            "v15_tid": "T1021.002",
            "v15_name": "Remote Services: SMB/Windows Admin Shares",
            "deprecation_status": "deprecated_to_subtechnique",
            "deprecation_note": "Deprecated; meta-refresh redirect to /techniques/T1021/002 (1:1 to sub-technique).",
            "source_url": "https://attack.mitre.org/techniques/T1077/",
            "source_method": "meta-refresh redirect",
            "verified_date": "2026-05-10"
        },
        "T1078": {
            "v15_tid": "T1078",
            "v15_name": "Valid Accounts",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1078/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1081": {
            "v15_tid": "T1552.001",
            "v15_name": "Unsecured Credentials: Credentials In Files",
            "deprecation_status": "deprecated_to_subtechnique",
            "deprecation_note": "Deprecated; meta-refresh redirect to /techniques/T1552/001 (1:1 to sub-technique).",
            "source_url": "https://attack.mitre.org/techniques/T1081/",
            "source_method": "meta-refresh redirect",
            "verified_date": "2026-05-10"
        },
        "T1082": {
            "v15_tid": "T1082",
            "v15_name": "System Information Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1082/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1083": {
            "v15_tid": "T1083",
            "v15_name": "File and Directory Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1083/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1087": {
            "v15_tid": "T1087",
            "v15_name": "Account Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1087/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1088": {
            "v15_tid": "T1548.002",
            "v15_name": "Abuse Elevation Control Mechanism: Bypass User Account Control",
            "deprecation_status": "deprecated_to_subtechnique",
            "deprecation_note": "Deprecated; meta-refresh redirect to /techniques/T1548/002 (1:1 to sub-technique).",
            "source_url": "https://attack.mitre.org/techniques/T1088/",
            "source_method": "meta-refresh redirect",
            "verified_date": "2026-05-10"
        },
        "T1105": {
            "v15_tid": "T1105",
            "v15_name": "Ingress Tool Transfer",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques; v6 名為 'Remote File Copy')",
            "source_url": "https://attack.mitre.org/techniques/T1105/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1107": {
            "v15_tid": "T1070.004",
            "v15_name": "Indicator Removal: File Deletion",
            "deprecation_status": "deprecated_to_subtechnique",
            "deprecation_note": "Deprecated; meta-refresh redirect to /techniques/T1070/004 (1:1 to sub-technique).",
            "source_url": "https://attack.mitre.org/techniques/T1107/",
            "source_method": "meta-refresh redirect",
            "verified_date": "2026-05-10"
        },
        "T1110": {
            "v15_tid": "T1110",
            "v15_name": "Brute Force",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1110/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1115": {
            "v15_tid": "T1115",
            "v15_name": "Clipboard Data",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1115/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1126": {
            "v15_tid": "T1070.005",
            "v15_name": "Indicator Removal: Network Share Connection Removal",
            "deprecation_status": "deprecated_to_subtechnique",
            "deprecation_note": "Deprecated; meta-refresh redirect to /techniques/T1070/005 (1:1 to sub-technique).",
            "source_url": "https://attack.mitre.org/techniques/T1126/",
            "source_method": "meta-refresh redirect",
            "verified_date": "2026-05-10"
        },
        "T1134": {
            "v15_tid": "T1134",
            "v15_name": "Access Token Manipulation",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1134/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1135": {
            "v15_tid": "T1135",
            "v15_name": "Network Share Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1135/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1201": {
            "v15_tid": "T1201",
            "v15_name": "Password Policy Discovery",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (leaf, 無 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1201/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        },
        "T1222": {
            "v15_tid": "T1222",
            "v15_name": "File and Directory Permissions Modification",
            "deprecation_status": "unchanged",
            "deprecation_note": "未變更,主技術仍存在於 v15.1 (parent, 有 sub-techniques)",
            "source_url": "https://attack.mitre.org/techniques/T1222/",
            "source_method": "active page (no deprecation)",
            "verified_date": "2026-05-10"
        }
    }
}


def main():
    """生成映射表 JSON"""
    output_path = Path("data/processed/labels/pre_sub_to_v15_mapping.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(PRE_SUB_TO_SUB_MAPPING, f, ensure_ascii=False, indent=2)

    n_filled = len(PRE_SUB_TO_SUB_MAPPING['mappings'])
    n_expected = PRE_SUB_TO_SUB_MAPPING['total_unique_pre_sub_tids']

    print("=== 映射表已生成 ===")
    print(f"路徑: {output_path}")
    print(f"已填入: {n_filled} / {n_expected}")

    if n_filled == n_expected:
        print("[OK] 38 個 TID 全部已對應")
    else:
        print(f"[WARN] 缺少 {n_expected - n_filled} 個對應,請補完")

    # 1 → many 統計
    needs_per_step = [
        tid for tid, info in PRE_SUB_TO_SUB_MAPPING['mappings'].items()
        if info.get('needs_per_step_resolution', False)
    ]
    print(f"\n=== 需 per-step 細分的 TID: {len(needs_per_step)} ===")
    for tid in needs_per_step:
        print(f"  {tid} → {PRE_SUB_TO_SUB_MAPPING['mappings'][tid]['v15_tid']}")


if __name__ == '__main__':
    main()
