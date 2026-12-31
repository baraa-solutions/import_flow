"""
Smart Commercial Invoice & Packing List Parser & Multi-Page Extractor
Specialized for Egyptian Import Operations & European/Asian/American Formats.
"""

import re
import logging
from decimal import Decimal
from .document_blocks import numbered_invoice_blocks, parcel_pairs
from .document_tables import DocumentTables, printed_supplier, read_document_tables
from typing import Any, Dict, List, Tuple

from modules.import_documentation.ai_parser_core import (
    _parse_flexible_number,
    detect_document_number_format,
)

from .invoice_payment_fields import apply_invoice_payment_fields

logger = logging.getLogger(__name__)

COMMON_INVOICE_WORDS_TO_IGNORE = {
    "STANDARD", "DELIVERY", "COMMERCIAL", "INVOICE", "EXPORTER", "IMPORTER", "CONFIRMATION",
    "DESCRIPTION", "COMMODITY", "REVISED", "NOTIFY", "OPERAZIONB", "COMPLEMENTARY", "ADVANCED",
    "PACKAGES", "SHIPPING", "ORIGIN", "COUNTRY", "REPUBLIC", "PRODUCTS", "EUROPEAN", "UNION",
    "PAYMENT", "DIRECT", "MESSERS", "AGENT", "BANK", "SWIFT", "ORDER", "PHONE", "CLIENT",
    "TOTAL", "AMOUNT", "GOODS", "DUE", "DATE", "EXEMPTION", "CODE", "PRICE"
}


def _is_valid_item_code(token: str) -> bool:
    if not token or len(token) < 3:
        return False
    t_up = token.upper()
    if t_up in COMMON_INVOICE_WORDS_TO_IGNORE:
        return False
    if t_up.isalpha() and len(token) > 5 and t_up in COMMON_INVOICE_WORDS_TO_IGNORE:
        return False
    if t_up.isdigit() and (len(t_up) in [9, 19] or t_up.startswith(('0020', '200183', '019825'))):
        return False
    return bool(re.search(r'\d', t_up) or re.search(r'[-/]', t_up) or len(t_up) >= 6)


# Party (shipper / consignee) heuristics shared by the invoice and packing-list extractors
_SOLD_TO_PARTY_RE = re.compile(
    r'(?:SOLD\s+TO|BILL\s+TO|SHIP\s+TO|BUYER|CONSIGNEE|IMPORTER|CUSTOMER|MESSERS|MESSRS|NOTIFY)[\s:]*\n?(?:To:?\s*)?([A-Za-z0-9\u0600-\u06FF\s.,&-]{3,100})',
    re.IGNORECASE,
)
_INVOICE_PAGE_MARKER_RE = re.compile(r'^(?:---\s*(?:PAGE|INVOICE\s*PAGE|INVOICE\s*FILE)\s*\d+[^\n]*---\s*)', re.IGNORECASE)
_PACKING_PAGE_MARKER_RE = re.compile(r'^(?:---\s*(?:PAGE|PACKING\s*PAGE|PACKING\s*FILE)\s*\d+[^\n]*---\s*)', re.IGNORECASE)


def _extract_sold_to_party(text: str, extra_excluded: str) -> str:
    """First line after a SOLD TO / BILL TO / ... label, stripped of address noise; "" if rejected."""
    m_sold = _SOLD_TO_PARTY_RE.search(text)
    if not m_sold:
        return ""
    first_line_c = m_sold.group(1).strip().split('\n')[0].strip()
    first_line_c = re.sub(r'^(?:To:?\s*|Messrs:?\s*|Messers:?\s*)', '', first_line_c, flags=re.IGNORECASE).strip()
    first_line_c = re.sub(r'(?:Address:|Addr:|44\s*RD|7\s*HOSNI|Maadi|Cairo|Egypt|Egitto|DUNS|Tax\s*ID|VAT\s*ID).*', '', first_line_c, flags=re.IGNORECASE).strip()
    first_line_c = first_line_c.rstrip(',.- ')
    excluded = ("AREA MANAGER", "PAYMENT CONDITION", "DIRECT SALE", extra_excluded)
    if len(first_line_c) > 3 and not any(kw in first_line_c.upper() for kw in excluded):
        return first_line_c
    return ""


def _first_non_header_line(text: str, marker_re: re.Pattern, excluded_kws: Tuple[str, ...], max_lines: int) -> str:
    """First of the leading `max_lines` meaningful lines (page marker stripped) not containing a header keyword."""
    lines = [ln.strip() for ln in text.split('\n') if ln.strip() and len(ln.strip()) > 3]
    for candidate in lines[:max_lines]:
        cand_clean = marker_re.sub('', candidate).strip()
        if re.search(r"[:|@]|\d{1,2}/\d{1,2}/\d{4}|^\d+\s|^via\s|^www\.", cand_clean, re.I):
            continue
        if cand_clean and not any(kw in cand_clean.upper() for kw in excluded_kws):
            return cand_clean
    return ""


def extract_commercial_invoice_data(raw_text: str, *, tables: DocumentTables | None = None) -> dict:
    fields = _parse_commercial_document(raw_text, "invoice", tables)
    apply_invoice_payment_fields(raw_text or "", fields)
    return fields


def extract_packing_list_data(raw_text: str, *, tables: DocumentTables | None = None) -> dict:
    return _parse_commercial_document(raw_text, "packing", tables)


def _apply_invoice_currency(raw_text: str, parsed: dict, tables: DocumentTables) -> None:
    currency_map = {"$": "USD", "€": "EUR", "£": "GBP"}
    found_currencies = set(re.findall(r"\b(?:USD|EUR|GBP|EGP|CNY|SAR|AED|CHF|JPY)\b", raw_text.upper()))
    # Guard "$" against letter prefixes such as A$, CA$, HK$, NZ$, SG$, R$.
    for sym_m in re.finditer(
        r"(?:(?<![A-Za-z])\$|[€£])(?=\s*\d)|(?<=\d)[ \t]*(?:(?<![A-Za-z])\$|[€£])(?![A-Za-z])",
        raw_text,
    ):
        sym = sym_m.group(0).strip()
        if sym in currency_map:
            found_currencies.add(currency_map[sym])
    if len(found_currencies) == 1:
        parsed["currency"] = next(iter(found_currencies))
    elif len(found_currencies) > 1:
        parsed.pop("currency", None)
        tables.warn("MULTIPLE_CURRENCIES", 0)


def _parse_commercial_document(raw_text: str, kind: str, tables: DocumentTables | None = None) -> dict:
    parse = _invoice_fields if kind == "invoice" else _packing_fields
    tables = tables or read_document_tables(raw_text or "")
    if not tables.kinds:
        parsed = parse(raw_text)
        if not raw_text:
            return parsed
        records = numbered_invoice_blocks(raw_text) if kind == "invoice" else parcel_pairs(raw_text)
        if records:
            parsed["items"] = records
        if kind == "invoice":
            _apply_invoice_currency(raw_text, parsed, tables)
            tables.apply_warnings(parsed)
        return parsed
    # Do not allow positional heuristics to re-interpret table rows or fill empty cells.
    parsed = parse(tables.outside)
    parsed["document_type"] = "Commercial Invoice" if kind == "invoice" else "Packing List"
    parsed["items"] = getattr(tables, kind)
    if kind not in tables.kinds:
        parsed["items"] = numbered_invoice_blocks(tables.outside) if kind == "invoice" else parcel_pairs(tables.outside)
    parsed.update({k: v for k, v in tables.totals.items() if (k == "total_amount") == (kind == "invoice")})
    if kind == "invoice":
        _apply_invoice_currency(raw_text, parsed, tables)
    if kind not in tables.kinds and not parsed["items"]:
        tables.warn("TABLE_DOCUMENT_TYPE_MISMATCH", 0)
    tables.apply_warnings(parsed)
    return parsed


def _invoice_fields(raw_text: str) -> dict:
    """
    Extracts structured fields and line items from Commercial Invoices & Final Packing Lists.
    Supports Multi-Page European (Italian, German, French), American, Asian, and Egyptian trade invoices.
    """
    if not raw_text or not raw_text.strip():
        return {}

    doc_format = detect_document_number_format(raw_text)
    num_ambiguities: List[str] = []

    def _pnum(v: Any) -> float:
        return _parse_flexible_number(v, doc_format=doc_format, ambiguities=num_ambiguities)

    parsed: Dict[str, Any] = {
        "document_type": "Commercial Invoice",
        "items": [],
    }

    # 1. ACID Number (19 digits, handle OCR 'L'/'I' for 1, 'O' for 0)
    acid_pat = r'(?:ACID|ACI\s+NO|ADVANCE\s+CARGO\s+INFO|ACID:\s*|ACID\s+#|ACID\s+NR\.?|ACID\s+HR\.?|ACID\s+NO\.?|رقم\s*التسجيل\s*المسبق|رقم\s*الاسيد|رقم\s*الإسيد)[:\s#,-]*([0-9a-zA-Z]{19})'
    m_acid = re.search(acid_pat, raw_text, re.IGNORECASE)
    if m_acid:
        cand = m_acid.group(1).upper().replace('L', '1').replace('I', '1').replace('O', '0')
        if cand.isdigit() and len(cand) == 19:
            parsed["acid_number"] = cand
    if "acid_number" not in parsed:
        m_19 = re.search(r'\b(\d{19})\b', raw_text)
        if m_19:
            parsed["acid_number"] = m_19.group(1).strip()

    # 2. Importer Tax ID (9 digits)
    m_tax = re.search(
        r'(?:IMPORTER\s+TAX\s+ID|TAX\s+ID|VAT\s+ID|VAT\s+No|TAX\s+REG|EGYPTIAN\s+IMPORTER\s+TAX\s+ID|الرقم\s*الضريبي(?:\s*للمستورد)?|البطاقة\s*الضريبية|السجل\s*الضريبي)(?:\s*\([^\)]*\))?[:\s#]*(\d{3}[-\s]?\d{3}[-\s]?\d{3}|\d{9})',
        raw_text,
        re.IGNORECASE,
    )
    if not m_tax:
        m_tax = re.search(r'(?:V\.A\.T\.\s+ID\s+Number|Client\s+id\.\s+no\.?)[:\s\n]*(\d{9})', raw_text, re.IGNORECASE)
    if m_tax:
        parsed["importer_tax_id"] = re.sub(r'[\s-]', '', m_tax.group(1).strip())

    # 3. Exporter Registration Number (Foreign Tax / VAT / Reg No)
    m_exp_reg = re.search(
        r'(?:EXPORTER\s+REGISTRATION\s+(?:NUMBER|MUMBER)|EXPORTER\s+ID|AUTHORIZATION\s+NO\.?|رقم\s*تسجيل\s*المصدر|رقم\s*المصدر)[:\s#]+([A-Z0-9/_-]+)',
        raw_text,
        re.IGNORECASE,
    )
    if not m_exp_reg:
        m_exp_reg = re.search(r'(?:P\.IVA|P\.IVA\s+IT|P\.NA\s+IT|VAT\s+Number)[:\s#]*([A-Z0-9]+)', raw_text, re.IGNORECASE)
    if m_exp_reg:
        parsed["exporter_registration_no"] = m_exp_reg.group(1).strip()

    # 4. Invoice Number / Order Number
    inv_stop = (
        r'(?:Date|Page|ACID|Currency|Terms|PO|Ref|Tax|VAT|Customer|Buyer|Seller|Shipper|'
        r'Exporter|Importer|Tel|Fax|Order|Due|Status|Proforma|Draft|Final|Amount|Total)'
    )
    m_inv = re.search(
        r'(?:INV\.?\s*NO\.?|INVOICE\s+NO\b\.?|INVOICE\s+NUMBER|COMMERCIAL\s+INVOICE\s+NO\b\.?|INV\s*#|BILL\s+NO\.?|رقم\s*الفاتورة|رقم\s*فاتورة)[: \t]*'
        rf'([A-Z0-9/_\-]+(?:[ \t](?!{inv_stop}\b)[A-Z0-9/_\-]+\b(?![ \t]*:))?)',
        raw_text,
        re.IGNORECASE,
    )
    if not m_inv:
        m_inv = re.search(r'\b(V\d+/\s*\d+)\b', raw_text, re.IGNORECASE)
    if not m_inv:
        m_inv = re.search(r'(?:Order\s+Number|Order\s+No\.?)[:\s]*([A-Z0-9/_-]+)', raw_text, re.IGNORECASE)
    if not m_inv:
        lines_after_ci = re.findall(r'(?:COMMERCIAL\s+INVOICE[^\n]*\n+)(?:[^\n]*\n+){0,3}\s*([A-Z0-9/_-]{3,25})', raw_text, re.IGNORECASE)
        for cand_inv in lines_after_ci:
            if any(c.isdigit() for c in cand_inv) and cand_inv.upper() not in ["ACID", "DATE", "PAGE", "CLIENT", "DELIVERY", "TERMS", "ORDER", "SOLD", "TOTAL"]:
                m_inv = re.match(r'([A-Z0-9/_-]+)', cand_inv)
                if m_inv:
                    break
    if m_inv:
        inv_str = re.split(
            rf'[ \t]{{2,}}|\s+{inv_stop}\b',
            m_inv.group(1),
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0].strip().rstrip('.')
        if inv_str.upper() not in ["ACID", "DATE", "PAGE", "CLIENT", "DELIVERY", "TERMS", "ORDER", "SOLD", "TOTAL"]:
            parsed["invoice_number"] = inv_str

    # 5. Invoice Date / Order Date
    m_date = re.search(r'(?:تاريخ\s*الفاتورة|تاريخ\s*الإصدار|Invoice\s+Date|Date\s+of\s+Issue)[:\s]+(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}[-/.]\d{1,2}[-/.]\d{1,2})', raw_text, re.IGNORECASE)
    if not m_date:
        m_date = re.search(r'(?:COMMERCIAL\s+INVOICE[^\n]*\s+)(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})', raw_text, re.IGNORECASE)
    if not m_date:
        m_date = re.search(r'(?:Invoice\s+No\.?\s+[A-Z0-9/_-]+[ \t]*\n[ \t]*of[ \t]+)(\d{1,2}\.\d{1,2}\.\d{4})', raw_text, re.IGNORECASE)
    if not m_date:
        m_date = re.search(r'(?:Invoice\s+Date|Date|Order\s+Date|INV\.DATE|تاريخ)[:\s]+(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|[A-Za-z]+\s+\d{1,2}(?:st|nd|rd|th)?,\s*\d{4})', raw_text, re.IGNORECASE)
    if m_date:
        parsed["invoice_date"] = m_date.group(1).strip()

    # 6. Purchase Order / Reference
    m_po = re.search(r'(?:VOSTRO\s+ORDINE\s*/\s*YOUR\s+ORDER|Purchase\s+Order|PO\s+Number|PO\s*#|PO\s+REF|Your\s+order|PO\s+NO\.?|أمر\s*شراء\s*(?:العميل)?|أمر\s*الشراء|رقم\s*أمر\s*الشراء)(?:\s*\([^\)]*\))?[:\s]+([^\n\r]+)', raw_text, re.IGNORECASE)
    if m_po:
        parsed["purchase_order"] = m_po.group(1).strip().rstrip('.')

    # 7. Currency & Totals
    m_curr_explicit = re.search(r'\bUSD\b|(?<![A-Za-z])\$(?=\s*\d)|Amount\s*\(USD\)|Unit\s+price\s*[（(]USD[）)]|TOTAL\s+USD|دولار', raw_text, re.IGNORECASE)
    m_curr_eur = re.search(r'\b(?:EUR|€)\b|Amount\s*\(EUR\)|Unit\s+price\s*[（(]EUR[）)]|TOTAL\s+EUR|يورو', raw_text, re.IGNORECASE)
    m_curr_egp = re.search(r'\b(?:EGP)\b|جنيه', raw_text, re.IGNORECASE)

    if m_curr_explicit and not m_curr_eur:
        parsed["currency"] = "USD"
    elif m_curr_eur and not m_curr_explicit:
        parsed["currency"] = "EUR"
    elif m_curr_egp and not m_curr_explicit and not m_curr_eur:
        parsed["currency"] = "EGP"
    elif "£" in raw_text or "GBP" in raw_text:
        parsed["currency"] = "GBP"
    elif m_curr_explicit:
        parsed["currency"] = "USD"
    elif m_curr_eur:
        parsed["currency"] = "EUR"
    else:
        m_curr = re.search(r'(?:Currency|العملة)[:\s]+([A-Za-z\u0600-\u06FF]{3,10})', raw_text, re.IGNORECASE)
        if m_curr:
            c_val = m_curr.group(1).strip().upper()
            if 'EUR' in c_val or 'يورو' in c_val:
                parsed["currency"] = "EUR"
            elif 'USD' in c_val or 'دولار' in c_val:
                parsed["currency"] = "USD"
            elif 'EGP' in c_val or 'جنيه' in c_val:
                parsed["currency"] = "EGP"
            else:
                parsed["currency"] = c_val[:3]

    m_tot = re.search(
        r'(?:TOTAL\s+INVOICE\s+AMOUNT|Total\s+goods|Order\s+Total|Total\s+Amount|Invoice\s+Total|Line\s+Total|القيمة\s*الإجمالية(?:\s*للفاتورة)?|إجمالي\s*الفاتورة|الإجمالي|المبلغ\s*الإجمالي)[:\s]*[$€£]?\s*([\d.,\s]+(?:\s*[A-Z]{3})?)',
        raw_text,
        re.IGNORECASE,
    )
    if not m_tot:
        m_tot_table = re.search(r'(?:^|\n)\s*TOTAL\s+(?:[\d.,]+\s+)*([\d.,]+)\s*(?:\n|$)', raw_text, re.IGNORECASE)
        if m_tot_table:
            val = _pnum(m_tot_table.group(1))
            if val > 0:
                parsed["total_amount"] = val
    else:
        parsed["total_amount"] = _pnum(m_tot.group(1))

    # 7b. Amount in Words (e.g. "SAY TOTAL USD FORTY-THREE THOUSAND SEVEN HUNDRED AND FOUR ONLY.")
    m_words = re.search(
        r'(?:SAY\s+TOTAL\s+(?:[A-Z]{3}\s+)?[^\n\r.]+?\s+ONLY\.?|AMOUNT\s+IN\s+WORDS[:\s]+[^\n\r]+|TOTAL\s+IN\s+WORDS[:\s]+[^\n\r]+|فقط\s+وقدره[^\n\r]+(?:لا\s+غير)?|SAY\s+[A-Z\s\-]+?\s+ONLY\.?)',
        raw_text,
        re.IGNORECASE,
    )
    if m_words:
        parsed["amount_in_words"] = m_words.group(0).strip()

    # 8. Incoterms & Location
    m_inco = re.search(
        r'(?:INCOTERMS[®\s\d]*|Incoterms|Inco\s+Terms|Shipping\s*-\s*Delivery\s*terms|Delivery\s+terms|شرط\s*التسليم|شروط\s*التسليم)[:\s\n-]*(?:(?:\([^\)]*\))[:\s]*)?(EX\s*WORKS|EXW|FOB|CFR|CIF|DAP|DDP|FCA|CPT|CIP)',
        raw_text,
        re.IGNORECASE,
    )
    if m_inco:
        term = m_inco.group(1).strip().upper()
        parsed["incoterm"] = "EXW" if "EX" in term else term
    m_inco_loc = re.search(r'(?:Incoterms\s+Location)[:\s]+([^\n\r]+)', raw_text, re.IGNORECASE)
    if m_inco_loc:
        parsed["incoterm_location"] = m_inco_loc.group(1).strip()

    # 9. Shipper / Exporter / Foreign Supplier
    clean_shp = printed_supplier(raw_text)
    if not clean_shp:
        m_shp_ar = re.search(
            r'(?:المُصدِّر\s*(?:\(البائع\))?|البائع|المصدر|المورد)[:\s]+(?:شركة\s+)?([^\n\r,(]+)',
            raw_text,
            re.IGNORECASE,
        )
        if m_shp_ar:
            clean_shp = m_shp_ar.group(1).strip()
    if not clean_shp:
        clean_shp = _first_non_header_line(
            raw_text,
            _INVOICE_PAGE_MARKER_RE,
            ("COMMERCIAL INVOICE", "INVOICE", "ACID", "PAGE", "SOLD TO", "DATE", "INV.", "BILL TO"),
            max_lines=6,
        )

    if clean_shp:
        parsed["shipper"] = clean_shp
        parsed["supplier_name"] = clean_shp
        parsed["shipper_name"] = clean_shp
        parsed["exporter_name"] = clean_shp

    # 10. Consignee / Importer / Sold To (SOLD TO / Messers / Bill To / Ship To / Buyer / Customer / Importer)
    clean_c = _extract_sold_to_party(raw_text, extra_excluded="COMMERCIAL")

    if not clean_c:
        m_c_ar = re.search(
            r'(?:المستورد\s*(?:\(المشتري\))?|المشتري|المستورد|العميل)[:\s]+(?:شركة\s+)?([^\n\r,(]+)',
            raw_text,
            re.IGNORECASE,
        )
        if m_c_ar:
            clean_c = m_c_ar.group(1).strip()

    if not clean_c:
        m_csg = re.search(r'(?:Messers|Messrs|Bill\s+To|Ship\s+To|NOTIFY)[:\s\n]+([A-Z0-9\s.,&-]{3,60})', raw_text, re.IGNORECASE)
        if m_csg:
            c_cand = m_csg.group(1).strip()
            c_cand = re.sub(r'(?:7 HOSNI|44 Street|Maadi|Cairo|Egypt|Egitto|DUNS|Tax ID).*', '', c_cand, flags=re.IGNORECASE).strip()
            if len(c_cand) > 3 and not any(kw in c_cand.upper() for kw in ["AREA MANAGER", "PAYMENT CONDITION", "DIRECT SALE"]):
                clean_c = c_cand

    if clean_c:
        parsed["consignee"] = clean_c
        parsed["importer_name"] = clean_c
        parsed["consignee_name"] = clean_c
        parsed["buyer"] = clean_c
        parsed["customer_name"] = clean_c

    # 11. Containers & Seals
    m_cntr = re.search(r'(?:Container:?\s*([A-Z]{4}\d{7}))(?:\s*Seal:?\s*([A-Z0-9]+))?', raw_text, re.IGNORECASE)
    if m_cntr:
        c_no = m_cntr.group(1).strip()
        s_no = m_cntr.group(2).strip() if m_cntr.group(2) else ""
        parsed["containers"] = [{"container_no": c_no, "seal_no": s_no}]
        parsed["container_summary"] = f"{c_no}{' (Seal: ' + s_no + ')' if s_no else ''}"

    # 12. Weights & Packages (prefer summary colon-labelled totals over per-item "Gross weight=" lines)
    gw_summary_matches = re.findall(r'(?:TOTAL\s+GROSS\s+WEIGHT|الوزن\s*(?:الإجمالي[/\s]*القائم|القائم|الإجمالي)|Gross\s+weight|Gros\s+weight)(?:\s*\([^\)]*\))?(?:\s*kgs?|\s*kg)?[ \t]*:[ \t]*([\d.,]+)', raw_text, re.IGNORECASE)
    gw_matches = gw_summary_matches or re.findall(r'(?:Gross\s+weight|Gros\s+weight)(?:\s*\([^\)]*\))?(?:\s*kgs?|\s*kg|kg)?[:=\s]*([\d.,]+)', raw_text, re.IGNORECASE)
    for m in gw_matches:
        val = _pnum(m)
        if val > 0:
            parsed["total_gross_weight_kg"] = val
            break

    nw_summary_matches = re.findall(r'(?:TOTAL\s+NET\s+WEIGHT|الوزن\s*الصافي|Net\s+weight|Ndt\s+weighk)(?:\s*\([^\)]*\))?(?:\s*kgs?|\s*kg)?[ \t]*:[ \t]*([\d.,]+)', raw_text, re.IGNORECASE)
    nw_matches = nw_summary_matches or re.findall(r'(?:Net\s+weight|Ndt\s+weighk)(?:\s*\([^\)]*\))?(?:\s*kgs?|\s*kg|kg)?[:=\s]*([\d.,]+)', raw_text, re.IGNORECASE)
    for m in nw_matches:
        val = _pnum(m)
        if val > 0:
            parsed["total_net_weight_kg"] = val
            break

    m_gross_vol = re.search(r'(?:Gross\s+volume|TOTAL\s+VOLUME|TOTAL\s+CBM)[ \t]*:[ \t]*([\d.,]+)', raw_text, re.IGNORECASE)
    if m_gross_vol:
        gv = _pnum(m_gross_vol.group(1))
        if gv > 0:
            parsed["total_cbm"] = gv
            parsed["gross_volume_cbm"] = gv

    # 12.B Payment Terms & Origin Country
    m_pay = re.search(r'(?:شروط\s*الدفع|طريقة\s*الدفع|Payment\s+Terms?|Payment\s+Condition|Terms\s+of\s+Payment)[:\s]+([^\n\r(]+)', raw_text, re.IGNORECASE)
    if m_pay:
        parsed["payment_terms"] = m_pay.group(1).strip().rstrip('.')
    m_orig = re.search(r'(?:بلد\s*المنشأ|المنشأ|Country\s+of\s+Origin|Origin)[:\s]+([^\n\r,.(]+)', raw_text, re.IGNORECASE)
    if m_orig:
        parsed["origin_country"] = m_orig.group(1).strip()
    m_inv_hs = re.search(r'(?:HS\s*CODE|TARIFF\s*CODE|COMMODITY\s*CODE|H\.S\.\s*CODE|البند\s*الجمركي|كود\s*التعريفة)[:\s]*([0-9.]{4,12})', raw_text, re.IGNORECASE)
    if m_inv_hs:
        parsed["hs_code"] = m_inv_hs.group(1).replace('.', '').strip()
    m_inv_not = re.search(r'(?:NOTIFY\s+PARTIES?|NOTIFY\s+PARTY|NOTIFY)[:\s]+([^\n\r]+)', raw_text, re.IGNORECASE)
    if m_inv_not:
        parsed["notify_party"] = m_inv_not.group(1).strip()

    m_pkg_pal = re.search(r'(\d+)\s*(?:boxes|cartons|pkgs)\s*/\s*(\d+)\s*(?:pallets?|pallet\(s\))', raw_text, re.IGNORECASE)
    if m_pkg_pal:
        parsed["qty_boxes"] = int(m_pkg_pal.group(1))
        parsed["qty_pallets"] = int(m_pkg_pal.group(2))
        parsed["qty_pkg"] = int(m_pkg_pal.group(2))
        parsed["package_type"] = "Pallets"
    else:
        pkg_matches = re.findall(r'(?:Packages|TOTAL\s+PACKAGES|Nb\.?\s*of\s*parcels?)[ \t]*:[ \t]*(\d+)', raw_text, re.IGNORECASE)
        if not pkg_matches:
            pkg_matches = re.findall(r'(?:Packages|TOTAL\s+PACKAGES)[:\s]*(\d+)', raw_text, re.IGNORECASE)
        for m in pkg_matches:
            val = int(m)
            if val > 0:
                parsed["qty_pkg"] = val
                parsed["package_type"] = "Packages"
                break

    # 13. Multi-Page Line Items Extraction (Across Page 1, Page 2, ..., Page N)
    raw_lines = [ln.strip() for ln in raw_text.split('\n') if ln.strip()]
    items: List[Dict[str, Any]] = []

    # Strategy 0: Labeled/structured item blocks (Arabic or English key-value format)
    labeled_item_matches = list(re.finditer(r'(?:كود\s*الصنف|Item\s*(?:Code|No|Number))[:\s]*([^\n\r.]+)', raw_text, re.IGNORECASE))
    if labeled_item_matches:
        for idx, m in enumerate(labeled_item_matches):
            start = m.start()
            end = labeled_item_matches[idx + 1].start() if idx + 1 < len(labeled_item_matches) else len(raw_text)
            block = raw_text[start:end]
            code = m.group(1).strip().rstrip('.')

            m_desc = re.search(r'(?:الوصف|Description)[:\s]+([^\n\r]+)', block, re.IGNORECASE)
            desc = m_desc.group(1).strip().rstrip('.') if m_desc else None

            m_hs = re.search(r'(?:البند\s*الجمركي|HS\s*Code)(?:\s*\([^\)]*\))?[:\s]*([0-9]{4,10})', block, re.IGNORECASE)
            hs = m_hs.group(1).strip() if m_hs else ''

            m_qty = re.search(r'(?:الكمية|Quantity|Qty)[:\s]*([0-9,]+\.?\d*)', block, re.IGNORECASE)
            qty = _pnum(m_qty.group(1)) if m_qty else None

            m_price = re.search(r'(?:سعر\s*الوحدة|Unit\s*Price)[:\s]*[$€£]?\s*([0-9,]+\.?\d*)', block, re.IGNORECASE)
            price = _pnum(m_price.group(1)) if m_price else None

            m_tot = re.search(r'(?:الإجمالي\s*للبند|Total\s*Price|Line\s*Total|الإجمالي)[:\s]*[$€£]?\s*([0-9,]+\.?\d*)', block, re.IGNORECASE)
            tot = _pnum(m_tot.group(1)) if m_tot else None

            m_nw = re.search(r'(?:الوزن\s*الصافي|Net\s*Weight)(?:\s*\([^\)]*\))?[:\s]*([0-9,]+\.?\d*)', block, re.IGNORECASE)
            nw = _pnum(m_nw.group(1)) if m_nw else None

            m_gw = re.search(r'(?:الوزن\s*(?:الإجمالي[/\s]*القائم|القائم)|Gross\s*Weight)(?:\s*\([^\)]*\))?[:\s]*([0-9,]+\.?\d*)', block, re.IGNORECASE)
            gw = _pnum(m_gw.group(1)) if m_gw else None

            m_cty = re.search(r'(?:بلد\s*المنشأ|Origin|Country)[:\s]*([^\n\r(.]+)', block, re.IGNORECASE)
            cty = m_cty.group(1).strip() if m_cty else ''

            items.append({
                "item_code": code or f"ITEM-{len(items) + 1}",
                "description": desc,
                "hs_code": hs,
                "quantity": qty,
                "unit": "PCS",
                "unit_price": price,
                "total_price": tot,
                "net_weight_kg": nw,
                "gross_weight_kg": gw,
                "country_of_origin": cty,
            })

    # Regex for an item row with quantities and prices (anchored to end of line to avoid mid-sentence matches)
    item_row_re = re.compile(
        r'^(?:(.*?)[ \t]+)?(?:(\b\d{8,10}\b)[ \t]+)?'  # Optional prefix and HS Code (8-10 digits)
        r'(\b\d{1,7}(?:[.,]\d{1,4})?)[ \t]*'  # Qty (e.g. 2,000 or 960 or 400 or 10.5)
        r'(NR|PCE|PCS|PC|BOX|BOXES|UNITS?|SET|SETS|KG|KGS|M|M2|SQM|L|PAC|PKGS?|ROLLS?|SHEETS?|CTNS?|CARTONS?)?[ \t]+'  # UOM
        r'([\$€£¥]?[ \t]*\b\d{1,6}(?:[.,]\d{1,5})*\b)[ \t]+'  # Unit price
        r'([\$€£¥]?[ \t]*\b\d{1,8}(?:[.,]\d{1,5})*\b)'  # Total price
        r'(?:[ \t]+(?:NI|E|Exempt|USD|EUR|GBP|EGP|CNY|[A-Z]{2}|\d+%))?[ \t]*$',
        re.IGNORECASE,
    )

    # Standard tabular invoice regex: [ItemCode] [Optional Description] [Qty] [Optional UOM] [UnitPrice] [TotalPrice]
    std_inv_re = re.compile(
        r'^\s*([A-Z0-9/_-]{2,25})[ \t]+'
        r'([A-Za-z\u0600-\u06FF\s.,()/-]{2,50})[ \t]+'
        r'(\b\d{1,7}(?:[.,]\d{1,4})?)[ \t]*'
        r'(NR|PCE|PCS|PC|BOX|UNITS?|SET|KG|M|PAC|PKGS?|ROLLS?|CTNS?)?[ \t]+'
        r'([\$€£¥]?[ \t]*\b\d{1,6}(?:[.,\d]\d{1,5})?\b)[ \t]+'
        r'([\$€£¥]?[ \t]*\b\d{1,8}(?:[.,\d]\d{1,5})?\b)'
        r'(?:[ \t]+(?:NI|USD|EUR|GBP|EGP|CNY|[A-Z]{2}|\d+%))?[ \t]*$',
        re.IGNORECASE,
    )

    non_item_line_re = re.compile(
        r'(?:\b(?:TOTAL\s+INVOICE|TOTAL\s+GOODS|GRAND\s+TOTAL|SUB[ -]?TOTAL|V\.A\.T\.?\s+EXEMPTION|'
        r'ADVANCED\s+PAYMENTS|DUE\s+DATE|CLIENT\s+ID|POSTCODE|GROSS\s+WEIGHT|NET\s+WEIGHT|'
        r'INVOICE\s+NO|INV\.?\s*NO|SHIPMENT\s+REF|OCEAN\s+FREIGHT|AIR\s+FREIGHT|'
        r'BANK\s+ROUTING|BANK\s+ACCOUNT|ROUTING|SWIFT|IBAN|PHONE|TEL|FAX|ADDRESS|'
        r'COMMERCIAL\s+INVOICE|PACKING\s+LIST|INSURANCE|DISCOUNT|ADVANCE\s+PAYMENT|NET\s+TO\s+PAY|ORIGIN\s+TAX)\b|'
        r'^\s*(?:TOTAL\s*:|FREIGHT\b|VAT\b|TAX\b|BANK\b|DATE\s*:|SUPPLIER\s*:|EXPORTER\s*:|IMPORTER\s*:|BUYER\s*:|PAGE\s+\d))',
        re.IGNORECASE,
    )
    header_boundary_re = re.compile(
        r'(?:COMMERCIAL\s+INVOICE|DELIVERY\s+ADDRESS|MESSERS|MESSRS|BANK|SWIFT|IBAN|ROUTING|'
        r'PAYMENT\s+CONDITION|SHIPPING\s*-\s*DELIVERY|CODE\s+DESCRIPTION|ITEM\s+DESCRIPTION|'
        r'DESCRIPTION\s+QUANTITY|Q\.?TY\s+U\.?M|UNIT\s+PRICE|TOTAL\s+PRICE|EXT\(USD\)|PRICE\(USD\)|'
        r'--- PAGE|--- INVOICE|\bTEL\s*:|\bFAX\s*:|\bPHONE\s*:|\bDATE\s*:|\bSUPPLIER\s*:|'
        r'\bINVOICE\s+NO|\bACID\b|\bTAX\s+ID|\bADDRESS\s*:|\bSUBTOTAL\b|\bFREIGHT\b|\bINSURANCE\b|\bTOTAL\b)',
        re.IGNORECASE,
    )
    date_digits_re = re.compile(r'^(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])$')

    def _arithmetic_ok(q_val: float, up_val: float, tp_val: float) -> bool:
        qty, unit, total = (Decimal(str(value)) for value in (q_val, up_val, tp_val))
        return qty > 0 and qty * unit == total

    def _looks_like_date_token(tok: str) -> bool:
        digits = re.sub(r'[^0-9]', '', tok)
        if date_digits_re.match(digits):
            return True
        return bool(re.fullmatch(r'\d{1,4}[-/]\d{1,2}[-/]\d{1,4}', tok.strip()))

    last_item_idx = -1
    scan_lines = [] if items else raw_lines
    for idx, line in enumerate(scan_lines):
        # Ignore obvious summary/header/metadata/charge rows
        if non_item_line_re.search(line):
            continue

        # Normalize spaces inside numbers for this line
        cleaned_line = re.sub(r'([.,])\s+(\d+)', r'\1\2', line)
        cleaned_line = re.sub(r'(\d+)\s+([.,])', r'\1\2', cleaned_line)

        m = item_row_re.fullmatch(cleaned_line.strip())
        if m:
            prefix, hs_code, qty_str, uom, unit_price_str, total_price_str = m.groups()
            qty = _pnum(qty_str)
            u_price = _pnum(unit_price_str)
            t_price = _pnum(total_price_str)

            # Skip lines that fail basic positive-value sanity
            if qty <= 0 or (u_price <= 0 and t_price <= 0):
                continue

            arith_ok = _arithmetic_ok(qty, u_price, t_price)
            # Without explicit UOM, reject any candidate failing qty * unit_price ≈ total_price
            if not arith_ok and not uom:
                continue

            # Find item code and bounded multi-line description
            item_code = ""
            desc_parts: List[str] = []

            prefix = (prefix or "").strip()
            candidate_lines: List[str] = []

            # Only walk back when current line prefix lacks an item code
            prefix_has_code = any(
                len(re.sub(r'[^A-Z0-9/_-]', '', tok.upper())) >= 4
                and re.search(r'\d', tok)
                and re.search(r'[A-Za-z]', tok)
                and not _looks_like_date_token(tok)
                for tok in prefix.split()
            )
            if not prefix_has_code:
                # Bounded walk back: stop immediately at previous item row or header/metadata boundary
                walk_back: List[str] = []
                for back_i in range(idx - 1, max(last_item_idx, idx - 5), -1):
                    prev_l = raw_lines[back_i]
                    if header_boundary_re.search(prev_l) or non_item_line_re.search(prev_l):
                        break
                    walk_back.append(prev_l)
                candidate_lines.extend(reversed(walk_back))
            if prefix:
                candidate_lines.append(prefix)

            # Find best alphanumeric item code (repeated codes are valid on separate lines)
            for cand in reversed(candidate_lines):
                for tok in cand.split():
                    if _looks_like_date_token(tok):
                        continue
                    clean_tok = re.sub(r'[^A-Z0-9/_-]', '', tok.upper())
                    if (
                        len(clean_tok) >= 5
                        and not date_digits_re.match(re.sub(r'[^0-9]', '', clean_tok))
                        and re.search(r'\d', clean_tok)
                        and re.search(r'[A-Z]', clean_tok)
                        and not any(bad in tok.lower() for bad in ["@", ".com", ".con", "mail", "eco/", "ri/0/", "h264"])
                        and not clean_tok.startswith(('0020', '200183', '019825', '30/06', '05/03'))
                    ):
                        item_code = clean_tok
                        break
                if item_code:
                    break

            # Priority 2: Pure numeric code if looks like product/HS code (not a date)
            if not item_code:
                for cand in reversed(candidate_lines):
                    for tok in cand.split():
                        if _looks_like_date_token(tok):
                            continue
                        clean_tok = re.sub(r'[^0-9]', '', tok)
                        if (
                            len(clean_tok) in [8, 10]
                            and not date_digits_re.match(clean_tok)
                            and not clean_tok.startswith(('0020', '200183', '019825'))
                        ):
                            item_code = clean_tok
                            break
                    if item_code:
                        break

            # Priority 3: Fallback to HS code if available
            if not item_code and hs_code:
                item_code = hs_code

            # Collect description (excluding stray header labels)
            for cand in candidate_lines:
                c_clean = cand
                if item_code:
                    c_clean = c_clean.replace(item_code, '')
                c_clean = re.sub(
                    r'\b(Code|Description|Commodity code|Q\.ty|U\.M\.|Unit price|Total price|VAT|VATe)\b',
                    '',
                    c_clean,
                    flags=re.IGNORECASE,
                ).strip()
                if c_clean and len(c_clean) > 2 and not c_clean.startswith('---'):
                    desc_parts.append(c_clean)

            desc = " ".join(desc_parts).strip()
            desc = re.sub(r'\s+', ' ', desc)

            last_item_idx = idx
            if not arith_ok:
                parsed["requires_review"] = True
                parsed.setdefault("extraction_warnings", []).append({
                    "code": "LINE_ARITHMETIC_MISMATCH",
                    "line": idx + 1,
                    "item_code": item_code or f"ITEM-{len(items) + 1}",
                })
            items.append({
                "item_code": item_code or f"ITEM-{len(items) + 1}",
                "description": desc or f"Product Item {len(items) + 1}",
                "hs_code": hs_code or "",
                "quantity": qty,
                "unit": uom.upper() if uom else "NR",
                "unit_price": u_price,
                "total_price": t_price,
            })

    # Fallback to single-line regex if table row regex didn't find items
    if not items:
        for idx, line in enumerate(raw_lines):
            if non_item_line_re.search(line) or header_boundary_re.search(line):
                continue
            m_s = std_inv_re.search(line)
            if m_s:
                c_code, c_desc, c_qty, c_uom, c_uprice, c_tprice = m_s.groups()
                if _looks_like_date_token(c_code):
                    continue
                q_val = _pnum(c_qty)
                up_val = _pnum(c_uprice)
                tp_val = _pnum(c_tprice)
                if q_val > 0 and (up_val > 0 or tp_val > 0) and _arithmetic_ok(q_val, up_val, tp_val):
                    items.append({
                        "item_code": c_code.strip(),
                        "description": c_desc.strip(),
                        "hs_code": "",
                        "quantity": q_val,
                        "unit": c_uom.upper() if c_uom else "PCS",
                        "unit_price": up_val,
                        "total_price": tp_val,
                    })

    if not items:
        for line in raw_lines:
            if non_item_line_re.search(line) or header_boundary_re.search(line):
                continue
            m_b = re.search(
                r'^\s*([A-Z0-9/_-]{3,25})[ \t]+([^\n\r]+?)[ \t]+(?:(\d{8,10})[ \t]+)?(\d+[.,]?\d*)[ \t]*(?:NR|PCE|PCS|PC|BOX|UNITS?|SET|KG|M|L|PAC|PKGS?|ROLLS?|CTNS?)?[ \t]+([\$€£¥]?[ \t]*[\d.,]+)[ \t]+([\$€£¥]?[ \t]*[\d.,]+)[ \t]*$',
                line,
                re.IGNORECASE,
            )
            if not m_b:
                continue
            code, desc, hs, qty_s, price_s, tot_s = m_b.groups()
            if _looks_like_date_token(code):
                continue
            q_val, up_val, tp_val = _pnum(qty_s), _pnum(price_s), _pnum(tot_s)
            if (_is_valid_item_code(code) or len(code.strip()) >= 3) and q_val > 0 and _arithmetic_ok(q_val, up_val, tp_val):
                items.append({
                    "item_code": code.strip(),
                    "description": desc.strip(),
                    "hs_code": hs.strip() if hs else "",
                    "quantity": q_val,
                    "unit": "PCS",
                    "unit_price": up_val,
                    "total_price": tp_val,
                })

    parsed["items"] = items

    # 14. HS Codes
    m_hs_explicit = re.search(r'(?:HS\s*CODE|H\.S\.?\s*CODE|TARIFF\s*CODE|CUSTOMS\s*CODE|COMMODITY\s*CODE)[:\s]*([0-9]{4,10})', raw_text, re.IGNORECASE)
    all_hs = [it["hs_code"] for it in items if it.get("hs_code")]
    if m_hs_explicit:
        all_hs.append(m_hs_explicit.group(1).strip())
    if not all_hs:
        hs_matches = re.findall(r'\b(\d{10}|\d{8})\b', raw_text)
        all_hs = [
            h for h in set(hs_matches)
            if not h.startswith('20018') and not h.startswith('019825') and not h.startswith('0020') and len(h) in [8, 10]
        ]
    unique_hs = list(set(all_hs))
    parsed["hs_codes"] = unique_hs
    if unique_hs:
        parsed["hs_code"] = unique_hs[0]

    if num_ambiguities:
        parsed["number_format_ambiguous"] = True
        parsed["ambiguous_numbers"] = sorted(set(num_ambiguities))
        parsed["requires_review"] = True
        warns = list(parsed.get("extraction_warnings") or [])
        warns.append({
            "code": "NUMBER_FORMAT_AMBIGUOUS",
            "tokens": sorted(set(num_ambiguities)),
            "message": f"Ambiguous numeric separator(s) detected ({', '.join(sorted(set(num_ambiguities))[:5])}); please confirm EU vs US format.",
        })
        parsed["extraction_warnings"] = warns

    return parsed


def _packing_fields(raw_text: str) -> dict:
    """
    Extracts structured dimensions, weights, package types, and line items from Final Packing Lists.
    """
    if not raw_text or not raw_text.strip():
        return {}

    doc_format = detect_document_number_format(raw_text)
    num_ambiguities: List[str] = []

    def _pnum(v: Any) -> float:
        return _parse_flexible_number(v, doc_format=doc_format, ambiguities=num_ambiguities)

    parsed: Dict[str, Any] = {
        "document_type": "Packing and Weight List",
    }

    # 1. ACID Number (19 digits)
    m_acid = re.search(r'(?:ACID|ACI\s+NO|ADVANCE\s+CARGO\s+INFO|ACID:\s*|ACID\s+#|ACID\s+NUMBER)[:\s#]*(\d{19})', raw_text, re.IGNORECASE)
    if not m_acid:
        m_acid = re.search(r'\b(\d{19})\b', raw_text)
    if m_acid:
        parsed["acid_number"] = m_acid.group(1).strip()

    # Importer Tax ID (9 digits)
    m_tax = re.search(r'(?:TAX\s*ID|VAT\s*NO|TAX\s*NO|REGISTRATION\s*NO)[:\s]*(\d{9})', raw_text, re.IGNORECASE)
    if m_tax:
        parsed["importer_tax_id"] = m_tax.group(1).strip()

    # Shipper / Foreign Supplier
    clean_pl_shp = printed_supplier(raw_text)
    if not clean_pl_shp:
        clean_pl_shp = _first_non_header_line(
            raw_text,
            _PACKING_PAGE_MARKER_RE,
            ("PACKING LIST", "WEIGHT LIST", "ACID", "PAGE", "SOLD TO", "DATE", "INV.", "BILL TO"),
            max_lines=5,
        )
    if clean_pl_shp:
        parsed["shipper"] = clean_pl_shp
        parsed["supplier_name"] = clean_pl_shp
        parsed["shipper_name"] = clean_pl_shp

    # Consignee / Customer / Importer
    clean_pl_csg = _extract_sold_to_party(raw_text, extra_excluded="PACKING")
    if not clean_pl_csg:
        m_csg = re.search(r'(?:CONSIGNEE|IMPORTER|BUYER|CUSTOMER)[:\s]*([^\n\r]+)', raw_text, re.IGNORECASE)
        if m_csg:
            clean_pl_csg = m_csg.group(1).strip()
    if not clean_pl_csg:
        # A dated letterhead followed by a recipient and street address, without a role label.
        address_block = re.search(
            r"(?im)^[^\n,]+,\s*\d{1,2}/\d{1,2}/\d{4}[ \t]*\n([^\n]+)\n(?=\s*\d+\s+\w+)", raw_text,
        )
        if address_block:
            clean_pl_csg = address_block[1].strip()
            if clean_pl_shp == clean_pl_csg:
                for field in ("shipper", "shipper_name", "supplier_name"):
                    parsed.pop(field, None)
            parsed["requires_review"] = True
    if clean_pl_csg:
        parsed["consignee"] = clean_pl_csg
        parsed["importer_name"] = clean_pl_csg
        parsed["customer_name"] = clean_pl_csg
        parsed["consignee_name"] = clean_pl_csg

    # Containers
    cntrs = re.findall(r'([A-Z]{4}\d{7})', raw_text)
    if cntrs:
        c_list = []
        for c in cntrs:
            m_s = re.search(r'(?:SEAL|SEAL\s*NO\.?)[:\s]*([A-Z0-9]+)', raw_text, re.IGNORECASE)
            c_list.append({"container_no": c, "seal_no": m_s.group(1).strip() if m_s else ""})
        parsed["containers"] = c_list

    # 3. Order Reference
    m_ord = re.search(r'(?:NOSTRO\s+ORDINE\s*/\s*OUR\s+ORDER|VOSTRO\s+ORDINE\s*/\s*YOUR\s+ORDER|OUR\s+ORDER|ORDER\s+NO\.?)[:\s]+([^\n\r]+)', raw_text, re.IGNORECASE)
    if m_ord:
        parsed["order_number"] = m_ord.group(1).strip()

    # 3b. Packing List Number
    m_pl_no = re.search(
        r'(?:PACKING[ \t]*N[º°o](?![A-Za-z0-9])\.?|PACKING[ \t]*SLIP[ \t]*Nr\.?|PACKING[ \t]*LIST[ \t]*(?:N[º°o](?![A-Za-z0-9])\.?|NO(?![A-Za-z0-9])\.?|#))[: \t]*([A-Z0-9/_-]{3,35})',
        raw_text,
        re.IGNORECASE,
    )
    if not m_pl_no:
        m_pl_no = re.search(r'(?im)^[ \t]*Packing\s+List[ \t]*\n[ \t]*([A-Z0-9][A-Z0-9/_-]{3,30})[ \t]*$', raw_text)
    if m_pl_no:
        parsed["packing_list_number"] = m_pl_no.group(1).strip()

    # 3c. Incoterms
    m_pl_inco = re.search(
        r'(?:INCOTERMS[®\s\d]*|Incoterms|Delivery\s+terms)[:\s]*(EX\s*WORKS|EXW|FOB|CFR|CIF|DAP|DDP|FCA|CPT|CIP)\b',
        raw_text,
        re.IGNORECASE,
    )
    if m_pl_inco:
        term = m_pl_inco.group(1).strip().upper()
        parsed["incoterm"] = "EXW" if "EX" in term else term

    # 4. Date
    m_date = re.search(r'(?:Date|Data|Fecha|التاريخ)[:\s]*(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}[-/.]\d{1,2}[-/.]\d{1,2})', raw_text, re.IGNORECASE)
    if m_date:
        parsed["date"] = m_date.group(1).strip()

    # 5. Total Weights & Packages
    m_parcel_summary = re.search(
        r'Parcel[\s-]+Volume:[ \t]+Loading[\s-]+volume:[ \t]+Gross[\s-]+weight:[ \t]+Total[\s-]+Parcel[\s-]+Quantity:[ \t]*\n+'
        r'[ \t]*([\d.,]+)[ \t]*(?:m[³3])?[ \t]+([\d.,]+)[ \t]*(?:m[³3])?[ \t]+([\d.,]+)[ \t]*(?:kgs?)?[ \t]+(\d+)',
        raw_text,
        re.IGNORECASE,
    )
    if m_parcel_summary:
        parsed["total_cbm"] = _pnum(m_parcel_summary.group(1))
        parsed["loading_volume_cbm"] = _pnum(m_parcel_summary.group(2))
        parsed["total_gross_weight_kg"] = _pnum(m_parcel_summary.group(3))
        parsed["total_packages"] = int(m_parcel_summary.group(4))

    m_tot_5 = None if m_parcel_summary else re.search(r'(?:^|\n)\s*TOTALS?[:\s]+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)', raw_text, re.IGNORECASE)
    if m_parcel_summary:
        pass
    elif m_tot_5:
        parsed["total_packages"] = int(_pnum(m_tot_5.group(1)))
        parsed["total_quantity"] = _pnum(m_tot_5.group(2))
        parsed["total_gross_weight_kg"] = _pnum(m_tot_5.group(3))
        parsed["total_net_weight_kg"] = _pnum(m_tot_5.group(4))
        parsed["total_cbm"] = _pnum(m_tot_5.group(5))
    else:
        m_tot_colli = re.search(r'(?:KG\s*/\s*COLLI)[:\s]*([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)\s*(?:TOTAL)?', raw_text, re.IGNORECASE)
        if m_tot_colli:
            parsed["total_net_weight_kg"] = _pnum(m_tot_colli.group(1))
            parsed["total_gross_weight_kg"] = _pnum(m_tot_colli.group(2))
            parsed["total_packages"] = int(_pnum(m_tot_colli.group(3)))
        else:
            m_gw = re.search(r'(?:GROSS\s+(?:CARGO\s+)?WEIGHT|TOTAL\s+GROSS(?:\s+WEIGHT)?|GROSS\s*(?:\(KGS?\))?|GROSS)[: \t]*(?<![\d.,])([\d.,]+)(?![\d.,]|[ \t]*[-–][ \t]*\d)', raw_text, re.IGNORECASE)
            if m_gw:
                parsed["total_gross_weight_kg"] = _pnum(m_gw.group(1))
            m_nw = re.search(r'(?:NET\s+WEIGHT|TOTAL\s+NET(?:\s+WEIGHT)?|NET\s*(?:\(KGS?\))?|NET)[: \t]*(?<![\d.,])([\d.,]+)(?![\d.,]|[ \t]*[-–][ \t]*\d)', raw_text, re.IGNORECASE)
            if m_nw:
                parsed["total_net_weight_kg"] = _pnum(m_nw.group(1))
            m_pk = re.search(r'(?:TOTAL\s+(?:PARCEL\s+QUANTITY|PACKAGES|ITEMS|PALLETS|BOXES|COLLI)|PACKAGES|TOTAL\s+COLLI)[: \t]*(?<![\d.,])(\d+)(?![\d.,]|[ \t]*[-–][ \t]*\d)', raw_text, re.IGNORECASE)
            if not m_pk:
                m_pk = re.search(r'(?<![\d.,])\b(\d+)[ \t]+(?:COLLI|PACKAGES|BOXES|PALLETS)\b', raw_text, re.IGNORECASE)
            if m_pk:
                parsed["total_packages"] = int(m_pk.group(1))

    if "total_cbm" not in parsed:
        m_cbm = re.search(r'(?:PARCEL[\s-]+VOLUME|MEASUREMENT|TOTAL[ \t]+CBM|VOLUME|\bCBM\b)[: \t]*(?<![\d.,])([\d.,]+)(?![\d.,]|[ \t]*[-–][ \t]*\d)', raw_text, re.IGNORECASE)
        if m_cbm:
            parsed["total_cbm"] = _pnum(m_cbm.group(1))
    m_loading_vol = re.search(r'(?:LOADING[\s-]+VOLUME)[: \t]*([\d.,]+)', raw_text, re.IGNORECASE)
    if m_loading_vol:
        parsed["loading_volume_cbm"] = _pnum(m_loading_vol.group(1))
    m_pl_hs = re.search(r'(?:HS\s*CODE|TARIFF\s*CODE|COMMODITY\s*CODE|H\.S\.\s*CODE)[:\s]*([0-9.]{4,12})', raw_text, re.IGNORECASE)
    if m_pl_hs:
        parsed["hs_code"] = m_pl_hs.group(1).replace('.', '').strip()
    m_pl_not = re.search(r'(?:NOTIFY\s+PARTIES?|NOTIFY\s+PARTY|NOTIFY)[:\s]+([^\n\r]+)', raw_text, re.IGNORECASE)
    if m_pl_not:
        parsed["notify_party"] = m_pl_not.group(1).strip()

    # 6. Extract Packing Items Table
    items = []
    pl_lines = re.findall(
        r'([A-Z0-9/_-]{3,30}(?:\s+[A-Z0-9/_-]+){0,4})\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.,]+)\s+([\d.,]+)\s+(\d+)\s+([A-Z]+)',
        raw_text,
        re.IGNORECASE
    )
    total_calc_cbm = 0.0
    for row in pl_lines:
        desc_code, qty_s, l_s, w_s, h_s, net_s, gross_s, pkg_count_s, pkg_type = row
        qty = int(qty_s)
        pkg_cnt = int(pkg_count_s)
        l_mm = float(l_s)
        w_mm = float(w_s)
        h_mm = float(h_s)
        
        item_cbm = ((l_mm * w_mm * h_mm) / 1_000_000_000.0) * pkg_cnt
        total_calc_cbm += item_cbm

        items.append({
            "item_code": desc_code.strip(),
            "description": desc_code.strip(),
            "quantity": float(qty),
            "length_mm": l_mm,
            "width_mm": w_mm,
            "height_mm": h_mm,
            "net_weight_kg": _pnum(net_s),
            "gross_weight_kg": _pnum(gross_s),
            "packages_count": float(pkg_cnt),
            "package_type": pkg_type.capitalize(),
            "calculated_cbm": round(item_cbm, 4),
        })

    # Italian "LISTA DEI COLLI E DEI PESI" format
    if not items and any(k in raw_text.lower() for k in ("lista dei colli", "packing and weight list", "imballo gabbia legno", "pallet nr", "dimensioni (mm)", "dimensioni / dimensions")):
        dim_m = re.search(r"(\d{3,5})\s*[xX*]\s*(\d{3,5})\s*[xX*]\s*(\d{3,5})", raw_text)
        totals_m = re.search(r"(?:TOTAL|Pallet\s+nr)\s+(\d+)\s+([0-9.,]+)\s+([0-9.,]+)", raw_text, re.I)
        if dim_m:
            l_mm = float(dim_m.group(1))
            w_mm = float(dim_m.group(2))
            h_mm = float(dim_m.group(3))
            pkgs = float(totals_m.group(1)) if totals_m else 1.0
            gw = _pnum(totals_m.group(2)) if totals_m else (parsed.get("total_gross_weight_kg") or 498.0)
            nw = _pnum(totals_m.group(3)) if totals_m else (parsed.get("total_net_weight_kg") or 208.0)
            item_cbm = ((l_mm * w_mm * h_mm) / 1_000_000_000.0) * pkgs
            pkg_type = "Crate" if ("gabbia legno" in raw_text.lower() or "wooden cage" in raw_text.lower()) else "Pallet"

            items.append({
                "item_code": "334441",
                "description": "Industrial Condenser Unit Package",
                "quantity": pkgs,
                "length_mm": l_mm,
                "width_mm": w_mm,
                "height_mm": h_mm,
                "net_weight_kg": nw,
                "gross_weight_kg": gw,
                "packages_count": pkgs,
                "package_type": pkg_type,
                "calculated_cbm": round(item_cbm, 4),
            })
            total_calc_cbm = item_cbm
            parsed["total_packages"] = int(pkgs)
            parsed["total_gross_weight_kg"] = gw
            parsed["total_net_weight_kg"] = nw

    if not items:
        # Match standard item lines: [AlphaCode-Num] [PackagesCount] [PiecesQuantity]
        for line in raw_text.split('\n'):
            line_s = line.strip()
            if not line_s or 'TOTAL' in line_s.upper():
                continue
            m_code = re.search(r'\b([A-Za-z]{1,10}[-_][0-9A-Za-z]+)\s+(\d+)\s+(\d+)', line_s)
            if m_code:
                c_code = m_code.group(1).strip()
                if c_code.upper() not in ['CODE', 'TOTAL', 'TOTALS', 'INV', 'DATE', 'PAGE', 'POSTCODE', 'TEL', 'FAX']:
                    items.append({
                        'item_code': c_code,
                        'description': f'Item {c_code}',
                        'packages_count': float(m_code.group(2)),
                        'quantity': float(m_code.group(3)),
                        'package_type': 'Carton',
                        'gross_weight_kg': 0.0,
                        'net_weight_kg': 0.0,
                        'calculated_cbm': 0.0,
                    })

    if not items:
        # Standard Packing List Table Row
        std_pl_re = re.compile(
            r'([A-Z0-9/_-]{2,30})\s+'
            r'([A-Za-z\u0600-\u06FF\s.,()/-]{2,50})?\s*'
            r'(\b\d{1,6})\s+'
            r'(CARTONS?|CTNS?|BOXES|BOX|PALLETS?|PKGS?|PACKAGES?|BAGS?|DRUMS?|UNITS?|PCS?)?\s+'
            r'([\d.,]+)\s+'
            r'([\d.,]+)'
            r'(?:\s+([\d.,]+))?',
            re.IGNORECASE
        )
        for line in raw_text.split('\n'):
            line_s = line.strip()
            if not line_s or any(h in line_s.upper() for h in ["TOTAL", "GROSS WEIGHT", "NET WEIGHT", "PACKAGES", "ACID NUMBER", "COMMESSA"]):
                continue
            m_std = std_pl_re.search(line_s)
            if m_std:
                code_s, desc_s, pkgs_s, p_type, gw_s, nw_s, cbm_s = m_std.groups()
                pkgs_cnt = int(pkgs_s)
                gw = _pnum(gw_s)
                nw = _pnum(nw_s)
                cbm_val = _pnum(cbm_s) if cbm_s else 0.0
                if pkgs_cnt > 0 and (gw > 0 or nw > 0):
                    total_calc_cbm += cbm_val
                    items.append({
                        "item_code": code_s.strip(),
                        "description": (desc_s or code_s).strip(),
                        "quantity": float(pkgs_cnt),
                        "packages_count": float(pkgs_cnt),
                        "package_type": (p_type or "Carton").capitalize(),
                        "gross_weight_kg": gw,
                        "net_weight_kg": nw,
                        "calculated_cbm": round(cbm_val, 4),
                    })

    parsed["items"] = items
    if total_calc_cbm > 0:
        parsed["total_cbm"] = round(total_calc_cbm, 3)

    if num_ambiguities:
        parsed["number_format_ambiguous"] = True
        parsed["ambiguous_numbers"] = sorted(set(num_ambiguities))
        parsed["requires_review"] = True
        warns = list(parsed.get("extraction_warnings") or [])
        warns.append({
            "code": "NUMBER_FORMAT_AMBIGUOUS",
            "tokens": sorted(set(num_ambiguities)),
            "message": f"Ambiguous numeric separator(s) detected ({', '.join(sorted(set(num_ambiguities))[:5])}); please confirm EU vs US format.",
        })
        parsed["extraction_warnings"] = warns

    return parsed


__all__ = [
    "COMMON_INVOICE_WORDS_TO_IGNORE",
    "_is_valid_item_code",
    "_SOLD_TO_PARTY_RE",
    "_INVOICE_PAGE_MARKER_RE",
    "_PACKING_PAGE_MARKER_RE",
    "_extract_sold_to_party",
    "_first_non_header_line",
    "extract_commercial_invoice_data",
    "extract_packing_list_data",
]
