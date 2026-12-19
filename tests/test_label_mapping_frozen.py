"""資料層凍結測試 — label_mapping.json (61 entries) 的 9 個關鍵不變項。

對齊論文 1 tests/test_phase_4_data_freeze.py 「各 test 獨立載入」風格,
不使用 module-scoped fixture (規則 16: 每個 test 獨立驗證資料層)。

凍結時點: Phase 1.3 B4-α 收尾 Step A (2026-05-12)
更新時點: Phase 1.3 Step 1.3.16 (2026-05-15) — Step E 跨 repo 同步後,
  原 freeze 4 (test_paper1_36_entries_preserved_exactly) 假設破裂,
  拆為 freeze 4a (純數量) + freeze 4b (歷史 snapshot 內容)。

資料來源 verification: build_label_mapping.py 通過 4 層 assertion (完整性 / 邊界 /
規則 5 / metadata 統計) 後寫入。

9 項凍結:
  1.  total_labels = 61 (label_mappings 數,metadata 同步驗)
  2.  unique_techniques = 38
  3.  unique_tactics = 10
  4a. label_mappings 總數 = 61 (純數量,與 freeze 1 區別在不檢 metadata)
  4b. 論文 1 歷史 36 entries 內容 deep-equal 保留 (規則 5,hardcode snapshot)
  5.  schema_version = "1.0"
  6.  mitre_attack_version = "v15.1"
  7.  description 含「Mordor 61 檔」(訓練集敘事 anchor)
  8.  provenance 兩段 (paper1_36_entries / paper2_25_entries) 存在且非空

不凍結 (避免雙重維護):
  - 具體 prefix 清單 (label_mappings.keys())
  - 個別 entry 內容 (paper1 36 entries 已在 freeze 4 涵蓋,paper2 25 entries
    在 paper2_label_mapping_research_judgement.json 中間檔已凍結)
  - tactic 百分比分布 (只鎖 unique 數,允許 distribution 隨資料修正調整)
  - created_date / updated_date (時間欄位本就會隨 build 演進)
  - metadata 內 total_labels / unique_techniques 之外的欄位

理由: freeze test 鎖數量與結構,不鎖細節 entry。細節 entry 在
paper2_label_mapping_research_judgement.json 已凍結,於此重複會造成雙重維護。
"""
from __future__ import annotations

import json
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
LABEL_MAPPING_PATH = REPO_ROOT / 'data' / 'processed' / 'labels' / 'label_mapping.json'


def _load() -> dict:
    """每 test 各自呼叫,不用 fixture 共用 (對齊論文 1 風格 + 規則 16)。"""
    assert LABEL_MAPPING_PATH.exists(), (
        f'label_mapping.json 不存在: {LABEL_MAPPING_PATH}'
    )
    with open(LABEL_MAPPING_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


# --------------------------------------------------------------------------- #
# 論文 1 Phase 1.3 凍結快照: 36 個 prefix 的 entry 內容
# --------------------------------------------------------------------------- #
# 凍結來源: paper1-bilstm-transformer-attack-prediction commit 4bf8e84
#   "Phase 1.3 完成:TTP 標註映射(36 source files → 27 unique techniques、
#    9 tactics、100% 標註覆蓋)"
# 抓取時間: 2026-05-15 (Step E 跨 repo 同步當天,從 paper 1 git history 抓)
#
# 此 snapshot 為論文 1 歷史不變項 — 不論論文 1 repo 之後演進到什麼狀態
# (Step E 已把 paper 1 label_mapping.json 升級到 61 entries),
# 這 36 個歷史 prefix 的 entry 內容必須永久保留在論文 2 合併版內。
PAPER1_HISTORICAL_36_SNAPSHOT = {
    'cmd_bitsadmin_download_psh_script': {
        'technique_id': 'T1197', 'technique_name': 'BITS Jobs',
        'tactic': 'Defense Evasion'},
    'cmd_discover_iexplorer_version_registry': {
        'technique_id': 'T1518', 'technique_name': 'Software Discovery',
        'tactic': 'Discovery'},
    'cmd_dumping_ntds_dit_file_ntdsutil': {
        'technique_id': 'T1003.003', 'technique_name': 'OS Credential Dumping: NTDS',
        'tactic': 'Credential Access'},
    'cmd_dumping_ntds_dit_file_volume_shadow_copy': {
        'technique_id': 'T1003.003', 'technique_name': 'OS Credential Dumping: NTDS',
        'tactic': 'Credential Access'},
    'cmd_lsass_memory_dumpert_syscalls': {
        'technique_id': 'T1003.001', 'technique_name': 'OS Credential Dumping: LSASS Memory',
        'tactic': 'Credential Access'},
    'cmd_mshta_javascript_getobject_sct': {
        'technique_id': 'T1218.005', 'technique_name': 'System Binary Proxy Execution: Mshta',
        'tactic': 'Defense Evasion'},
    'cmd_mshta_vbscript_execute_psh': {
        'technique_id': 'T1218.005', 'technique_name': 'System Binary Proxy Execution: Mshta',
        'tactic': 'Defense Evasion'},
    'cmd_netsh_fw_mod_open_ports': {
        'technique_id': 'T1562.004',
        'technique_name': 'Impair Defenses: Disable or Modify System Firewall',
        'tactic': 'Defense Evasion'},
    'cmd_psexec_lsa_secrets_dump': {
        'technique_id': 'T1003.004', 'technique_name': 'OS Credential Dumping: LSA Secrets',
        'tactic': 'Credential Access'},
    'cmd_sam_copy_esentutl': {
        'technique_id': 'T1003.002',
        'technique_name': 'OS Credential Dumping: Security Account Manager',
        'tactic': 'Credential Access'},
    'cmd_seatbelt_group_user': {
        'technique_id': 'T1087.001', 'technique_name': 'Account Discovery: Local Account',
        'tactic': 'Discovery'},
    'cmd_service_mod_fax': {
        'technique_id': 'T1543.003',
        'technique_name': 'Create or Modify System Process: Windows Service',
        'tactic': 'Persistence'},
    'cmd_sharpview_pcre_net': {
        'technique_id': 'T1018', 'technique_name': 'Remote System Discovery',
        'tactic': 'Discovery'},
    'cmd_userinitmprlogonscript_batch': {
        'technique_id': 'T1037.001',
        'technique_name': 'Boot or Logon Initialization Scripts: Logon Script (Windows)',
        'tactic': 'Persistence'},
    'covenant_getdomaingroup_ldap_searchrequest_domain_admins': {
        'technique_id': 'T1069.002',
        'technique_name': 'Permission Groups Discovery: Domain Groups',
        'tactic': 'Discovery'},
    'covenant_installutil': {
        'technique_id': 'T1218.004',
        'technique_name': 'System Binary Proxy Execution: InstallUtil',
        'tactic': 'Defense Evasion'},
    'covenant_lolbin_wuauclt_createremotethread': {
        'technique_id': 'T1055.003',
        'technique_name': 'Process Injection: Thread Execution Hijacking',
        'tactic': 'Defense Evasion'},
    'covenant_persiststartup': {
        'technique_id': 'T1547.001',
        'technique_name': 'Boot or Logon Autostart Execution: Registry Run Keys',
        'tactic': 'Persistence'},
    'covenant_persistwmi': {
        'technique_id': 'T1546.003',
        'technique_name': 'Event Triggered Execution: WMI Event Subscription',
        'tactic': 'Persistence'},
    'covenant_psremoting_command': {
        'technique_id': 'T1021.006',
        'technique_name': 'Remote Services: Windows Remote Management',
        'tactic': 'Lateral Movement'},
    'covenant_psremoting_grunt': {
        'technique_id': 'T1021.006',
        'technique_name': 'Remote Services: Windows Remote Management',
        'tactic': 'Lateral Movement'},
    'credential_access_lsass_memory_psh_lsass_memory_dump_comsvcs': {
        'technique_id': 'T1003.001', 'technique_name': 'OS Credential Dumping: LSASS Memory',
        'tactic': 'Credential Access'},
    'credential_dumping_sam_reg_cmd_save_cmd_sam_copy_esentutl': {
        'technique_id': 'T1003.002',
        'technique_name': 'OS Credential Dumping: Security Account Manager',
        'tactic': 'Credential Access'},
    'msf_record_mic': {
        'technique_id': 'T1123', 'technique_name': 'Audio Capture',
        'tactic': 'Collection'},
    'proxylogon_ssrf_rce_poc': {
        'technique_id': 'T1190', 'technique_name': 'Exploit Public-Facing Application',
        'tactic': 'Initial Access'},
    'psh_cmstp_execution_bypassuac': {
        'technique_id': 'T1218.003', 'technique_name': 'System Binary Proxy Execution: CMSTP',
        'tactic': 'Defense Evasion'},
    'psh_control_panel_execution': {
        'technique_id': 'T1218.002',
        'technique_name': 'System Binary Proxy Execution: Control Panel',
        'tactic': 'Defense Evasion'},
    'psh_input_capture_promptforcreds': {
        'technique_id': 'T1056.002', 'technique_name': 'Input Capture: GUI Input Capture',
        'tactic': 'Collection'},
    'psh_lsass_memory_dump_comsvcs': {
        'technique_id': 'T1003.001', 'technique_name': 'OS Credential Dumping: LSASS Memory',
        'tactic': 'Credential Access'},
    'psh_mavinject_dll_notepad': {
        'technique_id': 'T1055.001', 'technique_name': 'Process Injection: DLL Injection',
        'tactic': 'Defense Evasion'},
    'psh_powershell_httplistener': {
        'technique_id': 'T1071.001',
        'technique_name': 'Application Layer Protocol: Web Protocols',
        'tactic': 'Command and Control'},
    'psh_python_webserver': {
        'technique_id': 'T1071.001',
        'technique_name': 'Application Layer Protocol: Web Protocols',
        'tactic': 'Command and Control'},
    'psh_windows_vault_web_credentials': {
        'technique_id': 'T1555.004',
        'technique_name': 'Credentials from Password Stores: Windows Credential Manager',
        'tactic': 'Credential Access'},
    'rdp_interactive_taskmanager_lsass_dump': {
        'technique_id': 'T1003.001', 'technique_name': 'OS Credential Dumping: LSASS Memory',
        'tactic': 'Credential Access'},
    'schtask_create': {
        'technique_id': 'T1053.005', 'technique_name': 'Scheduled Task/Job: Scheduled Task',
        'tactic': 'Execution'},
    'schtask_modification': {
        'technique_id': 'T1053.005', 'technique_name': 'Scheduled Task/Job: Scheduled Task',
        'tactic': 'Execution'},
}


# --------------------------------------------------------------------------- #
# Freeze 1: total_labels = 61 (= 論文 1 36 + 論文 2 25)
# --------------------------------------------------------------------------- #
def test_total_labels_is_61():
    data = _load()
    actual_count = len(data['label_mappings'])
    assert actual_count == 61, (
        f'label_mappings 應為 61 (B4-α Step A 凍結),實際 {actual_count}'
    )
    assert data['metadata']['total_labels'] == 61, (
        f"metadata.total_labels 應為 61,實際 {data['metadata']['total_labels']}"
    )


# --------------------------------------------------------------------------- #
# Freeze 2: unique_techniques = 38
# --------------------------------------------------------------------------- #
def test_unique_techniques_is_38():
    data = _load()
    techniques = {e['technique_id'] for e in data['label_mappings'].values()}
    assert len(techniques) == 38, (
        f'unique technique_id 應為 38 (論文 1 27 + 論文 2 新增 11),'
        f'實際 {len(techniques)}'
    )
    assert data['metadata']['unique_techniques'] == 38


# --------------------------------------------------------------------------- #
# Freeze 3: unique_tactics = 10
# --------------------------------------------------------------------------- #
def test_unique_tactics_is_10():
    data = _load()
    tactics = {e['tactic'] for e in data['label_mappings'].values()}
    assert len(tactics) == 10, (
        f'unique tactic 應為 10 (覆蓋 ATT&CK 14 enterprise tactics 中 10 個),'
        f'實際 {len(tactics)}'
    )
    assert data['metadata']['unique_tactics'] == 10


# --------------------------------------------------------------------------- #
# Freeze 4a: total label_mappings 為 61 (拆分自原 freeze 4 的純數量檢查)
# --------------------------------------------------------------------------- #
def test_label_mapping_has_61_entries_total():
    """label_mappings 總數為 61 (論文 1 36 + 論文 2 25,B4-α 收尾後不變項)。

    拆分自原 test_paper1_36_entries_preserved_exactly。Step E (2026-05-15)
    把論文 1 repo 的 label_mapping.json 同步為論文 2 的 61-entry 版本後,
    原 test 依賴「論文 1 repo 仍有 36 entries」的假設破裂,故拆為:
    (1) 純數量檢查 (本 test) — 不跨 repo
    (2) 歷史內容保留檢查 (test_paper1_36_entries_subset_preserved) — 用
        hardcode snapshot,不依賴論文 1 repo 當前狀態

    與 freeze 1 (test_total_labels_is_61) 並存:freeze 1 同時驗證
    metadata.total_labels 一致,本 test 只 cover label_mappings dict 本身。
    """
    data = _load()
    n = len(data['label_mappings'])
    assert n == 61, f'entries 數變動 (預期 61,實際 {n})'


# --------------------------------------------------------------------------- #
# Freeze 4b: 論文 1 歷史 36 entries 內容完整保留 (規則 5,永久不變項)
# --------------------------------------------------------------------------- #
def test_paper1_36_entries_subset_preserved():
    """論文 1 Phase 1.3 凍結的 36 entries 必須在合併版內 deep-equal 保留 (規則 5)。

    這是 Step E 之後的**永久不變項**:
    - 不論 Step E 之後論文 1 repo 演進到什麼狀態 (e.g., 論文 1 自己升級 mapping)
    - 不論論文 2 未來重跑 build_label_mapping.py
    - 不論論文 1 repo 是否存在於本機 (CI 環境、論文 1 封存後)
    - 這 36 個歷史 prefix 的 entry 內容都必須完整保留在論文 2 合併版內

    fixture 來源: PAPER1_HISTORICAL_36_SNAPSHOT (本檔頂部 hardcode),
    抓自論文 1 commit 4bf8e84 (Phase 1.3 凍結點)。

    與原 test_paper1_36_entries_preserved_exactly 的差異:
    - 原 test 動態從論文 1 repo 載入,比對「當前」狀態 → 跨 repo 耦合
    - 本 test hardcode 歷史 snapshot,鎖「歷史」狀態 → 跨 repo 解耦
    """
    paper2_mappings = _load()['label_mappings']

    drift_entries = []
    for prefix, expected_entry in PAPER1_HISTORICAL_36_SNAPSHOT.items():
        if prefix not in paper2_mappings:
            drift_entries.append(f'{prefix}: 缺失於合併版')
            continue
        actual_entry = paper2_mappings[prefix]
        # deep-equal 比對三個必要欄位 (technique_id / technique_name / tactic)
        for field in ('technique_id', 'technique_name', 'tactic'):
            if field not in actual_entry:
                drift_entries.append(
                    f'{prefix}: 缺 {field} 欄位 (actual={actual_entry!r})'
                )
            elif actual_entry[field] != expected_entry[field]:
                drift_entries.append(
                    f'{prefix}.{field}: 內容不符\n'
                    f'    expected (paper1 snapshot): {expected_entry[field]!r}\n'
                    f'    actual   (paper2 merged):   {actual_entry[field]!r}'
                )
    assert not drift_entries, (
        '論文 1 歷史 36 entries 在合併版內漂移,規則 5 違反:\n  - '
        + '\n  - '.join(drift_entries)
    )


# --------------------------------------------------------------------------- #
# Freeze 5: schema_version = "1.0"
# --------------------------------------------------------------------------- #
def test_schema_version_is_1_0():
    data = _load()
    assert data['schema_version'] == '1.0', (
        f"schema_version 應為 '1.0' (沿用論文 1),"
        f"實際 {data.get('schema_version')!r}"
    )


# --------------------------------------------------------------------------- #
# Freeze 6: mitre_attack_version = "v15.1"
# --------------------------------------------------------------------------- #
def test_mitre_attack_version_is_v15_1():
    data = _load()
    assert data['mitre_attack_version'] == 'v15.1', (
        f"mitre_attack_version 應為 'v15.1',"
        f"實際 {data.get('mitre_attack_version')!r}"
    )


# --------------------------------------------------------------------------- #
# Freeze 7: description 含「Mordor 61 檔」(訓練集敘事 anchor)
# --------------------------------------------------------------------------- #
def test_description_mentions_mordor_61():
    data = _load()
    desc = data.get('description', '')
    assert 'Mordor 61 檔' in desc, (
        f"description 應含『Mordor 61 檔』(訓練集規模敘事 anchor),"
        f"實際內容: {desc!r}"
    )


# --------------------------------------------------------------------------- #
# Freeze 8: provenance 兩段 (paper1_36_entries / paper2_25_entries) 存在且非空
# --------------------------------------------------------------------------- #
def test_provenance_two_sections_present_and_nonempty():
    data = _load()
    assert 'provenance' in data, "provenance 欄位缺失"
    prov = data['provenance']
    assert isinstance(prov, dict), f"provenance 應為 dict,實際 {type(prov).__name__}"
    assert 'paper1_36_entries' in prov, "provenance.paper1_36_entries 缺失"
    assert 'paper2_25_entries' in prov, "provenance.paper2_25_entries 缺失"
    assert prov['paper1_36_entries'].strip(), "provenance.paper1_36_entries 內容空"
    assert prov['paper2_25_entries'].strip(), "provenance.paper2_25_entries 內容空"
