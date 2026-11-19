"""
Corporate & Legal Letter Templates for AI Formal Letter Drafting (AI-DRAFT-014)
Standard Egyptian Foreign Trade, Customs, and Banking Formulations.
"""

TEMPLATE_METADATA = [
    {
        "template_type": "demurrage_extension",
        "title_ar": "خطاب طلب مد فترة سماح غرامات التأخير للتوكيل الملاحي",
        "title_en": "Demurrage Free-Time Extension Request",
        "description_ar": "مخاطبة التوكيل الملاحي لمنح مهلة سماح إضافية قبل احتساب غرامات الأرضيات والتأخير.",
    },
    {
        "template_type": "bank_delegation",
        "title_ar": "خطاب تفويض بنكي معتمد لاستلام بوالص الشحن والمستندات الأصلية",
        "title_en": "Bank Delivery Order & Original Documents Delegation",
        "description_ar": "تفويض ممثل الشركة أو المخلص الجمركي رسمياً لدى البنك لاستلام البوالص ومستندات الإفراج.",
    },
    {
        "template_type": "bank_form4",
        "title_ar": "طلب استخراج نموذج (4) جمركي لفتح اعتماد أو سداد مستندي",
        "title_en": "Bank Form 4 Application Letter",
        "description_ar": "مخاطبة إدارة العمليات المصرفية الخارجية بالبنك لإصدار نموذج 4 لتقديمه للجمارك المصرية.",
    },
    {
        "template_type": "customs_broker_mandate",
        "title_ar": "خطاب تفويض وتوكيل مخلص جمركي رسمي مع التعهدات القانونية",
        "title_en": "Customs Broker Formal Mandate & Undertaking",
        "description_ar": "تفويض رسمي موجه لمصلحة الجمارك بالسماح للمخلص بالسير في إجراءات الكشف والمعاينة والإفراج.",
    },
    {
        "template_type": "supplier_final_originals_request",
        "title_ar": "طلب إرسال أصول المستندات النهائية والرفع على منظومة كارجو إكس",
        "title_en": "Request for Final Original Documents and CargoX Upload",
        "description_ar": "مخاطبة المورد الأجنبي رسمياً لإرسال المستندات الأصلية المعتمدة ورفعها على منظومة CargoX طبقاً لبيانات ACID.",
    },
    {
        "template_type": "inspection_request",
        "title_ar": "خطاب طلب فحص ومعاينة ما قبل الشحن وإصدار شهادة المطابقة (COC / PSI)",
        "title_en": "Pre-Shipment Inspection & COC Request Letter",
        "description_ar": "مخاطبة شركة الفحص والتفتيش المعتمدة لإجراء الفحص الظاهري وسحب العينات وإصدار شهادة المطابقة.",
    },
    {
        "template_type": "supplier_coo_request",
        "title_ar": "طلب إصدار شهادة المنشأ من المورد بناءً على مسودة البوليصة المعتمدة",
        "title_en": "Supplier Certificate of Origin (COO) Issuance Request",
        "description_ar": "مخاطبة المورد الأجنبي لإصدار شهادة المنشأ طبقاً لمسودة البوليصة المعتمدة وقبل إبحار السفينة تفادياً لإصدارها بأثر رجعي مع تضمين رقم ACID في وصف البضاعة.",
    },
]

DEMURRAGE_EXTENSION_TEMPLATE = """التاريخ: {current_date}

السادة / {recipient_name} المحترمون
(التوكيل الملاحي / إدارة متابعة الحاويات والغرامات)

تحية طيبة وبعد،،،

الموضوع: طلب مد فترة السماح (Free Time Extension) للحاويات
الشحنة الواردة بموجب بوليصة الشحن رقم: [{bl_number}]
على الباخرة: [{vessel_name}] — رحلة رقم: [{voyage_number}]
رقم القيد الجمركي المبدئي (ACID): [{acid_number}]

نحيط سيادتكم علماً بأننا شركة / {company_name}
سجل تجاري رقم: [{commercial_registry}] — بطاقة ضريبية رقم: [{tax_id}]
العنوان: {company_address}

وبالإشارة إلى الشحنة المنوه عنها بعاليه، الواردة إلى ميناء الوصول، نحيط سيادتكم علماً بأن الرسالة تخضع حالياً لإجراءات الفحص والمعاينة بمعرفة لجان الفحص الرقابي المشترك (الهيئة العامة للرقابة على الصادرات والواردات / مصلحة الجمارك المصرية)، وتقتضي هذه الإجراءات القانونية بعض الوقت الإضافي لاستخراج نتائج المطابقة النهائية وإتمام الإفراج الجمركي.

لذا، وحرصاً على استمرار التعاون المثمر بيننا وبين خطكم الملاحي الموقر، نلتمس من سيادتكم التكرم بالموافقة الكريمة على مد مهلة السماح الممنوحة للحاويات لتصبح [{extension_days}] يوماً بدون احتساب أي غرامات تأخير (Demurrage & Detention Charges)، وذلك حتى يتسنى لنا استكمال إجراءات سحب الحاويات وإعادتها فارغة للمحطة بحالة سليمة فور استلامها.

{custom_notes_section}

شاكرين لسيادتكم حسن التعاون ووافر التقدير،،،

مقدمه لسيادتكم:
شركة / {company_name}
المدير التنفيذي / مدير العمليات والاستيراد: ........................................
التوقيع: ........................................
خاتم الشركة:
"""

BANK_DELEGATION_TEMPLATE = """التاريخ: {current_date}

السيد الأستاذ / مدير عام العمليات المصرفية والتجارة الخارجية
بنك / {bank_name} — فرع / {bank_branch}

تحية طيبة وبعد،،،

الموضوع: تفويض رسمي معتمد لاستلام مستندات الشحنة رقم ACID: [{acid_number}]
بوليصة الشحن رقم: [{bl_number}] — أمر الشراء رقم: [{po_number}]

تفويض رسمي

نفيد سيادتكم نحن شركة / {company_name}
سجل تجاري رقم: [{commercial_registry}] — بطاقة ضريبية رقم: [{tax_id}]
وحساب رقم: [{bank_account_no}] طرف مصرفكم الموقر.

بأننا قد فوضنا بموجب هذا الخطاب الرسمي السيد / {delegate_name}
المخلص الجمركي / مندوب الشركة
بطاقة رقم قومي: [{delegate_national_id}] — رخصة تخليص رقم: [{broker_license}]

وذلك في الحضور أمام مصرفكم الموقر واستلام كافة المستندات الأصلية المتعلقة بالشحنة الواردة المبينة أعلاه، بما في ذلك:
1. بوليصة الشحن البحرية الأصلية (Original Bill of Lading) المظهرة أو إذن التسليم.
2. الفواتير التجارية الأصلية المعتمدة وقوائم التعبئة (Invoice & Packing List).
3. شهادات المنشأ الأصلية وأي مستندات ملحقة.
4. التوقيع نيابة عنا على دفاتر الاستلام والإشعارات البنكية اللازمة.

ويعد هذا التفويض سارياً ومسؤوليتنا التامة عن كافة ما يترتب عليه من إجراءات، دون أدنى مسؤولية على مصرفكم الموقر.

{custom_notes_section}

وتفضلوا بقبول فائق الاحترام والتقدير،،،

عن شركة / {company_name}
المفوض بالتوقيع لدى البنك: ........................................
التوقيع: ........................................
(صحة توقيع بنكي معتمد)
"""

BANK_FORM4_APPLICATION_TEMPLATE = """التاريخ: {current_date}

السيد الأستاذ / مدير إدارة تمويل التجارة الخارجية والعمليات الاستيرادية
بنك / {bank_name} — فرع / {bank_branch}

تحية طيبة وبعد،،،

الموضوع: طلب إصدار نموذج (4) جمركي لصالح مصلحة الجمارك المصرية
رقم التسجيل المسبق للشحنات (ACID): [{acid_number}]
بوليصة الشحن رقم: [{bl_number}] — أمر التوريد: [{po_number}]

نرجو من سيادتكم التكرم باتخاذ اللازم نحو إصدار نموذج (4) جمركي إلكتروني معتمد وموافاة الجمارك المصرية به عبر منظومة نافذة (Nafeza)، وذلك بخصوص الشحنة الاستيرادية الخاصة بنا طبقاً للبيانات التالية:

- الشركة المستوردة: {company_name}
- السجل التجاري: {commercial_registry}
- البطاقة الضريبية: {tax_id}
- المورد الخارجي: {supplier_name}
- القيمة الإجمالية للشحنة: {total_amount} {currency_code}
- طريقة السداد: {payment_method}
- رقم الاعتماد المستندي / التحصيل المستندي: {documentary_collection_ref}

نحيطكم علماً بأنه قد تم سداد كافة المستحقات والمصاريف والعمولات البنكية المقررة وفقاً للتعليمات والضوابط المصرفية المعمول بها لدى البنك المركزي المصري.

يرجى سرعة إرسال الإشعار الإلكتروني للإفراج الجمركي تفادياً لأي تأخير في إجراءات التخليص بالميناء.

{custom_notes_section}

شاكرين حسن وسرعة تعاونكم المعهود،،،

شركة / {company_name}
المفوض بالتوقيع: ........................................
التوقيع: ........................................
خاتم الشركة:
"""

CUSTOMS_BROKER_MANDATE_TEMPLATE = """التاريخ: {current_date}

السيد الأستاذ / مدير عام جمارك {port_of_discharge}
مصلحة الجمارك المصرية — مجمع خدمات نافذة

تحية طيبة وبعد،،،

الموضوع: تفويض وتوكيل رسمي بالسير في إجراءات التخليص الجمركي
رقم القيد الجمركي المبدئي (ACID): [{acid_number}]
بوليصة الشحن رقم: [{bl_number}] — الباخرة: [{vessel_name}]

تفويض وتعهد رسمي

تقر نحن شركة / {company_name}
المقيدة بالسجل التجاري رقم: [{commercial_registry}]
وبالبطاقة الضريبية رقم: [{tax_id}]
والمتعاملة جمركياً بالرقم الجمركي: [{importer_customs_id}]
ومقرها القانوني: {company_address}

بأننا نفوض ونوكل السيد / {broker_name}
مخلص جمركي عام — رخصة جمركية رقم: [{broker_license}]
التابع لمكتب / {broker_office_name}

وذلك في اتخاذ كافة الإجراءات الجمركية القانونية أمام مصلحة الجمارك وهيئات الفحص والرقابة على الصادرات والواردات، وفتح الشهادة الجمركية (نموذج 46)، وحضور لجان الكشف والمعاينة وسحب العينات، واستلام إذن الإفراج النهائي للشحنة الموضحة بياناتها بعاليه، وسداد الرسوم الجمركية والضرائب المقررة نيابة عنا.

كما نتعهد بصحة وسلامة كافة الفواتير والمستندات المقدمة من خلاله ومطابقتها التامة لمشمول البضاعة الفعلية الواردة بالطرود والحاويات.

{custom_notes_section}

وهذا تفويض منا بذلك لتقديمه لجهات الاختصاص،،،

المقر بما فيه:
شركة / {company_name}
رئيس مجلس الإدارة / المدير العام: ........................................
التوقيع: ........................................
خاتم الشركة:
(مصدق عليه من الغرفة التجارية أو صحة توقيع بنكي)
"""

SUPPLIER_FINAL_ORIGINALS_REQUEST_TEMPLATE = """Date: {current_date}

To: {supplier_name}
Attention: {supplier_contact_person}
Email: {supplier_email}
Country: {supplier_country}

Subject: URGENT: Request for Final Approved Original Shipping Documents & CargoX Upload
Shipment / File Reference: {import_file_code}
Purchase Order No.: {po_number}
Proforma Invoice No.: {pi_number}
Nafeza ACID Number: {acid_number}
Port of Discharge: {port_of_discharge}

Dear Valued Partner,

We are pleased to inform you that the draft shipping and commercial documents for the above-referenced shipment have been reviewed and officially APPROVED by our commercial operations team and licensed customs broker in Egypt.

To proceed with final customs clearance and avoid regulatory penalties or container demurrage charges under Egyptian Customs Law No. 207/2020, please execute the following two mandatory actions urgently:

=======================================================
1. MANDATORY CARGOX BLOCKCHAIN UPLOAD (ACID: {acid_number})
=======================================================
Please immediately upload the final electronic documents to the CargoX platform linked to ACID number [{acid_number}].
Importer CargoX / Trade Entity Details:
- Importer Legal Name: {company_name}
- Egyptian Tax ID / VAT: {tax_id}
- Commercial Registry: {commercial_registry}
- CargoX Account / Company ID: {importer_cargox_id}

=======================================================
2. PHYSICAL ORIGINAL DOCUMENTS COURIER DISPATCH
=======================================================
Please courier the stamped and signed physical original hard copies of the approved documents to our designated delivery address:
- Consignee / Delivery Address: {courier_delivery_address}
- Attention: {courier_contact_person}
- Contact Phone: {courier_phone}
- Dispatch Deadline: {dispatch_deadline}

Upon dispatch, please promptly send us the international courier tracking / AWB number (DHL / FedEx / Aramex).

=======================================================
LIST OF FINAL APPROVED DOCUMENTS REQUIRED:
=======================================================
{approved_documents_list}

=======================================================
CRITICAL COMPLIANCE NOTICE (DO NOT ALTER APPROVED DRAFTS):
=======================================================
Please note that all final original documents must strictly match the approved drafts referenced above. No alterations in prices, weights, quantities, HS codes, or descriptions are permitted. Any deviation will cause immediate customs rejection and severe regulatory holds under Egyptian customs regulations.

{custom_notes_section}
Thank you for your prompt cooperation and continued partnership.

Sincerely,
{company_name}
Import & Supply Chain Operations Department
Authorized Signatory: ........................................
Stamp & Signature:

{arabic_bilingual_section}"""


INSPECTION_REQUEST_TEMPLATE = """التاريخ: {current_date}

السادة / شركة {recipient_name} المحترمون
(إدارة الفحص والتفتيش الدولي وإصدار شهادات المطابقة — جمهورية مصر العربية)

تحية طيبة وبعد،،،

الموضوع: طلب رسمي لإجراء فحص ما قبل الشحن وإصدار شهادة المطابقة (COC / PSI)
رقم التسجيل المسبق للشحنات (ACID): [{acid_number}]
أمر التوريد رقم: [{po_number}] — الفاتورة المبدئية رقم: [{pi_number}]

بالإشارة إلى الشحنة الاستيرادية الخاصة بشركتنا:
- الشركة المستوردة: {company_name}
- السجل التجاري: [{commercial_registry}] — البطاقة الضريبية: [{tax_id}]
- الرقم الجمركي الموحد: [{importer_customs_id}]
- المورد الأجنبي / المصدر: {supplier_name}
- ميناء الوصول بجمهورية مصر العربية: {port_of_discharge}

نرجو من سيادتكم التكرم باتخاذ اللازم نحو إجراء الفحص الفني والمعاينة الظاهرية وسحب العينات اللازمة للبضاعة الجاهزة للشحن وفقاً للبيانات الموضحة أدناه، وإصدار شهادة المطابقة المعتمدة لدى الهيئة العامة للرقابة على الصادرات والواردات المصرية (GOEIC):

1. مشمول البضاعة: {goods_description}
2. القيمة التقديرية للشحنة: {total_amount} {currency_code}
3. المواصفة القياسية المعتمدة: {standard_specification}
4. موقع ومكان الفحص: {inspection_location}
5. تاريخ الفحص المقترح: {requested_inspection_date}

{custom_notes_section}

يرجى سرعة التنسيق مع ممثل المصنع / المورد لتحديد موعد الزيارة الميدانية وتزويدنا بمسودة الشهادة فور انتهاء أعمال المعاينة تفادياً لأي تأخير في مواعيد الشحن والإبحار.

شاكرين لسيادتكم حسن وسرعة تعاونكم الدائم،،،

عن شركة / {company_name}
إدارة الاستيراد والتجارة الخارجية: ........................................
التوقيع: ........................................
خاتم الشركة:
"""


