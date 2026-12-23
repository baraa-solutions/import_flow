"""Multi-line commercial records with identifiers separated from their values."""
import re

from .ai_parser_core import _parse_flexible_number, detect_document_number_format


def _clean_block_description(block: str, code: str) -> str | None:
    lines = [l.strip() for l in block.splitlines() if l.strip()]
    desc_candidates = []
    start_collecting = False
    for line in lines:
        if line.startswith(("Total net", "Net to pay", "Surcharge", "VAT", "Your ref", "...")):
            continue
        if any(stop in line.lower() for stop in ["gross weight", "net weight", "v=", "parcels", "hts ", "country of origin", "item n°"]):
            break
        if re.match(r"^\d{1,4}\s+" + re.escape(code), line):
            start_collecting = True
            continue
        if start_collecting:
            is_noise = (
                re.match(r"^[0-9A-Z\s\._\-]{1,6}$", line) or
                re.match(r"^[\d\.\s,]+mm[\s\S]*", line, re.I) or
                re.fullmatch(r"(?:[A-Z0-9]{1,3}[ \t]+){3,}[A-Z0-9]{1,3}", line)
            )
            if not is_noise:
                desc_candidates.append(line)
    if desc_candidates:
        return " - ".join(desc_candidates)
    return None


def numbered_invoice_blocks(text: str) -> list[dict]:
    if not re.search(r"\b(?:HTS|Item\s+N(?:°|o|r)\s*:)", text, re.I):
        return []
    items = []
    # Use horizontal whitespace only ([ \t]) so a spec line ending in "04\n" followed by a
    # description line does not prematurely split an item block in half.
    locale = detect_document_number_format(text)
    item_blocks = re.split(r"\n(?=[ \t]*\d{1,4}[ \t]+(?!\d+[.,]\d+[ \t])[A-Z0-9./_-]{3,32}\b)", text)
    for block in item_blocks:
        m_head = re.match(r"^[ \t]*(\d{1,4})[ \t]+([A-Z0-9./_-]{3,32})", block)
        if not m_head:
            continue
        code = m_head.group(2).strip()

        m_hts = re.search(r"HTS\s*(\d{4,10})\s+Country\s+of\s+Origin\s+([A-Za-z\s]+?)(?:\n|Item|$)", block, re.IGNORECASE)
        hs_code = m_hts.group(1).strip() if m_hts else None
        origin = m_hts.group(2).strip() if m_hts else None

        # Must have Item N°: or HTS to be a genuine invoice line item block
        has_item_no = "item n°:" in block.lower() or "item no:" in block.lower() or "item nr:" in block.lower()
        if not m_hts and not has_item_no:
            continue

        m_nums = re.search(r"Item\s+N(?:°|o|r)\s*:\s*\d+\s*\n\s*(\d+(?:[\.,]\d+)?)[ \t]+([0-9.,]+)[ \t]+([0-9.,]+)[ \t]+([0-9.,]+)", block, re.IGNORECASE)
        if not m_nums:
            m_nums = re.search(r"(\d+(?:[\.,]\d+)?)[ \t]+([0-9.,]+)[ \t]+([0-9.,]+)[ \t]+([0-9.,]+)\s*(?:\n|$)", block)
        if not m_nums or any(len(value.split(",")[0].split(".")[0]) >= 9 for value in m_nums.groups()):
            continue

        qty, unit_price, net_price, customs_val = (
            _parse_flexible_number(value, doc_format=locale) for value in m_nums.groups()
        )

        desc = _clean_block_description(block, code)

        gw = None
        nw = None
        cbm = None
        gw_m = re.search(r"Gross\s+weight\s*=\s*([0-9.,]+)", block, re.IGNORECASE)
        if gw_m:
            gw = _parse_flexible_number(gw_m.group(1), doc_format=locale)
        nw_m = re.search(r"Net\s+weight\s*=\s*([0-9.,]+)", block, re.IGNORECASE)
        if nw_m:
            nw = _parse_flexible_number(nw_m.group(1), doc_format=locale)
        v_m = re.search(r"V\s*=\s*([0-9.,]+)\s*M3", block, re.IGNORECASE)
        if v_m:
            cbm = _parse_flexible_number(v_m.group(1), doc_format=locale)

        if qty > 0:
            is_non_pref = bool(re.search(r"\bnon[\s\-]+preferential(?:\s+origin)?\b", block, re.IGNORECASE))
            item_row = {
                "item_code": code,
                "description": desc,
                "hs_code": hs_code,
                "country_of_origin": origin,
                "quantity": qty,
                "unit": None,
                "unit_price": unit_price,
                "total_price": net_price,
                "customs_value": customs_val,
                "gross_weight_kg": gw,
                "net_weight_kg": nw,
                "cbm_per_unit": round(cbm / qty, 3) if cbm is not None else None,
            }
            if is_non_pref:
                item_row["non_preferential_origin"] = True
                item_row["is_preferential_eligible"] = False
            items.append(item_row)
    return items

def parcel_pairs(text: str) -> list[dict]:
    """A parcel line with volume and weight, followed by its actual contents."""
    if not re.search(r"(?i)\bparcel[\s.-]*(?:no|number|id)\b", text):
        return []
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    rows = []
    for head, detail in zip(lines, lines[1:]):
        package = re.fullmatch(r"([\w./-]+)\s+(\d+(?:[.,]\d+)?)\s+(\d+(?:[.,]\d+)?)(?:\s+\d+)*", head)
        if not package or not any(c.isdigit() for c in package[1]):
            continue
        content = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s+([\w./-]+)\s+(.+?)(?:\s+\d+){0,2}\s+([\w./-]+)", detail)
        if not content or not re.search(r"[^\W\d_]", detail):
            continue
        rows.append({
            "item_code": content[4], "description": content[3], "parcel_number": package[1],
            "quantity": float(content[1].replace(",", ".")), "packages_count": 1,
            "gross_weight_kg": float(package[3].replace(",", ".")),
            "total_cbm": float(package[2].replace(",", ".")),
        })
    return rows
