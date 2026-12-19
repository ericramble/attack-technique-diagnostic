"""
OTRF metadata index builder

Phase 1.3 階段 2 (路徑 D 後半)

目的:
  從 OTRF Security-Datasets repo 抓 atomic Windows metadata yaml,
  對 25 個 B4-α 待標 prefix 反向匹配 attack_mappings,
  產出 OTRF metadata 對照索引 (供階段 3 與研究判斷做交叉驗證使用)。

路徑 D 約束:
  - 主來源仍是研究判斷 (階段 1 結果)
  - OTRF 是對照,不是修正源
  - 不一致時最終決策權在研究判斷 (階段 3 處理)
  - 本索引非 label_mapping.json 直接套用源

邏輯:
  1. GitHub API 列 /datasets/atomic/_metadata 目錄
  2. 過濾 SDWIN-*.yaml
  3. 對每個 SDWIN yaml fetch raw content + yaml.safe_load
  4. 取 files[*].link 末段 zip basename (去 .zip 副檔名)
  5. 對 25 個 B4-α prefix 做 exact match
  6. 匹配的 yaml → 提取 attack_mappings (list[{technique, sub-technique, tactics}])
  7. 輸出 data/processed/labels/otrf_metadata_index.json + stdout 統計

Schema 驗證 (1.3.10 階段 2 開工前透過 WebFetch 確認):
  - attack_mappings: list of {technique: Txxxx, sub-technique: "NNN", tactics: [TAxxxx]}
  - files: list of {type: Host/Network, link: URL with .zip}
  - 樣本: SDWIN-190301125905.yaml,zip basename = empire_powerview_ldap_ntsecuritydescriptor

規範:
  - 寫一個 JSON 索引輸出檔 + stdout 統計
  - GitHub API 列目錄 + raw.githubusercontent.com 取 yaml (避免 git clone 整個 repo)
"""

import json
import re
import sys
import urllib.request
from collections import OrderedDict
from pathlib import Path

import yaml

if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


# === 路徑與 URL 常數 ===
GITHUB_API_LIST = (
    "https://api.github.com/repos/OTRF/Security-Datasets/contents/"
    "datasets/atomic/_metadata"
)
PAPER1_LABEL_MAPPING = Path(
    r"D:\Research Project\paper1-bilstm-transformer-attack-prediction"
    r"\data\processed\labels\label_mapping.json"
)
MORDOR_PATH = Path(r"D:\Research Project\Mamba\mamba-ssm\data\raw\mordor")
OUTPUT_PATH = Path(
    r"D:\Research Project\paper2-cross-granularity-mamba"
    r"\data\processed\labels\otrf_metadata_index.json"
)

# CAV-009 + CAV-010 排除規則
EXCLUDE_PREFIXES = ("caldera_", "empire_apt3_")

# Mordor 檔名 timestamp pattern: _YYYY-MM-DDhhmmss.json
MORDOR_TIMESTAMP_PATTERN = re.compile(r'_\d{4}-\d{2}-\d{2}\d+\.json$')

# TAxxxx → 人類可讀名稱 (對齊 ATT&CK v15.1 enterprise tactics)
TACTIC_NAME_MAP = {
    "TA0001": "Initial Access",
    "TA0002": "Execution",
    "TA0003": "Persistence",
    "TA0004": "Privilege Escalation",
    "TA0005": "Defense Evasion",
    "TA0006": "Credential Access",
    "TA0007": "Discovery",
    "TA0008": "Lateral Movement",
    "TA0009": "Collection",
    "TA0010": "Exfiltration",
    "TA0011": "Command and Control",
    "TA0040": "Impact",
    "TA0042": "Resource Development",
    "TA0043": "Reconnaissance",
}

QUERIED_DATE = "2026-05-12"


def fetch_url(url: str, timeout: int = 30) -> str:
    """HTTP GET 回 text body"""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "paper2-otrf-index-builder/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode('utf-8')


def get_b4_alpha_prefixes() -> list[str]:
    """產出 25 個 B4-α 待標 prefix (對齊 list_b4_alpha_targets.py 邏輯)"""
    all_json = sorted(p.name for p in MORDOR_PATH.glob("*.json"))
    train_pool = [n for n in all_json if not n.startswith(EXCLUDE_PREFIXES)]

    with open(PAPER1_LABEL_MAPPING, 'r', encoding='utf-8') as f:
        p1_mapping = json.load(f)
    p1_prefixes = list(p1_mapping['label_mappings'].keys())
    p1_prefixes_longest_first = sorted(p1_prefixes, key=len, reverse=True)

    b4_alpha_filenames: list[str] = []
    for fname in train_pool:
        stem = fname[:-5]  # 去 .json
        match = None
        for prefix in p1_prefixes_longest_first:
            if stem.startswith(prefix):
                match = prefix
                break
        if match is None:
            b4_alpha_filenames.append(fname)

    prefixes: list[str] = []
    for fname in b4_alpha_filenames:
        m = MORDOR_TIMESTAMP_PATTERN.search(fname)
        prefix = fname[:m.start()] if m else fname[:-5]
        prefixes.append(prefix)

    return sorted(prefixes)


def list_metadata_yamls() -> list[dict]:
    """GitHub API 列 /datasets/atomic/_metadata,回傳 [{name, download_url}]"""
    body = fetch_url(GITHUB_API_LIST)
    items = json.loads(body)
    return [
        {"name": it["name"], "download_url": it["download_url"]}
        for it in items
        if it.get("type") == "file" and it.get("name", "").endswith(".yaml")
    ]


def extract_zip_basenames(parsed: dict) -> list[str]:
    """從 files[*].link 提取 zip basename (不含 .zip)"""
    basenames: list[str] = []
    for entry in parsed.get("files") or []:
        if not isinstance(entry, dict):
            continue
        link = entry.get("link") or ""
        if not link:
            continue
        zip_name = link.rsplit("/", 1)[-1]
        if zip_name.endswith(".zip"):
            basenames.append(zip_name[:-4])
    return basenames


def normalize_attack_mappings(mappings) -> list[dict]:
    """正規化 attack_mappings,組出 full TID 與 tactic name"""
    normalized: list[dict] = []
    for m in mappings or []:
        if not isinstance(m, dict):
            continue
        tech = m.get("technique")
        sub_raw = m.get("sub-technique")
        if isinstance(sub_raw, int):
            sub_str = f"{sub_raw:03d}"
        elif isinstance(sub_raw, str) and sub_raw.strip():
            sub_str = sub_raw.strip()
        else:
            sub_str = None
        full_tid = f"{tech}.{sub_str}" if (tech and sub_str) else tech

        tactics_raw = m.get("tactics") or []
        tactics_named = []
        for t in tactics_raw:
            if isinstance(t, str):
                tactics_named.append({"id": t, "name": TACTIC_NAME_MAP.get(t, t)})

        normalized.append({
            "technique": tech,
            "sub_technique": sub_str,
            "full_tid": full_tid,
            "tactics": tactics_named,
        })
    return normalized


def main():
    print("=== OTRF metadata index builder ===")
    print(f"路徑 D 階段 2: 產出 OTRF 對照索引 (非套用)")
    print()

    # Step 1: 取 25 prefix
    prefixes = get_b4_alpha_prefixes()
    prefix_set = set(prefixes)
    print(f"[Step 1] B4-α 待標 prefix 數: {len(prefixes)}")
    if len(prefixes) != 25:
        print(f"  [WARN] 預期 25 個 prefix,實際 {len(prefixes)} — 規則 16 觸發,停下回報")
        sys.exit(1)
    print()

    # Step 2: GitHub API 列目錄
    print(f"[Step 2] GitHub API 列 /datasets/atomic/_metadata ...")
    try:
        all_yamls = list_metadata_yamls()
    except Exception as e:
        print(f"  [ERROR] 列目錄失敗: {e}")
        sys.exit(1)
    print(f"  目錄 yaml 總數: {len(all_yamls)}")
    sdwin_yamls = [y for y in all_yamls if y["name"].startswith("SDWIN-")]
    print(f"  SDWIN-*.yaml 過濾後: {len(sdwin_yamls)}")
    print()

    # Step 3+4+5: 對每個 SDWIN yaml fetch + parse + match
    print(f"[Step 3] fetch + parse + 對 25 prefix 匹配 ...")
    matches: "OrderedDict[str, dict]" = OrderedDict()
    fetch_errors: list[tuple[str, str]] = []
    parse_errors: list[tuple[str, str]] = []

    for idx, y in enumerate(sdwin_yamls, 1):
        url = y["download_url"]
        try:
            content = fetch_url(url)
        except Exception as e:
            fetch_errors.append((y["name"], str(e)))
            continue
        try:
            parsed = yaml.safe_load(content)
        except Exception as e:
            parse_errors.append((y["name"], str(e)))
            continue
        if not isinstance(parsed, dict):
            parse_errors.append((y["name"], "not a dict"))
            continue

        zip_basenames = extract_zip_basenames(parsed)

        # exact match 對 25 prefix
        for zb in zip_basenames:
            if zb in prefix_set and zb not in matches:
                attack_mappings = normalize_attack_mappings(
                    parsed.get("attack_mappings")
                )
                matches[zb] = {
                    "yaml_id": y["name"][:-5] if y["name"].endswith(".yaml") else y["name"],
                    "yaml_url": url,
                    "yaml_title": parsed.get("title"),
                    "matched_zip_basename": zb,
                    "otrf_attack_mappings": attack_mappings,
                }

        # progress 每 20 個印一次
        if idx % 20 == 0 or idx == len(sdwin_yamls):
            print(f"  進度 {idx:>3}/{len(sdwin_yamls)} — 已匹配 {len(matches)}/25")

    print()

    # Step 6: 統計
    matched_prefixes = sorted(matches.keys())
    unmatched_prefixes = sorted(prefix_set - matches.keys())

    print(f"[Step 4] 匹配統計")
    print(f"  總計 25 prefix 中:")
    print(f"    匹配:  {len(matched_prefixes)}")
    print(f"    未匹配: {len(unmatched_prefixes)}")
    if fetch_errors:
        print(f"  fetch 錯誤: {len(fetch_errors)}")
        for name, err in fetch_errors[:5]:
            print(f"    - {name}: {err}")
    if parse_errors:
        print(f"  parse 錯誤: {len(parse_errors)}")
        for name, err in parse_errors[:5]:
            print(f"    - {name}: {err}")
    print()

    # Step 5: 匹配明細
    print(f"[Step 5] 匹配明細 ({len(matched_prefixes)} 筆):")
    for pfx in matched_prefixes:
        m = matches[pfx]
        attk_summary = ", ".join(
            am.get("full_tid") or "?" for am in m["otrf_attack_mappings"]
        ) or "(no attack_mappings)"
        print(f"  [OK] {pfx}")
        print(f"        yaml: {m['yaml_id']}")
        print(f"        OTRF TID: {attk_summary}")
    print()

    if unmatched_prefixes:
        print(f"[Step 5b] 未匹配 prefix ({len(unmatched_prefixes)} 筆):")
        for pfx in unmatched_prefixes:
            print(f"  [--] {pfx}")
        print()

    # Step 7: 輸出 JSON
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    output = {
        "schema_version": "1.0",
        "source_repo": "OTRF/Security-Datasets",
        "source_path": "datasets/atomic/_metadata",
        "queried_date": QUERIED_DATE,
        "purpose": "OTRF metadata 對照索引 (路徑 D 階段 2);供階段 3 與研究判斷做交叉驗證",
        "note": "本索引非 label_mapping.json 直接套用源,僅作對照;不一致時最終決策權在研究判斷 (路徑 D)",
        "total_yaml_scanned": len(sdwin_yamls),
        "matched_prefixes": len(matched_prefixes),
        "unmatched_prefixes_count": len(unmatched_prefixes),
        "matches": dict(matches),
        "unmatched": unmatched_prefixes,
    }
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    file_size = OUTPUT_PATH.stat().st_size
    print(f"[Step 6] 輸出 JSON")
    print(f"  路徑: {OUTPUT_PATH}")
    print(f"  大小: {file_size:,} bytes")
    print()

    # 結論
    rate = len(matched_prefixes) / 25
    print(f"=== 結論 ===")
    if rate >= 0.7:
        print(f"[OK] 階段 2 完成,匹配率 {len(matched_prefixes)}/25 = {rate:.0%}")
    elif rate > 0:
        print(f"[WARN] 匹配率 {len(matched_prefixes)}/25 = {rate:.0%} 低於 70%,可能需檢視匹配邏輯或 OTRF metadata 完整度")
    else:
        print(f"[FAIL] 0 匹配,規則 16 觸發,請檢視 OTRF schema 是否變動或匹配邏輯錯誤")


if __name__ == '__main__':
    main()
