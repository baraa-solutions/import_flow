"""
COO Certificate Extractor
Extracts Certificate of Origin fields from COO / EUR.1 PDFs.
"""

from __future__ import annotations

from typing import Any, Dict, List

from modules.smart_document_upload.extractors.base_extractor import BaseExtractor


import re


class COOCertificateExtractor(BaseExtractor):
    """
    Enhanced Certificate of Origin Extractor.
    Extracts structured fields from EUR.1 Movement Certificates, China CCPIT, and Standard COO documents
    by delegating cleanly to dedicated modular parsers.
    """

    def required_fields(self) -> List[str]:
        return ["certificate_number", "origin_country"]

    def extract(self, raw_text: str, spatial_boxes: dict) -> Dict[str, Any]:
        raw = (raw_text or "").replace('\r', '\n')
        # Clean markdown tokens (**bold**, # headers, etc.) for robust regex matching
        clean_text = re.sub(r'[*#_`]', '', raw)
        text = clean_text

        is_china = bool(re.search(r'PEOPLE\'?S\s+REPUBLIC\s+OF\s+CHINA|CCPIT|ECOCCPIT|CHINA\s+COUNCIL|26C\d{6}/\d+', text, re.I))
        is_eur1 = bool(re.search(r'MOVEMENT\s*CERTIFICATE|EUR\.?1|PREFERENTIAL\s*TRADE\s*BETWEEN|REVISED\s*RULES|VILNIAUS|MUITIN', text, re.I))

        if is_china and not is_eur1:
            from modules.import_documentation.ai_document_parser import extract_coo_china_ccpit_text
            china_data = extract_coo_china_ccpit_text(text)
            gw_str = f"{china_data.get('gross_weight_kg')} KGS" if china_data.get('gross_weight_kg') else None
            china_origin = china_data.get("origin_country") or china_data.get("country_of_origin")
            if not china_origin and re.search(r"\b(?:CHINA|PEOPLE'?S\s+REPUBLIC\s+OF\s+CHINA)\b", text, re.I):
                china_origin = "China"
            result = {
                "certificate_number": china_data.get("certificate_number"),
                "issue_date": china_data.get("issue_date"),
                "origin_country": china_origin,
                "country_of_origin": china_origin,
                "destination_country": china_data.get("destination_country"),
                "exporter_name": china_data.get("exporter_name"),
                "exporter_reg_id": china_data.get("exporter_reg_id"),
                "consignee_name": china_data.get("importer_name"),
                "importer_name": china_data.get("importer_name"),
                "product_description": china_data.get("product_description"),
                "goods_description": china_data.get("product_description"),
                "hs_code": china_data.get("hs_code"),
                "acid_number": china_data.get("acid_number"),
                "gross_weight": gw_str,
                "invoice_number": china_data.get("invoice_number"),
                "invoice_date": china_data.get("invoice_date"),
                "remarks": None,
            }
            self.detect_non_preferential_origin(raw, result)
            return result
        elif is_eur1:
            from modules.import_documentation.ai_document_parser import extract_eur1_certificate_text
            eur1_data = extract_eur1_certificate_text(text)
            hs_str = ", ".join(eur1_data.get("hs_codes", [])) if eur1_data.get("hs_codes") else ""
            gw_str = f"{eur1_data.get('gross_weight_kg')}KG" if eur1_data.get('gross_weight_kg') else None
            eur1_origin = eur1_data.get("origin_country") or eur1_data.get("country_of_origin")
            result = {
                "certificate_number": eur1_data.get("certificate_number"),
                "issue_date": eur1_data.get("endorsement_date") or eur1_data.get("issue_date"),
                "origin_country": eur1_origin,
                "country_of_origin": eur1_data.get("country_of_origin") or eur1_data.get("origin_country"),
                "destination_country": eur1_data.get("destination_country"),
                "exporter_name": eur1_data.get("exporter_name"),
                "exporter_reg_id": eur1_data.get("exporter_reg_id"),
                "consignee_name": eur1_data.get("importer_name"),
                "importer_name": eur1_data.get("importer_name"),
                "product_description": eur1_data.get("goods_description"),
                "goods_description": eur1_data.get("goods_description"),
                "hs_code": hs_str,
                "acid_number": eur1_data.get("acid_number"),
                "gross_weight": gw_str,
                "invoice_number": eur1_data.get("invoice_number"),
                "remarks": eur1_data.get("remarks"),
            }
            self.detect_non_preferential_origin(raw, result)
            return result
        else:
            from modules.import_documentation.ai_document_parser import extract_standard_coo_text
            std_data = extract_standard_coo_text(text)
            std_origin = std_data.get("country_of_origin")
            if std_origin == "Standard":
                std_origin = None
            result = {
                "certificate_number": std_data.get("certificate_number"),
                "issue_date": std_data.get("issue_date"),
                "origin_country": std_origin,
                "country_of_origin": std_origin,
                "destination_country": std_data.get("destination_country"),
                "exporter_name": std_data.get("exporter_name"),
                "exporter_reg_id": std_data.get("exporter_reg_id"),
                "consignee_name": std_data.get("importer_name"),
                "importer_name": std_data.get("importer_name"),
                "product_description": std_data.get("product_description"),
                "goods_description": std_data.get("product_description"),
                "hs_code": std_data.get("hs_code"),
                "acid_number": std_data.get("acid_number"),
                "gross_weight": std_data.get("gross_weight"),
                "invoice_number": std_data.get("invoice_number"),
                "remarks": None,
            }
            self.detect_non_preferential_origin(raw, result)
            return result


class InspectionCertificateExtractor(BaseExtractor):
    """Extracts Inspection Certificate / Quality Certificate (VoC / COC) fields."""

    def required_fields(self) -> List[str]:
        return ["certificate_number", "inspection_agency", "importer_name", "exporter_name"]

    def extract(self, raw_text: str, spatial_boxes: dict) -> Dict[str, Any]:
        text = raw_text or ""
        text_clean = re.sub(r'[\u0600-\u06FF\ufe70-\ufeff]', '', text)

        # 1. Inspection Agency (no hardcoded default)
        agency = None
        if re.search(r'T[UÜ]V\s*RHEINLAND|TUV', text, re.I):
            agency = "TÜV Rheinland"
        elif "COTECNA" in text.upper():
            agency = "COTECNA"
        elif "SGS" in text.upper():
            agency = "SGS"
        elif "INTERTEK" in text.upper():
            agency = "Intertek"
        elif "BUREAU VERITAS" in text.upper():
            agency = "Bureau Veritas"

        # 2. Certificate Number (no placeholder default)
        cert_no = None
        m_deg = re.search(r'\b(DEG-\d{6}|[A-Z]{2,4}-\d{5,8})\b', text)
        if m_deg:
            cert_no = m_deg.group(1)
        else:
            m_coc = re.search(r'CoC\s*No\.?\s*[:\s]*([A-Za-z0-9\-_/\s]+?)(?=\n|Issuance|Date|$)', text_clean, re.I)
            if m_coc:
                c_val = m_coc.group(1).strip()
                cert_no = c_val if c_val and not re.search(r'Issuance', c_val, re.I) else None
            else:
                cert_no = self.find_first([
                    r"(?:Certificate\s+(?:No\.?|Number|#)|Cert\.?\s*No\.?|Report\s+No\.?)[:\s]*([A-Z0-9/\-]{4,30})",
                ], text)

        # 3. Importer Extraction (multiline & label safe, no hardcoded company names)
        importer = None
        m_imp = re.search(r'(?:Importer|المستورد)[:\s]+(.*?)(?=\b(?:Exporter|المصدر|Address|العنوان|Producer|المنتج)\b)', text, re.DOTALL | re.I)
        if m_imp:
            raw_imp = m_imp.group(1).strip()
            clean_imp = re.sub(r'[\u0600-\u06FF\ufe70-\ufeff]', ' ', raw_imp)
            clean_imp = re.sub(r'\s+', ' ', clean_imp).strip()
            if len(clean_imp) >= 3:
                importer = clean_imp
        if not importer:
            m_imp2 = re.search(r'Importer[^\n]*\s*([A-Z0-9\s,\.\-&]{4,60}\s+(?:BRANDS|TRADING|CONSTRUCTION|IMPORT|COMPANY|GROUP|ENTERPRISE|ASSOCIATES)[^\n]*)', text_clean, re.I)
            importer = m_imp2.group(1).strip() if m_imp2 else None

        # 4. Exporter & Producer Extraction (multiline & label safe, no hardcoded company names)
        exporter = None
        m_exp = re.search(r'(?:Exporter|المصدر)[:\s]+(.*?)(?=\b(?:Producer|المنتج|Address|العنوان|Place|الفحص)\b)', text, re.DOTALL | re.I)
        if m_exp:
            raw_exp = m_exp.group(1).strip()
            clean_exp = re.sub(r'[\u0600-\u06FF\ufe70-\ufeff]', ' ', raw_exp)
            clean_exp = re.sub(r'\s+', ' ', clean_exp).strip()
            if len(clean_exp) >= 3:
                exporter = clean_exp
        if not exporter:
            m_exp2 = re.search(r'Exporter[^\n]*\s*([A-Z0-9\s,\.\-&]{4,60}\s+(?:SPA|S\.P\.A\.|INTERNATIONAL|UAB|GMBH|LTD|CORP|COMPANY|LLC)[^\n]*)', text_clean, re.I)
            exporter = m_exp2.group(1).strip() if m_exp2 else None

        producer = exporter
        m_prod = re.search(r'(?:Producer|المنتج)[:\s]+(.*?)(?=\b(?:Address|العنوان|Place|الفحص|Invoice)\b)', text, re.DOTALL | re.I)
        if m_prod:
            raw_prod = m_prod.group(1).strip()
            clean_prod = re.sub(r'[\u0600-\u06FF\ufe70-\ufeff]', ' ', raw_prod)
            clean_prod = re.sub(r'\s+', ' ', clean_prod).strip()
            if len(clean_prod) >= 3:
                producer = clean_prod

        # 5. Invoices (supports multiple invoices)
        invs = re.findall(r'\b(IT-DN26-\d{6}|IN\d{5,8}|INV-[A-Z0-9\-]+|YH\d{6,10}-\d+)\b', text)
        invs = list(dict.fromkeys(invs))
        if not invs:
            m_com = re.search(r'Commercial\s*Invoice\s*No\.?\s*[:\s]*([A-Z0-9\-_]+)', text, re.I)
            if m_com:
                invs = [m_com.group(1).strip()]
        inv_str = ", ".join(invs) if invs else (self.find_first([r"(?:Invoice\s+No\.?|Invoice\s+#)[:\s]*([A-Z0-9/\-]{4,25})"], text) or "")

        # 6. ACID Number
        acid_no = None
        m_acid = re.search(r'(?:ACI\s*CODE|ACID\s*Number|ACID|التسجيل\s*المسبق)[:\s\-_]*([0-9]{19})', text, re.I)
        if not m_acid:
            m_acid = re.search(r'\b([0-9]{19})\b', text)
        if m_acid:
            acid_no = m_acid.group(1).strip()

        # 7. Standards Tested
        standards = []
        for s in re.findall(r'(EN\s*[\d\.\-]+(?::\s*\d{4})?|ES\s*[\d\.\-]+(?:/\s*\d{4})?|ES\s*\d{3,4}(?:-\d+/\d{4})?)', text, re.I):
            if s not in standards and len(s) > 4:
                standards.append(s)

        spec_str = ", ".join(standards[:4]) if standards else None

        # 8. Origin & Port (no hardcoded defaults)
        origin_country = "Italy" if "ITALY" in text.upper() else ("Lithuania" if "LITHUANIA" in text.upper() else ("China" if "CHINA" in text.upper() else None))
        port_of_entry = "Alexandria" if "ALEXANDRIA" in text.upper() else ("Damietta" if "DAMIETTA" in text.upper() else ("Sokhna" if "SOKHNA" in text.upper() else None))

        # 9. Inspection Date & Place
        insp_date = self.find_first([
            r"(?:Date\s+of\s+Inspection|Inspection\s+Date|الفحص\s+تاريخ)[:\s]+(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
        ], text)
        insp_place = origin_country

        cert_result = self.find_first([
            r"(?:Result|Conclusion|Status)[:\s]+(CONFORMING[^\n]{0,40}|NON[-\s]?CONFORMING[^\n]{0,40}|PASSED|FAILED|REJECTED)",
        ], text)

        return {
            "certificate_number": cert_no,
            "inspection_agency": agency,
            "regulatory_authority": "General Organization for Export and Import Control (GOEIC)" if "GOEIC" in text.upper() else None,
            "importer_name": importer,
            "exporter_name": exporter,
            "producer_name": producer,
            "invoice_number": inv_str,
            "invoices_list": invs,
            "acid_number": acid_no,
            "country_of_origin": origin_country,
            "origin_country": origin_country,
            "port_of_entry": port_of_entry,
            "inspection_date": insp_date,
            "place_of_inspection": insp_place,
            "standards": standards,
            "standard_specification": spec_str,
            "product_description": spec_str,
            "result": cert_result,
            "remarks": None,
        }


class FinancialDocumentExtractor(BaseExtractor):
    """Extracts Financial Invoice / Payment document fields."""

    def required_fields(self) -> List[str]:
        return ["invoice_number", "amount", "currency"]

    def extract(self, raw_text: str, spatial_boxes: dict) -> Dict[str, Any]:
        text = raw_text or ""
        return {
            "invoice_number": self.find_first([
                r"(?:Invoice\s+(?:No\.?|#|Number))[:\s]*([A-Z0-9/\-]{3,25})",
            ], text),
            "invoice_date": self.find_first([
                r"(?:Invoice\s+Date|Date)[:\s]+(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
            ], text),
            "supplier_name": self.find_first([
                r"(?:Supplier|Vendor|From|Beneficiary)[:\s]+([A-Za-z0-9\s&,.'-]{3,80}?)(?:\n|,|\|)",
            ], text),
            "amount": self.find_float([
                r"(?:Total\s+Amount|Grand\s+Total|Amount\s+Due|Total)[:\s]+(?:USD|EUR|EGP|GBP)?\s*([0-9,]+\.?\d*)",
            ], text),
            "currency": self.normalize_currency(text),
            "payment_terms": self.find_first([
                r"(?:Payment\s+Terms?)[:\s]+([^\n]{3,60})",
                r"\b(Net\s+\d+|T/T|L/C|CAD|Advance)\b",
            ], text),
            "bank_name": self.find_first([
                r"(?:Bank\s+Name|Bank)[:\s]+([A-Za-z0-9\s&,.'-]{3,60}?)(?:\n|,|\|)",
            ], text),
            "swift_code": self.find_first([
                r"(?:SWIFT|BIC)[:\s]*([A-Z]{4}[A-Z]{2}[A-Z0-9]{2}(?:[A-Z0-9]{3})?)",
            ], text),
            "iban": self.find_first([
                r"(?:IBAN)[:\s]*([A-Z]{2}[0-9]{2}[A-Z0-9]{4,34})",
            ], text),
            "due_date": self.find_first([
                r"(?:Due\s+Date|Payment\s+Due)[:\s]+(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
            ], text),
        }
