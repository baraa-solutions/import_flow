# التصميم العلاقي ذو الأربعة مستويات (`DEC-EXT-06` & `DEC-EXT-07`)

> **المرجع الأساسي:** فرع `batch/track-e-design-docs` عند `c1b03267`.
> **الأساس التخطيطي:** [`docs/plans/upcoming_technical_tasks_backlog.md`](./upcoming_technical_tasks_backlog.md#L178-L196) (البنود `13`–`16` وقرارا `DEC-EXT-06` و`DEC-EXT-07`).
> **النماذج الحالية المرجعية:** `modules/master_items/model.py`، `modules/import_files/model.py`، `modules/purchase_orders/model.py`، `modules/containers/model.py`، `modules/import_documentation/packing_list_item_variants_model.py`، `modules/production_sync/service.py:275`.
> **تحذير حاكم:** **لا يوجد تفويض بأي `migration` أو تعديل كود أو قاعدة بيانات حية بعد.** هذه الوثيقة تصميم معماري للمراجعة المالية والاعتماد الصريح من المالك والمحاسب فقط.

---

## 1. ملخص المعمارية وتنبيه تعارض الاسم مع `production_sync`

يقترح `DEC-EXT-06` و`DEC-EXT-07` الانتقال من تخزين JSON مجمّع في `import_files.invoices_data` و`packing_lists_data` إلى **أربعة مستويات علاقية مترابطة دون نسخ البنود**:

1. **المستوى 1 — المستندات والإصدارات:** هوية المستند منفصلة عن إصداراته (مصدر الملف، بصمة SHA-256، صفحة/خلية القيمة، وحالة المراجعة).
2. **المستوى 2 — الطلب والفواتير والرسوم:** `purchase_orders` / `po_line_items` ← تخصيصات كمية (`po_line_invoice_allocations`) ← `supplier_invoices` / `supplier_invoice_lines` / `supplier_invoice_charges`.
3. **المستوى 3 — التعبئة والحاويات:** `packing_lists` ← `handling_units` (بالتات/كراتين/محتوياتها) ← رابط مع `shipment_containers` القائم، مع فصل `lot_number` و`dye_lot_number`.
4. **المستوى 4 — التسليم والاستلام:** `delivery_notes` ← `delivery_note_lines` مربوطة بسطور الفاتورة/أمر الشراء/وحدات المناولة دون نسخ البيانات المالية.

> [!WARNING]
> **تعارض اسم حرج في `modules/production_sync/service.py:275`:**
> يحتوي الجدول المسموح به للمزامنة في `modules/production_sync/service.py:275` على الاسم النصي **`"supplier_documents"`** (ضمن قائمة جداول قديمة مثل `commercial_invoices`, `importing_companies`, `service_partners`, `shipments` لا تطابق جميعها أسماء `Base.metadata` الحالية).
> **الحل المقترح عند التنفيذ:**
> - **الخيار الموصى به:** تسمية الجدولين الجديدين باسم واضح لا يتصادم مع أي قائمة تراثية: **`import_supplier_documents`** و**`import_supplier_document_versions`** (أو `trade_documents` / `trade_document_versions`)، **أو** التحقق أولًا عبر لقطة حديثة من قاعدة التشغيل (`sorour_logistics.db` المعزولة) إن كان جدول `supplier_documents` موجودًا فعليًا في القاعدة قبل اعتماد الاسم، وتحديث قائمة `production_sync/service.py:275` صراحة عند التنفيذ.
> - تُستخدم الأسماء `supplier_documents` / `supplier_document_versions` في المخطط أدناه للتطابق مع نص `DEC-EXT-07` مع وسم التنبيه الصريح بوجوب الحسم قبل كتابة الـ migration.

---

## 2. المخطط العلاقي الكامل (Mermaid ERD — 4 Tiers)

```mermaid
erDiagram
    SUPPLIERS ||--o{ PURCHASE_ORDERS : issues_to
    SUPPLIERS ||--o{ SUPPLIER_DOCUMENTS : provides
    SUPPLIERS ||--o{ SUPPLIER_INVOICES : bills
    SUPPLIERS ||--o{ ITEM_SUPPLIER_CATALOG : maps_codes
    SUPPLIERS ||--o{ SUPPLIER_MATERIAL_CODES : defines_materials

    IMPORT_FILES ||--o{ PURCHASE_ORDERS : groups
    IMPORT_FILES ||--o{ SUPPLIER_DOCUMENTS : attaches
    IMPORT_FILES ||--o{ SUPPLIER_INVOICES : links_optional
    IMPORT_FILES ||--o{ PACKING_LISTS : links_optional
    IMPORT_FILES ||--o{ SHIPMENT_CONTAINERS : tracks
    IMPORT_FILES ||--o{ DELIVERY_NOTES : receives

    SUPPLIER_DOCUMENTS ||--o{ SUPPLIER_DOCUMENT_VERSIONS : versions
    SUPPLIER_DOCUMENT_VERSIONS ||--o{ SUPPLIER_INVOICES : source_of
    SUPPLIER_DOCUMENT_VERSIONS ||--o{ PACKING_LISTS : source_of
    SUPPLIER_DOCUMENT_VERSIONS ||--o{ DELIVERY_NOTES : source_of

    PURCHASE_ORDERS ||--o{ PO_LINE_ITEMS : contains
    PO_LINE_ITEMS ||--o{ PO_LINE_INVOICE_ALLOCATIONS : allocated_qty
    SUPPLIER_INVOICES ||--o{ SUPPLIER_INVOICE_LINES : has_lines
    SUPPLIER_INVOICES ||--o{ SUPPLIER_INVOICE_CHARGES : has_charges
    SUPPLIER_INVOICE_LINES ||--o{ PO_LINE_INVOICE_ALLOCATIONS : covers_po_qty

    PACKING_LISTS ||--o{ HANDLING_UNITS : contains_units
    HANDLING_UNITS ||--o{ HANDLING_UNITS : parent_pallet
    HANDLING_UNITS ||--o{ HANDLING_UNIT_CONTENTS : holds
    SUPPLIER_INVOICE_LINES ||--o{ HANDLING_UNIT_CONTENTS : packed_as
    SHIPMENT_CONTAINERS ||--o{ HANDLING_UNITS : loaded_in

    PACKING_LISTS ||--o{ PACKING_LOT_RECORDS : records_lots
    HANDLING_UNITS ||--o{ PACKING_LOT_RECORDS : "optional_evidence_only"

    DELIVERY_NOTES ||--o{ DELIVERY_NOTE_LINES : delivers
    DELIVERY_NOTE_LINES }o--|| SUPPLIER_INVOICE_LINES : references_optional
    DELIVERY_NOTE_LINES }o--|| HANDLING_UNITS : references_optional
    DELIVERY_NOTE_LINES }o--|| PO_LINE_ITEMS : references_optional

    MASTER_ITEMS ||--o{ ITEM_SUPPLIER_CATALOG : linked_skus
    ITEM_SUPPLIER_CATALOG ||--o{ SUPPLIER_CODE_ALIASES : alt_codes
    MASTER_ITEMS ||--o{ ITEM_UOM_CONVERSIONS : converts
```

---

## 3. مواصفات الجداول والقيود والفهارس

> **معايير المشروع الملتزمة في جميع الجداول:**
> - **تخزين أحادي اللغة** (أكواد `ENUM` / `ISO` إنجليزية فقط في القاعدة، بلا نصوص عربية صلبة).
> - **المبالغ المالية:** `Numeric(14, 2)` للإجماليات و`Numeric(14, 4)` لأسعار الوحدات (تجنبًا لفروق `Float`).
> - **الحذف الناعم والتدقيق:** `is_active`, `created_at`, `created_by`, `updated_at`, `updated_by`, `version`.
> - **دعم المستندات غير المرتبطة:** `import_file_id` و`po_id` كلاهما **nullable** لدعم رفع/استخلاص مستند قبل إنشاء `PO` أو ملف الاستيراد ثم ربطه لاحقًا.

### 3.1 المستوى الأول — هوية المستند وإصداراته (`DEC-EXT-07`)

#### جدول `supplier_documents` *(⚠️ تحذير الاسم مقابل `production_sync/service.py:275`)*
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `document_id` | `INTEGER` | `PK`, autoincrement |
| `document_uid` | `VARCHAR(64)` | `UNIQUE, NOT NULL` (UUID ثابت لا يتغير عبر الإصدارات) |
| `supplier_id` | `INTEGER` | `FK -> suppliers.supplier_id`, nullable (قبل التعرف/الربط) |
| `import_file_id` | `INTEGER` | `FK -> import_files.import_file_id`, nullable (دعم المستند المستقل) |
| `doc_category` | `VARCHAR(30)` | `NOT NULL`, `CHECK IN ('PROFORMA_INVOICE','COMMERCIAL_INVOICE','PACKING_LIST','DELIVERY_NOTE','COMBINED_BUNDLE','CREDIT_NOTE','DEBIT_NOTE','OTHER')` |
| `external_doc_number` | `VARCHAR(100)` | nullable, normalized uppercase trimmed |
| `current_version_id` | `INTEGER` | `FK -> supplier_document_versions.version_id`, nullable |
| `lifecycle_status` | `VARCHAR(30)` | `NOT NULL`, `CHECK IN ('DRAFT','UNDER_REVIEW','APPROVED','SUPERSEDED','CANCELLED')` |
| `is_active`, `created_*`, `updated_*`, `version` | معياري | audit + soft delete + optimistic locking |

- **الفهارس:** `idx_sup_docs_file_cat (import_file_id, doc_category)`، `idx_sup_docs_sup_num (supplier_id, external_doc_number)`.

#### جدول `supplier_document_versions`
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `version_id` | `INTEGER` | `PK`, autoincrement |
| `document_id` | `INTEGER` | `FK -> supplier_documents.document_id ON DELETE CASCADE`, `NOT NULL` |
| `version_no` | `INTEGER` | `NOT NULL` (`1, 2, 3, ...`) |
| `file_storage_path` | `VARCHAR(500)` | `NOT NULL` (مسار النسخة الأصلية غير المعدلة) |
| `file_sha256` | `CHAR(64)` | `NOT NULL`, indexed (منع إعادة رفع نفس الملف كإصدار وهمي) |
| `source_channel` | `VARCHAR(30)` | `NOT NULL`, `CHECK IN ('PDF_TEXT','PDF_SCANNED_OCR','EXCEL','IMAGE','MANUAL_ENTRY','LEGACY_BACKFILL')` |
| `mime_type` | `VARCHAR(100)` | nullable |
| `page_count` | `INTEGER` | nullable |
| `parser_name` / `parser_version` | `VARCHAR(80)` / `VARCHAR(40)` | nullable (لتتبع دقة المحلل) |
| `extraction_warnings_json` | `JSON` | nullable (تحذيرات الغموض وتباين النمط الرقمي) |
| `requires_review` | `BOOLEAN` | `NOT NULL, DEFAULT 1` |
| `extraction_provenance_json` | `JSON` | nullable — `{field_path: {source_page, cell_ref, raw_text, corrected_by, corrected_at}}` |
| `supersedes_version_id` | `INTEGER` | `FK -> supplier_document_versions.version_id`, nullable |
| `review_status` | `VARCHAR(30)` | `NOT NULL`, `CHECK IN ('EXTRACTED','NEEDS_REVIEW','VERIFIED','REJECTED')` |
| `created_at`, `created_by` | معياري | **Append-only**: لا يُعدّل محتوى إصدار سابق بعد اعتماده |

- **القيد الفريد:** `UNIQUE (document_id, version_no)`.
- **الفهارس:** `idx_sup_doc_ver_sha (file_sha256)`، `idx_sup_doc_ver_doc (document_id, version_no)`.

---

### 3.2 المستوى الثاني — الفواتير والسطور والرسوم وتخصيصات `PO`

#### جدول `supplier_invoices`
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `invoice_id` | `INTEGER` | `PK`, autoincrement |
| `document_id` | `INTEGER` | `FK -> supplier_documents.document_id`, nullable (للمنشأ قديمًا `LEGACY_HEADER_ONLY`) |
| `source_version_id` | `INTEGER` | `FK -> supplier_document_versions.version_id`, nullable |
| `supplier_id` | `INTEGER` | `FK -> suppliers.supplier_id`, `NOT NULL` (المورد المُصدر للفاتورة) |
| `beneficiary_supplier_id` | `INTEGER` | `FK -> suppliers.supplier_id`, nullable (عند التفويض لطرف ثالث — متسق مع `D21`) |
| `import_file_id` | `INTEGER` | `FK -> import_files.import_file_id`, nullable |
| `invoice_role` | `VARCHAR(25)` | `NOT NULL`, `CHECK IN ('PROFORMA','COMMERCIAL','FINAL','CREDIT_NOTE','DEBIT_NOTE')` |
| `invoice_number` | `VARCHAR(100)` | `NOT NULL` |
| `normalized_invoice_number` | `VARCHAR(100)` | `NOT NULL` (trim + upper + إزالة فراغات مكررة) |
| `revision_no` | `INTEGER` | `NOT NULL, DEFAULT 1` |
| `supersedes_invoice_id` | `INTEGER` | `FK -> supplier_invoices.invoice_id`, nullable (لحفظ التعديلات كإصدارات لا بالاستبدال الصامت) |
| `invoice_date` | `DATE` | nullable (**لا يُختلق تاريخ اليوم** عند غيابه — `TASK-EXTRACT-002 #03`) |
| `agreement_date` | `DATE` | nullable (منفصل عن `invoice_date`) |
| `currency_code` | `CHAR(3)` | `NOT NULL` (`ISO 4217` — لا قيمة افتراضية صامتة) |
| `incoterm_code` | `VARCHAR(10)` | nullable |
| `subtotal_goods_fx` | `Numeric(14, 2)` | nullable (إجمالي سطور البضاعة فقط) |
| `total_charges_fx` | `Numeric(14, 2)` | nullable (إجمالي `supplier_invoice_charges` الموجبة) |
| `total_discounts_fx` | `Numeric(14, 2)` | nullable (الخصومات التجارية/التمويلية) |
| `financing_markup_fx` | `Numeric(14, 2)` | nullable (مكافئ `financing_markup_amount` في `ImportFile`) |
| `printed_total_fx` | `Numeric(14, 2)` | nullable (الإجمالي **المطبوع** في الورقة كما هو) |
| `computed_total_fx` | `Numeric(14, 2)` | nullable (المجموع **المحسوب** من السطور + الرسوم − الخصومات) |
| `customs_total_fx` | `Numeric(14, 2)` | nullable (إن اختلفت القيمة الجمركية عن التجارية) |
| `data_completeness` | `VARCHAR(30)` | `NOT NULL`, `CHECK IN ('FULL_LINES','LEGACY_HEADER_ONLY','HEADER_DRAFT')` |
| `approval_status` | `VARCHAR(30)` | `NOT NULL`, `CHECK IN ('DRAFT','NEEDS_REVIEW','APPROVED','SUPERSEDED','CANCELLED')` |
| `approved_at` / `approved_by` | `DATETIME` / `VARCHAR(100)` | nullable |
| `acid_number_printed` | `VARCHAR(50)` | nullable (للتحقق من `SDU_ACID_CONFLICT`) |
| `is_active`, `created_*`, `updated_*`, `version` | معياري | audit + soft delete + optimistic locking |

- **القيد الفريد لمنع تكرار رقم الفاتورة للمورد (SQLite partial unique index):**
  ```sql
  CREATE UNIQUE INDEX uq_supplier_invoice_active_number
  ON supplier_invoices (supplier_id, invoice_role, normalized_invoice_number)
  WHERE is_active = 1 AND approval_status NOT IN ('SUPERSEDED', 'CANCELLED');
  ```
  > يسمح هذا القيد بوجود `PROFORMA` رقم `INV-100` و`COMMERCIAL` رقم `INV-100` منفصلين عن بعضهما، ويسمح بإصدار نسخة جديدة إذا وُسمت السابقة بـ `SUPERSEDED` أو `CANCELLED`، لكنه **يمنع تمامًا** إدخال فاتورتين تجاريتين نشطتين بنفس الرقم لنفس المورد!
- **فهرس للـ FX والدفتر:** `idx_sup_inv_ledger (supplier_id, invoice_role, approval_status, invoice_date)`.
- **قاعدة محاسبية صارمة:** **فواتير `PROFORMA` لا تدخل إطلاقًا** في دفتر المورد (`billed_fx`) أو `fob_valuation_service` كأساس `BASIS_INVOICE`.

#### جدول `supplier_invoice_lines`
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `invoice_line_id` | `INTEGER` | `PK`, autoincrement |
| `invoice_id` | `INTEGER` | `FK -> supplier_invoices.invoice_id ON DELETE CASCADE`, `NOT NULL` |
| `line_no` | `INTEGER` | `NOT NULL` (يحفظ **كل سطر أصلي** ولو تكرر الكود بنفس الكمية والسعر!) |
| `line_kind` | `VARCHAR(25)` | `NOT NULL`, `CHECK IN ('GOODS','SAMPLE','FREE_OF_CHARGE','SERVICE','PACKING_CHARGE','DISCOUNT','FINANCING')` |
| `master_item_id` | `INTEGER` | `FK -> master_items.item_id`, nullable |
| `catalog_id` | `INTEGER` | `FK -> item_supplier_catalog.catalog_id`, nullable |
| `supplier_item_code_raw` | `VARCHAR(100)` | nullable |
| `description_en` / `description_ar` | `VARCHAR(500)` | nullable |
| `hs_code` | `VARCHAR(20)` | nullable |
| `origin_country_code` | `CHAR(2)` | nullable (`ISO 3166-1 alpha-2` — مستقل عن بلد المورد) |
| `is_preferential_origin` | `BOOLEAN` | nullable (**null = غير متحقق**، لا `False` افتراضيًا) |
| `preferential_agreement_code` | `VARCHAR(50)` | nullable |
| `quantity` | `Numeric(14, 4)` | `NOT NULL` (الكمية كما في المستند) |
| `uom_code` | `VARCHAR(20)` | `NOT NULL` (الوحدة من **نفس مصدر** الكمية والسعر — `DEC-EXT-05`) |
| `unit_price_fx` | `Numeric(14, 4)` | nullable (`0.0` المطبوع ≠ `NULL` المجهول!) |
| `price_basis_uom_code` | `VARCHAR(20)` | nullable (أساس سعر الوحدة لتجنب خطأ `Carton` مع `720 PCS`) |
| `line_total_fx` | `Numeric(14, 2)` | nullable |
| `customs_unit_price_fx` | `Numeric(14, 4)` | nullable |
| `is_free_of_charge` | `BOOLEAN` | `NOT NULL, DEFAULT 0` |
| `color_label` | `VARCHAR(100)` | nullable (اختياري — **لا يُستنتج من الكود**) |
| `lot_number` | `VARCHAR(100)` | nullable (دفعة التصنيع/التشغيل) |
| `dye_lot_number` | `VARCHAR(100)` | nullable (دفعة الصباغة/اللون — منفصل عن `lot_number`) |
| `source_page` / `source_cell_ref` | `INTEGER` / `VARCHAR(40)` | nullable (تتبع مصدر السطر) |

- **القيد الفريد:** `UNIQUE (invoice_id, line_no)`. (لا نضع `UNIQUE` على `supplier_item_code_raw` حفاظًا على السطور المكررة الصحيحة!).

#### جدول `supplier_invoice_charges`
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `charge_id` | `INTEGER` | `PK`, autoincrement |
| `invoice_id` | `INTEGER` | `FK -> supplier_invoices.invoice_id ON DELETE CASCADE`, `NOT NULL` |
| `charge_type` | `VARCHAR(30)` | `NOT NULL`, `CHECK IN ('FREIGHT','INSURANCE','PACKING','HANDLING','SURCHARGE','FINANCING_FEE','DISCOUNT','OTHER')` |
| `description` | `VARCHAR(255)` | nullable |
| `amount_fx` | `Numeric(14, 2)` | `NOT NULL` (موجب للرسوم، سالب أو موثق كـ `DISCOUNT`) |
| `is_included_in_goods_value` | `BOOLEAN` | `NOT NULL, DEFAULT 0` (لدعم `D24` / فواتير `DDP` الشاملة ومنع التكرار) |
| `affects_customs_base` | `BOOLEAN` | nullable (مثل التغليف قبل النولون والتأمين — `C31`) |
| `allocation_method` | `VARCHAR(25)` | nullable (`BY_VALUE`, `BY_WEIGHT`, `BY_CBM`, `BY_QTY`, `NONE`) |
| `notes` | `TEXT` | nullable |

#### جدول `po_line_invoice_allocations` *(دعم `N:M`: فاتورة لثلاثة أوامر وأمر على شحنتين)*
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `allocation_id` | `INTEGER` | `PK`, autoincrement |
| `po_id` | `INTEGER` | `FK -> purchase_orders.po_id`, `NOT NULL` |
| `po_line_item_id` | `INTEGER` | `FK -> po_line_items.item_id`, `NOT NULL` |
| `invoice_line_id` | `INTEGER` | `FK -> supplier_invoice_lines.invoice_line_id ON DELETE CASCADE`, `NOT NULL` |
| `allocated_qty` | `Numeric(14, 4)` | `NOT NULL`, `CHECK (allocated_qty > 0)` |
| `allocated_uom_code` | `VARCHAR(20)` | `NOT NULL` |
| `conversion_factor_to_po_uom` | `Numeric(14, 6)` | `NOT NULL, DEFAULT 1.0` |
| `allocated_amount_fx` | `Numeric(14, 2)` | nullable |
| `allocation_status` | `VARCHAR(25)` | `NOT NULL`, `CHECK IN ('PROPOSED','CONFIRMED','REVERSED')` |
| `created_at`, `created_by` | معياري | audit |

- **القيد الفريد:** `UNIQUE (po_line_item_id, invoice_line_id)`.
- **قاعدة التحقق:** `SUM(allocated_qty * conversion_factor_to_po_uom)` لسطر `PO` النشط ≤ `po_line_items.quantity` (إلا بتجاوز موثق ومبرر).

---

### 3.3 المستوى الثالث — التعبئة ووحدات المناولة والحاويات والدفعات

> **تكامل مع النماذج القائمة:** لا نعيد إنشاء جدول حاويات — نربط مباشرة بـ `shipment_containers` (`modules/containers/model.py:23-99`). كما يُبقى `packing_list_items` و`packing_list_item_variants` (`modules/import_documentation/packing_list_item_variants_model.py:18-52`) كجداول توافق إلى حين ترحيل الشاشات القديمة.

#### جدول `packing_lists`
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `packing_list_id` | `INTEGER` | `PK`, autoincrement |
| `document_id` | `INTEGER` | `FK -> supplier_documents.document_id`, nullable |
| `source_version_id` | `INTEGER` | `FK -> supplier_document_versions.version_id`, nullable |
| `supplier_id` | `INTEGER` | `FK -> suppliers.supplier_id`, nullable |
| `import_file_id` | `INTEGER` | `FK -> import_files.import_file_id`, nullable |
| `invoice_id` | `INTEGER` | `FK -> supplier_invoices.invoice_id`, nullable (إن ارتبطت بفاتورة محددة) |
| `pl_number` | `VARCHAR(100)` | nullable |
| `pl_date` | `DATE` | nullable |
| `origin_variant` | `VARCHAR(30)` | `NOT NULL`, `CHECK IN ('STANDALONE','EMBEDDED_IN_FORM4','COMBINED_WITH_INVOICE','LEGACY')` |
| `declared_total_packages` | `INTEGER` | nullable (المعلن في المستند — منفصل عن المحسوب) |
| `computed_total_packages` | `INTEGER` | nullable (المحسوب من `handling_units`) |
| `declared_gross_weight_kg` | `Numeric(14, 4)` | nullable |
| `computed_gross_weight_kg` | `Numeric(14, 4)` | nullable |
| `declared_net_weight_kg` | `Numeric(14, 4)` | nullable |
| `computed_net_weight_kg` | `Numeric(14, 4)` | nullable |
| `declared_parcel_volume_cbm` | `Numeric(12, 4)` | nullable (**`C13`: حجم الطرود المعلن**) |
| `declared_loading_volume_cbm` | `Numeric(12, 4)` | nullable (**`C13`: حجم التحميل المعلن**) |
| `computed_parcel_volume_cbm` | `Numeric(12, 4)` | nullable (المحسوب من الأبعاد) |
| `is_active`, `created_*`, `updated_*`, `version` | معياري | audit + soft delete |

#### جدول `handling_units` *(هرمية بالتة ← كرتونة/طرد، مع رابط `ShipmentContainer`)*
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `handling_unit_id` | `INTEGER` | `PK`, autoincrement |
| `packing_list_id` | `INTEGER` | `FK -> packing_lists.packing_list_id ON DELETE CASCADE`, `NOT NULL` |
| `parent_unit_id` | `INTEGER` | `FK -> handling_units.handling_unit_id`, nullable (مثال: كرتونة داخل بالتة) |
| `container_id` | `INTEGER` | `FK -> shipment_containers.container_id`, nullable (**دعم صنف موزّع على حاويتين**) |
| `unit_type` | `VARCHAR(25)` | `NOT NULL`, `CHECK IN ('PALLET','CARTON','CRATE','BUNDLE','DRUM','LOOSE_PIECE','OTHER')` |
| `unit_mark_no` | `VARCHAR(100)` | nullable (مثل `PLT-01`, `CTN 1-20`) |
| `length_cm` / `width_cm` / `height_cm` | `Numeric(10, 2)` | nullable |
| `gross_weight_kg` / `net_weight_kg` | `Numeric(14, 4)` | nullable (**لا يُوزّع وزن إجمالي على الوحدات بلا دليل!**) |
| `parcel_volume_cbm` | `Numeric(12, 4)` | nullable |
| `is_stackable` | `BOOLEAN` | nullable |

#### جدول `handling_unit_contents`
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `content_id` | `INTEGER` | `PK`, autoincrement |
| `handling_unit_id` | `INTEGER` | `FK -> handling_units.handling_unit_id ON DELETE CASCADE`, `NOT NULL` |
| `invoice_line_id` | `INTEGER` | `FK -> supplier_invoice_lines.invoice_line_id`, nullable |
| `po_line_item_id` | `INTEGER` | `FK -> po_line_items.item_id`, nullable |
| `master_item_id` | `INTEGER` | `FK -> master_items.item_id`, nullable |
| `quantity` | `Numeric(14, 4)` | `NOT NULL` |
| `uom_code` | `VARCHAR(20)` | `NOT NULL` |
| `color_label` | `VARCHAR(100)` | nullable (اختياري — لا يُسند قسرًا لأول بند عند الغموض) |
| `item_net_weight_kg` | `Numeric(14, 4)` | nullable |

#### جدول `packing_lot_records` *(فصل `lot_number` و`dye_lot_number` + ربط بالتة **بدليل فقط**)*
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `lot_record_id` | `INTEGER` | `PK`, autoincrement |
| `packing_list_id` | `INTEGER` | `FK -> packing_lists.packing_list_id ON DELETE CASCADE`, `NOT NULL` |
| `invoice_line_id` | `INTEGER` | `FK -> supplier_invoice_lines.invoice_line_id`, nullable |
| `handling_unit_id` | `INTEGER` | `FK -> handling_units.handling_unit_id`, **nullable** (**يجب تركه `NULL` عند غياب دليل توزيع الدفعة على بالتة محددة!**) |
| `lot_number` | `VARCHAR(100)` | nullable |
| `dye_lot_number` | `VARCHAR(100)` | nullable |
| `color_label` | `VARCHAR(100)` | nullable |
| `quantity` | `Numeric(14, 4)` | nullable |
| `uom_code` | `VARCHAR(20)` | nullable |
| `linkage_evidence_type` | `VARCHAR(30)` | `NOT NULL`, `CHECK IN ('EXPLICIT_DOCUMENT_REF','BARCODE_SCAN','WAREHOUSE_VERIFY','UNLINKED_NO_EVIDENCE')` |
| `evidence_ref` | `VARCHAR(255)` | nullable (رقم الصفحة/الخلية/المحضر المثبت للربط) |

- **قيد `CHECK` حاسم:**
  ```sql
  CHECK (
    (handling_unit_id IS NULL AND linkage_evidence_type = 'UNLINKED_NO_EVIDENCE')
    OR (handling_unit_id IS NOT NULL AND linkage_evidence_type <> 'UNLINKED_NO_EVIDENCE')
  )
  ```
  > يمنع على مستوى قاعدة البيانات اختلاق توزيع 3 دفعات على بالتات بدون دليل صريح (معيار `TASK-EXTRACT-002`: *«وثلاث دفعات بلا دليل على توزيعها على البالتات»*).

---

### 3.4 المستوى الرابع — إشعارات التسليم (`delivery_notes` & `delivery_note_lines`)

#### جدول `delivery_notes`
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `delivery_note_id` | `INTEGER` | `PK`, autoincrement |
| `document_id` | `INTEGER` | `FK -> supplier_documents.document_id`, nullable |
| `source_version_id` | `INTEGER` | `FK -> supplier_document_versions.version_id`, nullable |
| `supplier_id` | `INTEGER` | `FK -> suppliers.supplier_id`, nullable |
| `import_file_id` | `INTEGER` | `FK -> import_files.import_file_id`, nullable |
| `dn_number` | `VARCHAR(100)` | `NOT NULL` |
| `dn_date` | `DATE` | nullable |
| `received_at_location` | `VARCHAR(150)` | nullable |
| `status` | `VARCHAR(25)` | `NOT NULL`, `CHECK IN ('DRAFT','VERIFIED','RECEIVED','DISCREPANCY','CANCELLED')` |
| `is_active`, `created_*`, `updated_*`, `version` | معياري | audit + soft delete |

#### جدول `delivery_note_lines`
| العمود | النوع | القيود / الملاحظات |
|---|---|---|
| `dn_line_id` | `INTEGER` | `PK`, autoincrement |
| `delivery_note_id` | `INTEGER` | `FK -> delivery_notes.delivery_note_id ON DELETE CASCADE`, `NOT NULL` |
| `line_no` | `INTEGER` | `NOT NULL` |
| `invoice_line_id` | `INTEGER` | `FK -> supplier_invoice_lines.invoice_line_id`, nullable |
| `po_line_item_id` | `INTEGER` | `FK -> po_line_items.item_id`, nullable |
| `handling_unit_id` | `INTEGER` | `FK -> handling_units.handling_unit_id`, nullable |
| `delivered_qty` | `Numeric(14, 4)` | `NOT NULL` |
| `uom_code` | `VARCHAR(20)` | `NOT NULL` |
| `lot_number` / `dye_lot_number` | `VARCHAR(100)` | nullable |
| `notes` | `TEXT` | nullable |

- **القيد الفريد:** `UNIQUE (delivery_note_id, line_no)`.

---

### 3.5 تطوير `ItemSupplierCatalog` و`supplier_material_codes` وتحويلات الوحدات

#### الوضع الحالي عند `c1b03267`
- في `modules/master_items/model.py:92-144`: لا يوجد **أي قيد `UNIQUE`** على `(supplier_id, supplier_item_code)`، بل فهرس عادي فقط على `supplier_item_code` (`line 115`).
- وفي `modules/master_items/service.py:463-505` (`sync_po_items`): تبدأ المطابقة بالبحث العالمي `MasterItemRepository.get_by_code(db, raw_code)` ثم تربط/تحدّث `ItemSupplierCatalog` بـ `(item_id, supplier_id)` وتستبدل `last_confirmed_price` مباشرةً حتى لو التبس الكود أو تغيرت المواصفة أو تعددت الموديلات لنفس الكود!

#### التحديثات المقترحة (`DEC-EXT-06` + `TASK-EXTRACT-002 #08 & #15`)
1. **تعديل `item_supplier_catalog`:**
   - إضافة عمود `normalized_supplier_item_code VARCHAR(100)` (trim + upper + إزالة الرموز الفاصلة الاختيارية وفق سياسة تطبيع موثقة).
   - إضافة `default_uom_code VARCHAR(20)` و`price_basis_uom_code VARCHAR(20)` (لتفادي خلط أسعار `PCS` بأسعار `CTN` أو `SQM`).
   - إضافة `spec_variant_key VARCHAR(100)` (nullable — لدعم مواصفات متعددة تحت موديل واحد).
   - إضافة `egs_code VARCHAR(64)` (nullable — **معلّق على قرار المحاسب أدناه**).
   - **القيد الفريد الجزئي الجديد:**
     ```sql
     CREATE UNIQUE INDEX uq_item_supplier_catalog_norm_code
     ON item_supplier_catalog (supplier_id, normalized_supplier_item_code)
     WHERE is_active = 1 AND normalized_supplier_item_code IS NOT NULL;
     ```
     > قبل إنشاء هذا الفهرس في أي migration مستقبلي يجب تشغيل فحص غير إتلافي للبحث عن أي صفوف مكررة لنفس `(supplier_id, normalized_supplier_item_code)` وحسمها يدويًا دون دمج صامت.
2. **جدول `supplier_code_aliases` (أكواد بديلة وأدوارها):**
   - `alias_id (PK)`, `catalog_id (FK -> item_supplier_catalog)`, `supplier_id (FK)`, `alias_code`, `normalized_alias_code`, `code_role CHECK IN ('ORDER_CODE','INVOICE_CODE','PACKING_CODE','FACTORY_REF','LEGACY_CODE','EAN_GTIN')`, `is_active`.
   - `UNIQUE (supplier_id, code_role, normalized_alias_code) WHERE is_active = 1`.
3. **جدول `supplier_material_codes`:**
   - `material_code_id (PK)`, `supplier_id (FK -> suppliers.supplier_id)`, `material_code`, `normalized_material_code`, `material_name_en`, `material_name_ar`, `color_code (nullable)`, `finish_notes (nullable)`, `is_active`.
   - `UNIQUE (supplier_id, normalized_material_code) WHERE is_active = 1`.
   - **قاعدة صارمة:** يُربط `material_code` بسطر الفاتورة/المواصفة كمرجع مستقل؛ **لا يُستنتج اللون من الكود** ولا يُدمج مع كود الصنف.
4. **جدول `item_uom_conversions`:**
   - `conversion_id (PK)`, `master_item_id (FK -> master_items.item_id, nullable)`, `supplier_id (FK, nullable)`, `from_uom_code VARCHAR(20)`, `to_uom_code VARCHAR(20)`, `factor Numeric(14, 6) CHECK (factor > 0)`, `source_note VARCHAR(255)`, `is_verified BOOLEAN DEFAULT 0`, `effective_from DATE`.
   - مثال مدعوم: `1 CTN = 10 PCS`، `1 BOX = 2.40 SQM`. **يُمنع التحويل التلقائي بين الوحدات إذا غاب عامل تحويل `is_verified = 1`.**

#### سؤال مفتوح للمحاسب (مطلوب حسمه قبل الـ migration): مستوى كود `EGS`
> **السؤال:** في منظومة الفاتورة الإلكترونية المصرية (مصلحة الضرائب)، على أي مستوى يُربط كود **`EGS`**؟
> - **الخيار 1:** على مستوى `master_items` (الصنف القياسي العام) — مناسب إذا كان كل لون/مقاس لا يُفصل ضريبيًا.
> - **الخيار 2:** على مستوى المواصفة/المورد (`item_supplier_catalog` / `variant`) — مناسب إذا كانت مصلحة الضرائب تُلزم بكود `EGS` مختلف لكل مواصفة أو موديل/مصنّع.
> - **الخيار 3:** ربط افتراضي على `master_items` مع إمكانية `override` صريح على مستوى `item_supplier_catalog`. *(الموصى به تقنيًا بانتظار تأكيد المحاسب الضريبي)*.

---

## 4. خطة الانتقال والتراجع من `ImportFile.invoices_data` (`DEC-EXT-07`)

### 4.1 مبدأ مصدر الحقيقة الواحد
| المرحلة | مصدر الكتابة الأساسي | وضع `ImportFile.invoices_data` | وضع `fob_valuation_service` و`ledger_service` |
|---|---|---|---|
| **الحالة الراهنة (`c1b03267`)** | عدة مسارات متفرقة (`import_file_form_submitter`, `smart_document_upload`, `clone/split`) | JSON حي غير مقيد | يقرأ `invoices_data` ويقرأ `invoice_date` (بينما الاستخراج يكتب `"date"`!) |
| **المرحلة التمهيدية (قبل migration)** | إيقاف الكتابة غير المنسقة وتوحيد مفتاح `invoice_date` | JSON مؤقت متفق عليه | توحيد القراءة (`inv.get("invoice_date") or inv.get("date")`) مع وسم تحذير |
| **بعد اعتماد الـ migration** | **`supplier_invoices` + `supplier_invoice_lines` + `supplier_invoice_charges` فقط** | **للقراءة الانتقالية فقط (Read-Only Projection)** — يُحدّث آليًا من الجداول الجديدة إن احتاجته شاشة قديمة، ويُحظر تعديله المباشر | يقرأ من `supplier_invoices` المعتمدة (`invoice_role IN ('COMMERCIAL','FINAL','CREDIT_NOTE','DEBIT_NOTE')` و`approval_status='APPROVED'`) فقط؛ **ولا يُدخل `PROFORMA` أبدًا** |

### 4.2 قواعد ترحيل البيانات القديمة بدون اختلاق (`LEGACY_HEADER_ONLY`)
1. **عدم الاختلاق:** إذا وُجد صف داخل `import_files.invoices_data` بلا سطور بنود حقيقية (`items` فارغة أو غير موثوقة)، يُرحّل كرأس فقط بوسم `data_completeness = 'LEGACY_HEADER_ONLY'` و`source_channel = 'LEGACY_BACKFILL'`، **دون توليد سطور وهمية** (`supplier_invoice_lines`).
2. **عدم الدمج الصامت:** لا يُجمع محتوى `po_packing_reconciliation_sessions` مع `invoices_data` تلقائيًا (وفق `V14`). بل يُولَّد تقرير مصالحة يعرض الفروق لكل ملف لمراجعة المحاسب.
3. **فصل `PROFORMA` عن التجارية:** الصفوف التي تحمل علامة مبدئية أو يطابق رقمها `pi_number` دون تأكيد كونها فاتورة تجارية تُوسم `invoice_role = 'PROFORMA'` (خارج دفتر المورد) وتُرفع للمراجعة اليدوية إن وُجدت عليها مدفوعات.
4. **معالجة التكرار:** عند تكرار `(supplier_id, invoice_role, normalized_invoice_number)` في البيانات القديمة، يُوقَف الترحيل الآلي لهذا الملف ويُدرج في قائمة الحجر للمراجعة اليدوية قبل تفعيل الفهرس الفريد الجزئي.

### 4.3 عقد توافق `date` / `invoice_date` مع إصلاح FX (`f03ea95a`)
- **الخلل القائم عند `c1b03267`:**
  - `modules/smart_document_upload/service.py:863` يكتب `"date": data.invoice_date`.
  - `modules/financial_settlement/fob_valuation_service.py:545,580,608` يقرأ `inv.get("invoice_date")` فقط → فيتجاهل `"date"`!
  - بينما عند الانتقال إلى `supplier_invoices` يصبح العمود الرسمي الوحيد هو `invoice_date DATE NULL` (منفصل تمامًا عن `agreement_date`).
- **قاعدة التوافق والاختبار:**
  1. في القراءة الانتقالية من `invoices_data`: يُفحص تعارض `date` و`invoice_date`؛ عند وجود القيمتين واختلافهما يُرفض التقييم بوضع `NEEDS_REVIEW` بدل الاختيار الصامت؛ وعند وجود `date` فقط يُحوَّل إلى `invoice_date` في الترحيل مع تسجيل `legacy_date_key_used = true`.
  2. عند غياب التاريخ تمامًا: يبقى `invoice_date = NULL` ويُطبّق مبدأ `fx-fail-closed` (لا يُختلق تاريخ اليوم لسحب سعر الصرف!).

### 4.4 خطة التراجع (Rollback Plan)
- **تراجع المخطط (قبل التحويل النهائي للقراءة):**
  - بما أن الجداول الجديدة تُضاف **إضافية بالكامل (Additive-only)** دون حذف أو إتلاف `import_files.invoices_data` أو `packing_list_items` أو `packing_list_item_variants`:
  - في حال أي خلل، يمكن إرجاع `feature flag` القراءة إلى `invoices_data` ثم تشغيل `alembic downgrade -1` (فقط بعد التحقق من وجود نسخة احتياطية مستقلة ومجرّبة من القاعدة).
- **تراجع البيانات (Data Backfill):**
  - يحمل كل صف مرحَّل `source_channel = 'LEGACY_BACKFILL'`، مما يسمح بعزله أو عكسه دون المساس بأي صفوف أُنشئت حديثًا.
- **شرط لا رجعة عنه:** بمجرد تفعيل الكتابة الحصرية على `supplier_invoices` وتعطيل الكتابة المباشرة على `invoices_data` لعدة أيام تشغيلية، لا يُنفّذ `downgrade` إلا بعد تصدير لقطة مطابقة وإقرار المالك المالي.

---

## 5. الأثر المالي وقائمة ما قبل الترحيل (Pre-Migration Checklist)

### الأثر المالي المتوقع (قبل اعتماد أي migration)
- **دفتر المورد (`supplier_ledger_entries`):** بعد التحول إلى `supplier_invoices` المعتمدة فقط، ستنخفض أرصدة `billed_fx` للملفات التي تسلّلت إليها فواتير `PROFORMA` (كما في مثال `V14`: من `22,000` إلى `12,000`)، وستظهر مديونية حقيقية للملفات المعتمدة التي كانت فارغة في `invoices_data` (من `0` إلى `12,000`).
- **تكلفة الوصول (`CLO-02`) والموازنة:** ثبات خط أساس `PO` (`10,000`) منفصلًا عن الفاتورة النهائية المعتمدة (`12,000`) يمنع تشويه انحرافات الموازنة ويُظهر الفرق الحقيقي (`+2,000`).
- **سعر الصرف (`FX`):** تصحيح فجوة `date`/`invoice_date` قد يغيّر قيمة `fob_total_egp` لبعض الملفات التاريخية إن استُخدم تاريخ بديل بدل تاريخ الفاتورة الحقيقي — لذا يُشترط تشغيل مقارنة «قبل/بعد» على لقطة معزولة دون الكتابة على القاعدة الحية.

### قائمة فحص ما قبل الترحيل (NO MIGRATION AUTHORIZED YET)
- [ ] **اعتماد المالك الصريح** لقراري `D13` و`D21` و`DEC-EXT-06` و`DEC-EXT-07`.
- [ ] **حسم المحاسب الضريبي** لمستوى ربط كود `EGS` (`master_items` أم `item_supplier_catalog` أم الاثنان مع `override`).
- [ ] **حسم تسمية الجدول** مقابل `"supplier_documents"` في `modules/production_sync/service.py:275` بعد فحص لقطة حديثة من قاعدة التشغيل.
- [ ] **فحص غير إتلافي (Dry-Run)** على لقطة معزولة لـ:
  - [ ] حصر كل الصفوف في `item_supplier_catalog` المكررة على `(supplier_id, normalized_supplier_item_code)`.
  - [ ] تصنيف كل صفوف `import_files.invoices_data` إلى: `FULL_LINES`، `LEGACY_HEADER_ONLY`، `PROFORMA_SUSPECT`، `DUPLICATE_SUSPECT`، `DATE_KEY_CONFLICT`.
  - [ ] قياس أثر `FX` قبل/بعد على عينة الملفات التاريخية التي تملك `"date"` دون `"invoice_date"`.
- [ ] **بيانات اختبار مصطنعة 100%** (وفق `upcoming_technical_tasks_backlog.md:184`):
  - [ ] فاتورة واحدة تغطي **ثلاثة أوامر شراء**.
  - [ ] أمر شراء واحد موزّع على **شحنتين جزئيتين**.
  - [ ] صنف واحد موزّع على **حاويتين (`ShipmentContainer`)**.
  - [ ] طرد مستقل لكل قطعة + تعدد وحدات (`PCS`/`CTN`/`SQM`).
  - [ ] **ثلاث دفعات (`lot_number`/`dye_lot_number`) بلا دليل** على توزيعها على البالتات (التحقق من بقاء `handling_unit_id IS NULL` و`UNLINKED_NO_EVIDENCE`).
- [ ] **خطة نسخ احتياطي واسترجاع** مجربة ومستقلة عن القاعدة الحية قبل أي خطوة تشغيلية.
- [ ] **توحيد رأس Alembic واحد** وتأكيد الترتيب المتفق عليه في خارطة الطريق (`production_roadmap_2026_12_23.md:67`): الاستخراج ← التعريفة ← وكلاء الشحن ← المشاريع.
