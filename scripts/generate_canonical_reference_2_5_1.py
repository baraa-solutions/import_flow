#!/usr/bin/env python3
"""
Canonical 2.5.1 Architectural and Screen Reference Generator for ImportFlow ERP.

Reads exclusively from commit 57c79415 of Project A (F:\\SorourLogistics) via git show.
Outputs docs/frozen_reference_2_5_1.json including:
- Canonical 6 phases and 25 steps
- Complete 88 screens registry (0..87)
- 10 Sidebar Hubs and menu item mappings
- Agreed deviations list (Screen 70 in Phase 6)
- Allowed additions in B (Screens 88 and 89)
"""

import ast
import json
import re
import subprocess
from pathlib import Path

REPO_A = r"F:\SorourLogistics"
COMMIT_A = "57c79415"


def git_show(file_path: str) -> str:
    cmd = ["git", "-C", REPO_A, "show", f"{COMMIT_A}:{file_path}"]
    return subprocess.check_output(cmd, encoding="utf-8")


def parse_backend_phases_and_steps():
    content = git_show("modules/lifecycle_board/lifecycle_kanban_service.py")
    tree = ast.parse(content)
    raw_phases = None
    ordered_step_codes = None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "PHASES_DEFINITION":
                    raw_phases = ast.literal_eval(node.value)
                elif isinstance(target, ast.Name) and target.id == "ORDERED_STEP_CODES":
                    ordered_step_codes = ast.literal_eval(node.value)

    if not raw_phases or not ordered_step_codes:
        raise ValueError("Could not extract PHASES_DEFINITION or ORDERED_STEP_CODES via AST")

    step_to_phase_map = {}
    step_name_map = {}
    phases = []

    for p in raw_phases:
        pid = p["phase_id"]
        phase_obj = {
            "phase_id": pid,
            "title_en": p["title_en"],
            "title_ar": p["title_ar"],
            "color_hex": p["color_hex"],
            "step_codes": p["step_codes"],
            "step_names": {k: list(v) for k, v in p.get("step_names", {}).items()},
        }
        phases.append(phase_obj)
        for code, names in p.get("step_names", {}).items():
            step_to_phase_map[code] = pid
            step_name_map[code] = list(names)

    return phases, ordered_step_codes, step_to_phase_map, step_name_map


def parse_screen_registry():
    content = git_show("frontend/lib/features/home/widgets/home_screen_registry.dart")
    match = re.search(r"const List<Widget> kHomeScreenRegistry = \[(.*?)\];", content, re.DOTALL)
    if not match:
        raise ValueError("Could not find kHomeScreenRegistry in home_screen_registry.dart")

    screens = []
    current_comment = ""
    for line in match.group(1).splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("//"):
            current_comment = line.lstrip("/").strip()
            continue
        w_match = re.match(r"([A-Za-z0-9_]+)\((.*?)\),?", line)
        if w_match:
            idx = len(screens)
            widget_name = w_match.group(1)
            params = w_match.group(2).strip()
            key_val = None
            key_match = re.search(r"ValueKey\('([^']+)'\)", params)
            if key_match:
                key_val = key_match.group(1)

            screens.append({
                "index": idx,
                "widget": widget_name,
                "key": key_val,
                "comment": current_comment,
            })
            current_comment = ""

    return screens


def parse_sidebar_hubs():
    content = git_show("frontend/lib/features/home/widgets/home_sidebar_nav_list.dart")

    hubs = []
    # Split by _buildHubTile(
    tiles = content.split("_buildHubTile(")[1:]
    for tile in tiles:
        ten = re.search(r"titleEn:\s*'([^']+)'", tile)
        tar = re.search(r"titleAr:\s*'([^']+)'", tile)
        if not ten or not tar:
            continue
        title_en = ten.group(1)
        title_ar = tar.group(1)

        # parse menu items
        items = []
        item_matches = re.finditer(
            r"_buildMenuItem\(\s*ref\s*,\s*Icons\.([a-zA-Z0-9_]+)\s*,\s*'([^']+)'\s*,\s*'([^']+)'\s*,\s*(\d+)\s*\)",
            tile,
        )
        for im in item_matches:
            items.append({
                "icon": im.group(1),
                "title_en": im.group(2),
                "title_ar": im.group(3),
                "screen_index": int(im.group(4)),
            })
        hubs.append({
            "title_en": title_en,
            "title_ar": title_ar,
            "items": items,
        })

    return hubs


def main():
    print("Reading canonical reference from A (commit 57c79415)...")
    phases, ordered_steps, step_to_phase, step_name_map = parse_backend_phases_and_steps()
    screens = parse_screen_registry()
    sidebar_hubs = parse_sidebar_hubs()

    # Map screen indices to their base Hub in commit 57c79415
    screen_to_hub = {}
    for hub in sidebar_hubs:
        for it in hub["items"]:
            screen_to_hub[it["screen_index"]] = {
                "hub_en": hub["title_en"],
                "hub_ar": hub["title_ar"],
            }

    for s in screens:
        hub_info = screen_to_hub.get(s["index"])
        s["base_hub_en"] = hub_info["hub_en"] if hub_info else None
        s["base_hub_ar"] = hub_info["hub_ar"] if hub_info else None

    # Construct complete frozen reference
    ref_data = {
        "version": "2.5.1",
        "reference_source": "ImportFlow (Project A)",
        "reference_commit": COMMIT_A,
        "phase_count": len(phases),
        "step_count": len(ordered_steps),
        "screen_count": len(screens),
        "phases": phases,
        "ordered_step_codes": ordered_steps,
        "step_to_phase_map": step_to_phase,
        "step_name_map": step_name_map,
        "forbidden_canonical_steps": [
            f"STEP_{num}" for num in [
                51, 65, 70, 71, 73, 74, 79, 80, 81, 82, 83, 85, 86, 87, 88, 89
            ]
        ],
        "forbidden_phase_codes": ["PHASE_7", "PHASE_8", "PHASE_9", "PHASE_10"],
        "screens": screens,
        "sidebar_hubs": sidebar_hubs,
        "agreed_deviations": [
            {
                "screen_index": 70,
                "screen_name": "LogisticsInvoicesScreen",
                "agreed_hub_en": "6. Inbound & Closure",
                "agreed_hub_ar": "المرحلة 6: الاستلام المخزني والتسوية المالية",
                "base_hub_en": "2. Shipment Initiation",
                "base_hub_ar": "المرحلة 2: بداية الشحنة والتسجيل المسبق",
                "reason": "اتفاق مع صاحب A",
                "date": "2026-11-15",
            }
        ],
        "allowed_b_additional_screens": [88, 89],
    }

    out_path = Path("docs/frozen_reference_2_5_1.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(ref_data, f, ensure_ascii=False, indent=2)

    print(f"Generated {out_path} successfully:")
    print(f"- Phases: {len(phases)}")
    print(f"- Steps: {len(ordered_steps)}")
    print(f"- Screens: {len(screens)}")
    print(f"- Sidebar Hubs: {len(sidebar_hubs)}")
    print(f"- Agreed Deviations: {len(ref_data['agreed_deviations'])}")
    print(f"- Allowed B Additions: {ref_data['allowed_b_additional_screens']}")


if __name__ == "__main__":
    main()
