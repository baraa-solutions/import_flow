"""
modules/formal_letters/coo_request_template.py
Formal Letter & Email Template for Proactive Supplier Certificate of Origin (COO) Request.
Asks foreign suppliers to issue the COO based on the approved Draft B/L prior to vessel departure,
without retrospective effect, and including the 19-digit Egyptian ACID number in the goods description.
"""
from __future__ import annotations

import urllib.parse
from datetime import date
from typing import Any, Dict, Optional


TEMPLATE_META = {
    "template_type": "supplier_coo_request",
    "title_ar": "طلب إصدار شهادة المنشأ من المورد بناءً على مسودة البوليصة المعتمدة",
    "title_en": "Supplier Certificate of Origin (COO) Issuance Request",
    "description_ar": (
        "مخاطبة المورد الأجنبي لإصدار شهادة المنشأ طبقاً لمسودة البوليصة المعتمدة "
        "وقبل إبحار السفينة تفادياً لإصدارها بأثر رجعي، مع تضمين رقم ACID في وصف البضاعة."
    ),
}

SUPPLIER_COO_REQUEST_TEMPLATE = """Date: {current_date}

To: {supplier_name}
Attention: {supplier_contact} (Export Operations & Shipping Documentation Dept.)
Email: {supplier_email}

Subject: URGENT: Request for Certificate of Origin (COO) Issuance based on Approved Draft B/L [{draft_bl_number}] — ACID: [{acid_number}]

Dear Valued Partner / Export Documentation Team,

We are pleased to inform you that the Draft Bill of Lading (Draft B/L No. [{draft_bl_number}]) for our upcoming import shipment has been officially REVIEWED and APPROVED by our supply chain operations team and licensed customs clearance office in Egypt.

To ensure seamless customs clearance at destination port ({port_of_discharge}) and strict compliance with Egyptian Customs Law No. 207/2020, please proceed immediately with the issuance of the official Certificate of Origin (COO) based on the approved draft B/L details below, adhering strictly to the following critical instructions:

=======================================================
1. CRITICAL TIMING — ISSUE BEFORE VESSEL SAILS (NO RETROSPECTIVE ISSUANCE)
=======================================================
- The Certificate of Origin must be issued by the competent issuing authority / Chamber of Commerce (e.g. CCPIT) strictly PRIOR to the actual departure / sailing date (ETD: {etd_date}).
- Under Egyptian Customs regulations, certificates of origin must be issued timely upon draft B/L approval. DO NOT wait until post-sailing, and ensure the certificate is issued without any "ISSUED RETROSPECTIVELY" stamp or notation whenever possible.

=======================================================
2. MANDATORY INCLUSION OF 19-DIGIT ACID NUMBER IN GOODS DESCRIPTION
=======================================================
- Under Egyptian Ministry of Finance regulations (Nafeza Advance Cargo Information system), the 19-digit ACID number [{acid_number}] MUST be clearly and legibly printed inside the GOODS DESCRIPTION field (Box 7 / Box 8) of the Certificate of Origin.
- Failure to state the ACID number in the Certificate of Origin description will result in customs clearance delays and documentation rejection.

=======================================================
3. APPROVED DRAFT B/L & SHIPMENT SPECIFICATIONS
=======================================================
- Bill of Lading (B/L) Draft No.: {draft_bl_number}
- Shipper / Foreign Exporter: {shipper_name}
- Consignee / Egyptian Importer: {consignee_name}
- Importer Tax ID / VAT: {importer_tax_id}
- Advance Cargo Information Number (ACID): {acid_number}
- Commercial Invoice No. & Date: {invoice_number_and_date}
- Shipment Invoice Value: {invoice_amount}
- Purchase Order / PI Ref: {po_and_pi_numbers}
- Description of Goods: {goods_description}
- Harmonized Tariff (HS) Code: {hs_code}
- Package Quantity & Type: {packages_count_and_type}
- Total Gross Weight: {gross_weight_kg}
- Total Net Weight: {net_weight_kg}
- Volume / Measurement: {measurement_cbm}
- Ocean Vessel & Voyage: {vessel_and_voyage}
- Port of Loading (POL): {port_of_loading}
- Port of Discharge (POD): {port_of_discharge}
- Estimated Time of Departure (ETD): {etd_date}

=======================================================
4. ADVANCE DIGITAL COPY & CARGOX SUBMISSION
=======================================================
- As soon as the Certificate of Origin is issued, please email a high-resolution color scanned copy (PDF) to our operations team for initial verification.
- Once verified, the document must be included in your final CargoX document envelope linked to ACID [{acid_number}].

{custom_notes_section}

Thank you for your prompt attention to this matter and your continued cooperation.

Sincerely,
{importer_company_name}
Supply Chain & Foreign Procurement Operations
Contact: Import Documentation Dept.

{arabic_bilingual_section}"""


ARABIC_BILINGUAL_SUBSECTION = """=======================================================
--- النسخة العربية للسجلات والتوثيق الداخلي والمراجعة الجمركية ---
=======================================================
التاريخ: {current_date}

السادة / {supplier_name} المحترمون
(إدارة التصدير والتوثيق التجاري)

تحية طيبة وبعد،،،

الموضوع: طلب إصدار شهادة المنشأ الرسمية للشحنة بناءً على مسودة بوليصة الشحن المعتمدة
ملف الاستيراد: {import_file_code} | رقم مسودة البوليصة: {draft_bl_number}
رقم القيد الجمركي المبدئي (ACID): {acid_number} | ميناء الشحن: {port_of_loading} ➔ ميناء الوصول: {port_of_discharge}
الباخرة / الرحلة: {vessel_and_voyage} | تاريخ الإبحار المتوقع (ETD): {etd_date}

بالإشارة إلى اعتماد مسودة بوليصة الشحن (Draft B/L) الخاصة بالشحنة الموضحة بعاليه من قِبل إدارة العمليات والمكتب المعتمد للتخليص الجمركي بمصر، يرجى التكرم بسرعة استخراج شهادة المنشأ الرسمية (Certificate of Origin) المعتمدة من الغرفة التجارية المختصة وفقاً لبيانات مسودة البوليصة المعتمدة المرفقة، مع الالتزام التام بالتعليمات الإلزامية التالية:

1. الالتزام بإصدار شهادة المنشأ قبل تاريخ إبحار السفينة (ETD) دون أي تأشير بأثر رجعي (Without Retrospective Effect)، استناداً إلى بيانات مسودة البوليصة المعتمدة لتفادي أي ملاحظات جمركية بمصر.
2. تدوين رقم التسجيل المسبق للشحنات (ACID) المكون من 19 رقماً بشكل صريح وواضح داخل خانة وصف البضاعة (Goods Description) بشهادة المنشأ طبقاً لقانون الجمارك رقم 207 لسنة 2020 والقرارات الوزارية المنظمة لمنظومة نافذة.
3. مطابقة بيانات المصدر، والمستورد، والأوزان الإجمالية، وعدد الطرود، وبنود التعريفة الجمركية (HS Code) مع الفاتورة المعتمدة ومسودة البوليصة.
4. إرسال صورة ملونة عالية الجودة من الشهادة فور صدورها للمراجعة، تمهيداً لرفعها على منصة كارجو إكس (CargoX).

{arabic_custom_notes}

وتفضلوا بقبول فائق الاحترام والتقدير،،،
شركة / {importer_company_name}
إدارة الاستيراد والتجارة الخارجية"""


def render_supplier_coo_request(
    data: Dict[str, Any],
    include_arabic_copy: bool = True,
    custom_notes: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Renders the formal letter requesting Certificate of Origin from foreign supplier.
    Gracefully handles missing or blank fields (including ACID).
    Returns dict with letter_body, email_subject, email_body, and mailto_link.
    """
    today_str = data.get("current_date") or date.today().strftime("%Y-%m-%d")

    # Safe defaults to prevent any KeyError or string formatting crashes
    raw_acid = data.get("acid_number")
    acid_str = str(raw_acid).strip() if raw_acid and str(raw_acid).strip() else "[ACID PENDING / NOT APPLICABLE]"
    acid_ar_str = str(raw_acid).strip() if raw_acid and str(raw_acid).strip() else "[رقم ACID قيد الاستخراج / غير متوفر]"

    draft_bl = data.get("draft_bl_number") or "DRAFT-BL"
    supplier_name = data.get("supplier_name") or "Foreign Exporter"
    supplier_email = data.get("supplier_email") or "export@supplier.com"
    supplier_contact = data.get("supplier_contact") or "Export Documentation Manager"
    importer_name = data.get("importer_company_name") or data.get("consignee_name") or "SCAS FOR CONSTRUCTION AND FINISHING"
    importer_tax_id = data.get("importer_tax_id") or "Egyptian Tax Authority Registered"
    import_file_code = data.get("import_file_code") or f"FILE-{data.get('import_file_id', '')}"
    shipper_name = data.get("shipper_name") or supplier_name
    consignee_name = data.get("consignee_name") or importer_name

    invoice_no = data.get("invoice_number") or data.get("invoice_numbers") or "Draft Commercial Invoice"
    invoice_date = data.get("invoice_date") or ""
    inv_no_date = f"{invoice_no} ({invoice_date})" if invoice_date else str(invoice_no)

    inv_amount = data.get("invoice_amount") or data.get("total_amount") or "As per Commercial Invoice"
    po_pi = data.get("po_and_pi_numbers") or f"PO: {data.get('po_number', 'N/A')} / PI: {data.get('pi_number', 'N/A')}"
    goods_desc = data.get("goods_description") or "Imported Goods as per Approved Commercial Invoice"
    hs_code = data.get("hs_code") or "As per Tariff Classification"
    packages = data.get("packages_count_and_type") or data.get("packages_count") or "Standard Export Packing"
    gross_wt = data.get("gross_weight_kg") or "As per Packing List"
    net_wt = data.get("net_weight_kg") or "As per Packing List"
    cbm = data.get("measurement_cbm") or "Standard CBM"

    vessel = data.get("vessel_name") or "Ocean Vessel"
    voyage = data.get("voyage_number") or ""
    vessel_voyage = f"{vessel} / Voyage {voyage}" if voyage else str(vessel)

    pol = data.get("port_of_loading") or "Port of Origin"
    pod = data.get("port_of_discharge") or "Alexandria / El Dekheila Port, Egypt"
    etd = data.get("etd_date") or data.get("etd") or "Prior to Departure"

    notes_en = f"Special Instructions / Notes:\n{custom_notes}" if custom_notes else ""
    notes_ar = f"ملاحظات وتعليمات خاصة:\n{custom_notes}" if custom_notes else ""

    if include_arabic_copy:
        ar_section = ARABIC_BILINGUAL_SUBSECTION.format(
            current_date=today_str,
            supplier_name=supplier_name,
            import_file_code=import_file_code,
            draft_bl_number=draft_bl,
            acid_number=acid_ar_str,
            port_of_loading=pol,
            port_of_discharge=pod,
            vessel_and_voyage=vessel_voyage,
            etd_date=etd,
            importer_company_name=importer_name,
            arabic_custom_notes=notes_ar,
        )
    else:
        ar_section = ""

    body = SUPPLIER_COO_REQUEST_TEMPLATE.format(
        current_date=today_str,
        supplier_name=supplier_name,
        supplier_contact=supplier_contact,
        supplier_email=supplier_email,
        draft_bl_number=draft_bl,
        acid_number=acid_str,
        port_of_discharge=pod,
        etd_date=etd,
        shipper_name=shipper_name,
        consignee_name=consignee_name,
        importer_tax_id=importer_tax_id,
        invoice_number_and_date=inv_no_date,
        invoice_amount=inv_amount,
        po_and_pi_numbers=po_pi,
        goods_description=goods_desc,
        hs_code=hs_code,
        packages_count_and_type=packages,
        gross_weight_kg=gross_wt,
        net_weight_kg=net_wt,
        measurement_cbm=cbm,
        vessel_and_voyage=vessel_voyage,
        port_of_loading=pol,
        custom_notes_section=notes_en,
        importer_company_name=importer_name,
        arabic_bilingual_section=ar_section,
    )

    subject = f"URGENT: Request for Certificate of Origin (COO) Issuance - Approved Draft B/L [{draft_bl}] - ACID: [{acid_str}]"
    
    # Mailto link encoding
    mailto_params = {
        "subject": subject,
        "body": body,
    }
    encoded_query = urllib.parse.urlencode(mailto_params, quote_via=urllib.parse.quote)
    mailto_link = f"mailto:{supplier_email}?{encoded_query}"

    return {
        "template_type": TEMPLATE_META["template_type"],
        "title_ar": TEMPLATE_META["title_ar"],
        "title_en": TEMPLATE_META["title_en"],
        "letter_body": body,
        "email_subject": subject,
        "email_body": body,
        "mailto_link": mailto_link,
        "recipient_email": supplier_email,
        "acid_number": acid_str,
        "draft_bl_number": draft_bl,
    }
