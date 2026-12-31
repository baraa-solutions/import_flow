"""Multi-line commercial records with identifiers separated from their values."""
import re

from .ai_parser_core import _parse_flexible_number, detect_document_number_format


_BLOCK_FOOTER_RE = re.compile(
    r"(?im)^[ \t]*(?:---[ \t]*PAGE\b|page[ \t]+\d+[ \t]*/[ \t]*\d+|total[ \t]+net\b|net[ \t]+without[ \t]+vat\b|"
    r"net[ \t]+to[ \t]+pay\b|your[ \t]+order[ \t]+reference\b|invoice[ \t]+items[ \t]+summary\b|"
    r"delivery[ \t]+terms\b|nb[ \t]+of[ \t]+parcel\b|n°[ \t]*tva\b|tél\.|fax[ \t]+n°|iban[ \t]*:|"
    r"surcharge\b|\.\.\.[ \t]+your[ \t]+ref\b)"
)
_PRICE_NUM_PAT = r"\d+(?:[.,]\d{3})*[.,]\d{1,5}"
_INLINE_4NUM_HEADER_RE = re.compile(
    r"^[ \t]*(\d{1,4})[ \t]+"
    r"([A-Z0-9./_-]{3,32}?)"
    r"(?=[1-9]\.\d{3}[ \t]*mm\b|[ \t]|$)"
    r"(?:[^\n]*?[ \t]+)"
    rf"(\d+(?:[.,]\d+)?)[ \t]+({_PRICE_NUM_PAT})[ \t]+({_PRICE_NUM_PAT})[ \t]+({_PRICE_NUM_PAT})[ \t]*$",
    re.MULTILINE,
)
_INLINE_SPLIT_RE = re.compile(
    rf"\n(?=[ \t]*\d{{1,4}}[ \t]+[A-Z0-9./_-]{{3,32}}(?:[^\n]*?[ \t]+)\d+(?:[.,]\d+)?[ \t]+{_PRICE_NUM_PAT}[ \t]+{_PRICE_NUM_PAT}[ \t]+{_PRICE_NUM_PAT}[ \t]*(?:\n|$))"
)
_NO_SPACE_DIM_RE = re.compile(r"([1-9]\.\d{3})$")
_MULTI_LINE_COUNTRY_CONT = {"republic", "kingdom", "states", "emirates", "zealand", "africa", "arabia", "federation"}


def _strip_glued_dim(code: str, rest_of_line: str) -> str:
    """Strip an EU dimension glued onto the end of a product code (e.g. 'W9F2T04001.000 mm')."""
    if re.match(r"^[ \t]*mm\b", rest_of_line, re.IGNORECASE) or "1.000 mm" in code or "1.200 mm" in code:
        m = _NO_SPACE_DIM_RE.search(code)
        if m:
            return code[: m.start()].strip()
    if re.match(r"^[1-9]\.\d{3}[ \t]*mm\b", rest_of_line, re.IGNORECASE):
        return code.strip()
    m_tail = re.match(r"^([A-Z0-9/_-]*?[A-Z0-9])([1-9]\.\d{3})$", code)
    if m_tail and re.match(r"^[ \t]*mm\b", rest_of_line, re.IGNORECASE):
        return m_tail.group(1)
    return code.strip()


def _clean_block_description(block: str, code: str) -> str | None:
    lines = [l.strip() for l in block.splitlines() if l.strip()]
    desc_candidates = []
    start_collecting = False
    for line in lines:
        if line.startswith(("Total net", "Net to pay", "Surcharge", "VAT", "Your ref", "...")):
            continue
        if any(stop in line.lower() for stop in ["gross weight", "net weight", "v=", "parcels", "hts ", "country of origin", "item n°", "item no:", "item nr:"]):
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


def _extract_origin(block: str) -> tuple[str | None, str | None]:
    m_hts = re.search(
        r"HTS\s*(\d{4,10})\s+Country\s+of\s+Origin\s+([A-Za-z][A-Za-z \t]*?)(?:\n|$)",
        block,
        re.IGNORECASE,
    )
    if not m_hts:
        return None, None
    hs_code = m_hts.group(1).strip()
    origin = " ".join(m_hts.group(2).split()).strip()
    # Join wrapped 2nd word of country name (e.g. "Czech\nRepublic")
    after = block[m_hts.end():]
    next_line = after.splitlines()[0].strip() if after.splitlines() else ""
    if next_line and next_line.lower() in _MULTI_LINE_COUNTRY_CONT:
        origin = f"{origin} {next_line}"
    # Strip trailing "Item" if glued without newline
    origin = re.sub(r"\s+Item\s*$", "", origin, flags=re.IGNORECASE).strip()
    return hs_code, origin


def numbered_invoice_blocks(text: str) -> list[dict]:
    if not re.search(r"\b(?:HTS|Item\s+N(?:°|o|r)\s*:)", text, re.I):
        return []
    items = []
    locale = detect_document_number_format(text)
    has_inline_4num = bool(_INLINE_4NUM_HEADER_RE.search(text))
    if has_inline_4num:
        raw_blocks = _INLINE_SPLIT_RE.split("\n" + text.lstrip("\n"))
    else:
        # Use horizontal whitespace only ([ \t]) so a spec line ending in "04\n" followed by a
        # description line does not prematurely split an item block in half.
        raw_blocks = re.split(r"\n(?=[ \t]*\d{1,4}[ \t]+(?!\d+[.,]\d+[ \t])[A-Z0-9./_-]{3,32}\b)", text)

    for raw_block in raw_blocks:
        # Cut off any trailing page header/footer/order total before parsing this block
        cut = _BLOCK_FOOTER_RE.search(raw_block)
        block = raw_block[: cut.start()] if cut else raw_block
        block = block.lstrip("\n")
        if not block.strip():
            continue

        first_line = block.splitlines()[0]
        m_inline = _INLINE_4NUM_HEADER_RE.match(first_line) if has_inline_4num else None
        if m_inline:
            raw_code = m_inline.group(2).strip()
            rest = first_line[m_inline.end(2):]
            code = _strip_glued_dim(raw_code, rest)
            num_groups = m_inline.groups()[2:6]
        else:
            m_head = re.match(r"^[ \t]*(\d{1,4})[ \t]+([A-Z0-9./_-]{3,32})", block)
            if not m_head:
                continue
            raw_code = m_head.group(2).strip()
            rest = first_line[m_head.end(2):]
            code = _strip_glued_dim(raw_code, rest)
            m_nums = re.search(
                r"Item\s+N(?:°|o|r)\s*:\s*\d+\s*\n\s*(\d+(?:[\.,]\d+)?)[ \t]+([0-9.,]+)[ \t]+([0-9.,]+)[ \t]+([0-9.,]+)",
                block,
                re.IGNORECASE,
            )
            if not m_nums:
                m_nums = re.search(
                    r"(\d+(?:[\.,]\d+)?)[ \t]+([0-9.,]+)[ \t]+([0-9.,]+)[ \t]+([0-9.,]+)[ \t]*(?:\n|$)",
                    block,
                )
            if not m_nums:
                continue
            num_groups = m_nums.groups()

        hs_code, origin = _extract_origin(block)

        # Must have Item N°: or HTS to be a genuine invoice line item block
        has_item_no = bool(re.search(r"\bItem\s+N(?:°|o|r)\s*:", block, re.IGNORECASE))
        if not hs_code and not has_item_no:
            continue

        if any(len(value.split(",")[0].split(".")[0]) >= 9 for value in num_groups):
            continue

        qty, unit_price, net_price, customs_val = (
            _parse_flexible_number(value, doc_format=locale) for value in num_groups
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
            if cbm is not None:
                item_row["total_cbm"] = cbm
            if is_non_pref:
                item_row["non_preferential_origin"] = True
                item_row["is_preferential_eligible"] = False
            items.append(item_row)
    return items


_PARCEL_HEAD_RE = re.compile(
    r"([\w./-]+)\s+(\d+(?:[.,]\d+)?)\s+(\d{1,3}(?:\.\d{3})*,\d+|\d{1,3}(?:,\d{3})*\.\d+|\d+(?:[.,]\d+)?)(?:\s+\d+)*"
)
_PARCEL_DETAIL_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s+([\w./-]+)\s+(.+?)(?:\s+\d+){0,2}\s+([\w./-]+)"
)
_PARCEL_BREAK_RE = re.compile(
    r"^(?:---[ \t]*page\b|page(?:/stage)?\b|acid\s*:|parcel[\s.-]*(?:no|number|id)\b|qty\s*:|packing\s+list\b|iban\b|tél\.|fax\b|n°\s*tva\b)",
    re.IGNORECASE,
)


def parcel_pairs(text: str) -> list[dict]:
    """A parcel line with volume and weight, followed by one or more content lines."""
    if not re.search(r"(?i)\bparcel[\s.-]*(?:no|number|id)\b", text):
        return []
    locale = detect_document_number_format(text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    rows = []
    cur_parcel: tuple[str, float, float] | None = None
    cur_parcel_emitted = False

    for line in lines:
        if _PARCEL_BREAK_RE.match(line):
            cur_parcel = None
            cur_parcel_emitted = False
            continue
        package = _PARCEL_HEAD_RE.fullmatch(line)
        if package and any(c.isdigit() for c in package[1]) and not re.search(r"[A-Za-z]{2,}", package[1]):
            cur_parcel = (
                package[1],
                _parse_flexible_number(package[2], doc_format=locale),
                _parse_flexible_number(package[3], doc_format=locale),
            )
            cur_parcel_emitted = False
            continue
        if cur_parcel is None:
            continue
        if "|" in line:
            parts = [p.strip() for p in line.split("|") if p.strip()]
            content_line = " ".join(parts)
            # Pipe-delimited multi-item parcel sub-rows preserve exact column boundaries
            # (e.g. "1 | MAT_CODE 01 | Desc | 130 | 35300 | SKU_CODE").
            if len(parts) == 6 and re.fullmatch(r"\d+(?:[.,]\d+)?", parts[0]):
                parcel_no, vol, gw = cur_parcel
                row = {
                    "item_code": parts[5],
                    "description": parts[2],
                    "parcel_number": parcel_no,
                    "quantity": _parse_flexible_number(parts[0], doc_format=locale),
                    "packages_count": 0 if cur_parcel_emitted else 1,
                }
                if not cur_parcel_emitted:
                    row["gross_weight_kg"] = gw
                    row["total_cbm"] = vol
                cur_parcel_emitted = True
                rows.append(row)
                continue
        else:
            content_line = line
        content = _PARCEL_DETAIL_RE.fullmatch(content_line)
        if content and re.search(r"[^\W\d_]", content_line):
            parcel_no, vol, gw = cur_parcel
            row = {
                "item_code": content[4],
                "description": content[3].strip(),
                "parcel_number": parcel_no,
                "quantity": _parse_flexible_number(content[1], doc_format=locale),
                "packages_count": 0 if cur_parcel_emitted else 1,
            }
            if not cur_parcel_emitted:
                row["gross_weight_kg"] = gw
                row["total_cbm"] = vol
            cur_parcel_emitted = True
            rows.append(row)
    return rows
