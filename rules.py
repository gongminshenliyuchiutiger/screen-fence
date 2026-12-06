"""虛擬桌面分類規則引擎：不搬移任何實體檔案，純以規則與釘選清單計算各柵欄顯示內容。"""

import os


def normalize_extensions(raw_exts) -> list[str]:
    """將副檔名清單或逗號分隔字串正規化為小寫且帶點號的格式（如 ['.pdf', '.png']）。"""
    if isinstance(raw_exts, str):
        tokens = [t.strip() for t in raw_exts.replace(";", ",").split(",")]
    elif isinstance(raw_exts, (list, tuple, set)):
        tokens = [str(t).strip() for t in raw_exts]
    else:
        return []

    result: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if not token:
            continue
        ext = token.lower()
        if not ext.startswith("."):
            ext = "." + ext
        if ext not in seen:
            seen.add(ext)
            result.append(ext)
    return result


def normalize_keywords(raw_keywords) -> list[str]:
    """將關鍵字清單或逗號分隔字串正規化為小寫清單。"""
    if isinstance(raw_keywords, str):
        tokens = [t.strip() for t in raw_keywords.replace(";", ",").split(",")]
    elif isinstance(raw_keywords, (list, tuple, set)):
        tokens = [str(t).strip() for t in raw_keywords]
    else:
        return []

    result: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        kw = token.lower()
        if kw and kw not in seen:
            seen.add(kw)
            result.append(kw)
    return result


def normalize_rule(rule: dict | None) -> dict:
    """確保自動分類規則字典包含所有標準欄位。"""
    rule = rule if isinstance(rule, dict) else {}
    return {
        "extensions": normalize_extensions(rule.get("extensions", [])),
        "keywords": normalize_keywords(rule.get("keywords", [])),
        "include_folders": bool(rule.get("include_folders", False)),
        "catch_all": bool(rule.get("catch_all", False)),
    }


def has_explicit_rule(rule: dict) -> bool:
    """檢查規則是否包含明確條件（副檔名、關鍵字或資料夾）。"""
    return bool(rule["extensions"] or rule["keywords"] or rule["include_folders"])


def matches_rule(path: str, rule: dict) -> bool:
    """判斷指定路徑是否符合明確分類規則（不含 catch_all）。"""
    name = os.path.basename(path).lower()
    if not name:
        return False

    if rule["include_folders"] and os.path.isdir(path):
        return True

    if rule["extensions"] and not os.path.isdir(path):
        _, ext = os.path.splitext(name)
        if ext in rule["extensions"]:
            return True

    if rule["keywords"]:
        for kw in rule["keywords"]:
            if kw in name:
                return True

    return False


def classify_desktop_files(
    desktop_files: list[str], fences_specs: list[dict]
) -> dict[str, list[str]]:
    """
    計算每個虛擬柵欄應顯示的檔案路徑清單。

    優先順序：
    1. 手動釘選（pinned_paths）：使用者手動拖入或指派的項目最優先，支援非桌面路徑。
    2. 明確自動規則（extensions / keywords / include_folders）：未分配的桌面項目依序匹配。
    3. 未分類收件匣（catch_all）：承接其餘所有未被分配的桌面項目。
    """
    result: dict[str, list[str]] = {spec["id"]: [] for spec in fences_specs}
    assigned_norms: set[str] = set()

    # 預先整理各柵欄的排除清單與正規化規則
    excluded_map: dict[str, set[str]] = {}
    rule_map: dict[str, dict] = {}
    for spec in fences_specs:
        fid = spec["id"]
        excluded_map[fid] = {
            os.path.normcase(os.path.abspath(p))
            for p in spec.get("excluded_paths", [])
            if p
        }
        rule_map[fid] = normalize_rule(spec.get("auto_rules"))

    # 第一階段：手動釘選項目（優先權最高）
    for spec in fences_specs:
        fid = spec["id"]
        fence_seen: set[str] = set()
        for raw_path in spec.get("pinned_paths", []):
            if not raw_path or not os.path.exists(raw_path):
                continue
            abs_path = os.path.abspath(raw_path)
            norm = os.path.normcase(abs_path)
            if norm in fence_seen:
                continue
            fence_seen.add(norm)
            assigned_norms.add(norm)
            result[fid].append(abs_path)

    # 第二階段：明確自動規則匹配（僅針對尚未分配的桌面項目）
    remaining_desktop: list[str] = []
    for path in desktop_files:
        abs_path = os.path.abspath(path)
        norm = os.path.normcase(abs_path)
        if norm in assigned_norms or not os.path.exists(abs_path):
            continue

        matched = False
        for spec in fences_specs:
            fid = spec["id"]
            rule = rule_map[fid]
            if not has_explicit_rule(rule):
                continue
            if norm in excluded_map[fid]:
                continue
            if matches_rule(abs_path, rule):
                result[fid].append(abs_path)
                assigned_norms.add(norm)
                matched = True
                break

        if not matched:
            remaining_desktop.append(abs_path)

    # 第三階段：未分類收件匣（catch_all）
    for spec in fences_specs:
        fid = spec["id"]
        if not rule_map[fid]["catch_all"]:
            continue
        for abs_path in remaining_desktop:
            norm = os.path.normcase(abs_path)
            if norm in assigned_norms or norm in excluded_map[fid]:
                continue
            result[fid].append(abs_path)
            assigned_norms.add(norm)

    return result


def sort_file_paths(paths: list[str], sort_by: str = "name") -> list[str]:
    """依指定方式排序檔案清單，不影響原始清單。"""
    if sort_by == "manual" or not paths:
        return list(paths)

    def safe_mtime(p: str) -> float:
        try:
            return os.path.getmtime(p)
        except OSError:
            return 0.0

    def safe_size(p: str) -> int:
        try:
            return 0 if os.path.isdir(p) else os.path.getsize(p)
        except OSError:
            return 0

    if sort_by == "mtime":
        return sorted(paths, key=lambda p: (-safe_mtime(p), os.path.basename(p).lower()))
    if sort_by == "size":
        return sorted(paths, key=lambda p: (-safe_size(p), os.path.basename(p).lower()))
    if sort_by == "type":
        return sorted(
            paths,
            key=lambda p: (
                0 if os.path.isdir(p) else 1,
                os.path.splitext(p)[1].lower(),
                os.path.basename(p).lower(),
            ),
        )
    # 預設 "name"：資料夾優先，接著依名稱不區分大小寫排序
    return sorted(paths, key=lambda p: (not os.path.isdir(p), os.path.basename(p).lower()))

