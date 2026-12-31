// Templates of the backend system messages (docs/system_message_codes.json) in Arabic.
// Keep in sync with the contract: test/system_message_catalog_parity_test.dart checks every
// code, part and param. Placeholders are `{param}`; formatting is done by SystemMessageRenderer.

// ignore_for_file: lines_longer_than_80_chars

const Map<String, Map<String, String>> systemMessageCatalogAr = {
  'AIR_AIRLINE_NOT_FOUND': {
    'note': 'شركة الطيران / الناقل رقم {provider_id} غير موجود أو غير مفعل.',
  },
  'AIR_AIRPORT_NOT_FOUND': {
    'note': 'المطار رقم {location_id} غير موجود أو غير مفعل.',
  },
  'AIR_AWB_CHECK_DIGIT_INVALID': {
    'note': 'رقم التحقق في بوليصة الشحن الجوي \'{awb_number}\' غير صحيح (الخانة الأخيرة يجب أن تساوي باقي قسمة الرقم التسلسلي على 7).',
  },
  'AIR_AWB_DUPLICATE': {
    'note': 'البوليصة الجوية {awb_number} مسجلة بالفعل في السجل {air_record_code}.',
  },
  'AIR_AWB_FORMAT_INVALID': {
    'note': 'رقم بوليصة الشحن الجوي \'{awb_number}\' يجب أن يتكون من 11 رقماً (3 أرقام كود الناقل + 8 أرقام).',
  },
  'AIR_DATES_INVALID': {
    'note': 'تاريخ الوصول ({arrival_date}) لا يمكن أن يسبق تاريخ الرحلة ({flight_date}).',
  },
  'AIR_IMPORT_FILE_NOT_FOUND': {
    'note': 'ملف الاستيراد رقم {import_file_id} غير موجود.',
  },
  'AIR_LOCATION_NOT_AIRPORT': {
    'note': 'الموقع \'{location_name}\' ليس مطاراً.',
  },
  'AIR_MODE_INVALID': {
    'note': 'نمط الشحن \'{shipment_mode}\' غير صالح للبوليصة الجوية: استخدم جوي (AIR) أو بريد سريع (COURIER).',
  },
  'AIR_RECORD_NOT_FOUND': {
    'note': 'سجل البوليصة الجوية رقم {air_record_id} غير موجود.',
  },
  'AIR_REVIEW_ALREADY_DECIDED': {
    'note': 'تم اتخاذ قرار نهائي في هذه المراجعة بالفعل ({status}).',
  },
  'AIR_REVIEW_BLOCKING_MISMATCH': {
    'note': 'لا يمكن اعتماد مسودة البوليصة الجوية مع وجود {open_discrepancies_count} اختلاف جوهري.',
  },
  'AIR_REVIEW_FIELD_MISMATCH': {
    'note': 'الحقل {field} في المسودة \'{draft_value}\' بينما سجل الشحنة \'{system_value}\'.',
  },
  'AIR_REVIEW_FIELD_MISSING': {
    'note': 'الحقل {field} غير موجود في مسودة البوليصة الجوية.',
  },
  'AIR_REVIEW_NOT_FOUND': {
    'note': 'جلسة مراجعة البوليصة الجوية رقم {awb_review_id} غير موجودة.',
  },
  'AIR_REVIEW_SOD_VIOLATION': {
    'note': 'مخالفة فصل المهام: لا يمكن لمنشئ جلسة مراجعة بوليصة الشحن الجوي اعتمادها أو البت فيها.',
  },
  'AIR_REVIEW_WEIGHT_OUT_OF_TOLERANCE': {
    'note': 'الحقل {field} في المسودة {draft_value} كجم يختلف عن سجل الشحنة {system_value} كجم بأكثر من {tolerance_pct}%.',
  },
  'AIR_SAME_AIRPORTS': {
    'note': 'مطار القيام ومطار الوصول لا يمكن أن يكونا نفس المطار.',
  },
  'AIR_SUB_MODE_INVALID': {
    'note': 'النمط الفرعي \'{shipment_sub_mode}\' لا يتبع نمط الشحن {shipment_mode}.',
  },
  'ACID_TAX_ID_MISMATCH': {
    'note': 'الـ 9 أرقام الأولى من رقم ACID لا تطابق الرقم الضريبي للمستورد المصري',
  },
  'ALERT_ACID_EXPIRY_RADAR': {
    'title': 'أرقام ACID تقترب من انتهاء الصلاحية',
    'body': 'يوجد عدد {count} رقم ACID ستنتهي صلاحيتها خلال 7 أيام أو أقل ({acid_numbers}). يرجى سرعة استكمال الإجراءات الجمركية.',
  },
  'ALERT_BACKUP_OVERDUE': {
    'title': 'نسخة احتياطية متأخرة أو مفقودة',
    'body': 'مر {hours} ساعة منذ آخر نسخة احتياطية صالحة (>26h). يرجى مراجعة مسار النسخ الاحتياطية وتشغيل سكربت النسخ فوراً.',
  },
  'ALERT_DB_HEALTH_DEGRADED': {
    'title': 'فحص صحة قاعدة البيانات غير سليم',
    'body': 'تقرير الفحص العميق أظهر حالة غير سليمة ({verdict_enum_db_health_verdict}). المشاكل المرصودة: {issues}.',
  },
  'ALERT_DEMURRAGE_RISK': {
    'title': 'خطر غرامات أرضيات وتأخير حاويات',
    'body': 'يوجد عدد {count} حاوية قاربت فترة سماحها المجانية على النفاد (<48h) أو مستحقة للغرامة ({container_numbers}).',
  },
  'ALERT_DISK_CRITICAL': {
    'title': 'مساحة التخزين حرجة للغاية',
    'body': 'المساحة المتبقية على القرص أقل من 2 جيجابايت ({free_gb} GB). خطر تعطل قاعدة البيانات!',
  },
  'ALERT_DISK_LOW': {
    'title': 'انخفاض مساحة التخزين',
    'body': 'المساحة المتبقية على القرص أقل من 5 جيجابايت ({free_gb} GB). يرجى تفريغ الملفات المؤقتة واللوجز.',
  },
  'ALERT_DISPATCHED': {
    'title': '[{severity_enum_alert_severity}] {alert_title}',
    'body': '{alert_message} (الإجراء: راجع تبويب {target_tab})',
  },
  'ALERT_OFFSITE_BACKUP_OVERDUE': {
    'title': 'النسخ الاحتياطي السحابي الخارجي متأخر',
    'body': 'مر {hours} ساعة دون مزامنة نسخة احتياطية جديدة في مجلد Google Drive (>26h). يرجى التحقق من برنامج المزامنة.',
  },
  'ALERT_SLOW_QUERY_SPIKE': {
    'title': 'ارتفاع غير طبيعي في الاستعلامات البطيئة',
    'body': 'تم تسجيل {count} استعلام بطيء (>150ms). يرجى فحص شاشة المراقبة.',
  },
  'ALERT_STUCK_SHIPMENTS': {
    'title': 'شحنات معلقة بلا تقدم',
    'body': 'يوجد عدد {count} ملف استيراد معلق في نفس المرحلة دون تحديث لأكثر من 10 أيام ({import_file_codes}).',
  },

  'CC_BROKER_AUTHORIZED': {
    'title': 'تم تفويض المخلص الجمركي إلكترونياً — {broker_name}',
    'body': 'تم اعتماد وتفويض المخلص الجمركي ({broker_name}) للشحنة ({import_file_code}) برقم تفويض ({delegation_no}). الملف جاهز لسداد إذن التسليم والبدء في الإقرار الجمركي 46 ك.م.',
    'note': 'تم تعيين وتفويض المخلص الجمركي ({broker_name}) برقم تفويض ({delegation_no}). انتقال الملف إلى مرحلة إقرار 46 ك.م.',
  },
  'CC_CLEARANCE_INVOICE_RECORDED': {
    'title': 'تسجيل فاتورة تخليص ومصاريف موانئ (CL-05)',
    'body': 'تم تسجيل فاتورة {expense_category_enum_clearance_expense_category} برقم ({invoice_number}) بمبلغ {net_amount} ج.م للمقدم {provider_name} للشحنة {import_file_code}.',
  },
  'CC_DECLARATION_46_REGISTERED': {
    'title': 'تم قيد الإقرار الجمركي 46 ك.م — {import_file_code}',
    'body': 'تم قيد وتثبيت الإقرار الجمركي 46 ك.م برقم ({declaration_no}) على ({channel_enum_customs_channel}) للشحنة ({import_file_code}) بمكتب جمارك ({customs_office}). الملف قيد الكشف والمعاينة وسحب العينات (CL-01).',
    'note': 'تم قيد وتثبيت الإقرار الجمركي 46 ك.م برقم ({declaration_no}) على ({channel_enum_customs_channel}). انتقال الشحنة إلى الكشف والمعاينة وسحب العينات.',
  },
  'CC_DELIVERY_ORDER_PAID': {
    'title': 'تم سداد إذن التسليم واستلام D/O — {import_file_code}',
    'body': 'تم تسجيل سداد مصاريف التوكيل الملاحي ({shipping_agent_name}) واستلام إذن التسليم ({do_number}) للشحنة ({import_file_code}). تنتهي الصلاحية في ({expiry_date}). الملف جاهز لقيد نموذج 46 ك.م.',
    'note': 'تم سداد مصاريف التوكيل الملاحي واستلام إذن التسليم ({do_number}). جاهز لقيد 46 ك.م.',
  },
  'CC_DUTIES_ASSESSED': {
    'title': 'تم احتساب الرسوم والضرائب الجمركية — {import_file_code}',
    'body': 'تم تثمين واعتماد المطالبة الجمركية رقم ({claim_no}) للشحنة ({import_file_code}) بإجمالي مستحق ({total_amount} ج.م). جاهز للسداد عبر منظومة سداد (CL-03).',
    'note': 'تم احتساب الرسوم والضرائب الجمركية بمطالبة نافذة #{claim_no} بإجمالي ({total_amount} ج.م). جاهز للسداد عبر سداد.',
  },
  'CC_DUTIES_PAID': {
    'title': 'تم سداد الرسوم الجمركية — {import_file_code}',
    'body': 'تم تأكيد سداد الرسوم الجمركية للشحنة ({import_file_code}) بمبلغ ({paid_amount} ج.م) عبر منظومة سداد ({sadad_no}) وإيصال #{receipt_no}. جاهز لصدور أمر الإفراج الجمركي الأخضر (CL-04).',
    'note': 'تم سداد الرسوم الجمركية بنجاح برقم سداد {sadad_no} وإيصال {receipt_no}. بانتظار صدور إذن الإفراج النهائي.',
  },
  'CC_DUTIES_PAID_BANK': {
    'note': 'تم سداد الرسوم الجمركية برقم إيصال ({receipt_no}) لدى {bank_enum_duty_bank}. بانتظار صدور إذن الإفراج النهائي.',
  },
  'CC_INSPECTION_RECORDED': {
    'title': 'تم تسجيل الكشف والمعاينة وسحب العينات — {import_file_code}',
    'body': 'تم تسجيل محضر الكشف والمعاينة الميدانية للشحنة ({import_file_code}) بنتيجة ({inspection_result_enum_inspection_result}) في ({inspection_yard_enum_inspection_yard}). محضر سحب العينات: ({sampling_record_no}). جاهز لاحتساب الرسوم النهائية (CL-02).',
    'note': 'تم إنجاز الكشف والمعاينة بنتيجة ({inspection_result_enum_inspection_result}). محضر سحب العينات: ({sampling_record_no}). انتقال الشحنة لاحتساب الرسوم الجمركية.',
  },
  'CC_RECORD_OPENED': {
    'note': 'تم فتح سجل التخليص الجمركي ({clearance_code}) وانتقال الملف إلى مرحلة قيد ومطابقة الإقرار الجمركي 46.',
  },
  'CC_RELEASE_ISSUED': {
    'title': 'صدور إذن الإفراج الجمركي الأخضر — {import_file_code}',
    'body': 'صدر إذن الإفراج الجمركي الأخضر النهائي برقم ({permit_no}) للشحنة ({import_file_code}). تم الترخيص بالصرف والتحميل على سيارات النقل الداخلي (TR-01).',
    'note': 'صدر أمر الإفراج النهائي الأخضر برقم ({permit_no}). تم ترخيص الصرف والنقل إلى مرحلة النقل والمخازن.',
  },
  'CC_RELEASE_ISSUED_TO_DEMURRAGE': {
    'note': 'صدر أمر الإفراج النهائي برقم ({permit_no}). تم نقل الملف إلى مرحلة إدارة الغرامات وفترات السماح.',
  },
  'CC_TASK_DECLARATION_46': {
    'title': 'قيد الإقرار الجمركي ونموذج 46 ك.م (CS-03) — {import_file_code}',
    'body': 'تم سداد مصاريف التوكيل الملاحي واستلام إذن التسليم (D/O: {do_number}) بصلاحية حتى {expiry_date}. يرجى سرعة قيد وتثبيت الإقرار الجمركي ونموذج 46 ك.م عبر نافذة MTS للبدء في إجراءات الكشف والتثمين.',
  },
  'CC_TASK_DELIVERY_ORDER_PAYMENT': {
    'title': 'سداد إذن التسليم الملاحي واستلام D/O (CS-02) — {import_file_code}',
    'body': 'تم تعيين وتفويض المخلص الجمركي ({broker_name}) برقم تفويض ({delegation_no}). يرجى سداد مصاريف التوكيل الملاحي واستلام إذن التسليم (Delivery Order) لبدء الكشف والمعاينة وقيد الإقرار 46.',
  },
  'CC_TASK_DUTY_ASSESSMENT': {
    'title': 'احتساب الرسوم والضرائب الجمركية النهائية (CL-02) — {import_file_code}',
    'body': 'تم تسجيل الكشف والمعاينة وسحب العينات للشحنة ({import_file_code}) بنجاح بنتيجة ({inspection_result_enum_inspection_result}). يرجى مراجعة المطالبة الجمركية واحتساب الرسوم والضرائب الجمركية النهائية (ضريبة الوارد، القيمة المضافة، رسم التنمية، رسوم الخدمات).',
  },
  'CC_TASK_DUTY_PAYMENT': {
    'title': 'تسجيل سداد الرسوم الجمركية عبر سداد / E-Finance (CL-03) — {import_file_code}',
    'body': 'صدرت المطالبة الجمركية رقم ({claim_no}) بإجمالي رسوم ({total_amount} ج.م) للشحنة ({import_file_code}). يرجى إصدار أمر التحويل والسداد عبر منظومة سداد وتوثيق إيصال السداد البنكي.',
  },
  'CC_TASK_FREE_TIME_MONITOR': {
    'title': 'مراقبة فترات السماح وتفادي غرامات الأرضيات والتأخير (TR-02) — {import_file_code}',
    'body': 'متابعة خروج الحاويات من الميناء وتفريغها بالمخزن قبل انتهاء فترات السماح ({free_days} يوم) لتفادي غرامات الخط الملاحي.',
  },
  'CC_TASK_INLAND_TRANSPORT': {
    'title': 'تنسيق وحجز سيارات النقل الداخلي للمخزن (TR-01) — {import_file_code}',
    'body': 'تم صدور إذن الإفراج النهائي الأخضر برقم ({permit_no}). يرجى تأكيد وحجز شاحنات النقل وتوثيق أرقام السيارات والسائقين لنقل الشحنة من الميناء إلى المستودع.',
  },
  'CC_TASK_INSPECTION': {
    'title': 'تسجيل الكشف والمعاينة وسحب العينات (CL-01) — {import_file_code}',
    'body': 'تم قيد وتثبيت الإقرار الجمركي 46 ك.م برقم ({declaration_no}) على ({channel_enum_customs_channel}) بمكتب جمارك ({customs_office}). يرجى البدء في إجراءات المعاينة الميدانية وسحب العينات لجهات العرض المحددة.',
  },
  'CC_TASK_RELEASE': {
    'title': 'صدور أمر الإفراج الجمركي الأخضر وبدء إجراءات النقل (CL-04) — {import_file_code}',
    'body': 'تم سداد الرسوم الجمركية بمبلغ ({paid_amount} ج.م) بنجاح عبر سداد برقم ({sadad_no}) للشحنة ({import_file_code}). يرجى استخراج إذن الإفراج النهائي الأخضر وتنسيق خروج الحاويات.',
  },

  'CGX_ENVELOPE_SEALED': {
    'title': 'تم اعتماد وختم مظروف CargoX وتحويله للجمارك — {envelope_code}',
    'body': 'تم إغلاق وتوثيق مظروف CargoX رقم ({envelope_code}) بالرقم التعريفي ACID ({acid_number}) والتوقيع الإلكتروني بنجاح وتحويل المستندات لمصلحة الجمارك المصرية (إيصال: {receipt_no}).',
    'note': 'تم إغلاق مظروف CargoX ({envelope_code}) وتحويله رسمياً لمصلحة الجمارك المصرية. الانتقال إلى مرحلة تحصيل أصول المستندات.',
  },
  'CGX_TASK_COLLECT_ORIGINALS': {
    'title': 'استلام وتوثيق أصول المستندات البنكية للشحنة (SH-04) — {import_file_code}',
    'body': 'تم إغلاق وختم مظروف CargoX ({envelope_code}) وإرساله للجمارك (إيصال: {receipt_no}). يرجى استلام وتوثيق أصول المستندات البنكية لتجهيز الإقرار 46 ك.م.',
  },

  'CLO_DOSSIER_EXPORTED': {
    'title': 'تم تصدير التقرير والملف الشامل للشحنة {import_file_code}',
    'body': 'قام {exported_by} بتصدير واعتماد الملف الشامل للشحنة {import_file_code} بصيغة {export_format}. أصبحت الشحنة جاهزة للإغلاق الرسمي والأرشفة الرقمية (CLO-04).',
    'note': 'تم تصدير الملف الشامل ({export_format}) بواسطة {exported_by}.',
  },
  'CLO_FILE_CLOSED': {
    'title': 'تم الإغلاق الرسمي والأرشفة الرقمية: {import_file_code}',
    'body': 'تم إغلاق الملف الاستيرادي {import_file_code} رسمياً بنجاح بنسبة إنجاز 100%، وتم إصدار شهادة الإغلاق {closure_code} وحفظه في {archive_location}.',
    'note': 'تم الإغلاق النهائي للملف الاستيرادي وأرشفته (الكود: {closure_code}) بواسطة {auditor_name}.',
  },
  'CLO_FILE_REOPENED': {
    'title': 'إعادة فتح الشحنة: {import_file_code}',
    'body': 'تمت إعادة فتح الملف الاستيرادي {import_file_code} رسمياً بواسطة المشرف {reopened_by}. السبب: {justification}',
  },
  'CLO_TASK_OFFICIAL_CLOSURE': {
    'title': 'الإغلاق الرسمي والأرشفة الرقمية للملف (CLO-04)',
    'body': 'تم تصدير واعتماد الملف الشامل للشحنة {import_file_code} بنجاح بصيغة {export_format}. المطلوب الآن استكمال قائمة التحقق النهائية وإصدار شهادة الإغلاق والأرشفة الرقمية.',
  },

  'DAILY_REPORT_FAILED': {
    'title': 'فشل توليد التقرير اليومي لمنظومة المراقبة',
    'body': 'فشل توليد تقرير المراقبة اليومي الآلي: {error}',
  },
  'DAILY_REPORT_READY': {
    'title': 'تقرير المراقبة اليومي — {report_date}',
  },

  'DD_CHARGES_POSTED': {
    'note': 'تم ترحيل غرامات وفترات سماح الحاويات ({tracking_code}) إلى التسوية المالية. الانتقال إلى مرحلة استلام المخزن.',
  },
  'DD_EMPTY_CONTAINERS_RETURNED': {
    'title': 'إرجاع الحاويات الفارغة بسلام — {import_file_code}',
    'body': 'تم تأكيد إرجاع {container_count} حاوية بموجب إيصال EIR #{eir_number} إلى {depot_enum_empty_container_depot} وإيقاف عدادات الغرامات. الشحنة جاهزة للتسوية النهائية.',
    'note': 'تم إرجاع الحاويات الفارغة بموجب إيصال EIR #{eir_number} وإيقاف عدادات الغرامات بالكامل.',
  },
  'DD_FREE_DAYS_RECORDED': {
    'title': 'تم توثيق فترات السماح المجانية ({demurrage_free_days} يوم) (BK-02)',
    'body': 'تم تسجيل وتثبيت فترات السماح المجانية للشحنة ({import_file_code}) بنجاح. أيام سماح الأرضيات: {demurrage_free_days} يوم، أيام سماح الحاوية الفارغة: {detention_free_days} يوم. المرجع: {agreement_reference}. تم تحديث رادار الغرامات تلقائياً وتوفير متوقع: {estimated_saving_amount} دولار.',
  },
  'DD_TASK_SETTLE_FINAL_INVOICES': {
    'title': 'تجميع وتسوية الفواتير الختامية وتكلفة الوصول (CLO-01)',
    'body': 'تم استلام إيصال EIR #{eir_number} وإغلاق ملف الخط الملاحي بسلام. يرجى تجميع فواتير المورد، النولون، المخلص، والنقل، واحتساب تكلفة الوصول النهائية للشحنة.',
  },

  'DOC_ACID_CONFLICT': {
    'note': 'رقم ACID {acid_number} يختلف عن الرقم المسجل في الملف {import_file_code} ({current_acid_number}).',
  },
  'DOC_ACID_AMBIGUOUS': {
    'note': 'يوجد أكثر من جلسة ACID نشطة بنفس الرقم ({acid_number}). يرجى تحديد ملف الاستيراد صراحةً.',
  },

  'DOC_ACID_REGISTERED': {
    'title': 'تم قيد وتدقيق رقم ACID: {acid_number}',
    'body': 'تم قيد وتدقيق الرقم التعريفي المبدئي (ACID: {acid_number}) بنجاح للشحنة ({import_file_code}). صلاحية الرقم حتى {expiry_date}. تم نقل الشحنة إلى مرحلة حجز النولون (STEP_06).',
    'note': 'تم قيد وتدقيق الرقم التعريفي المبدئي بنجاح (ACID: {acid_number}) للشحنة ({import_file_code}).',
  },
  'DOC_BANK_DOCUMENT_RECORDED': {
    'title': 'اعتماد وتوثيق {doc_type}: {reference_no}',
    'body': 'تم توثيق واعتماد {doc_type} برقم ({reference_no}) عبر بنك {bank_name} للشحنة ({import_file_code}). تم نقل الشحنة إلى مرحلة الإجراءات الجمركية ونموذج 46 (STEP_13).',
    'note': 'تم استلام وتوثيق المستند البنكي ({doc_type}) برقم ({reference_no}) للشحنة ({import_file_code}).',
  },
  'DOC_COO_APPROVED': {
    'note': 'اكتمال واعتماد شهادة المنشأ ({certificate_type} - {certificate_number}) وتحديث الموافقة الجمركية بنجاح.',
  },
  'DOC_CUSTOMS_APPROVAL_GRANTED': {
    'note': 'اعتماد الموافقة الجمركية على الأوراق والمستندات رسمياً بالجلسة ({session_code}) ونقل الشحنة إلى المرحلة الرابعة (منصة CargoX وتحصيل الأصول).',
  },
  'DOC_DRAFT_BLOCKING_FIELD_EMPTY': {
    'reason': 'حقل حرج فارغ: {field_enum_draft_bl_field}',
  },
  'DOC_DRAFT_BLOCKING_CRITICAL_MISMATCH': {
    'reason': 'اختلاف حرج في {field_enum_draft_bl_field}',
  },
  'DOC_DRAFT_BL_REVIEWED': {
    'title': 'اكتمال المراجعة المزدوجة لمسودة بوليصة الشحن: {import_file_code} (SH-02)',
    'body': 'تمت مطابقة واعتماد مسودة بوليصة الشحن ({draft_bl_number}) لملف الشحنة ({import_file_code}) بنجاح والتأكد من تطابقها الكامل مع أمر الشراء والفاتورة التجارية. تم تجهيز الملف لمرحلة CargoX (SH-03).',
    'note': 'اكتمال واعتماد مراجعة مسودة بوليصة الشحن ({draft_bl_number}) وتحديث الموافقة الجمركية بنجاح (SH-02).',
  },
  'DOC_INSPECTION_REVIEW_APPROVED': {
    'note': 'تم اعتماد مراجعة مسودة شهادة الفحص والتفتيش ({review_code}). الانتقال إلى مرحلة الاعتماد الجمركي النهائي للأوراق.',
  },
  'DOC_INSPECTION_REVIEW_UPDATED': {
    'note': 'تم تحديث واعتماد مراجعة شهادة الفحص ({review_code}). الانتقال إلى مرحلة الاعتماد الجمركي للأوراق.',
  },
  'DOC_INVOICE_BL_MATCH_DONE': {
    'note': 'اكتمال المطابقة الذكية بين الفاتورة ({invoice_number}) والبوليصة ({draft_bl_number}) وتحديث مصفوفة الموافقة الجمركية للمستندات.',
  },
  'DOC_PO_RECONCILIATION_DONE': {
    'note': 'تم إتمام مطابقة الفاتورة وقائمة التعبئة مع أمر الشراء ({session_code}). الانتقال إلى مراجعة مسودة بوليصة الشحن.',
  },
  'DOC_PO_RECONCILIATION_UPDATED': {
    'note': 'تم تحديث واعتماد مطابقة الفاتورة وقائمة التعبئة مع أمر الشراء ({session_code}). الانتقال إلى مسودة بوليصة الشحن.',
  },
  'DOC_TASK_CARGOX_TRANSFER': {
    'title': 'منصة النقل الرقمي CargoX واعتماد الملفات: {import_file_code} (SH-03)',
    'body': 'تمت المراجعة المزدوجة واعتماد مسودة بوليصة الشحن ({draft_bl_number}) بنجاح والتأكد من مطابقتها التامة مع أمر الشراء والفاتورة لمنع غرامات التعديل الجمركي. يجب الآن قيام المصدر برفع حزمة المستندات واعتماد المظروف الرقمي (Envelope ID) عبر منصة CargoX لربطه بنافذة.',
  },
  'DOC_TASK_DECLARATION_46': {
    'title': 'قيد الإقرار الجمركي ونموذج 46 ك.م: {import_file_code} (CS-03)',
    'body': 'تم اعتماد وتوثيق المستند البنكي ({doc_type}) برقم المرجع ({reference_no}) من بنك ({bank_name}). يرجى استكمال تقديم نموذج 46 ك.م وبدء إجراءات الكشف والمطابقة الجمركية عبر نافذة.',
  },
  'DOC_TASK_FREIGHT_BOOKING': {
    'title': 'تأكيد حجز النولون وتحديد الخط الملاحي: {import_file_code} (BK-01)',
    'body': 'تم إصدار وتدقيق رقم الـ ACID ({acid_number}). يجب تأكيد حجز النولون (Booking No) مع الخط الملاحي أو وكيل الشحن وتحديد مواعيد الإبحار المتوقعة (ETD) والوصول (ETA) وتثبيت فترات السماح (Free Days).',
  },

  'EMAIL_PARSE_MATCHED': {
    'note': 'تم مطابقة الإيميل بنجاح استناداً إلى [{reference}] مع الشحنة [{import_file_code}] وتوليد مهمة المتابعة/السداد رقم #{task_code}.',
  },
  'EMAIL_PARSE_NO_REFERENCE': {
    'note': 'تم استلام الإيميل ولم يُعثر على رقم بوليصة أو ACID أو أمر شراء أو مشروع لشحنة مسجلة.',
  },
  'EMAIL_PARSE_UNMATCHED_ACID': {
    'note': 'تم استخراج رقم ACID [{acid_number}] ولكن لم يتم العثور على شحنة نشطة مسجلة به.',
  },
  'EMAIL_PARSE_UNMATCHED_BL': {
    'note': 'تم استخراج البوليصة [{bl_number}] ولكن لم يتم العثور على شحنة نشطة مسجلة بهذا الرقم.',
  },
  'EMAIL_PARSE_UNMATCHED_PO': {
    'note': 'تم استخراج أمر الشراء [{po_number}] ولم يتم العثور على شحنة نشطة مرتبطة به.',
  },
  'EMAIL_SYNC_EMPTY': {
    'body': 'تم فحص الصندوق ولا توجد رسائل جديدة.',
  },
  'EMAIL_SYNC_ERROR': {
    'body': 'خطأ أثناء جلب الإيميلات من الخادم: {error}',
  },
  'EMAIL_SYNC_ERROR_OUTLOOK': {
    'body': 'خطأ أثناء جلب الرسائل من تطبيق Microsoft Outlook: {error}',
  },
  'EMAIL_SYNC_SUMMARY': {
    'body': 'تم فحص {count} إيميل، ومطابقة {matched_count} شحنة، وتوليد {tasks_count} مهمة سداد.',
  },
  'EMAIL_SYNC_SUMMARY_OUTLOOK': {
    'body': 'تم فحص {count} إيميل من تطبيق Microsoft Outlook، ومطابقة {matched_count} شحنة، وتوليد {tasks_count} مهمة سداد.',
  },
  'EMAIL_TASK_APPROVED': {
    'title': 'سداد مصاريف إذن التسليم ({import_file_code})',
    'body': 'تم الاعتماد والتوجيه عبر مراجعة البريد الذكي.',
    'note': 'تم الاعتماد والتوجيه بواسطة المستخدم: {user_name}',
  },
  'EMAIL_TASK_AUTO_GENERATED': {
    'note': 'تم التوليد التلقائي عبر المستمع الذكي للإيميلات استناداً إلى: {reference}',
  },
  'EMAIL_TASK_DELIVERY_ORDER_PAYMENT': {
    'title': 'سداد مصاريف إذن التسليم ({import_file_code})',
    'body': 'تم رصد إشعار وصول / متابعة بريدية رسمية مرتبطة بـ [{reference}]. مطلوب المتابعة الفورية مع التوكيل الملاحي لسداد مصاريف إذن التسليم والعوائد المينائية قبل وصول السفينة المتوقع بتاريخ {eta_date} لتفادي أي غرامات تأخير أو أرضيات.',
    'note': 'تم التوليد التلقائي عبر المستمع الذكي للإيميلات استناداً إلى: {reference}',
  },

  'FA_ADVANCE_PAYMENT_REQUESTED': {
    'note': 'تم إصدار طلب سداد الدفعة المقدمة للمورد ({payment_code}) بمبلغ {requested_amount} {currency_code}',
  },
  'FA_APPROVED_BUDGET_VARIANCE': {
    'title': 'تنبيه فارق مالي بميزانية معتمدة: {import_file_code}',
    'body': 'تم تعديل تكاليف في المصدر لميزانية معتمدة ({budget_code}) للشحنة ({import_file_code}) بواسطة {modified_by}. الفارق يتطلب مراجعة واعتماد إصدار جديد للميزانية (Budget Revision).',
  },
  'FA_BUDGET_APPROVED': {
    'title': 'تم اعتماد الميزانية التقديرية: {budget_code}',
    'body': 'تم اعتماد الميزانية التقديرية ({budget_code}) بإجمالي {total_amount} ج.م من قبل {approved_by}.',
  },
  'FA_BUDGET_APPROVED_FILE': {
    'title': 'تم اعتماد الميزانية التقديرية: {budget_code}',
    'body': 'تم اعتماد الميزانية التقديرية ({budget_code}) للملف ({import_file_code}) بإجمالي {total_amount} ج.م من قبل {approved_by}.',
  },
  'FA_BUDGET_NEEDS_REVALIDATION': {
    'title': 'ميزانية تحتاج إعادة تحقق: {import_file_code}',
    'body': "تم تعديل تكاليف في مرحلة سابقة بواسطة {modified_by} للشحنة ({import_file_code}). تم إيقاف دورة الاعتماد وتحويل الميزانية ({budget_code}) إلى 'تحتاج إعادة تحقق'.",
  },
  'FA_PAYMENT_REQUEST_APPROVED': {
    'title': 'تمت الموافقة على طلب الصرف: {payment_code}',
    'body': 'تمت الموافقة على طلب الصرف رقم ({payment_code}) بمبلغ {requested_amount} {currency_code} لصالح المورد ({supplier_name}). الطلب جاهز للتنفيذ والتحويل البنكي.',
  },
  'FA_PAYMENT_REQUEST_APPROVED_FILE': {
    'title': 'تمت الموافقة على طلب الصرف: {payment_code}',
    'body': 'تمت الموافقة على طلب الصرف رقم ({payment_code}) للملف ({import_file_code}) بمبلغ {requested_amount} {currency_code} لصالح المورد ({supplier_name}). الطلب جاهز للتنفيذ والتحويل البنكي.',
  },
  'FA_PAYMENT_REQUEST_CREATED': {
    'title': 'طلب سداد دفعة مقدمة للمورد: {payment_code}',
    'body': 'تم إصدار طلب سداد دفعة مقدمة للمورد ({supplier_name}) بمبلغ {requested_amount} {currency_code} ({requested_egp_amount} ج.م) للشحنة ({import_file_code}). يستحق في {due_date}. يتطلب المراجعة والاعتماد وسداد السويفت البنكي.',
  },
  'FA_PAYMENT_REQUEST_CREATED_GENERIC': {
    'title': 'طلب سداد مالي جديد: {payment_code}',
    'body': 'تم إصدار طلب سداد مالي للمورد ({supplier_name}) بمبلغ {requested_amount} {currency_code} ({requested_egp_amount} ج.م). يستحق في {due_date}.',
  },
  'FA_SWIFT_PAID': {
    'title': 'تم سداد الدفعة وحوالة السويفت - جاهز لطلب ACID ({import_file_code})',
    'body': 'تم تأكيد سداد التحويل البنكي وحوالة السويفت رقم ({swift_ref}) بمبلغ ({paid_amount} {currency_code}) للملف الاستيرادي ({import_file_code}). تم فتح مرحلة استخراج ACID عبر نافذة.',
    'note': 'تم سداد الحوالة البنكية وسويفت MT103 رقم {swift_ref} بمبلغ {paid_amount} {currency_code}',
  },
  'FA_TASK_ISSUE_ACID': {
    'title': '[{import_file_code}] — استخراج الرقم التعريفي المبدئي للشحنة ACID عبر نافذة',
    'body': 'تم تحويل السويفت البنكي بنجاح برقم {swift_ref}. المطلوب الآن استخراج الرقم المبدئي ACID للشحنة ({import_file_code}) عبر منصة نافذة ورفع المستندات الأولية.',
  },
  'FA_TASK_SUPPLIER_PAYMENT': {
    'title': 'سداد الدفعة المقدمة للمورد وحساب السويفت: {supplier_name} ({payment_code})',
    'body': 'سداد دفعة المورد بمبلغ {requested_amount} {currency_code} ({requested_egp_amount} ج.م) المستحقة في {due_date} للشحنة ({import_file_code}) ومطابقة إشعار التحويل البنكي MT103/SWIFT.',
  },
  'FA_TASK_SUPPLIER_PAYMENT_GENERIC': {
    'title': 'سداد مستحقات المورد: {supplier_name} ({payment_code})',
    'body': 'سداد دفعة المورد بمبلغ {requested_amount} {currency_code} ({requested_egp_amount} ج.م) المستحقة في {due_date} للشحنة ({import_file_code}) ومطابقة إشعار التحويل البنكي MT103/SWIFT.',
  },

  'FB_BOOKING_CONFIRMED': {
    'title': 'تم تأكيد حجز الشحن (Booking: {booking_no})',
    'body': 'تم تأكيد حجز الشحن برقم ({booking_no}) للشحنة ({import_file_code}) بنجاح. الخط الملاحي: {shipping_line_name}، السفينة: {vessel_name}، ETD: {etd_date}، ETA: {eta_date}. فترة السماح: {demurrage_free_days} يوم.',
  },
  'FB_SAILING_CONFIRMED': {
    'title': 'تم تأكيد إبحار الشحنة وبوليصة الشحن (B/L: {bl_number})',
    'body': 'أبحرت الشحنة ({import_file_code}) بنجاح بتاريخ ({atd_date}). الباخرة: {vessel_name}، الرحلة: {voyage_number}. رقم بوليصة الشحن: ({bl_number}). موعد الوصول المتوقع المحدث (ETA): {eta_date}.',
    'note': 'تم تأكيد إبحار الشحنة الفعلي بتاريخ {atd_date} وإصدار بوليصة الشحن B/L: {bl_number}',
  },
  'FB_TASK_DRAFT_BL_REVIEW': {
    'title': 'المراجعة المزدوجة لمسودة بوليصة الشحن ومطابقتها مع أمر الشراء: {import_file_code} (SH-02)',
    'body': 'تم تأكيد إبحار الشحنة الفعلي وتسجيل رقم بوليصة الشحن ({bl_number}) على الباخرة ({vessel_name}) برحلة ({voyage_number}). يجب إجراء المطابقة الفورية بين بيانات البوليصة (Shipper, Consignee, Notify, Goods, Net/Gross Wt) وبين أمر الشراء والفاتورة التجارية لتفادي غرامات التعديل الجمركي.',
  },
  'FB_TASK_FREE_DAYS': {
    'title': 'تسجيل وتثبيت فترات السماح المجانية للحاويات: {import_file_code} (BK-02)',
    'body': 'تم تأكيد حجز الشحن برقم ({booking_no}) على الخط الملاحي ({shipping_line_name}) والسفينة ({vessel_name}). يجب توثيق وتأكيد أيام السماح المجانية المتفق عليها ({demurrage_free_days} يوم) لتغذية رادار احتساب غرامات التأخير.',
  },

  'FS_INVOICES_SETTLED': {
    'title': 'تم اعتماد تسوية فواتير الشحنة {import_file_code}',
    'body': 'قام {settled_by} باعتماد ومطابقة كافة فواتير ومصروفات الشحنة {import_file_code} بعدد {invoice_count} فاتورة وبإجمالي {total_amount} ج.م، تمهيداً لاحتساب تكلفة الوصول (CLO-02).',
  },
  'FS_LANDED_COST_APPROVED': {
    'title': 'تم اعتماد تكلفة الوصول الفعلية للشحنة {import_file_code}',
    'body': 'قام {approved_by} باعتماد تكلفة الوصول الفعلية للشحنة {import_file_code} بإجمالي {total_amount} ج.م (معامل زيادة {markup_factor}x، انحراف {variance_pct}% - {variance_status_enum_landed_cost_variance_status}).',
    'note': 'تم اعتماد تكلفة الوصول الفعلية والانحراف ({settlement_code}).',
  },
  'FS_SETTLEMENT_CREATED': {
    'note': 'تم إنشاء سجل التسوية المالية وحساب تكلفة الوصول الشاملة ({settlement_code}).',
  },
  'FS_TASK_CALCULATE_LANDED_COST': {
    'title': 'احتساب تكلفة الوصول الفعلية وتوزيعها على الأصناف (CLO-02)',
    'body': 'تم الانتهاء من تجميع ومطابقة فواتير ومصروفات الشحنة {import_file_code} بعدد {invoice_count} فاتورة وبإجمالي {total_amount} ج.م. يرجى تشغيل محرك تكلفة الوصول وتوزيع التكاليف على الأصناف.',
  },
  'FS_TASK_EXPORT_DOSSIER': {
    'title': 'إصدار وتصدير التقرير والملف الشامل PDF/Excel (CLO-03)',
    'body': 'تم اعتماد تكلفة الوصول الفعلية للشحنة {import_file_code} بإجمالي {total_amount} ج.م وانحراف {variance_pct}%. يرجى تصدير الملف الشامل وحزمة المستندات.',
  },

  'GUIDE_HS_LAB_INSPECTION': {
    'title': 'فحص معملي وعرض رقابي إلزامي للبند الجمركي {hs_code}',
    'body': 'البند الجمركي {hs_code} ({product_category}) يخضع بشكل نمطي لمسار الكشف الأحمر وسحب العينات لصالح ({regulatory_bodies_enum_regulatory_body}) بنسبة 100% عبر {shipment_count} شحنات سابقة. يجب تجهيز الفواتير الأصلية المعتمدة وشهادات التحليل والمطابقة مسبقاً لتفادي غرامات الحاويات.',
    'evidence': 'خضعت جميع الشحنات السابقة للبند {hs_code} ({shipment_count} شحنة) للفحص المعملي ومسار الكشف الأحمر.',
    'reason': 'تكرار تحويل البند الجمركي {hs_code} إلى المسار الأحمر وسحب العينات في الشحنات السابقة.',
  },
  'GUIDE_PORT_COST_VARIANCE': {
    'title': 'ارتفاع تكلفة التخليص الفعلية عن التقديرات بميناء {port_name} (+{avg_variance_pct}%)',
    'body': 'تُشير الحسابات الختامية للشحنات المفرغة في {port_name} إلى زيادة فعلية في التكلفة النهائية (Landed Cost) عن الموازنة التقديرية بمتوسط +{avg_variance_pct}% عبر {shipment_count} شحنات. يُوصى بمراجعة بنود غرامات الأرضيات والمصاريف الإدارية المينائية مسبقاً.',
    'evidence': 'تجاوزت {shipment_count} شحنات سابقة بميناء {port_name} التكلفة التقديرية بمتوسط زيادة +{avg_variance_pct}%.',
    'reason': 'تكرار انحراف التكاليف الإجمالية الفعلية بالزيادة في ميناء {port_name}.',
  },
  'GUIDE_SEASONAL_CONGESTION': {
    'title': 'تأثيرات الازدحام الموسمي للشحنات خلال شهر {month}',
    'body': 'تشهد الشحنات المفتوحة خلال شهر {month} بطئاً عاماً في سلاسل الإمداد بسبب الإجازات الرسمية أو ذروة الشحن البحري العالمي. يُنصح بالبدء المبكر في استخراج ACID وحجز المساحات الملاحية قبل موعد الشحن بـ 3 أسابيع على الأقل.',
    'evidence': 'تسجيل حركة استيرادية مكثفة وتأخيرات موسمية في {shipment_count} شحنة خلال هذا الشهر.',
    'reason': 'تكرار بطء التوريد والترانزيت في دورة شهر {month} السنوية.',
  },
  'GUIDE_SUPPLIER_DELAY': {
    'title': 'تأخيرات متكررة في تسليم المورد {supplier_name} (+{avg_delay_days} يوم)',
    'body': 'يُلاحظ من واقع تحليل بيانات الشحنات السابقة أن المورد {supplier_name} يتأخر في جاهزية البضاعة بمتوسط +{avg_delay_days} يوم عن التاريخ التعاقدي (نسبة التكرار {frequency_pct}% عبر {delayed_count} من أصل {total_shipment_count} شحنات). يُوصى بإضافة هامش زمني للجدول الزمني وأخذ ذلك في الاعتبار عند إصدار ACID.',
    'evidence': 'تم رصد تأخير في {delayed_count} شحنة من إجمالي {total_shipment_count} شحنة بمتوسط تأخير قدره {avg_delay_days} يوم.',
    'reason': 'تكرار تأخر المورد {supplier_name} في استيفاء مواعيد التوريد التعاقدية في أكثر من شحنة.',
  },
  'GUIDE_SUPPLIER_DOC_ERRORS': {
    'title': 'أخطاء مستندية متكررة من المورد {supplier_name} ({category})',
    'body': 'تم تسجيل {mismatch_count} بطاقات عدم تطابق مستندي تخص المورد {supplier_name}، أبرزها ({category}). يجب إلزام المورد بتدقيق مسودات الشحن ومطابقة الأوزان والأوصاف قبل إصدار بوليصة الشحن النهائية.',
    'evidence': 'تسجيل {mismatch_count} حالات عدم تطابق مستندي سابقة في شحنات المورد، تتركز معظمها في {category}.',
    'reason': 'تكرار إصدار مستندات بها اختلافات من المورد {supplier_name}.',
  },
  'GUIDE_TRANSIT_DEVIATION': {
    'title': 'انحراف زمن الإبحار للخط {carrier_name} إلى {port_name} (+{avg_extra_days} يوم)',
    'body': 'يُظهر الرصد الإحصائي أن رحلات الخط الملاحي {carrier_name} المتجهة إلى {port_name} تسجل زيادة فعلية عن زمن الترانزيت المجدول بمتوسط +{avg_extra_days} يوم عبر {delayed_count} شحنات. يُنصح باشتراط فترة سماح كافية (Free Time >= 21 days) لتجنب غرامات التأخير.',
    'evidence': 'تأخرت {delayed_count} شحنة من أصل {total_shipment_count} بمعدل تأخير إضافي قدره {avg_extra_days} يوم مقارنة بزمن الترانزيت التعاقدي.',
    'reason': 'تكرار تجاوز الخط الملاحي {carrier_name} لأزمنة الترانزيت المجدولة على ميناء {port_name}.',
  },

  'LC_APPROVER_ROLE_UNKNOWN': {
    'note': 'دور المعتمد {role_code} لا يطابق أي دور معروف في النظام.',
  },
  'LC_CLOSURE_STEP_RESERVED': {
    'note': 'المرحلة STEP_21 مخصصة لمنظومة إغلاق الملفات ولا يمكن إكمالها مباشرة عبر HTTP.',
  },
  'LC_FILE_NOT_ACTIVE': {
    'note': 'ملف الاستيراد {import_file_code} في حالة {status} ولا يمكن تحريك مراحله على اللوحة.',
  },
  'LC_FILE_NOT_FOUND': {
    'note': 'ملف الاستيراد {import_file_code} غير موجود أو غير نشط.',
  },
  'LC_FILE_REF_REQUIRED': {
    'note': 'يلزم تحديد معرف ملف الاستيراد أو كود الملف.',
  },

  'LC_FILE_ON_HOLD': {
    'note': 'تم إيقاف الشحنة عند مرحلة [{phase_id}]: {reason}',
  },
  'LC_FILE_ON_HOLD_CODED': {
    'note': 'تم إيقاف الشحنة عند مرحلة [{phase_id}]: {reason_enum_hold_reason}',
  },
  'LC_FILE_ON_HOLD_CODED_WITH_NOTES': {
    'note': 'تم إيقاف الشحنة عند مرحلة [{phase_id}]: {reason_enum_hold_reason} | {notes}',
  },
  'LC_FILE_ON_HOLD_WITH_NOTES': {
    'note': 'تم إيقاف الشحنة عند مرحلة [{phase_id}]: {reason} | {notes}',
  },
  'LC_FILE_RESUMED': {
    'note': 'تم استئناف العمل: {notes}',
  },
  'LC_FILE_RESUMED_DEFAULT': {
    'note': 'تم استئناف العمل: استئناف تشغيل الشحنة',
  },
  'LC_INITIAL_ACTIVITY': {
    'note': 'تهيئة أولية لنشاط الشحنة',
  },
  'LC_MULTI_STAGE_ACTIVATED': {
    'note': 'تفعيل مرحلي متزامن',
  },
  'LC_PENDING_REFERENCE': {
    'note': 'مرجع معلق: {reference_number} — {reason}',
  },
  'LC_SKIP_DUAL_APPROVAL_REQUIRED': {
    'note': 'المرحلة {step_code} تتطلب اعتماداً مزدوجاً ولا يمكن تجاوزها لغير مديري النظام.',
  },
  'LC_SKIP_HAS_OPEN_TASKS': {
    'title': 'تعليق تخطي المرحلة: مهام مفتوحة ({step_code})',
    'body': 'المرحلة {step_code} تحتوي على {open_tasks_count} مهمة غير مكتملة. يلزم تأكيد التخطي (force_skip) لتجاوز المهام.',
    'note': 'تعذر تخطي المرحلة {step_code}: يوجد {open_tasks_count} مهمة غير مكتملة.',
  },
  'LC_STARTING_POINT_SET': {
    'note': 'نقطة البداية المحددة للشحنة: {step_code}',
  },
  'LC_STEP_ACTIVATED': {
    'note': 'تم التفعيل بعد إكمال {completed_step_code}',
  },
  'LC_STEP_ACTIVATED_AFTER_SKIP': {
    'note': 'تم التفعيل بعد تخطي {skipped_step_code}',
  },
  'LC_STEP_AUTO_CLOSED_PRIOR': {
    'note': 'تم الإكمال التلقائي عند إنجاز {completed_step_code}',
  },
  'LC_STEP_AUTO_COMPLETED': {
    'note': 'تم الاستيفاء التلقائي عند الانتقال إلى {target_step_code}',
  },
  'LC_STEP_BYPASSED_FOR_LATER_START': {
    'note': 'تم تجاوزها واكتمالها لبدء الشحنة مباشرة من مرحلة لاحقة',
  },
  'LC_STEP_COMPLETED': {
    'note': 'تم إنجاز {step_code} بنجاح',
  },
  'LC_STEP_NOT_ACTIVE': {
    'note': 'المرحلة {step_code} ليست قيد التنفيذ حالياً على ملف الاستيراد {import_file_code}.',
  },
  'LC_STEP_ALREADY_COMPLETED': {
    'note': 'المرحلة {step_code} مكتملة أو تم تخطيها بالفعل لملف الشحنة {import_file_code}.',
  },
  'LC_STEP_SEQUENCE_INVALID': {
    'note': 'لا يمكن تفعيل المرحلة {step_code} قبل الوصول إليها في مسار الشحنة لغير المسؤولين.',
  },
  'LC_TARGET_STEP_INVALID': {
    'note': 'لا يمكن الانتقال مباشرة إلى الخطوة {step_code} بدون صلاحيات المسؤول.',
  },
  'LC_STEP_ON_HOLD': {
    'note': 'معلقة مؤقتاً: {reason}',
  },
  'LC_STEP_ON_HOLD_CODED': {
    'note': 'معلقة مؤقتاً: {reason_enum_hold_reason}',
  },
  'LC_STEP_RESUMED': {
    'note': 'تم الاستئناف: {notes}',
  },
  'LC_STEP_RESUMED_DEFAULT': {
    'note': 'تم الاستئناف: استئناف تشغيل الشحنة',
  },
  'LC_STEP_SKIPPED': {
    'note': 'تم تخطي المرحلة: {reason}',
  },
  'LC_SYNC_BOOKING_CONFIRMED': {
    'note': 'تم تأكيد حجز الشحن {booking_code}',
  },
  'LC_SYNC_BOOKING_CONFIRMED_DETAILS': {
    'note': 'تم تأكيد حجز الشحن {booking_code} برقم تأكيد {confirmation_no} على الباخرة {vessel_name}',
  },
  'LC_SYNC_BOOKING_PENDING': {
    'note': 'طلب حجز الشحن {booking_code} قيد المتابعة والتأكيد مع الخط الملاحي',
  },
  'LC_SYNC_BUDGET_APPROVED': {
    'note': 'تم اعتماد الميزانية التقديرية للشحنة بنجاح',
  },
  'LC_SYNC_BUDGET_UNDER_REVIEW': {
    'note': 'تم إعداد الميزانية التقديرية وهي قيد المراجعة والاعتماد المالي',
  },
  'LC_SYNC_CARGO_ALLOCATION_DONE': {
    'note': 'تم إتمام وتدقيق بيانات تخصيص الحاويات وأوزان VGM لسجل الشحن {cargo_shipping_code} ({container_count} حاوية/طرد)',
  },
  'LC_SYNC_CARGO_ALLOCATION_DRAFT': {
    'note': 'سجل تخصيص الحاويات والشحن {cargo_shipping_code} قيد الإعداد والتدقيق (مسودة)',
  },
  'LC_SYNC_CUSTOMS_STUDY_DONE': {
    'note': 'تم إنجاز وتوثيق الاستشارة الجمركية والتعريفة',
  },
  'LC_SYNC_FREIGHT_STUDIES_DONE': {
    'note': 'تم إنجاز دراسات النولون والشحن والانتقال للدراسات الجمركية',
  },
  'LC_TASK_NEXT_STEP': {
    'title': '[{import_file_code}] — {step_code}',
    'body': 'تم إكمال {completed_step_code} للشحنة {import_file_code} والانتقال إلى {step_code} ضمن {phase_id}. الإجراء المطلوب: متابعة واستيفاء متطلبات المرحلة.',
    'note': 'توليد آلي بعد إكمال {completed_step_code}',
  },
  'LC_TASK_NEXT_STEP_SKIPPED': {
    'title': '[{import_file_code}] — {step_code}',
    'body': 'تم تخطي {completed_step_code} للشحنة {import_file_code} والانتقال إلى {step_code} ضمن {phase_id}. الإجراء المطلوب: متابعة واستيفاء متطلبات المرحلة.',
    'note': 'توليد آلي بعد تخطي {completed_step_code}',
  },

  'NA_ARCHIVE_IMPORT_FILE': {
    'action': 'أرشفة الملف الاستيرادي',
  },
  'NA_AUDIT_COO_PREFERENTIAL': {
    'action': 'تدقيق شهادة المنشأ وقواعد الاتفاقيات التفضيلية',
  },
  'NA_AUDIT_DRAFT_BL_INVOICES': {
    'action': 'تدقيق مسودة البوليصة والفواتير التجارية',
  },
  'NA_AUDIT_INSPECTION_CERTIFICATES': {
    'action': 'تدقيق شهادات الفحص قبل الشحن والمطابقة',
  },
  'NA_AUDIT_INVOICE_PACKING_VS_PO': {
    'action': 'تدقيق الفاتورة التجارية وقائمة التعبئة مقابل أمر الشراء',
  },
  'NA_AUDIT_LANDED_COST_CLOSURE': {
    'action': 'تدقيق تفاصيل تكلفة الوصول وإصدار شهادة الإغلاق',
  },
  'NA_AWAIT_LAB_APPROVAL_BEFORE_PRODUCTION': {
    'action': 'بانتظار اعتماد نتيجة المعامل قبل الإنتاج',
  },
  'NA_CLO_CALCULATE_LANDED_COST': {
    'action': 'احتساب تكلفة الوصول الفعلية وتوزيعها على الأصناف (CLO-02)',
  },
  'NA_CLO_CALCULATE_LANDED_COST_AND_SETTLE': {
    'action': 'احتساب تكلفة الوصول الفعلية والانحراف (CLO-02) والتسوية النهائية (CLO-01)',
  },
  'NA_CLO_COMPLETE_CHECKLIST': {
    'action': 'استكمال باقي مهام قائمة تحقق الإغلاق',
  },
  'NA_CLO_EXPORT_DOSSIER': {
    'action': 'إصدار وتصدير التقرير والملف الشامل PDF/Excel (CLO-03)',
  },
  'NA_CLO_OFFICIAL_CLOSURE': {
    'action': 'الإغلاق الرسمي والأرشفة الرقمية للملف (CLO-04)',
  },
  'NA_CLO_SETTLE_FINAL_INVOICES': {
    'action': 'تجميع وتسوية الفواتير الختامية للملف (CLO-01)',
  },
  'NA_CL_ASSESS_FINAL_DUTIES': {
    'action': 'احتساب الرسوم والضرائب الجمركية النهائية (CL-02)',
  },
  'NA_CL_AWAIT_LAB_RESULTS': {
    'action': 'بانتظار نتيجة المعامل',
  },
  'NA_CL_ISSUE_GREEN_RELEASE': {
    'action': 'صدور أمر الإفراج الجمركي الأخضر (CL-04)',
  },
  'NA_CL_RECORD_DUTY_PAYMENT': {
    'action': 'تسجيل سداد الرسوم الجمركية بسداد (CL-03)',
  },
  'NA_CL_RECORD_INSPECTION': {
    'action': 'تسجيل الكشف والمعاينة وسحب العينات (CL-01)',
  },
  'NA_CL_RE_EXPORT_OR_DISPOSAL': {
    'action': 'إعادة تصدير أو إعدام',
  },
  'NA_COLLECT_ORIGINALS_FORM4': {
    'action': 'تحصيل أصول المستندات وإنهاء نموذج 4',
  },
  'NA_COMPLETE_CLONED_FILE': {
    'action': 'إكمال بيانات الشحنة المستنسخة وفتح إجراءات ACID',
  },
  'NA_CONFIRM_ACID_PROCEED_BOOKING': {
    'action': 'تأكيد رقم ACID والانتقال لحجز النولون',
  },
  'NA_CONFIRM_BOOKING_REVIEW_DRAFT_BL': {
    'action': 'تأكيد الحجز مع الخط الملاحي ومراجعة مسودة البوليصة',
  },
  'NA_CREATE_PAYMENT_REQUEST_FORM4': {
    'action': 'إنشاء طلب السداد (BP-012) واستخراج نموذج 4',
  },
  'NA_CS01_ASSIGN_BROKER': {
    'action': 'تعيين المخلص الجمركي وإصدار التفويض الإلكتروني (CS-01)',
  },
  'NA_CS_PAY_DELIVERY_ORDER': {
    'action': 'سداد إذن التسليم الملاحي واستلام D/O (CS-02)',
  },
  'NA_CS_REGISTER_DECLARATION_46': {
    'action': 'قيد الإقرار الجمركي ونموذج 46 ك.م (CS-03)',
  },
  'NA_CUSTOMS_INSPECTION_DUTY_SETTLEMENT': {
    'action': 'الكشف الجمركي وسداد الرسوم',
  },
  'NA_EVALUATE_SCENARIOS_REQUEST_QUOTES': {
    'action': 'تقييم سيناريوهات الشحن (BP-007) وطلب عروض أسعار النولون (BP-008)',
  },
  'NA_FILE_ARCHIVED_READ_ONLY': {
    'action': 'الملف مؤرشف — حالة تاريخية للقراءة فقط',
  },
  'NA_FILE_CLOSED': {
    'action': 'تم إغلاق الملف الاستيرادي بنجاح',
  },
  'NA_FILE_CLOSED_EARLY': {
    'action': 'تم إغلاق الملف مبكراً عند {phase_id}',
  },
  'NA_FILE_CLOSED_EARLY_GENERIC': {
    'action': 'تم إغلاق الملف مبكراً',
  },
  'NA_FILE_FULLY_CLOSED_ARCHIVED': {
    'action': 'تم إغلاق الملف وأرشفته بالكامل',
  },
  'NA_FOLLOW_COMPENSATION_LANDED_COST': {
    'action': 'متابعة تعويض التأمين/المورد (CLO-01) واحتساب تكلفة الوصول (CLO-02)',
  },
  'NA_FOLLOW_LAB_RESULTS_WARRANTY_CLAIMS': {
    'action': 'متابعة نتائج المعامل ومطالبات الضمان مع المورد',
  },
  'NA_FOLLOW_UP_STEP': {
    'action': 'متابعة وتنفيذ {step_code}',
  },
  'NA_INSPECT_CARGO_SETTLE_TAXES': {
    'action': 'معاينة البضاعة وسداد الضرائب الجمركية',
  },
  'NA_INSPECT_GOODS_SETTLE_LANDED_COST': {
    'action': 'فحص البضاعة المستلمة وتسوية تكلفة الوصول',
  },
  'NA_ISSUE_ADVANCE_PAYMENT_REQUEST_ACID': {
    'action': 'صرف الدفعة المقدمة وطلب رقم ACID',
  },
  'NA_OBTAIN_CUSTOMS_APPROVAL_DRAFTS': {
    'action': 'الحصول على الموافقة الجمركية على مسودات المستندات',
  },
  'NA_PAY_DUTIES_RELEASE_CARGO': {
    'action': 'سداد الرسوم الجمركية والإفراج عن البضاعة من الميناء',
  },
  'NA_PENDING_REGULATORY_REQUIREMENTS': {
    'action': 'استيفاء {count} متطلبات رقابية معلقة ({requirements})',
  },
  'NA_PREPARE_FINANCIAL_APPROVAL': {
    'action': 'إعداد طلب الاعتماد المالي',
  },
  'NA_REGISTER_DECLARATION_46': {
    'action': 'قيد الإقرار الجمركي 46 ك.م',
  },
  'NA_RESUME_OPERATIONS': {
    'action': 'استئناف العمل عند {phase_id}',
  },
  'NA_RESUME_OPERATIONS_GENERIC': {
    'action': 'استئناف العمل',
  },
  'NA_REVIEW_DRAFT_BL_WITH_CARRIER': {
    'action': 'مراجعة مسودة البوليصة مع الخط الملاحي وإصدار التعديلات',
  },
  'NA_REVIEW_REGULATORY_REQUIREMENTS': {
    'action': 'مراجعة اشتراطات ومتطلبات الاستيراد الرقابية',
  },
  'NA_REVIEW_SETTLEMENT_AND_CLOSE': {
    'action': 'مراجعة التسوية النهائية وإغلاق الملف',
  },
  'NA_SH04_COLLECT_ORIGINALS': {
    'action': 'استلام وتوثيق أصول المستندات البنكية (SH-04)',
  },
  'NA_STEP03_REVIEW_REGULATORY_APPROVALS': {
    'action': 'مراجعة اشتراطات ومتطلبات الاستيراد للشحنة والموافقات الرقابية',
  },
  'NA_STEP04_APPROVE_ADVANCE_PAYMENT': {
    'action': 'مراجعة واعتماد سداد الدفعة المقدمة للمورد وتجهيز السويفت البنكي',
  },
  'NA_STEP04_APPROVE_BUDGET_SUPPLIER_PAYMENT': {
    'action': 'مراجعة واعتماد الميزانية التقديرية وسداد دفعة المورد',
  },
  'NA_STEP04_COMPLETE_PAYMENT_REQUEST_ACID': {
    'action': 'استكمال سداد المورد وطلب رقم ACID (STEP_05)',
  },
  'NA_STEP04_REVIEW_BUDGET_SUPPLIER_TRANSFER': {
    'action': 'مراجعة اعتمادات الميزانية والتحويل البنكي للمورد',
  },
  'NA_STEP05_REQUEST_ACID': {
    'action': 'طلب واستخراج رقم القيد الجمركي المبدئي (ACID) عبر منظومة نافذة',
  },
  'NA_STEP06_CONFIRM_BOOKING': {
    'action': 'تأكيد حجز الشحن مع الخط الملاحي أو وكيل الشحن الفائز',
  },
  'NA_STEP06_FOLLOW_BOOKING_CONFIRMATION': {
    'action': 'متابعة تأكيد حجز الشحن واستلام إشعار التأكيد (Booking Confirmation)',
  },
  'NA_STEP06_FOLLOW_BOOKING_CONFIRMATION_REF': {
    'action': 'متابعة تأكيد حجز الشحن واستلام إشعار التأكيد (Booking: {booking_no})',
  },
  'NA_STEP07_AUDIT_ALLOCATION_VGM': {
    'action': 'تدقيق بيانات تخصيص الحاويات وأوزان VGM ومراجعة مسودات مستندات الشحن',
  },
  'NA_STEP07_COMPLETE_CONTAINERS_VGM': {
    'action': 'استكمال أرقام الحاويات والأختام وأوزان VGM',
  },
  'NA_STEP07_FOLLOW_LOADING_PLAN': {
    'action': 'متابعة خطة التحميل وتوزيع الحاويات وشهادات VGM للشحنة (Booking: {booking_no})',
  },
  'NA_STEP08BL_MATCH_BL_PO_INVOICE': {
    'action': 'مراجعة وتدقيق بيانات البوليصة ومطابقتها مع أمر الشراء والفاتورة',
  },
  'NA_STEP08BL_REVIEW_DRAFT_BL': {
    'action': 'مراجعة وتدقيق مسودة بوليصة الشحن ومطابقتها مع الفاتورة (SH-02)',
  },
  'NA_STEP08COO_REVIEW_COO': {
    'action': 'مراجعة مسودة شهادة المنشأ والاتفاقيات التفضيلية',
  },
  'NA_STEP08PO_RECONCILE_INVOICE_PACKING_PO': {
    'action': 'مراجعة وتدقيق بنود الفاتورة والباكينج ومطابقة أمر الشراء',
  },
  'NA_STEP09_CARGOX_ENVELOPE': {
    'action': 'رفع واعتماد المظروف الرقمي وختم الوثائق عبر CargoX (SH-03)',
  },
  'NA_STEP09_FINAL_DOCS_APPROVAL': {
    'action': 'تدقيق ومراجعة الاعتماد الجمركي النهائي للأوراق',
  },
  'NA_STEP10_UPLOAD_APPROVED_TO_CARGOX': {
    'action': 'رفع المسودات المعتمدة وشهادات الفحص على منصة CargoX الرقمية',
  },
  'NA_SUBMIT_DOCS_BANK_FORM4': {
    'action': 'تقديم المستندات للبنك لاستخراج نموذج 4',
  },
  'NA_TRACK_DEMURRAGE_FREE_TIME': {
    'action': 'متابعة غرامات الحاويات وانتهاء فترات السماح',
  },
  'NA_TRACK_LAB_RESULTS': {
    'action': 'متابعة نتائج تحليل العينات بالجهات الرقابية والمعامل',
  },
  'NA_TR_BOOK_INLAND_TRANSPORT': {
    'action': 'تنسيق وحجز سيارات النقل الداخلي للمخزن (TR-01)',
  },
  'NA_TR_BOOK_INLAND_TRANSPORT_MONITOR_FREE_TIME': {
    'action': 'تنسيق وحجز سيارات النقل الداخلي للمخزن (TR-01) ومراقبة فترات السماح (TR-02)',
  },
  'NA_TR_CHECK_SEALS_ISSUE_GRN': {
    'action': 'التحقق من سلامة الأختام وإصدار إذن الإضافة GRN (TR-03)',
  },
  'NA_TR_FOLLOW_DISPATCH_FREE_TIME_RECEIVING': {
    'action': 'متابعة الصرف (TR-01) ورادار فترات السماح (TR-02) والاستلام المخزني (TR-03)',
  },
  'NA_TR_INSPECTION_DISCREPANCY_LANDED_COST': {
    'action': 'الفحص الفني ومحضر العجز والتلف (TR-04) وتكلفة الوصول (CLO-02)',
  },
  'NA_TR_RECEIVE_TRUCK_ISSUE_GRN': {
    'action': 'استلام الشاحنة وتفريغ الحاويات وإصدار إذن الإضافة GRN (TR-03)',
  },
  'NA_UPLOAD_CARGOX_PREPARE_DECLARATION_46': {
    'action': 'رفع المستندات الرقمية على CargoX وتجهيز الإقرار 46',
  },
  'NA_UPLOAD_DOCS_TO_CARGOX': {
    'action': 'رفع المستندات الرقمية على CargoX',
  },
  'NA_VALUATION_INSPECTION_SAMPLING': {
    'action': 'التثمين الجمركي والكشف وسحب العينات',
  },
  'NA_VERIFY_INVOICE_BL_MATCH': {
    'action': 'التحقق من تطابق البيانات بين الفاتورة والبوليصة',
  },
  'NA_VERIFY_QUANTITIES_DISCREPANCIES': {
    'action': 'التحقق من كميات البضاعة وتسوية الفروقات',
  },
  'NA_WAREHOUSE_READY_FOR_DISPATCH': {
    'action': 'مخزون المستودع جاهز للصرف',
  },

  'NOTIF_ACID_REQUEST_EXPIRY': {
    'title': 'تنبيه قرب انتهاء الرقم المبدئي ACID: {acid_number}',
    'body': 'رقم الـ ACID ({acid_number}) للشحنة متبقي عليه {days_left} أيام فقط قبل الشحن وتنتهي صلاحيته في {expiry_date}.',
  },
  'NOTIF_BUDGET_OVERRUN': {
    'title': 'تنبيه تجاوز ميزانية الشحنة: {import_file_code}',
    'body': 'المصروفات الفعلية المسجلة للشحنة {import_file_code} تجاوزت الميزانية التقديرية بنسبة {overrun_pct}% (الفعلي: {actual_amount} ج.م مقابل التقديري: {estimated_amount} ج.م). يرجى مراجعة الفروقات.',
  },
  'NOTIF_CARGOX_UPLOAD_DELAY': {
    'title': 'تنبيه تأخر رفع مستندات CargoX: {import_file_code}',
    'body': 'الشحنة {import_file_code} متوقع وصولها خلال {days_left} يوماً (ETA: {eta_date}) ولم يقم المورد {supplier_name} برفع أو اعتماد مظروف المستندات على CargoX. يرجى المتابعة العاجلة.',
  },
  'NOTIF_CERTIFICATE_EXPIRED': {
    'title': 'شهادة منتهية الصلاحية: {cert_type} ({holder_name})',
    'body': 'انتهت صلاحية شهادة {cert_type} رقم {cert_number} الخاصة بـ {holder_name} منذ {overdue_days} يوماً بتاريخ {expiry_date}. يرجى التجديد فوراً.',
  },
  'NOTIF_PO_INSTALLMENT_OVERDUE': {
    'title': 'تأخر استحقاق قسط أمر شراء: {po_number}',
    'body': 'القسط \'{installment_label}\' لأمر الشراء {po_number} متأخر بمقدار {overdue_days} يوم والمتبقي {remaining_amount} {currency_code}.',
  },
  'NOTIF_PSI_SET_AGREED_DATE': {
    'title': 'حدد موعد الفحص: {request_code}',
    'body': 'طلب الفحص قبل الشحن {request_code} لملف الشحنة {import_file_code} بدون موعد متفق عليه حتى الآن (تنبيه {alert_date}).',
  },
  'NOTIF_PSI_CONFIRM_INSPECTION': {
    'title': 'تأكد من المورد: هل تم الفحص؟ ({request_code})',
    'body': 'حلّ الموعد المتفق للفحص {agreed_date} للطلب {request_code} ({import_file_code}). تأكد من المورد هل تم الفحص أو أعد الجدولة مع ذكر السبب (تنبيه {alert_date}).',
  },
  'NOTIF_PSI_ETD_OVER_45D': {
    'title': 'تحذير: ETD يتجاوز 45 يوماً من الفحص ({request_code})',
    'body': 'موعد الإبحار المتوقع {etd_date} للشحنة {import_file_code} ({request_code}) يتجاوز تاريخ الفحص الفعلي {actual_date} بـ {gap_days} يوماً بدون تسجيل السفر الفعلي (تنبيه {alert_date}).',
  },
  'PSI_RESCHEDULE_REASON_REQUIRED': {
    'note': 'يجب كتابة سبب إعادة الجدولة عند تعديل موعد الفحص المتفق عليه.',
  },
  'PSI_ACTUAL_DATE_IN_FUTURE': {
    'note': 'تاريخ الفحص الفعلي {actual_date} لا يمكن أن يكون في المستقبل (تاريخ اليوم {today_date}).',
  },
  'D05_WAITING_INVALID_RANGE': {
    'note': 'وقت انتهاء التحميل لا يمكن أن يسبق وقت وصول الشاحنة.',
  },
  'D05_WAITING_INVALID_TERM': {
    'note': 'قيمة شرط انتظار التحميل غير صالحة للحقل {field}.',
  },
  'ROUTE_PREF_INSUFFICIENT_DATA': {
    'note': 'بيانات غير كافية لترشيح المسار ({matched_count}/{min_required_count} شحنة).',
  },
  'ETA_MANUAL_OVERRIDE_REASON_REQUIRED': {
    'note': 'يجب كتابة سبب واضح عند تعديل موعد الوصول المتوقع يدوياً فوق بيانات التتبع.',
  },
  'DEMURRAGE_DUPLICATE_MANUAL_AND_TRACKED': {
    'note': 'توجد جلسة تتبع أرضيات نشطة ({tracking_code}) للحاوية {container_number}؛ لا يمكن تسجيل قيد يدوي مكرر.',
  },
  'FREE_DAYS_TERMS_UNDETERMINED': {
    'note': 'شروط الأيام الحرة غير محددة؛ البنود الناقصة: {missing_terms}.',
  },
  'HOLIDAYS_CALENDAR_EMPTY_FOR_YEAR': {
    'note': 'لا توجد إجازات مسجلة في تقويم العطلات البنكية لسنة {year}؛ تم الاحتساب دون استبعاد إجازات لتلك السنة.',
  },
  'AUDIT_REASON_REQUIRED': {
    'note': 'يجب اختيار سبب تغيير نشط وصالح عند تعديل قيمة محفوظة.',
  },
  'AUDIT_REASON_INVALID': {
    'note': 'سبب التغيير \'{reason_code}\' غير موجود أو غير نشط.',
  },
  'AUDIT_REASON_DUPLICATE': {
    'note': 'كود سبب التغيير \'{reason_code}\' مسجل بالفعل.',
  },
  'AUDIT_REASON_NOT_FOUND': {
    'note': 'سبب التغيير رقم #{reason_id} غير موجود.',
  },
  'SMART_TASK_EVIDENCE_REQUIRED': {
    'note': 'يجب إرفاق دليل (رابط مرفق أو ملاحظة دليل) لإغلاق هذه المهمة.',
  },
  'SMART_TASK_NA_REASON_REQUIRED': {
    'note': 'يجب كتابة سبب لا يقل عن 5 أحرف لتحديد المهمة كـ غير منطبقة.',
  },
  'SMART_TASK_NA_MANAGER_REQUIRED': {
    'note': 'تحديد مهمة إلزامية أو مولدة تلقائياً كـ غير منطبقة يتطلب اعتماد المدير المخول.',
  },
  'SMART_TASK_INVALID_EXECUTION_KIND': {
    'note': 'نوع التنفيذ \'{execution_kind}\' غير صالح. القيم المسموحة: INTERNAL, EXTERNAL_FOLLOW_UP.',
  },
  'NOTIF_TASK_DUE_48H_REMINDER': {
    'title': 'مهمة مستحقة خلال 48 ساعة: {task_code}',
    'body': 'المهمة \'{title}\' ({task_code}) للملف {import_file_code} مستحقة بتاريخ {due_date}.',
  },
  'NOTIF_MANAGER_MORNING_DIGEST': {
    'title': 'الملخص التشغيلي الصباحي: {digest_date}',
    'body': 'ملخص يوم {digest_date}: {overdue_tasks_count} مهمة متأخرة و{daily_inspections_count} تنبيه فحص نشط.',
  },
  'NOTIF_CERTIFICATE_EXPIRING': {
    'title': 'شهادة قاربت على الانتهاء: {cert_type} ({holder_name})',
    'body': 'شهادة {cert_type} رقم {cert_number} الخاصة بـ {holder_name} متبقي عليها {days_left} يوماً وتنتهي بتاريخ {expiry_date}. يرجى التجديد قبل الانتهاء.',
  },
  'NOTIF_CHECKLIST_ETA_APPROACHING': {
    'title': 'تنبيه جاهزية قائمة التحقق قبل وصول الباخرة: {import_file_code}',
    'body': 'موعد وصول الباخرة المتوقع للشحنة {import_file_code} خلال {days_left} يوماً (ETA: {eta_date}) مع وجود {blocking_count} بند إلزامي معلق بقائمة التحقق. يرجى استيفاء المتطلبات لتجنب الاختناقات في الميناء.',
  },
  'NOTIF_CHECKLIST_GATE_BLOCKED': {
    'title': 'قائمة التحقق توقف الانتقال للمرحلة التالية: {import_file_code}',
    'body': 'الشحنة {import_file_code} لديها {blocking_count} بند إلزامي معلق في قائمة التحقق للمرحلة {target_phase}. تم تعليق الانتقال التلقائي أو اليدوي للمرحلة حتى التحقق أو منح استثناء رسمي.',
  },
  'NOTIF_COMPANY_IMPORTER_ID_EXPIRY': {
    'title': 'تنبيه انتهاء البطاقة الاستيرادية: {company_name}',
    'body': 'البطاقة الاستيرادية (رقم {importer_id}) متبقي عليها {days_left} يوماً وتنتهي في {expiry_date}. يرجى التجديد فوراً.',
  },
  'NOTIF_COMPANY_REGISTRATION_EXPIRY': {
    'title': 'تنبيه انتهاء السجل التجاري: {company_name}',
    'body': 'السجل التجاري (رقم {registration_number}) متبقي عليه {days_left} يوماً وينتهي في {expiry_date}.',
  },
  'NOTIF_CUSTOMS_FX_DROP': {
    'title': 'تنبيه انخفاض سعر الدولار الجمركي',
    'body': 'تم رصد انخفاض في سعر الصرف الجمركي للدولار بنسبة {change_pct}% (السعر الحالي: {current_rate} ج.م مقارنة بـ {previous_rate} ج.م). يرجى تحديث دراسات الرسوم الجمركية للشحنات الجارية.',
  },
  'NOTIF_CUSTOMS_FX_RISE': {
    'title': 'تنبيه ارتفاع سعر الدولار الجمركي',
    'body': 'تم رصد ارتفاع في سعر الصرف الجمركي للدولار بنسبة {change_pct}% (السعر الحالي: {current_rate} ج.م مقارنة بـ {previous_rate} ج.م). يرجى تحديث دراسات الرسوم الجمركية للشحنات الجارية.',
  },
  'NOTIF_CUSTOMS_FX_VOLATILITY': {
    'title': 'تنبيه تقلب سعر الدولار الجمركي',
    'body': 'تم رصد تغير في سعر الصرف الجمركي للدولار بنسبة {change_pct}% (السعر الحالي: {current_rate} ج.م مقارنة بـ {previous_rate} ج.م). يرجى تحديث دراسات الرسوم الجمركية للشحنات الجارية.',
  },
  'NOTIF_DEMURRAGE_ACTIVE': {
    'title': 'غرامات أرضيات نشطة: {import_file_code}',
    'body': 'شحنة {import_file_code} تتراكم عليها غرامات أرضيات بقيمة {fx_amount} دولار ({egp_amount} ج.م). يُرجى التدخل الفوري للتخليص والسحب.',
  },
  'NOTIF_DEMURRAGE_WARNING': {
    'title': 'تحذير أرضيات: {import_file_code}',
    'body': 'شحنة {import_file_code} متبقي لها {days_left} يوم قبل انتهاء فترة السماح وبدء احتساب الغرامات. الرجاء التعجيل في إجراءات التخليص.',
  },
  'NOTIF_DETENTION_RETURN_DEADLINE': {
    'title': 'تحذير مهلة إرجاع الحاويات الفارغة (Detention): {tracking_code}',
    'body': 'متبقي {days_left} يوماً على انتهاء فترة سماح الحاويات الفارغة للخط الملاحي {carrier_name} (بوليصة {bl_number}). يرجى إرجاع الحاويات لتفادي غرامات التأخير بالدولار.',
  },
  'NOTIF_DOCUMENT_SHORTAGE': {
    'title': 'نقص مستندي: {import_file_code}',
    'body': 'شحنة {import_file_code} وصلت أو قاربت الوصول لكن اكتمال المستندات {readiness_pct}% فقط ({verified_count}/7 مستندات). يُرجى استكمال الملف المستندي فوراً.',
  },
  'NOTIF_ETA_WITHOUT_CLEARANCE': {
    'title': 'ETA وشيك بدون تخليص: {import_file_code}',
    'body': 'شحنة {import_file_code} ستصل خلال {hours} ساعة ولم يُفتح لها ملف تخليص جمركي بعد. يُرجى المباشرة فوراً في إجراءات إقرار 46 ك.م.',
  },
  'NOTIF_FORM4_DELAY': {
    'title': 'تنبيه تأخر صدور نموذج 4 البنكي: {bank_name}',
    'body': 'طلب نموذج 4 مع بنك {bank_name} معلق منذ {pending_days} يوماً (مرجع: {bank_doc_code}). يرجى مراجعة البنك لتسريع الاعتماد قبل وصول البضاعة.',
  },
  'NOTIF_IMPORT_FILE_ACID_EXPIRY': {
    'title': 'تنبيه قرب انتهاء صلاحية ACID للشحنة: {import_file_code}',
    'body': 'رقم القيد الجمركي ({acid_number}) للشحنة ({import_file_code}) متبقي عليه {days_left} يوماً وينتهي في {expiry_date}. يرجى التمديد عبر نافذة لتفادي حظر الإفراج.',
  },
  'NOTIF_ORIGINALS_COLLECTION_DELAY': {
    'title': 'تنبيه تأخر استلام أصول المستندات: {import_file_code}',
    'body': 'البوليصة وأصول المستندات للشحنة {import_file_code} لم يتم استلامها بالكامل بينما موعد وصول الباخرة متبقي عليه {days_left} يوماً (ETA: {eta_date}). يرجى مراجعة تتبع شركة الشحن السريع.',
  },
  'NOTIF_REGULATORY_PENDING': {
    'title': 'تنبيه متطلبات رقابية وفحص مسبق: {import_file_code}',
    'body': 'الشحنة {import_file_code} تحتوي على أصناف (بند تعريفي: {hs_code}) تتطلب شهادة فحص مسبق أو موافقة رقابية ({authority_enum_regulatory_body}) ما زالت معلقة.',
  },

  'ODC_ORIGINALS_RECEIVED': {
    'title': 'تم استلام وتوثيق أصول المستندات البنكية — {collection_code}',
    'body': 'تم استلام وتوثيق كافة أصول المستندات البنكية للشحنة ({import_file_code}) بنسبة {completion_pct}% (الكود: {collection_code}). الملف جاهز للتخليص الجمركي.',
    'note': 'تم استلام وتوثيق أصول المستندات البنكية بالكامل (الكود: {collection_code}). الانتقال إلى نموذج 4 البنكي والتجهيز الجمركي.',
  },
  'ODC_TASK_ASSIGN_BROKER': {
    'title': 'تعيين المخلص الجمركي وإصدار التفويض الإلكتروني (CS-01) — {import_file_code}',
    'body': 'تم استلام وتوثيق أصول المستندات البنكية للشحنة ({import_file_code}) (جلسة {collection_code}). يرجى تعيين المخلص الجمركي وإصدار التفويض الإلكتروني للبدء في الإقرار 46.',
  },

  'REQ_TASK_COA': {
    'title': '[{import_file_code}] [ACID: {acid_number}] توفير شهادة التحليل والمطابقة المعملية (COA)',
    'body': 'استلام تقرير الاختبار الكيميائي/الميكانيكي من الشركة المصنعة',
  },
  'REQ_TASK_COO': {
    'title': '[{import_file_code}] [ACID: {acid_number}] استخراج وتدقيق شهادة المنشأ الأصلية',
    'body': 'يجب استلام وتدقيق شهادة المنشأ الأصلية لتطبيق المعاملة التفضيلية والإفراج الجمركي - الحالة الحالية: {status_enum_requirement_status}',
  },
  'REQ_TASK_COO_HS': {
    'title': '[{import_file_code}] [{hs_code}] [ACID: {acid_number}] استخراج وتدقيق شهادة المنشأ ({certificate_type})',
    'body': 'يجب استلام وتدقيق شهادة المنشأ للبند {hs_code} لتطبيق الإعفاء/التخفيض الجمركي - الحالة: {status_enum_requirement_status}',
  },
  'REQ_TASK_DECREE43': {
    'title': '[{import_file_code}] [ACID: {acid_number}] التحقق من تسجيل المصنع/المورد الأجنبي لدى GOEIC (قرار 43)',
    'body': 'البضاعة خاضعة للقرار الوزاري 43 لسنة 2016؛ يجب التحقق من قيد المصنع بالقائمة البيضاء لدى GOEIC قبل الشحن',
  },
  'REQ_TASK_DECREE43_HS': {
    'title': '[{import_file_code}] [{hs_code}] [ACID: {acid_number}] المورد يحتاج تسجيل مصنع بالقائمة البيضاء (قرار 43/2016)',
    'body': 'بند التعريفة {hs_code} يخضع للقرار الوزاري 43 لسنة 2016 والمورد غير مقيد بالقائمة البيضاء لدى GOEIC، ويلزم تسجيل المصنع أو استيفاء إعفاء معتمد قبل الشحن.',
  },
  'REQ_TASK_HALAL': {
    'title': '[{import_file_code}] [ACID: {acid_number}] توفير شهادة الحلال الرسمية',
    'body': 'توفير شهادة الحلال الصادرة من مركز معتمد من IS EG Halal',
  },
  'REQ_TASK_INSPECTION': {
    'title': '[{import_file_code}] [ACID: {acid_number}] إصدار شهادة الفحص قبل الشحن ({authority_enum_regulatory_body})',
    'body': 'الصنف يخضع للفحص الفني الإلزامي قبل الشحن في بلد المنشأ بواسطة {authority_enum_regulatory_body}',
  },
  'REQ_TASK_INSPECTION_HS': {
    'title': '[{import_file_code}] [{hs_code}] [ACID: {acid_number}] إصدار شهادة الفحص قبل الشحن ({authority_enum_regulatory_body})',
    'body': 'البند {hs_code} يخضع للفحص الفني الإلزامي قبل الشحن بواسطة {authority_enum_regulatory_body}',
  },
  'REQ_TASK_MSDS': {
    'title': '[{import_file_code}] [ACID: {acid_number}] توفير صحيفة بيانات سلامة المادة (MSDS) معتمدة ومحدثة',
    'body': 'توفير صحيفة MSDS للصنف لتحديد اشتراطات السلامة والتداول بالميناء والتخزين',
  },
  'REQ_TASK_PERMIT': {
    'title': '[{import_file_code}] [ACID: {acid_number}] استخراج الموافقة الاستيرادية المسبقة ({authority_enum_regulatory_body})',
    'body': 'يجب استخراج إذن/موافقة استيراد رسمية من {authority_enum_regulatory_body} قبل الشحن',
  },
  'REQ_TASK_PERMIT_HS': {
    'title': '[{import_file_code}] [{hs_code}] [ACID: {acid_number}] استخراج الموافقة الاستيرادية المسبقة ({authority_enum_regulatory_body})',
    'body': 'يجب استخراج إذن استيراد للبند {hs_code} من {authority_enum_regulatory_body} قبل الشحن',
  },

  'TASK_AUTO_PHASE_FOLLOW_UP': {
    'title': '{import_file_code} — {task_enum_phase_follow_up_task}',
    'body': 'مهمة توليد آلي من النظام للمتابعة: {task_enum_phase_follow_up_task}',
    'note': 'توليد تلقائي للشحنة {import_file_code}',
  },

  'TR_BOOKING_CONFIRMED': {
    'title': 'تم حجز سيارات النقل الداخلي (TR-01)',
    'body': 'تم حجز الشاحنة {truck_plate_number} لنقل الشحنة {import_file_code} من {pickup_location} إلى {destination_warehouse}. السائق: {driver_name} ({driver_phone}).',
  },
  'DOC_TASK_TAX_CODING_PULL': {
    'title': 'سحب شيت التكويد الضريبي من نافذة - {import_file_code}',
    'body': 'مطلوب من المستخلص الجمركي سحب شيت التكويد الضريبي من منصة نافذة تمهيداً لرفعه للمحاسب لشحنة {import_file_code}.',
  },
  'DOC_TASK_TAX_CODING_UPLOAD': {
    'title': 'رفع وتكويد شيت الأصناف الضريبي على منصة نافذة - {import_file_code}',
    'body': 'قام المستخلص بسحب شيت التكويد الضريبي. مطلوب من المحاسب استكمال التكويد ورفعه بحساب الشركة على نافذة لملف {import_file_code}.',
  },
  'DOC_TASK_ITEMS_VERIFY_BANK_LINK': {
    'title': 'سحب الأصناف للتأكد من التكويد والربط على بنك: {bank_name} - {import_file_code}',
    'body': 'تم رفع وتكويد شيت الأصناف بنجاح. مطلوب من المستخلص سحب الأصناف للتأكد من تمام التكويد، ثم ربط الشحنة على نافذة على {bank_name} لشحنة {import_file_code}.',
  },
  'DOC_TASK_ITEMS_VERIFY_SWIFT_BANK_LINK': {
    'title': 'سحب الأصناف للتأكد من التكويد والربط على البنك المنفذ للسويفت - {import_file_code}',
    'body': 'تم رفع وتكويد شيت الأصناف بنجاح. مطلوب من المستخلص سحب الأصناف للتأكد من تمام التكويد، ثم ربط الشحنة على نافذة على البنك المنفذ للسويفت لشحنة {import_file_code}.',
  },
  'DOC_TASK_FORM4_SUBMIT': {
    'title': 'تقديم ملف نموذج 4 لفرع بنك: {bank_name} - {import_file_code}',
    'body': 'تم استكمال التكويد الضريبي والربط على بنك {bank_name} على نافذة. جاهز لتقديم طلب نموذج 4 رسمياً للبنك ومتابعة الاعتماد لشحنة {import_file_code}.',
  },
  'DOC_REGULATORY_BODIES_DETECTED': {
    'title': 'عروض رقابية مكتشفة لشحنة {import_file_code}',
    'body': 'أظهر سحب الأصناف على نافذة وجود جهات عرض رقابية: {regulatory_bodies}. يرجى تجهيز ملف الفحص وسحب العينات مبكراً.',
  },
  'TR_TASK_TRACK_ARRIVAL_GRN': {
    'title': 'متابعة وصول الشاحنة للمستودع وإصدار إذن الإضافة GRN (TR-03)',
  },
  'TR_SEAL_BROKEN': {
    'title': 'إبلاغ عن كسر الختم الجمركي للشاحنة {truck_plate_number}',
    'body': 'وصلت الشاحنة {truck_plate_number} بختم جمركي مكسور/تالف ({seal_number}).',
    'note': 'تم الإبلاغ عن كسر الختم الجمركي {seal_number} عند الوصول.',
  },

  'WH_GRN_ISSUED': {
    'title': 'تم إصدار إذن الإضافة المخزني ({grn_code})',
    'body': 'وصلت بضاعة الشحنة {import_file_code} إلى {warehouse_name} وتم إصدار إذن الإضافة {grn_code}.',
    'note': 'تم استلام البضاعة في {warehouse_name} وإصدار إذن الإضافة {grn_code}.',
  },
  'WH_INSPECTION_PROTOCOL_APPROVED': {
    'title': 'محضر فحص المخزن ({protocol_no})',
    'body': 'اعتمدت {committee} محضر الفحص للشحنة {import_file_code}. القرار: {verdict_enum_warehouse_inspection_verdict} (المقبول: {accepted_qty}، العجز: {shortage_qty}، التالف: {damaged_qty}).',
  },
  'WH_INSPECTION_PROTOCOL_APPROVED_CLAIMS': {
    'title': 'محضر فحص المخزن ({protocol_no})',
    'body': 'اعتمدت {committee} محضر الفحص للشحنة {import_file_code}. القرار: {verdict_enum_warehouse_inspection_verdict} (المقبول: {accepted_qty}، العجز: {shortage_qty}، التالف: {damaged_qty}). مطالبة التأمين: {insurance_claim_ref}. إشعار مديونية المورد: {supplier_claim_ref}.',
  },
  'WH_TASK_INSPECTION_DISCREPANCY': {
    'title': 'الفحص الفني ومطابقة العجز والتلف (TR-04) — {grn_code}',
    'body': 'مطابقة كميات إذن الإضافة {grn_code} مع الفاتورة وتسجيل أي عجز أو تلف للشحنة {import_file_code}.',
  },
  'DOC_CHK_ACID_MATCH': {
    'note': 'رقم ACID مطابق تماماً',
  },
  'DOC_CHK_ACID_MISMATCH': {
    'note': 'رقم ACID في الفاتورة يختلف عن رقم ACID المسجل بالسستم!',
  },
  'DOC_CHK_AMOUNT_MATCH': {
    'note': 'القيمة الإجمالية والعملة متطابقة تماماً',
  },
  'DOC_CHK_AMOUNT_VARIANCE': {
    'note': 'فارق القيمة: {variance_amount} {currency} ({variance_pct}%)',
  },
  'DOC_CHK_CBM_MATCH': {
    'note': 'الحجم الإجمالي متطابق',
  },
  'DOC_CHK_CBM_VARIANCE': {
    'note': 'فارق الحجم: {difference_qty} م³ ({difference_pct}%)',
  },
  'PL_VARIANT_SUM_MISMATCH': {
    'note': 'مجموع طرود وقطع المتغيرات والألوان لا يتطابق مع البند الرئيسي في بيان العبوة',
  },
  'INV_AMOUNT_WORDS_MISMATCH': {
    'note': 'مبلغ الفاتورة المكتوب بالحروف لا يتطابق مع الإجمالي العددي',
  },
  'COO_BL_MARKS_MISMATCH': {
    'note': 'علامات الشحن في شهادة المنشأ لا تتطابق مع علامات بوليصة الشحن',
  },
  'DOC_CHK_CURRENCY_MISMATCH': {
    'note': 'اختلاف في العملة: مسجل بالسستم ({system_currency}) والمستخرج بالمستند ({document_currency})',
  },
  'DOC_CHK_GROSS_WEIGHT_MATCH': {
    'note': 'الوزن القائم متطابق',
  },
  'DOC_CHK_GROSS_WEIGHT_VARIANCE': {
    'note': 'فارق الوزن: {difference_qty} كجم ({difference_pct}%)',
  },
  'DOC_CHK_HS_CODE_MATCH': {
    'note': 'البند الجمركي مطابق',
  },
  'DOC_CHK_HS_CODE_MISMATCH': {
    'note': 'البند الجمركي المستخرج ({document_value}) يختلف عن المسجل ({system_value})',
  },
  'DOC_CHK_IMPORTER_MATCH': {
    'note': 'اسم المستورد مطابق',
  },
  'DOC_CHK_IMPORTER_MISMATCH': {
    'note': 'اسم المستورد المستخرج ({document_value}) يختلف عن المسجل ({system_value})',
  },
  'DOC_CHK_INVOICE_NO_MATCH': {
    'note': 'رقم الفاتورة مطابق تماماً لأمر الشراء والمنظومة',
  },
  'DOC_CHK_INVOICE_NO_MISMATCH': {
    'note': 'رقم الفاتورة بالمستند ({document_value}) يختلف عن رقم الفاتورة بالسستم ({system_value})!',
  },
  'DOC_CHK_NET_WEIGHT_MATCH': {
    'note': 'الوزن الصافي متطابق',
  },
  'DOC_CHK_NET_WEIGHT_VARIANCE': {
    'note': 'فارق الوزن الصافي: {difference_qty} كجم ({difference_pct}%)',
  },
  'DOC_CHK_PACKAGES_MATCH': {
    'note': 'عدد الطرود متطابق',
  },
  'DOC_CHK_PACKAGES_VARIANCE': {
    'note': 'فارق عدد الطرود: {difference_count} طرد',
  },
  'DOC_CHK_SUPPLIER_MATCH': {
    'note': 'اسم المورد مطابق',
  },
  'DOC_CHK_SUPPLIER_MISMATCH': {
    'note': 'اسم المورد المستخرج ({document_value}) يختلف عن المسجل بالسستم ({system_value})',
  },
  'DOC_CHK_TAX_ID_MATCH': {
    'note': 'الرقم الضريبي مطابق',
  },
  'DOC_CHK_TAX_ID_MISMATCH': {
    'note': 'اختلاف في الرقم الضريبي للمستورد.',
  },
  'DOC_COO_SIMILARITY': {
    'note': 'نسبة التشابه: {match_pct}%',
  },
  'DOC_COO_VALUE_NOT_FOUND': {
    'note': 'لم يتم العثور على القيمة في مسودة شهادة المنشأ',
  },
  'DOC_DRAFT_APPROVED_VALUE_MISMATCH': {
    'note': 'عدم تطابق! القيمة المعتمدة: \'{system_value}\' | قيمة المسودة: \'{draft_value}\'.',
  },
  'DOC_DRAFT_FIELD_MISSING': {
    'note': 'الحقل مطلوب ولم يتم استخراجه أو إدخاله في بيانات درافت البوليصة.',
  },
  'DOC_DRAFT_FUZZY_MATCH': {
    'note': 'مطابقة ذكية ممتازة بنسبة {match_pct}%.',
  },
  'DOC_DRAFT_NUMERIC_MATCH': {
    'note': 'مطابقة رقمية ممتازة (فرق {diff_pct}% ضمن نسبة السماح {tolerance_pct}%).',
  },
  'DOC_DRAFT_NUMERIC_UNVERIFIABLE': {
    'note': 'تعذر التحقق الرقمي من القيمة: {draft_value}',
  },
  'DOC_DRAFT_NUMERIC_VARIANCE': {
    'note': 'فرق أوزان يتجاوز نسبة السماح ({diff_pct}%). النظام: {system_qty} | الدرافت: {draft_qty}.',
  },
  'DOC_DRAFT_TEXT_MATCH': {
    'note': 'مطابقة نصية تامة 100%.',
  },
  'DOC_DRAFT_VALUE_FROM_DRAFT': {
    'note': 'تم استخراج القيمة من الدرافت ({draft_value}).',
  },
  'DOC_DRAFT_VALUE_MISMATCH': {
    'note': 'عدم تطابق! قيمة النظام: \'{system_value}\' | قيمة الدرافت: \'{draft_value}\'.',
  },
  'DOC_IBL_ACID_MATCH': {
    'note': 'رقم ACID الجمركي مطابق بنسبة 100%',
  },
  'DOC_IBL_ACID_MISMATCH': {
    'note': 'عدم تطابق رقم ACID يمنع الإفراج الجمركي ويوقف الشحنة فوراً.',
  },
  'DOC_IBL_ACID_NOT_EXTRACTED': {
    'note': 'لم يتم استخراج رقم ACID من الفاتورة أو البوليصة.',
  },
  'DOC_IBL_ARITHMETIC_MATCH': {
    'note': 'إعادة الحساب الرياضي لبنود الفاتورة مطابقة تماماً للإجمالي ({total_amount} {currency})',
  },
  'DOC_IBL_ARITHMETIC_MISMATCH': {
    'note': 'فارق حسابي: مجموع البنود المحسوب ({calculated_amount}) يختلف عن الإجمالي المعلن ({total_amount})',
  },
  'DOC_IBL_CONSIGNEE_MATCH': {
    'note': 'اسم المستورد متطابق قانونياً',
  },
  'DOC_IBL_CONSIGNEE_MISMATCH': {
    'note': 'اسم المستورد غير متطابق بين الفاتورة والبوليصة.',
  },
  'DOC_IBL_CONSIGNEE_NOT_EXTRACTED': {
    'note': 'تعذر استخراج اسم المستورد/المرسل إليه.',
  },
  'DOC_IBL_CURRENCY_MATCH': {
    'note': 'العملة موحدة ومطابقة عبر بنود الفاتورة والنظام ({currency})',
  },
  'DOC_IBL_CURRENCY_MISMATCH': {
    'note': 'تضارب في العملة: الفاتورة ({invoice_currency}) تختلف عن ملف الشحنة ({system_currency})',
  },
  'DOC_IBL_CONTAINERS_MATCH': {
    'note': 'أرقام الحاويات مطابقة تماماً',
  },
  'DOC_IBL_CONTAINERS_MISMATCH': {
    'note': 'عدم تطابق في أرقام الحاويات المسجلة بالفاتورة مع البوليصة.',
  },
  'DOC_IBL_CONTAINERS_DUMMY': {
    'note': 'تم رصد رقم حاوية مؤقت أو وهمي ({container_no}) يلزم تأكيد الرقم النهائي قبل الإدراج الجمركي',
  },
  'DOC_IBL_CONTAINERS_ISO_INVALID': {
    'note': 'رقم الحاوية ({container_no}) غير مطابق لرقم التحقق بمعيار ISO 6346 الدولي',
  },
  'DOC_IBL_GROSS_WEIGHT_EXCEEDS': {
    'note': 'فارق الوزن القائم يتجاوز نسبة التسامح المسموحة جمركياً.',
  },
  'DOC_IBL_GROSS_WEIGHT_MATCH': {
    'note': 'الوزن القائم متطابق وضمن النطاق المسموح به (<= {tolerance_pct}%)',
  },
  'DOC_IBL_HS_MATCH': {
    'note': 'كود البند الجمركي متطابق عبر المستندات والنظام',
  },
  'DOC_IBL_HS_MISMATCH': {
    'note': 'اختلاف في كود البند الجمركي بين الفاتورة ({invoice_hs}) والبوليصة ({bl_hs})',
  },
  'DOC_IBL_HS_NOT_EXTRACTED': {
    'note': 'لم يتم استخراج كود البند الجمركي من أحد المستندات',
  },
  'DOC_IBL_INCOTERMS_COHERENT': {
    'note': 'شرط التسليم {incoterm} متوافق مع سداد النولون ({freight_terms})',
  },
  'DOC_IBL_NET_WEIGHT_MATCH': {
    'note': 'الوزن الصافي متطابق',
  },
  'DOC_IBL_NET_WEIGHT_VARIANCE': {
    'note': 'يوجد فارق في الوزن الصافي بين الفاتورة ومسودة البوليصة.',
  },
  'DOC_IBL_NOTIFY_MATCH': {
    'note': 'بيانات الطرف المخطر متطابقة مع المستورد والمستندات',
  },
  'DOC_IBL_NOTIFY_MISMATCH': {
    'note': 'اختلاف في بيانات الطرف المخطر بين الفاتورة وبوليصة الشحن',
  },
  'DOC_IBL_NOTIFY_NOT_EXTRACTED': {
    'note': 'لم يتم استخراج بيانات الطرف المخطر من بوليصة الشحن',
  },
  'DOC_IBL_NOTIFY_PENDING_WARNING': {
    'note': 'الطرف المخطر يحتوي على عبارات معلقة (Please Advise / TBA) يلزم تعديلها وتأكيدها',
  },
  'DOC_IBL_PACKAGES_MATCH': {
    'note': 'عدد الطرود والبالتات متطابق تماماً',
  },
  'DOC_IBL_PACKAGES_MISMATCH': {
    'note': 'اختلاف في عدد الطرود أو وحدة التعبئة (كرتونة vs بالتة).',
  },
  'DOC_IBL_SEALS_CHECK': {
    'note': 'يرجى التأكد من رقم الرصاص الملاحي المثبت على الحاوية.',
  },
  'DOC_IBL_SEALS_MATCH': {
    'note': 'أرقام الرصاص الملاحي متطابقة',
  },
  'DOC_IBL_SHIPPER_MATCH': {
    'note': 'اسم المصدر متطابق في الفاتورة وبوليصة الشحن',
  },
  'DOC_IBL_SHIPPER_MISMATCH': {
    'note': 'اختلاف في اسم المصدر أو الشاحن بين الفاتورة والبوليصة.',
  },
  'DOC_IBL_SHIPPER_NOT_EXTRACTED': {
    'note': 'تعذر استخراج اسم الشاحن/المصدر.',
  },
  'DOC_IBL_TAX_ID_MATCH': {
    'note': 'رقم التسجيل الضريبي للمستورد مطابق',
  },
  'DOC_IBL_TAX_ID_MISMATCH': {
    'note': 'عدم تطابق البطاقة الضريبية يمنع مطابقة نافذة ونموذج 4.',
  },
  'DOC_IBL_TAX_ID_NOT_EXTRACTED': {
    'note': 'لم يتم استخراج البطاقة الضريبية للمستورد من المستندات.',
  },
  'DOC_INSPECTION_MATCH_RATE': {
    'note': 'نسبة التطابق: {match_pct}%',
  },
  'DOC_INSPECTION_OPTIONAL_NOT_INCLUDED': {
    'note': 'حقل غير إلزامي لم يتم تضمينه في مسودة الفحص',
  },
  'DOC_INSPECTION_VALUE_NOT_FOUND': {
    'note': 'لم يتم العثور على القيمة في مسودة شهادة الفحص المرفوعة',
  },
  'DOC_TOL_ARITHMETIC': {
    'note': 'دقة حسابية لبنود الفاتورة',
  },
  'DOC_TOL_CONTAINERS_EXACT': {
    'note': '0% (مطابقة تامة لأرقام الحاويات)',
  },
  'DOC_TOL_CURRENCY': {
    'note': '0% (تطابق تام للعملة)',
  },
  'DOC_TOL_EXACT': {
    'note': '0% (مطابقة حتمية تامة)',
  },
  'DOC_TOL_HS_CODE': {
    'note': 'مطابقة تصنيف البند الجمركي',
  },
  'DOC_TOL_ISO_CONTAINER': {
    'note': 'معيار ISO 6346 وفحص الحاويات المؤقتة',
  },
  'DOC_TOL_PACKAGES_EXACT': {
    'note': '0% (مطابقة عدد الطرود)',
  },
  'DOC_TOL_SEAL_MATCH': {
    'note': 'مطابقة رقم الرصاص',
  },
  'DOC_TOL_SIMILARITY': {
    'note': 'نسبة التشابه: {match_pct}%',
  },
  'DOC_TOL_TERMS_COHERENCE': {
    'note': 'توافق الشروط التجارية',
  },
  'DOC_TOL_WEIGHT_DIFFERENCE': {
    'note': 'الفرق: {difference_qty} كجم ({difference_pct}%)',
  },
  'CUSTOMS_FX_RATE_MISSING': {
    'note': 'لا يوجد سعر صرف جمركي للعملة {currency} بتاريخ {on_date}.',
  },
  'IR_ASSESSMENT_EXISTS': {
    'note': 'يوجد بالفعل تقييم متطلبات استيرادية نشط ({assessment_code}) لهذا الملف الاستيرادي.',
  },
  'OVER_SHIPPED': {
    'note': 'شحنة زائدة: تم شحن {shipped_qty} مقابل {ordered_qty} مطلوبة في أمر الشراء {po_number} البند {item_code}',
  },
  'PO_PL_DIMENSIONS_MISSING': {
    'note': 'البند رقم {line_num} ({item_code}): أبعاد الطرد غير مسجلة أو صفر؛ لا يمكن حساب الحجم (CBM) بدقة.',
  },
  'PO_PL_GROSS_BELOW_NET': {
    'note': 'البند رقم {line_num} ({item_code}): الوزن القائم للوحدة ({gross_qty} كجم) لا يمكن أن يقل عن الوزن الصافي ({net_qty} كجم).',
  },
  'PO_PL_HS_MISSING_IN_INVOICE': {
    'note': 'البند الجمركي \'{hs_code}\' موجود في قائمة التعبئة وغير موجود في الفاتورة التجارية.',
  },
  'PO_PL_HS_MISSING_IN_PACKING': {
    'note': 'البند الجمركي \'{hs_code}\' موجود في الفاتورة التجارية وغير موجود في قائمة التعبئة.',
  },
  'PO_PL_HS_QTY_MISMATCH': {
    'note': 'البند الجمركي \'{hs_code}\': كمية قائمة التعبئة ({packing_qty}) تختلف عن كمية الفاتورة ({invoice_qty}) [الفرق: {signed_difference}].',
  },
  'PO_PL_NEGATIVE_WEIGHT': {
    'note': 'البند رقم {line_num} ({item_code}): أوزان الوحدة لا يمكن أن تكون سالبة.',
  },
  'PO_PL_NO_ITEMS': {
    'note': 'لا توجد بنود قائمة تعبئة مسجلة لأمر الشراء هذا.',
  },
  'PO_PL_TOTAL_QTY_MISMATCH': {
    'note': 'عدم تطابق الكمية الإجمالية: إجمالي قطع قائمة التعبئة ({packing_qty}) يختلف عن إجمالي قطع الفاتورة ({invoice_qty}) [الفرق: {signed_difference}].',
  },
  'PO_INSTALLMENT_NOT_FOUND': {
    'note': 'قسط أمر الشراء رقم {installment_id} غير موجود أو غير مفعل.',
  },
  'PO_INSTALLMENT_PERCENTAGE_EXCEEDED': {
    'note': 'مجموع نسب الأقساط ({total_pct}%) لا يمكن أن يتجاوز 100%.',
  },
  'PO_INSTALLMENT_CUSTOM_DATE_REQUIRED': {
    'note': 'يجب تحديد تاريخ الاستحقاق الثابت عند اختيار حدث CUSTOM_DATE.',
  },
  'PO_INSTALLMENT_CUSTOM_DATE_FORBIDDEN': {
    'note': 'تاريخ الاستحقاق الثابت مسموح به فقط مع حدث CUSTOM_DATE.',
  },
  'PO_INSTALLMENT_INVALID_TRIGGER_EVENT': {
    'note': 'حدث استحقاق القسط \'{trigger_event}\' غير مدعوم.',
  },
  'PO_INSTALLMENT_ALREADY_PAID': {
    'note': 'القسط رقم {installment_id} مسدد بالكامل أو معفى بالفعل.',
  },
  'PO_INSTALLMENT_OVERPAYMENT': {
    'note': 'مبلغ الدفع ({payment_amount} {currency_code}) يتجاوز الرصيد المتبقي للقسط ({remaining_amount} {currency_code}).',
  },
  'PO_INSTALLMENT_BELOW_PAID': {
    'note': 'قيمة القسط ({new_amount} {currency_code}) لا يمكن أن تقل عن المبلغ المسدد بالفعل ({paid_amount} {currency_code}).',
  },
  'PO_INSTALLMENT_DELETE_LOCKED': {
    'note': 'لا يمكن حذف القسط رقم {installment_id} لوجود دفعات مسجلة أو ارتباطه بطلب صرف.',
  },
  'PO_INSTALLMENT_SCHEDULE_LOCKED': {
    'note': 'لا يمكن استبدال جدول الأقساط لأن ذلك سيحذف أقساطاً مسددة أو مرتبطة بطلب صرف ({installment_ids}).',
  },
  'PO_INSTALLMENT_PAYMENT_REQUEST_MISMATCH': {
    'note': 'طلب الصرف رقم {payment_request_id} لا يطابق أمر الشراء أو العملة ({currency_code}).',
  },
  'PO_INSTALLMENT_WAIVE_REASON_REQUIRED': {
    'note': 'يجب إدخال سبب واضح لإعفاء القسط.',
  },
  'PO_INSTALLMENT_TOTAL_BELOW_PAID': {
    'note': 'الإجمالي الجديد لأمر الشراء ({new_total_amount} {currency_code}) لا يمكن أن يقل عن إجمالي الأقساط المسددة ({paid_amount} {currency_code}).',
  },
  'PO_HAS_INSTALLMENT_PAYMENTS': {
    'note': 'لا يمكن حذف أمر الشراء {po_number} لوجود أقساط مسددة أو مرتبطة بطلبات صرف.',
  },
  'PO_INSTALLMENT_PO_NOT_EDITABLE': {
    'note': 'لا يمكن تعديل الأقساط عندما يكون أمر الشراء {po_number} في حالة \'{status}\'.',
  },
  'PREFILL_LINE_NO_HS': {
    'note': 'أمر الشراء {po_number} البند {item_code} بدون بند جمركي (HS Code) وتم تخطيه.',
  },
  'PREFILL_NO_HS': {
    'note': 'لم يتم العثور على بند جمركي (HS Code) للملف الاستيرادي {import_file_code}: أضف البند الجمركي في بنود أمر الشراء أو في الدراسة.',
  },
  'PREFILL_MIXED_CURRENCY': {
    'note': 'أوامر الشراء في هذا الملف الاستيرادي بعملات مختلفة ({currencies}): أدخل قيمة الشحنة والعملة يدوياً.',
  },
  'PO_ITEMS_ALLOCATED': {
    'note': 'بنود أمر الشراء {item_ids} لها شحنات مسجلة ولا يمكن حذفها؛ أرسل رقم البند (item_id) لتعديلها.',
  },
  'PO_NUMBER_TAKEN': {
    'note': 'رقم أمر الشراء {po_number} مستخدم بالفعل، يرجى إعادة المحاولة.',
  },
  'SCENARIO_SESSION_EXISTS': {
    'note': 'توجد بالفعل دراسة سيناريوهات شحن نشطة ({session_code}) لهذا الملف الاستيرادي.',
  },
  'SCENARIO_ITEMS_BOOKED': {
    'note': 'لا يمكن حذف خيارات الشحن ({item_ids}) المرتبطة بحجز شحن.',
  },
  'CONSULTATION_EXISTS': {
    'note': 'توجد بالفعل دراسة جمركية نشطة ({consultation_code}) لهذا الملف الاستيرادي.',
  },
  'CUSTOMS_MIXED_CURRENCY': {
    'note': 'أوامر الشراء في هذا الملف الاستيرادي بعملات مختلفة ({currencies}): إعادة الاحتساب تحتاج عملة واحدة لكل جانب.',
  },
  'FA_FX_RATE_MISSING': {
    'note': 'لا يوجد سعر صرف مسجل للعملة {currency_code}. أضفه من شاشة العملات.',
  },
  'FA_CURRENCY_MISSING': {
    'note': 'لا توجد عملة مسجلة لمبلغ {source}. حدد العملة أولاً.',
  },
  'FA_CURRENCY_UNKNOWN': {
    'note': 'العملة {currency_code} غير معرفة في شاشة العملات.',
  },
  'FA_SWIFT_CURRENCY_MISMATCH': {
    'note': 'عملة السويفت {swift_currency} لا تطابق عملة طلب الدفع {currency_code}.',
  },
  'FA_SWIFT_REF_ALREADY_USED': {
    'note': 'مرجع السويفت {swift_ref} مستخدم بالفعل في طلب الدفع {payment_code}.',
  },
  'FA_SWIFT_REF_REQUIRED': {
    'note': 'يجب إدخال الرقم المرجعي للسويفت قبل تسجيل السداد لطلب الصرف {payment_code}.',
  },
  'FA_SWIFT_BATCH_ALREADY_RECONCILED': {
    'note': 'دفعة السويفت {batch_code} تمت مطابقتها بالفعل مع طلب الدفع {payment_code}.',
  },
  'FA_SWIFT_BATCH_STATUS_INVALID': {
    'note': 'هذا الإجراء غير مسموح على دفعة السويفت {batch_code} وهي في حالة {status}.',
  },
  'FA_SWIFT_VALUE_DATE_INVALID': {
    'note': "تاريخ القيمة '{value}' في دفعة السويفت {batch_code} غير صالح أو غير مدخل بصيغة YYYY-MM-DD.",
  },
  'FA_PAYMENT_STATUS_INVALID': {
    'note': 'طلب الدفع {payment_code} في حالة {status}: الإجراء {action} غير مسموح.',
  },
  'FA_PAYMENT_LOCKED': {
    'note': 'لا يمكن تعديل أو حذف طلب دفع معتمد أو مدفوع ({payment_code}، {status}).',
  },
  'FA_PAYMENT_RATE_REQUIRED': {
    'note': 'عند تغيير عملة طلب الصرف {payment_code} يجب إدخال سعر الصرف الجديد للعملة {currency_code}.',
  },
  'FA_BUDGET_LOCKED': {
    'note': 'لا يمكن تعديل موازنة معتمدة أو تم استبدالها ({budget_code}، {status}): قم بمزامنتها لإنشاء مراجعة جديدة.',
  },
  'FA_BUDGET_STATUS_INVALID': {
    'note': 'لا يمكن اعتماد الموازنة {budget_code} وهي في حالة {status}.',
  },
  'FA_PAYMENT_DUPLICATE_TYPE': {
    'note': 'يوجد بالفعل طلب دفع مفتوح من نوع {payment_type} لهذا الملف ({payment_code}).',
  },
  'FA_BUDGET_DUPLICATE_FILE': {
    'note': 'توجد بالفعل موازنة للملف الاستيرادي {import_file_code}. عدّلها بدلاً من إنشاء موازنة جديدة.',
  },
  'FA_BUDGET_HARD_BLOCK': {
    'note': 'انحراف التكلفة بنسبة {variance_percentage}% في {field_name} يتجاوز الحد المسموح (حظر إلزامي): قم بمزامنة التكاليف أو اكتب مبرراً مكتوباً.',
  },
  'FA_BUDGET_SOD_DENIED': {
    'note': 'فصل المهام: المستخدم الذي عدّل التكاليف المصدرية لا يمكنه مزامنة الموازنة المعتمدة.',
  },
  'FA_BUDGET_SYNC_REVISION_CREATED': {
    'note': 'تم إنشاء مراجعة الموازنة {budget_code}، وتمت أرشفة النسخة المعتمدة كنسخة مستبدلة.',
  },
  'FA_BUDGET_SYNC_DONE': {
    'note': 'تمت مزامنة الموازنة {budget_code} مع التكاليف الفعلية؛ الحالة {status}.',
  },
  'FA_SWIFT_BATCH_CONFIRMED': {
    'note': 'تم تأكيد بيانات السويفت للدفعة {batch_code}؛ وأصبحت المطابقة متاحة.',
  },
  'FA_SWIFT_FILE_TOO_LARGE': {
    'note': 'حجم ملف السويفت يتجاوز الحد المسموح ({max_mb} ميجابايت).',
  },
  'FA_SWIFT_FILE_INVALID_BASE64': {
    'note': 'محتوى الملف المرفوع ليس بصيغة Base64 صحيحة.',
  },
  'FA_CODE_GENERATION_CONFLICT': {
    'note': 'الرقم المرجعي {reference_code} مستخدم بالفعل. يرجى إعادة المحاولة.',
  },
  'DOC_ACID_TRACKER_STATUS': {
    'note': 'حالة ACID: {status} (متبقي {days} يوم).',
  },
  'DOC_LEGAL_DOC_EXPIRED': {
    'note': '{doc_kind} رقم {doc_number} انتهت صلاحيته بتاريخ {expiry_date}: الشحن والإفراج الجمركي محظوران.',
  },
  'DOC_LEGAL_DOC_CRITICAL_BREACH': {
    'note': '{doc_kind} رقم {doc_number} تنتهي صلاحيته بتاريخ {expiry_date}، أي قبل أقل من 30 يوماً من تاريخ الوصول المتوقع {eta_date}.',
  },
  'DOC_LEGAL_DOC_EXPIRING_SOON': {
    'note': '{doc_kind} رقم {doc_number} تنتهي صلاحيته بتاريخ {expiry_date} (متبقي {days} يوم).',
  },
  'DOC_LEGAL_DOC_VALID': {
    'note': '{doc_kind} رقم {doc_number} ساري حتى {expiry_date}.',
  },
  'DOC_LEGAL_ACID_MISSING': {
    'note': 'لم يتم تسجيل تاريخ صلاحية ACID لهذه الشحنة بعد.',
  },
  'DOC_LEGAL_BANNER': {
    'note': 'تحذير حرج لسلامة الشحنة (تاريخ الوصول المتوقع + هامش 30 يوماً): يوجد عدد {critical_count} مستند يحتاج إلى إجراء.',
  },
  'DOC_INVOICE_BL_SYNCED': {
    'note': 'تمت مطابقة واعتماد الفاتورة {invoice_number} وبوليصة الشحن {draft_bl_number} ومزامنتهما مع الملف الاستيرادي والموافقات الجمركية.',
  },
  'DOC_INVOICE_BL_NOT_CERTIFIED': {
    'note': 'لا توجد جلسة مطابقة معتمدة للفاتورة والبوليصة لملف الاستيراد {import_file_id}: يجب اعتماد جلسة المطابقة أولاً قبل المزامنة.',
  },
  'ODC_COURIER_NOT_FOUND': {
    'note': 'شحنة البريد السريع {courier_no} غير مسجلة في جلسة المستندات الأصلية لهذا الملف. أضفها إلى الجلسة أولاً.',
  },
  'ODC_SESSION_NOT_FOUND': {
    'note': 'لا توجد جلسة تجميع مستندات أصلية للملف الاستيرادي {import_file_id}.',
  },
  'DCA_SESSION_FINAL_LOCKED': {
    'note': 'جلسة الاعتماد الجمركي {session_code} تم اعتمادها نهائياً ولا يمكن تعديلها.',
  },
  'DCA_SESSION_NOT_READY': {
    'note': 'لا يمكن اعتماد الجلسة: لم يتم تحديد حالات المستندات ({missing_statuses})؛ عدد تذاكر التصحيح المفتوحة: {open_tickets_count}.',
  },
  'DCA_TICKET_CLOSED': {
    'note': 'تذكرة التصحيح {ticket_code} مغلقة بالفعل ({status}).',
  },
  'DCA_SAME_REVIEWER': {
    'note': '{reviewer} قام بالفعل بالتوقيع على مستوى المراجعة الآخر في {approval_code}: المراجعة التجارية والمراجعة الجمركية تتطلبان مستخدمين مختلفين.',
  },
  'SDU_ACID_INVALID': {
    'note': 'رقم ACID المستخرج {acid_number} غير صحيح: يجب أن يتكون من 19 رقماً.',
  },
  'SDU_ACID_CONFLICT': {
    'note': 'رقم ACID المستخرج {acid_number} يختلف عن الرقم المسجل في الملف {import_file_code} ({current_acid_number}).',
  },
  'SDU_INVOICE_NUMBER_REQUIRED': {
    'note': 'رقم الفاتورة مطلوب لربط بيانات الفاتورة بملف الشحنة.',
  },
  'SDU_FILE_CLOSED': {
    'note': 'الملف الاستيرادي {import_file_code} في حالة {status}: لا يمكن تطبيق البيانات المستخرجة عليه.',
  },
  'SDU_INVOICE_APPLIED': {
    'note': 'تم تطبيق بيانات الفاتورة {invoice_no} على الملف {import_file_code}.',
  },
  'SDU_BL_APPLIED': {
    'note': 'تم تطبيق بيانات بوليصة الشحن على الشحنة {cargo_shipping_code} (عدد الحاويات: {containers_applied}).',
  },
  'SDU_EXTRACTED_ONLY': {
    'note': 'تم استخراج البيانات وهي جاهزة للاستخدام في ملف جديد.',
  },
  'SDU_NO_SHIPPING_RECORD': {
    'note': 'الملف الاستيرادي {import_file_code} ليس له سجل شحن نشط: أنشئه قبل تطبيق بيانات بوليصة الشحن.',
  },
  'XCHK_ACID_MISMATCH': {
    'note': 'عدم تطابق رقم ACID بين الفاتورة التجارية وبوليصة الشحن',
  },
  'XCHK_TAX_ID_MISMATCH': {
    'note': 'عدم تطابق الرقم الضريبي للمستورد المصري بين الفاتورة وبوليصة الشحن',
  },
  'XCHK_SHIPPER_MISMATCH': {
    'note': 'اسم الشاحن / المصدّر مختلف (نسبة التشابه {similarity_pct}%)',
  },
  'XCHK_CONSIGNEE_MISMATCH': {
    'note': 'اسم المستلم / المستورد مختلف (نسبة التشابه {similarity_pct}%)',
  },
  'XCHK_WEIGHT_OVER': {
    'note': 'فرق الوزن القائم {diff_kg} كجم ({variance_pct}%) يتجاوز الحد المسموح ({tolerance_pct}%)',
  },
  'XCHK_WEIGHT_MINOR': {
    'note': 'فرق بسيط في الوزن القائم قدره {diff_kg} كجم ({variance_pct}%) ضمن الحد المقبول',
  },
  'XCHK_PORTS_MISMATCH': {
    'note': 'ميناء الشحن أو ميناء التفريغ غير متطابق بالكامل',
  },
  'XCHK_INCOTERM_PREPAID_CONFLICT': {
    'note': 'تعارض في شروط الشحن: شرط الفاتورة {incoterm} بينما بوليصة الشحن نولون مدفوع مقدماً (Freight Prepaid)',
  },
  'XCHK_INCOTERM_COLLECT_CONFLICT': {
    'note': 'تعارض في شروط الشحن: شرط الفاتورة {incoterm} يشمل النولون بينما بوليصة الشحن نولون عند الوصول (Freight Collect)',
  },
  'XCHK_PACKAGES_MISMATCH': {
    'note': 'عدد الطرود مختلف بين الفاتورة ({invoice_packages}) وبوليصة الشحن ({bl_packages})',
  },
  'DD_SETTLEMENT_STALE': {
    'note': 'تمت إعادة احتساب غرامات التأخير للتتبع {tracking_code} لكن تسوية تكلفة الوصول الخاصة به مقفلة؛ لم يتم إعادة ترحيلها.',
  },
  'CC_RELEASE_RECORD_FILE_MISMATCH': {
    'note': 'سجل التخليص {clearance_id} لا يتبع الملف الاستيرادي {import_file_id}.',
  },
  'CC_DUTY_NOT_ASSESSED': {
    'note': 'لا يمكن تسجيل سداد الرسوم الجمركية قبل التقدير النهائي للرسوم (CL-02).',
  },
  'CC_DUTY_UNDERPAID': {
    'note': 'المبلغ المسدد {paid_amount} جنيه أقل من الرسوم الجمركية المقدرة {assessed_amount} جنيه.',
  },
  'CC_DUTY_NOT_PAID': {
    'note': 'لا يمكن إصدار الإفراج النهائي قبل سداد الرسوم الجمركية (CL-03).',
  },
  'CC_DUTY_PAID_AMOUNT_REQUIRED': {
    'note': 'مبلغ الرسوم الجمركية المسدد مطلوب ويجب أن يكون أكبر من صفر.',
  },
  'CC_ASSESS_REQUIRES_DECLARATION_46': {
    'note': 'لا يمكن تقدير الرسوم النهائية قبل تسجيل الإقرار الجمركي 46 (CS-03).',
  },
  'CC_UPDATE_NULL_NOT_ALLOWED': {
    'note': 'لا يمكن مسح هذه الحقول: {fields}.',
  },
  'CC_RESTORE_DUPLICATE_ACTIVE': {
    'note': 'لا يمكن الاستعادة: يوجد سجل تخليص نشط آخر ({clearance_code}) لهذا الملف.',
  },
  'CC_UNDER_BOND_NOT_ALLOWED': {
    'note': 'تم رفض الإفراج تحت الضمان: الشحنة مفرج عنها تحت الضمان بالفعل أو تم الإفراج النهائي عنها ({clearance_status}).',
  },
  'CC_INVOICE_FX_RATE_REQUIRED': {
    'note': 'سعر الصرف مطلوب للفاتورة بعملة {currency}.',
  },
  'CC_INVOICE_RECORD_FILE_MISMATCH': {
    'note': 'سجل التخليص {customs_clearance_id} لا يتبع الملف الاستيرادي {import_file_id}.',
  },
  'CC_ACID_EXPIRY_INVALID': {
    'note': 'تاريخ انتهاء ACID المسجل في الملف الاستيرادي {import_file_id} غير صحيح.',
  },
  'CC_REFERENCE_CODE_CONFLICT': {
    'note': 'تعذر إنشاء رقم مرجعي فريد بسبب عمليات حفظ متزامنة؛ يرجى إعادة المحاولة.',
  },
  'CC_RELEASE_QUARANTINE_LOCKED': {
    'note': 'لا يمكن إصدار الإفراج النهائي طالما {clearance_code} تحت قفل الحجر المعملي.',
  },
  'CC_REGULATORY_REQUIREMENTS_NOT_MET': {
    'note': 'لا يمكن إصدار الإفراج الجمركي: لم تكتمل موافقات الجهات الرقابية أو فحص ومعاينة البضاعة (GOEIC / سلامة الغذاء / الفحص الفني).',
  },
  'IF_FILE_ON_HOLD': {
    'note': 'ملف الشحنة {import_file_code} معلق ({hold_reason})؛ استأنف الملف قبل متابعة الإجراء.',
  },
  'IF_FILE_ALREADY_CLOSED': {
    'note': 'ملف الشحنة {import_file_code} مغلق بالفعل.',
  },
  'ITEM_CODE_ALREADY_EXISTS': {
    'note': 'كود الصنف مسجل بالفعل في دليل الأصناف.',
  },
  'ITEM_NOT_FOUND': {
    'note': 'الصنف غير مسجل أو محذوف.',
  },
  'ITEM_SUPPLIER_LINK_EXISTS': {
    'note': 'هذا الصنف مرتبط بالفعل بهذا المورد في كتالوج الأسعار.',
  },
  'SUPPLIER_NOT_FOUND': {
    'note': 'المورد الأجنبي غير موجود في الدليل.',
  },
  'TARIFF_NOT_FOUND': {
    'note': 'بند التعريفة الجمركية غير موجود أو غير مفعل.',
  },
  'CC_LAB_RESULT_ALREADY_FINAL': {
    'note': 'تم تسجيل نتيجة المعمل ورفع الحجر بالفعل، أو تم الإفراج النهائي عن الشحنة ({clearance_status}).',
  },
  'CC_ASSESSED_COMPONENTS_LOCKED': {
    'note': 'لا يمكن تعديل مكونات الرسوم بعد التقدير ({fields})؛ أعد تقدير الرسوم النهائية (CL-02).',
  },
  'CC_SETTLEMENT_LOCKED': {
    'note': 'لا يمكن تعديل فواتير التخليص بعد اعتماد تسوية تكلفة الوصول ({settlement_code}).',
  },
  'CC_ALREADY_RELEASED': {
    'note': 'تم الإفراج الجمركي النهائي عن هذه الشحنة ولا يمكن تعديل مراحل التخليص.',
  },
  'CC_ALREADY_PAID': {
    'note': 'تم سداد الرسوم الجمركية بالكامل لهذه الشحنة.',
  },
  'CC_DELETE_NOT_ALLOWED': {
    'note': 'لا يمكن حذف سجل التخليص الجمركي بعد سداد الرسوم أو صدور الإفراج النهائي.',
  },
  'CC_INVOICE_DUPLICATE': {
    'note': 'الفاتورة رقم \'{invoice_number}\' مسجلة بالفعل لنفس المورد على ملف الشحنة هذا.',
  },
  'CCQ_RFQ_STATUS_INVALID': {
    'note': 'حالة طلب عروض الأسعار \'{status}\' غير مسموحة؛ الترسية تتم من خلال إجراء الترسية فقط.',
  },
  'CCQ_RFQ_AWARDED': {
    'note': 'طلب عروض الأسعار تمت ترسيته بالفعل ولا يمكن تعديله أو حذفه أو ترسيته مجدداً.',
  },
  'CCQ_RFQ_CANCELLED': {
    'note': 'طلب عروض الأسعار {rfq_code} ملغي ولا يمكن ترسيته.',
  },
  'CCQ_QUOTE_EXPIRED': {
    'note': 'انتهت صلاحية عرض السعر بتاريخ {validity_date}.',
  },
  'CCQ_AWARDED_QUOTE_DELETE': {
    'note': 'لا يمكن حذف عرض السعر الذي تمت ترسيته.',
  },
  'CCQ_PRICE_LIST_DATE_RANGE': {
    'note': 'بداية الصلاحية {effective_from} بعد نهايتها {effective_to}.',
  },
  'SS_FX_RATE_MISSING': {
    'note': 'لا يوجد سعر صرف تجاري مسجل للعملة {currency} في تاريخ {on_date}.',
  },
  'WR_GRN_EXISTS': {
    'note': 'يوجد بالفعل إذن إضافة مخزنية (GRN) نشط ({grn_code}) لهذا الملف الاستيرادي.',
  },
  'WR_GRN_LINE_UNBALANCED': {
    'note': 'البند {item_code}: المقبول {accepted_qty} + العجز {shortage_qty} + التالف {damaged_qty} يجب أن يساوي الكمية المفوترة {invoiced_qty}.',
  },
  'WR_VERDICT_INVALID': {
    'note': 'قرار الفحص \'{verdict}\' غير معروف.',
  },
  'WR_VERDICT_INCONSISTENT': {
    'note': 'لا يمكن قبول الشحنة بالكامل مع وجود عجز {shortage_qty} وتالف {damaged_qty}.',
  },
  'WR_VERDICT_INCONSISTENT_EXPECTED': {
    'note': 'قرار الفحص {verdict} لا يتوافق مع نتيجة الفحص (المتوقع {expected_verdict}).',
  },
  'WR_STATUS_INVALID': {
    'note': 'حالة إذن الإضافة المخزنية \'{status}\' غير معروفة.',
  },
  'WR_DISCREPANCY_TYPE_INVALID': {
    'note': 'نوع الفرق \'{discrepancy_type}\' غير معروف.',
  },
  'WR_CLAIM_CURRENCY_INVALID': {
    'note': 'رمز عملة المطالبة \'{currency_code}\' غير صالح أو غير نشط.',
  },
  'WR_FIELD_NOT_EDITABLE': {
    'note': 'لا يمكن تعديل الحقل \'{field_name}\' مباشرة.',
  },
  'WR_STATUS_CHANGE_NOT_ALLOWED': {
    'note': 'لا يمكن تغيير حالة إذن الاستلام من \'{current_status}\' إلى \'{target_status}\'.',
  },
  'WR_CUSTOMS_NOT_RELEASED': {
    'note': 'لا يمكن إنشاء إذن استلام للملف {import_file_code}: يلزم وجود إفراج جمركي أو إذن إفراج تحت التحفظ.',
  },
  'WR_GRN_LOCKED': {
    'note': 'إذن الاستلام {grn_code} مقفل (محضر فحص معتمد أو مطالبات أو حظر جمركي نشط) ولا يمكن حذفه.',
  },
  'WR_DATE_IN_FUTURE': {
    'note': 'تاريخ الفحص لا يمكن أن يكون في المستقبل (أكثر من 24 ساعة).',
  },
  'IT_BOOKING_EXISTS': {
    'note': 'يوجد بالفعل حجز نقل داخلي نشط ({transport_code}) لبوليصة النقل {waybill_number} في هذا الملف.',
  },
  'IT_CARRIER_INVALID': {
    'note': 'شركة النقل رقم {carrier_id} غير موجودة أو غير نشطة.',
  },
  'IT_TRUCK_TYPE_INVALID': {
    'note': 'نوع الشاحنة \'{truck_type}\' غير صالح.',
  },
  'IT_SEAL_REQUIRED': {
    'note': 'رقم الختم مطلوب عند الإبلاغ عن كسر أو تلف الختم.',
  },
  'IT_DATE_IN_FUTURE': {
    'note': 'موعد {field_name} لا يمكن أن يكون في المستقبل بأكثر من 24 ساعة.',
  },
  'IT_STATUS_INVALID': {
    'note': 'حالة النقل الداخلي \'{status}\' غير معروفة.',
  },
  'IT_TRANSITION_NOT_ALLOWED': {
    'note': 'لا يمكن تسجيل {action} بينما الحجز في حالة \'{current_status}\'.',
  },
  'FC_ALREADY_CLOSED': {
    'note': 'الملف الاستيرادي {import_file_code} مغلق بالفعل. أعد فتحه أولاً.',
  },
  'LIST_SORT_FIELD_INVALID': {
    'note': 'حقل الترتيب \'{field}\' غير معروف. الحقول المسموح بها: {allowed}.',
  },
  'CURRENCY_NOT_FOUND': {
    'note': 'العملة الكود \'{currency}\' غير مسجلة في النظام.',
  },
  'CURRENCY_RATE_MISSING': {
    'note': 'لا يوجد سعر صرف مسجل للعملة \'{currency}\' من نوع \'{rate_type}\' بتاريخ {as_of_date}.',
  },
  'CURRENCY_RATE_EXISTS': {
    'note': 'يوجد سعر صرف نشط بالفعل للعملة {currency} بتاريخ {effective_date}. فعّل خيار الاستبدال replace=true للتحديث.',
  },
  'CURRENCY_BASE_EXISTS': {
    'note': 'العملة الأساسية ({base_currency}) مسجلة بالفعل؛ لا يمكن تعيين عملة أساسية ثانية.',
  },
  'PORT_TERMINAL_RATE_EXISTS': {
    'note': 'يوجد بالفعل سعر أرضيات للمحطة {terminal_code} لحاوية {container_size} يسري من {effective_date}. عدّل السعر الموجود أو اختر تاريخ سريان مختلفاً.',
  },
  'CT_CUSTOMS_RATE_MISSING': {
    'note': 'لا يوجد سعر صرف جمركي مسجل للعملة \'{currency}\' بتاريخ {on_date}.',
  },
  'TRM_INVALID_HS': {
    'note': 'البند الجمركي \'{hs_code}\' غير صالح: لازم 4 أرقام على الأقل.',
  },
  'TRM_INVALID_ORIGIN': {
    'note': 'بلد المنشأ \'{origin_country}\' لازم يكون رمز ISO من حرفين.',
  },
  'TRM_BASIS_FIELDS_MISSING': {
    'note': 'أساس الحساب {duty_basis} محتاج النسبة المئوية أو المبلغ الثابت وعملته.',
  },
  'TRM_INVALID_DATES': {
    'note': 'تاريخ نهاية السريان ({effective_to}) قبل تاريخ بدايته ({effective_from}).',
  },
  'TRM_OVERLAP': {
    'note': 'التدبير {measure_code} مسجل لنفس البند وبلد المنشأ والمصدّر في نفس الفترة.',
  },
  'TRM_NOT_FOUND': {
    'note': 'تدبير الحماية التجارية رقم {measure_id} غير موجود.',
  },
  'CT_TRADE_REMEDY_ORIGIN_MISSING': {
    'note': 'البند {hs_code} عليه تدبير {measure_type} حسب بلد المنشأ؛ حدّد بلد المنشأ لحساب الرسم.',
  },
  'CT_TRADE_REMEDY_EXPORTER_MISSING': {
    'note': 'تدبير {measure_type} على البند {hs_code} محدد لمصدّرين بعينهم؛ حدّد اسم المصدّر لحساب الرسم.',
  },
  'CT_TRADE_REMEDY_QTY_MISSING': {
    'note': 'رسم الحماية على البند {hs_code} محسوب على أساس {duty_basis}؛ أدخل الوزن أو الكمية الفعلية للصنف.',
  },
  'CT_TRADE_REMEDY_DEPOSIT': {
    'note': 'حصيلة رسوم الحماية التجارية ({decree_refs}) تُورَّد لحساب وزارة الاستثمار والتجارة الخارجية.',
  },
  'CT_TRADE_REMEDY_RATE_MISSING': {
    'note': 'البند {hs_codes} عليه إشارة رسوم إغراق أو تدابير وقائية لكن مفيش تدبير ساري مسجل، فالرسم مش داخل في الحساب. سجّل القرار في تدابير الحماية التجارية.',
  },
  'CT_AGREEMENT_DATA_INVALID': {
    'note': 'بيانات اتفاقية التجارة التفضيلية غير صحيحة ({reason}).',
  },
  'CT_TARIFF_RATE_MISSING': {
    'note': 'نسبة رسوم التعريفة الجمركية المطلوبة غير مسجلة للبند الجمركي {hs_code}.',
  },
  'IMPORT_FILE_CLOSED': {
    'note': 'ملف الشحنة {import_file_code} مغلق نهائياً ولا يمكن تعديل بياناته. يلزم إعادة فتحه أولاً.',
  },
  'IF_STATUS_TRANSITION_INVALID': {
    'note': 'لا يمكن تغيير حالة ملف الشحنة من \'{from}\' إلى \'{to}\'.',
  },
  'FC_CLOSURE_BLOCKED': {
    'note': 'لا يمكن إغلاق الملف: الشروط التالية غير مستوفاة: {blocking}.',
  },
  'FC_EXPORT_BLOCKED': {
    'note': 'لا يمكن تصدير واعتماد الملف الشامل: الشروط التالية غير مستوفاة: {blocking}.',
  },
  'FC_CLOSED_RECORD_LOCKED': {
    'note': 'سجل الإغلاق {closure_code} يتبع ملفاً مغلقاً: أعد فتح الملف أولاً.',
  },
  'FC_CLOSURE_EXISTS': {
    'note': 'لا يمكن الاستعادة: يوجد سجل إغلاق نشط آخر ({closure_code}) لهذا الملف.',
  },
  'FC_STATUS_INVALID': {
    'note': 'يمكن إعادة سجل الإغلاق إلى حالة مسودة فقط.',
  },
  'CURRENCY_CODE_UNKNOWN': {
    'note': 'رمز العملة غير معروف أو غير نشط \'{currency_code}\'.',
  },
  'SETTLEMENT_FX_RATE_CHANGED': {
    'note': 'تغيّر سعر الصرف للعملة {currency} بتاريخ {on_date} منذ تأكيد التسوية (المؤكد: {confirmed_rate}، الحالي: {live_rate}). يرجى إعادة تأكيد تسوية الفواتير قبل الاعتماد.',
  },
  'SETTLEMENT_FX_RATE_MISSING': {
    'note': 'لا يوجد سعر صرف مسجل للعملة {currency} بتاريخ {on_date}. يرجى إدخال سعر الصرف في شاشة العملات قبل احتساب التسوية.',
  },
  'SETTLEMENT_NOT_EDITABLE': {
    'note': 'التسوية {settlement_code} في حالة {status} ولا يمكن تعديلها أو إعادة احتسابها.',
  },
  'SETTLEMENT_COST_ALREADY_APPROVED': {
    'note': 'تكلفة الوصول الفعلية للملف الاستيرادي {import_file_code} معتمدة بالفعل ({status}).',
  },
  'SETTLEMENT_DUPLICATE_ACTIVE': {
    'note': 'لا يمكن الاستعادة: توجد تسوية نشطة أخرى ({settlement_code}) لهذا الملف الاستيرادي.',
  },
  'INVOICES_ALREADY_SETTLED': {
    'note': 'فواتير الملف {import_file_code} تمت تسويتها بالفعل ({status}).',
  },
  'JOURNAL_UNBALANCED': {
    'note': 'قيد اليومية غير متوازن بفارق {difference} جنيه ولا يمكن تصديره.',
  },
  'SETTLEMENT_LINE_NO_HS': {
    'note': 'البند {item_code} ليس له بند جمركي (HS Code): تم استبعاده من التقدير الجمركي.',
  },
  'SETTLEMENT_LINE_ZERO_VALUE': {
    'note': 'البند {item_code} ليس له قيمة: تم استبعاده من التقدير الجمركي.',
  },
  'SETTLEMENT_PO_NOT_ALLOCATED': {
    'note': 'أمر الشراء {po_number} مخصص لشحنات أخرى وليس له حصة في هذا الملف.',
  },
  'PAYMENT_STATUS_UNKNOWN': {
    'note': 'الفاتورة {invoice_no} مسددة جزئياً لكن المبلغ المسدد غير معروف: تم احتسابها كغير مسددة.',
  },
  'ESTIMATE_UNAVAILABLE': {
    'note': 'تكلفة الوصول التقديرية غير متاحة ({reason})؛ يتم احتساب الانحرافات مقابل صفر.',
  },
  'SETTLEMENT_UNPAID_INVOICE': {
    'note': 'رصيد غير مسدد لـ {party_name}: {amount} جنيه (الفاتورة {invoice_no}).',
  },
  'WHT_RATE_MISSING_WARNING': {
    'note': 'لا توجد نسبة ضريبة خصم من المنبع ({tax_code}) سارية بتاريخ {on_date}: لا يوجد خصم على الفاتورة {invoice_no}.',
  },
  'WHT_RATE_NOT_CONFIGURED': {
    'note': 'لا توجد نسبة ضريبة خصم من المنبع ({tax_code}) سارية بتاريخ {on_date} لفاتورة التخليص {invoice_code}: قم بضبط النسبة أو أدخل المبلغ المخصوم في الفاتورة.',
  },
  'WHT_FOREIGN_FORBIDDEN': {
    'note': 'لا يجوز تطبيق الخصم من المنبع على مورد أجنبي.',
  },
  'WHT_PROVIDER_REQUIRED': {
    'note': 'اختر مورداً مسجلاً قبل تطبيق الخصم من المنبع.',
  },
  'WHT_VAT_INVALID': {
    'note': 'تحقق من قيمة ضريبة القيمة المضافة ومبلغ الفاتورة ونسبة الخصم.',
  },
  'WHT_VAT_REQUIRED': {
    'note': 'أدخل قيمة ضريبة القيمة المضافة للفاتورة الشاملة للضريبة قبل تطبيق الخصم من المنبع.',
  },
  'INVOICE_PAYMENT_REVIEW': {
    'note': 'شروط دفع الفاتورة (الدفعة المقدمة أو الضريبة أو تعدد الصافي) تتطلب مراجعة يدوية قبل التطبيق.',
  },
  'LINE_ARITHMETIC_MISMATCH': {
    'note': 'حاصل ضرب الكمية في سعر الوحدة لا يطابق إجمالي البند المطبوع؛ تلزم المراجعة اليدوية.',
  },
  'RECALC_NO_VARIANCE': {
    'note': 'لا توجد انحرافات: جميع التكاليف مطابقة للمصادر الحية.',
  },
  'RECALC_SOFT_VARIANCE': {
    'note': 'تم رصد انحرافات في التكلفة أقل من {threshold}%. يمكنك المزامنة مع تحذير.',
  },
  'RECALC_HARD_BLOCK': {
    'note': 'تم رصد انحراف أعلى من {threshold}%. يلزم تقديم مبرر مكتوب.',
  },
  'RECALC_APPLIED': {
    'note': 'تم تطبيق إعادة الاحتساب ({action_taken}).',
  },
  'RECALC_RATE_MISSING': {
    'note': 'تعذرت مقارنة بعض البنود: لا يوجد سعر صرف لعملتها ({fields}).',
  },
  'RECALC_FREIGHT_MISSING': {
    'note': 'لم يتم تحديد قيمة النولون في طلب إعادة الاحتساب؛ تم احتساب القيمة سيف (CIF) بنولون صفري.',
  },
  'CT_SIMULATION_NO_LINES': {
    'note': 'لا توجد أصناف بها بند جمركي وقيمة لاحتساب الرسوم التقديرية.',
  },
  'CT_SIMULATION_NO_BROKER': {
    'note': 'لا يوجد مخلص جمركي معين لملف الاستيراد؛ لم يتم إنشاء جلسة استشارة جمركية.',
  },
  'SYSPARAM_UNKNOWN': {
    'note': 'معامل النظام \'{param_key}\' غير معروف أو غير موجود.',
  },
  'SYSPARAM_INVALID_VALUE': {
    'note': 'قيمة غير صالحة لمعامل النظام \'{param_key}\': {reason}',
  },
  'ACTUAL_SOURCE_MISSING': {
    'note': 'بند المصروفات \'{bucket}\' له قيمة تقديرية {estimated_egp} جنيه بدون فواتير فعلية مصدرية.',
  },
  'ACTUAL_WH_ARRIVAL': {
    'note': 'تاريخ الوصول الفعلي للمخزن.',
  },
  'ALLOCATION_BASIS_INCOMPLETE': {
    'note': 'أساس التوزيع \'{rule}\' لبند {bucket} غير مكتمل (قيم ناقصة في {item_codes})؛ تم الرجوع للتوزيع حسب القيمة.',
  },
  'CC_ACTUAL_DUTY_ZERO_CONFLICT': {
    'note': 'تعارض في إجمالي الرسوم الجمركية الفعلية: المصدر نافذة فعلي والقيمة الفعلية صفر أو مفقودة بينما المستحق أو المدفوع أو مجموع المكونات أكبر من صفر.',
  },
  'CC_ACTUAL_DUTY_ALREADY_VERIFIED': {
    'note': 'لا يمكن استبدال القيم الجمركية الفعلية المعتمدة للإقرار ({declaration_46_no}) بتقدير جديد.',
  },
  'CC_BANK_LINK_MOCK_DISABLED': {
    'note': 'تأكيد الربط البنكي المحاكى من نافذة معطّل في هذه البيئة. يُرفض دائماً في الإنتاج، ويتطلب تفعيل ALLOW_MOCK_BANK_LINK=true صراحةً في بيئات غير الإنتاج.',
  },
  'CC_BANK_LINK_PRECONDITIONS_FAILED': {
    'note': 'تم استلام رسالة قبول الربط البنكي وحفظها بحالة معلقة لحين استيفاء شروط المرحلة السابقة قبل فتح إجراءات التخليص.',
  },
  'CC_BANK_LINK_REQUIRES_TARIFF_CODING': {
    'note': 'لا يمكن قبول ربط البنك على نافذة قبل استكمال التكويد الجمركي للأصناف (tariff_coding_date).',
  },
  'CC_RECONCILE_DUPLICATE_REQUEST': {
    'note': 'تم تنفيذ طلب تسوية مكونات الرسوم بهذا المفتاح ({idempotency_key}) مسبقًا.',
  },
  'CC_RECONCILE_LOCAL_ESTIMATE_FORBIDDEN': {
    'note': 'لا يمكن تسوية مكونات الرسوم الجمركية لسجل مصدره تقدير محلي (LOCAL_ESTIMATE).',
  },
  'CC_RECONCILE_NULL_SOURCE_NEEDS_REVIEW': {
    'note': 'السجل غير موثق بمصدر NAFEZA_ACTUAL. أكّد مطابقة مستند نافذة مع رقم المطالبة أو السداد للترقية، أو أكّد المراجعة الإدارية التاريخية للسجلات القديمة.',
  },
  'CC_RECONCILE_TOTAL_MISMATCH': {
    'note': 'مجموع مكونات الرسوم الجمركية السبعة لا يطابق إجمالي الجمارك المعتمد ضمن هامش 0.01 ج.م.',
  },
  'CHECKLIST_GATE_BLOCKED': {
    'note': 'تم إيقاف الانتقال: يوجد {blocking_count} بند إلزامي معلق في قائمة التحقق للمرحلة {target_phase}.',
  },
  'DYNAMIC_WH_ESTIMATE': {
    'note': 'التاريخ المتوقع للوصول للمخزن (محسوب).',
  },
  'EMPTY_CONTAINER_RETURN': {
    'note': 'تاريخ إعادة الحاوية الفارغة.',
  },
  'FA_EGP_RATE_NOT_ONE': {
    'note': 'عند الدفع بالجنيه المصري يجب أن يكون سعر الصرف 1.0 (القيمة المرسلة {exchange_rate}).',
  },
  'FA_PAYMENT_CURRENCY_MISMATCH': {
    'note': 'عملة طلب الصرف {request_currency} لا تطابق عملة أمر الشراء {po_currency}.',
  },
  'FA_PAYMENT_EXCEEDS_PO': {
    'note': 'مبلغ الصرف {requested} يتجاوز سقف أمر الشراء {po_number} (الإجمالي {po_total}، المرتبط بالفعل {committed}).',
  },
  'INVOICES_NOT_READY': {
    'note': 'جاهزية تسوية الفواتير ({readiness}%) أقل من 100% بسبب فواتير غير مسددة ({unpaid_count}). يرجى تأكيد السداد أو الإقرار بالمبالغ غير المسددة.',
  },
  'INVOICES_NOT_SETTLED': {
    'note': 'لا يمكن اعتماد التكلفة الفعلية قبل تسوية فواتير الشحنة (الحالة: {status}).',
  },
  'LOG_SITE_DELIVERY_ETA_CHANGED': {
    'title': 'تحديث موعد الوصول المتوقع للموقع: {site_arrival} - {import_file_code}',
    'body': 'تم تحديث موعد وصول الباخرة {vessel_name} للميناء من {old_eta} إلى {new_eta}. الوصول المتوقع للموقع: {site_arrival} (+{total_buffer_days} يوم هامش زمني: 5 أيام نموذج 4، 7 أيام تخليص جمركي، 1 يوم نقل داخلي).',
  },
  'LOG_TASK_DELIVERY_ORDER': {
    'title': 'سداد مصاريف التوكيل الملاحي واستلام إذن التسليم (D/O) - {import_file_code}',
    'body': 'وصلت الباخرة {vessel_name} إلى {port_name}. يرجى سداد مصاريف الحاويات والتوكيل للحصول على إذن التسليم قبل بدء الأرضيات.',
  },
  'LOG_VESSEL_ARRIVED_PORT': {
    'title': 'رست الباخرة في {port_name} - {import_file_code}',
    'body': 'رست الباخرة {vessel_name} في {port_name}. بدأ احتساب أيام السماح للأرضيات. يرجى سداد مصاريف التوكيل الملاحي واستلام إذن التسليم.',
    'note': 'رست الباخرة {vessel_name} في {port_name} بتاريخ {arrival_date}.',
  },
  'OPEN_TASKS_BYPASSED': {
    'note': 'تم تجاوز {count} مهمة مفتوحة عند التخطي الإجباري.',
  },
  'PO_HAS_ALLOCATIONS': {
    'note': 'لا يمكن حذف أمر الشراء لوجود تخصيصات شحن مسجلة عليه.',
  },
  'PO_NOT_EDITABLE': {
    'note': 'لا يمكن تعديل أمر الشراء أو التخصيص عليه وهو في الحالة \'{status}\'.',
  },
  'SETTLEMENT_ACTUAL_FOB_MISSING': {
    'note': 'لا يمكن اعتماد التكلفة الفعلية بدون فاتورة بضاعة فعلية أو قيمة FOB لأمر الشراء.',
  },
  'SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY': {
    'note': 'الإقرار الجمركي 46 رقم ({declaration_46_no}) محفوظ بتقدير محلي مؤقت دون قيم جمركية فعلية معتمدة.',
  },
  'SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE': {
    'note': 'عدم تطابق مكونات البيان الجمركي ({invoice_no}): إجمالي الجمارك المسجل {c_duty} ج.م ومجموع المكونات المدخلة {components_sum} ج.م — الفرق {difference_egp} ج.م.',
  },
  'SETTLEMENT_CURRENCY_MISSING': {
    'note': 'العملة غير محددة لفاتورة {source} رقم {invoice_no}؛ يرجى إدخال عملة صحيحة.',
  },
  'SETTLEMENT_MANUAL_ROWS_NOT_AGGREGATED': {
    'note': 'التسوية تحتوي على بنود مصروفات يدوية غير موجودة في مصادر الفواتير المجمعة: {invoice_nos}.',
  },
  'SETTLEMENT_NOT_APPROVED': {
    'note': 'لا يمكن تصدير التسوية {settlement_code} لأن حالتها \'{status}\': يجب اعتمادها أولاً.',
  },
  'SETTLEMENT_NO_ITEMS': {
    'note': 'لا يمكن اعتماد التكلفة الفعلية: ملف الشحنة لا يحتوي على بنود أصناف لتوزيع التكلفة.',
  },
  'SETTLEMENT_RESERVED_INVOICE_NO': {
    'note': 'رقم الفاتورة \'{invoice_no}\' يستخدم البادئة المحجوزة لتسويات إعادة الاحتساب، ولا يُنشأ إلا من محرك إعادة الاحتساب.',
  },
  'SETTLEMENT_INVALID_INVOICE_DATE': {
    'note': "تاريخ الفاتورة '{invoice_date}' غير صالح. الصيغة المطلوبة YYYY-MM-DD.",
  },
  'SETTLEMENT_INVALID_PAYER': {
    'note': 'قيمة الطرف الدافع أو علامة السداد بواسطة البائع غير صالحة في بند المصروف.',
  },
  'SETTLEMENT_PAYER_CONFLICT': {
    'note': "تعارض في بيانات الطرف الدافع: القيمة payer='{payer}' تتناقض مع is_seller_paid={is_seller_paid}.",
  },
  'FOB_CUSTOMS_DATE_PENDING': {
    'note': 'لم يتم تسجيل تاريخ الشهادة الجمركية بعد: سيتم احتساب أساس FOB الجمركي فور توفره.',
  },
  'FOB_CUSTOMS_RATE_MISSING': {
    'note': 'لا يوجد سعر صرف جمركي لعملة {currency} في تاريخ {on_date}: تعذر احتساب أساس FOB الجمركي لهذه العملة.',
  },
  'FOB_DOUBLE_COUNT_DETECTED': {
    'note': 'تم احتساب قيمة البضاعة (FOB) أكثر من مرة في تسوية الملف: يجب احتساب FOB مرة واحدة فقط.',
  },
  'FOB_DUPLICATE_INVOICE_IGNORED': {
    'note': 'تم تجاهل الفاتورة التجارية المكررة {invoice_no} في تقييم FOB.',
  },
  'FOB_MTM_RATE_MISSING': {
    'note': 'لا يوجد سعر صرف لعملة {currency} في تاريخ {on_date}: تعذر إعادة تقييم الالتزام المفتوح.',
  },
  'FOB_NET_VALUE_INVALID': {
    'note': 'قيمة FOB الصافية غير صالحة للفاتورة {invoice_no}: لا يمكن أن يكون الخصم أو عمولة التمويل سالباً أو يتجاوز إجمالي الفاتورة.',
  },
  'NA_PAYMENT_MILESTONE_PENDING': {
    'action': 'استكمال المحطات البنكية لمسار {payment_term_enum_payment_term} قبل {gate}: {missing_milestones}',
  },
  'PAYMENT_INSTRUMENT_ALREADY_OPEN': {
    'note': 'يحتوي الملف الاستيرادي {import_file_code} بالفعل على أداة تمويل أساسية نشطة ({instrument_number}). يرجى إلغاؤها قبل فتح أداة جديدة.',
  },
  'PAYMENT_MILESTONE_GATE_BLOCKED': {
    'note': 'لا يمكن لملف الاستيراد {import_file_code} تجاوز البوابة {gate} في مسار الدفع {payment_term} حتى استيفاء محطاته البنكية.',
  },
  'PAYMENT_MILESTONE_GATE_HOLD': {
    'title': 'الشحنة معلقة عند بوابة مسار الدفع: {import_file_code}',
    'body': 'ملف الاستيراد {import_file_code} ({payment_term_enum_payment_term}) لم ينتقل إلى {gate}: في انتظار المحطات البنكية {missing_milestones}.',
  },
  'PAYMENT_PATHWAY_CONFLICT': {
    'note': 'التمويل من نوع {requested_type} يتعارض مع مسار الدفع للملف الاستيرادي {import_file_code}.',
  },
  'PAYMENT_PATHWAY_LOCKED': {
    'note': 'لا يمكن تغيير مسار الدفع لملف الاستيراد {import_file_code}: توجد أدوات تمويل أو طلبات صرف نشطة على المسار الحالي ({payment_term}). يرجى إلغاؤها أولاً.',
  },
  'SUPPLIER_CREDIT_LIMIT_EXCEEDED': {
    'note': 'تجاوز الحد الائتماني للمورد: الحد {limit_amount} {currency}، المستخدم {utilization_amount}، المطلوب {requested_amount}. يلزم اعتماد استثنائي من مدير النظام مع ذكر السبب.',
  },
  'SUPPLIER_CREDIT_LIMIT_INVALID': {
    'note': 'إعداد غير صالح للحد الائتماني للمورد ({field}).',
  },
  'SUPPLIER_CREDIT_OVERRIDE_FORBIDDEN': {
    'note': 'تجاوز الحد الائتماني للمورد يتطلب موافقة مدير النظام (ADMIN).',
  },
  'SUPPLIER_LEDGER_EGP_PAYMENT_NOT_CONVERTED': {
    'note': 'تعذر تحويل دفعة بالجنيه المصري على الملف {import_file_code} إلى عملة الملف ({reason}).',
  },
  'SUPPLIER_LEDGER_FILE_NOT_VALUED': {
    'note': 'تعذر تقييم ملف الاستيراد {import_file_code} في حساب المورد ({reason}).',
  },
  'SUPPLIER_LEDGER_INSTRUMENT_FX_MISSING': {
    'note': 'تعذر تقييم أداة مالية ({currency}) على ملف الاستيراد {import_file_code} في حساب المورد ({reason}).',
  },
  'SUPPLIER_LEDGER_REFUND_FX_MISSING': {
    'note': 'تعذر تقييم مبلغ مسترد من المورد ({currency}) على ملف الاستيراد {import_file_code} في حساب المورد ({reason}).',
  },
  'DOC_DRAFT_ON_BOARD_DATE_MISMATCH': {
    'note': 'عدم تطابق تاريخ الشحن على المتن: مسودة البوليصة ({draft_date}) تختلف عن تاريخ الحجز المسجل ({booking_date}).',
  },
  'DOC_DRAFT_ON_BOARD_DATE_MISSING': {
    'note': 'تاريخ الشحن على المتن غير مسجل بمسودة البوليصة (حقل اختياري يوصى بإضافته قبل اعتماد الوثيقة النهائية).',
  },
  'DOC_DRAFT_ON_BOARD_DATE_MATCH': {
    'note': 'تطابق كامل في تاريخ الشحن على المتن بين مسودة البوليصة وتأكيد الحجز ({on_board_date}).',
  },
  'COO_ISSUED_RETROSPECTIVELY': {
    'note': 'تم إصدار شهادة المنشأ بعد تاريخ الإبحار/الشحن الفعلي (بأثر رجعي). تقبل الجمارك ذلك بشكل عام، لكن يفضل طلبها من المورد بناءً على مسودة البوليصة قبل الشحن.',
  },
  'COO_DECLARATION_BEFORE_INVOICE': {
    'note': 'تاريخ إقرار المصدر (الخانة 11: {decl_date}) يسبق تاريخ الفاتورة التجارية ({inv_date}).',
  },
  'COO_CERTIFICATION_BEFORE_DECLARATION': {
    'note': 'تاريخ اعتماد الجهة المصدرة (الخانة 12: {cert_date}) يسبق تاريخ إقرار المصدر ({decl_date}).',
  },
  'COO_CERTIFICATION_BEFORE_INVOICE': {
    'note': 'تاريخ اعتماد شهادة المنشأ ({cert_date}) يسبق تاريخ الفاتورة التجارية ({inv_date}).',
  },
  'COO_REQUEST_TASK_TITLE': {
    'title': 'طلب شهادة المنشأ من المورد بناءً على مسودة البوليصة المعتمدة (قبل الإبحار دون أثر رجعي)',
  },
  'COO_REQUEST_TASK_UNKNOWN_FLAG': {
    'title': 'يرجى تأكيد ما إذا كانت شهادة المنشأ مطلوبة لهذه الشحنة',
  },
  'COO_REQUEST_OVERDUE': {
    'title': 'طلب شهادة المنشأ من المورد ما زال معلقاً مع اقتراب موعد الإبحار المتوقع. يرجى المتابعة العاجلة لتفادي الإصدار بأثر رجعي.',
    'body': 'طلب شهادة المنشأ من المورد ما زال معلقاً مع اقتراب موعد الإبحار المتوقع. يرجى المتابعة العاجلة لتفادي الإصدار بأثر رجعي.',
    'note': 'طلب شهادة المنشأ من المورد ما زال معلقاً مع اقتراب موعد الإبحار المتوقع. يرجى المتابعة العاجلة لتفادي الإصدار بأثر رجعي.',
  },
  'COO_REQUEST_SENT': {
    'note': 'تم إرسال طلب إصدار شهادة المنشأ للمورد بنجاح عبر {sent_method} بتاريخ {sent_date}.',
  },
  'COO_REQUEST_AUTO_CLOSED': {
    'note': 'تم إغلاق مهمة متابعة شهادة المنشأ آلياً بعد تسجيل رقم الشهادة {cert_no}.',
  },
  'FORM4_BEFORE_FINAL_DOCS': {
    'note': 'تاريخ إصدار استمارة 4 ({form4_issue_date}) سابق لتاريخ اعتماد المستندات النهائية ({docs_approval_date}). في الدورة الاستيرادية المعتادة يصدر البنك النموذج بعد استلام المستندات المعتمدة.',
  },
  'ORIGINALS_ISSUED_FIELD': {
    'title': 'عدد بوالص الشحن الأصلية الصادرة',
  },
  'ORIG_BL_SET_INCOMPLETE': {
    'note': 'طاقم بوليصة الشحن الأصلية غير مكتمل: تم استلام {received} من أصل {issued} أصول قبل إذن التسليم.',
  },
  'PO_LINE_DESC_AR_OPTIONAL': {
    'title': 'الوصف بالعربية اختياري لبنود أمر التوريد',
  },
  'XCHK_EXW_FREIGHT_BLANK': {
    'note': 'شرط التعاقد {incoterm} يستوجب سداد المشتري للنولون ولكن خانة النولون بالبوليصة فارغة ولم تسجل فاتورة شحن.',
  },
  'DECREE_43_COMPLIANT': {
    'note': 'البند الجمركي {hs_code} مستوفٍ بالكامل لمتطلبات القيد بالقرار 43 لسنة 2016.',
  },
  'DECREE_43_EXEMPT': {
    'note': "الغرض من الاستيراد '{import_purpose}' معفى قانوناً من قيود القرار 43 لسنة 2016 لتسجيل المصانع المؤهلة (استخدام خاص أو مستلزمات إنتاج ومصانع).",
  },
  'DECREE_43_NOT_REGISTERED': {
    'note': 'البند الجمركي {hs_code} خاضع للقرار 43 لسنة 2016 لتسجيل المصانع المؤهلة، ولا يوجد تسجيل سارٍ أو في مهلة السماح للشركة {company_id}.',
  },
  'FA_SWIFT_AMOUNT_INVALID': {
    'note': "مبلغ السويفت غير صالح في دفعة السويفت {batch_code}: '{value}'.",
  },
  'FA_INVALID_CHARGE_BEARER': {
    'note': "جهة تحمل المصاريف '{value}' غير صالحة للحقل {field_name}. القيم المسموحة: OUR أو SHA أو BEN.",
  },
  'FA_SWIFT_FEE_AMOUNT_INVALID': {
    'note': 'قيم مبالغ السويفت الإجمالي/العمولة/الصافي غير صالحة: {reason}.',
  },
  'FA_SWIFT_VARIANCE_REASON_REQUIRED': {
    'note': 'يجب ذكر سبب الفرق عند وجود فرق غير صفري في السويفت ({variance_amount}).',
  },
  'GRACE_PERIOD': {
    'note': 'تسجيل القرار 43 في مهلة السماح القانونية. يرجى سرعة تجديد الشهادات الداعمة قبل انقضاء المهلة.',
  },
  'HS_MISMATCH': {
    'note': 'البند الجمركي {hs_code} غير مدرج ضمن بنود التعريفة المعتمدة في تسجيل القرار 43.',
  },
  'ORIGIN_MISMATCH': {
    'note': "بلد المنشأ '{country_of_origin}' أو المصنع '{manufacturer_name}' غير مدرج بقائمة المصانع والمناشئ المعتمدة بالقرار 43 للشركة.",
  },
  'PO_CONSISTENCY_ERROR': {
    'note': 'فشل التحقق من توافق أوامر الشراء المحددة مع ملف الشحنة.',
  },
  'WHITE_LIST_ACTIVE': {
    'note': 'الشركة مدرجة بالقائمة البيضاء (قرار 770/2005): إفراج بفحص ظاهري فقط دون سحب عينات معملية روتينية.',
  },
  'WHITE_LIST_INACTIVE': {
    'note': 'البند الجمركي {hs_code} خاضع لرقابة GOEIC والشركة غير مدرجة بالقائمة البيضاء: خاضع للفحص المعملي الكامل أو شهادة فحص ILAC معتمدة.',
  },
  'WHITE_LIST_OUT_OF_SCOPE': {
    'note': 'البند الجمركي {hs_code} خارج المصانع والصناعات المسجلة بقرار القائمة البيضاء: يلزم شهادة فحص ILAC معتمدة حتى للشركات المدرجة بالقائمة البيضاء.',
  },
  'ISO_EXPIRED': {
    'note': 'شهادة الآيزو الخاصة بالشركة منتهية الصلاحية: لا يُمنح إعفاء الفحص الظاهري بالقائمة البيضاء وتلزم شهادة ILAC معتمدة.',
  },
  'DATE_AMBIGUOUS': {
    'note': "تاريخ المستند '{value}' مكتوب بصيغة غير حاسمة قد يلتبس فيها اليوم مع الشهر",
  },
  'DATE_IN_FUTURE': {
    'note': "تاريخ المستند '{value}' يقع في المستقبل مقارنة بالتاريخ المرجعي {ref_date}",
  },
  'DATE_UNPARSEABLE': {
    'note': "تعذر قراءة أو تحليل التاريخ '{value}' للحقل {field}",
  },
  'DATE_SEQUENCE_INVOICE_AFTER_BL': {
    'note': 'تاريخ الفاتورة ({inv_date}) لاحق لتاريخ بوليصة الشحن ({bl_date})',
  },
  'DATE_SEQUENCE_PL_AFTER_BL': {
    'note': 'تاريخ قائمة التعبئة ({pl_date}) لاحق لتاريخ بوليصة الشحن ({bl_date})',
  },
  'DOC_IBL_GROSS_WEIGHT_DIFF': {
    'note': 'اختلاف في الوزن القائم بين الفاتورة ({inv_weight} كجم) والبوليصة ({bl_weight} كجم) بفارق {diff_qty} كجم',
  },
  'DOC_IBL_LINE_WEIGHT_SUM_MATCH': {
    'note': 'مجموع الأوزان القائمة للبنود يطابق إجمالي رأس المستند ({header_qty} كجم)',
  },
  'DOC_IBL_LINE_WEIGHT_SUM_MISMATCH': {
    'note': 'مجموع الأوزان القائمة للبنود ({items_qty} كجم) يختلف عن إجمالي رأس المستند ({header_qty} كجم) بفارق {diff_qty} كجم',
  },
  'DOC_IBL_HS_LENGTH_MISMATCH': {
    'note': 'عدم تطابق عدد أرقام كود البند الجمركي بين الفاتورة ({invoice_hs}) والبوليصة ({bl_hs})',
  },
  'DOC_IBL_HS_SUBHEADING_DIFF': {
    'note': 'اختلاف كود البند الجمركي في الرقمين 9 و10 فقط بين الفاتورة ({invoice_hs}) والبوليصة ({bl_hs})',
  },
  'WEIGHT_DIFF': {
    'note': 'تنبيه اختلاف وزن: الفاتورة {inv_weight} كجم مقابل البوليصة {bl_weight} كجم (الفارق {diff_kg} كجم)',
  },
  'XCHK_LINE_WEIGHT_SUM_MISMATCH': {
    'note': 'مجموع أوزان البنود ({items_sum} كجم) يختلف عن إجمالي الوزن في رأس المستند ({header_weight} كجم) بفارق {diff_kg} كجم',
  },
  'FACTORY_NOT_SPECIFIED': {
    'note': 'لم يُحدد اسم المصنع لبلد المنشأ؛ يلزم المراجعة اليدوية مقابل قائمة مصانع القرار 43.',
  },
  'ORIGIN_COUNTRY_ONLY_ENTRY': {
    'note': 'إدخال القرار 43 المعتمد مسجّل ببلد المنشأ فقط دون اسم مصنع؛ يرجى التحقق من المصنع يدوياً.',
  },
  'REGISTRATION_EXPIRED': {
    'note': 'انتهت صلاحية القيد الرقابي وتجاوز مهلة السماح المعتمدة.',
  },
  'REGISTRATION_EXPIRING_SOON': {
    'note': 'قيد التسجيل الرقابي قارب على الانتهاء؛ يرجى البدء في إجراءات التجديد قبل انتهاء الصلاحية.',
  },
  'REGISTRATION_EXPIRY_MISSING': {
    'note': 'تم تفعيل القيد الرقابي دون تسجيل تاريخ انتهاء الصلاحية.',
  },
  'REGISTRATION_IN_GRACE': {
    'note': 'انتهت صلاحية القيد الرقابي ويعمل حالياً داخل مهلة السماح القانونية بعد الانتهاء.',
  },
  'REGISTRATION_SOURCE_CONFLICT': {
    'note': 'تم رصد تعارض بين بيانات التسجيل في بطاقة الشركة وسجل الهيئة العامة للرقابة على الصادرات والواردات (GOEIC).',
  },
  'COO_CERTIFICATE_NUMBER_ALREADY_USED': {
    'note': "رقم الشهادة '{certificate_number}' معتمد بالفعل في ملف الاستيراد رقم {existing_import_file_id}.",
  },
  'CONCURRENCY_CONFLICT': {
    'note': 'تم تعديل السجل بواسطة مستخدم آخر. يرجى إعادة تحميل أحدث نسخة والمحاولة مرة أخرى.',
  },
  'DATABASE_BUSY': {
    'note': 'قاعدة البيانات مشغولة مؤقتاً. يرجى إعادة المحاولة بعد لحظات.',
  },
  'RECORD_VERSION_CONFLICT': {
    'note': 'تعذر الحفظ بسبب تعارض التعديل: قام مستخدم آخر بتحديث هذا السجل. يرجى إعادة التحميل والمحاولة مرة أخرى.',
  },
  'VERSION_REQUIRED': {
    'note': 'رقم نسخة السجل مطلوب عند تحديث سجل خاضع للتحكم المتفائل بالإصدار.',
  },
  'IF_PO_REQUIRED': {
    'note': 'لا يمكن نقل ملف الاستيراد {import_file_code} إلى المرحلة {step_code} قبل ربط أمر شراء واحد على الأقل.',
  },
  'AI_INVALID_SESSION': {
    'note': 'جلسة المحادثة غير صالحة أو منتهية. يرجى بدء محادثة جديدة.',
  },
  'AI_INVALID_TOOL': {
    'note': 'أداة غير معروفة في استجابة المساعد الذكي.',
  },
  'AI_PROVIDER_ERROR': {
    'note': 'تعذر الحصول على رد من خوادم الذكاء الاصطناعي حالياً. يرجى المحاولة بعد لحظات.',
  },
  'AI_PROVIDER_NOT_CONFIGURED': {
    'note': 'المساعد الذكي غير مهيأ على الخادم حالياً. يرجى التواصل مع مدير النظام.',
  },
  'AI_RATE_LIMIT_EXCEEDED': {
    'note': 'تم تجاوز الحد المسموح من طلبات المساعد الذكي. يرجى الانتظار قليلاً ثم المحاولة مرة أخرى.',
  },
  'DOC_FINAL_INVOICE_CURRENCY_MISMATCH': {
    'note': 'عملة الفاتورة النهائية ({invoice_currency}) لا تطابق عملة التحويل البنكي ({swift_currency}) ولا يوجد سعر صرف للمقارنة. يلزم اعتماد استثناء بمختص.',
  },
  'DOC_FINAL_INVOICE_SWIFT_EXCEPTION_FORBIDDEN': {
    'note': "صلاحية 'import_documentation.approve' مطلوبة لاعتماد استثناء فرق الفاتورة النهائية عن السويفت.",
  },
  'DOC_FINAL_INVOICE_SWIFT_EXCEPTION_REQUIRED': {
    'note': 'تعذر اعتماد الفاتورة النهائية: قيمة الفاتورة ({invoice_amount} {currency}) تختلف عن إجمالي السويفت ({swift_amount} {currency}) بفرق {difference_amount} ({difference_percentage}%). يلزم اعتماد استثناء بمختص مع ذكر السبب.',
  },
  'FORM4_INVOICE_TRANSFER_MISMATCH': {
    'note': 'إيقاف نموذج 4: قيمة الفاتورة ({invoice_amount} {currency}) لا تطابق التحويل ({transfer_amount} {currency}) بفارق {difference_amount} ({difference_percentage}%).',
  },
  'FORM4_VALUE_MISMATCH': {
    'note': 'قيمة نموذج 4 ({form4_amount} {form4_currency}) لا تطابق الفاتورة ({invoice_amount} {currency}) والتحويل ({transfer_amount} {currency}).',
  },
  'REFUND_STATUS_INVALID': {
    'note': "لا يمكن تنفيذ الإجراء ({action}) على مرتجع المورد {refund_code} وهو بحالة '{status}'.",
  },
  'SETTLEMENT_SUPPLIER_REFUND_OPEN': {
    'note': 'مرتجع مورد مفتوح ({refund_code}): {amount} {currency} على {bank_name} (سويفت {swift_reference_no}) — الحالة: {status}.',
  },
  'FB_ETA_AUTO_CHANGED_ALERT': {
    'title': 'تنبيه تغيّر موعد الوصول ({delta_days} يوم): {booking_code}',
    'body': 'تغيّر موعد الوصول المتوقع للحجز {booking_code} ({import_file_code}) من {old_eta} إلى {new_eta} (فارق {delta_days} يوم، الحد المسموح {threshold_days} يوم، المصدر: {eta_source}).',
  },
  'AUTH_PERMISSIONS_LOAD_FAILED': {
    'note': 'تعذّر تحميل الصلاحيات',
  },
  'AUTH_SESSION_ALREADY_ACTIVE': {
    'note': 'هذا الحساب نشط بالفعل على جهاز "{device_name}" منذ {login_at}. يرجى تسجيل الخروج من الجهاز الآخر أو التواصل مع مدير النظام لتحرير الجلسة.',
  },
  'BANK_PACKAGE_INCOMPLETE': {
    'note': 'لا يمكن تمرير نموذج 4 وحزمة المستندات البنكية غير مكتملة دون استثناء مدير مسجّل في سجل المراجعة.',
  },
  'BANK_PACKAGE_OVERRIDE_APPROVED': {
    'note': 'تم اعتماد استثناء المدير لحزمة البنك غير المكتملة للملف {import_file_code}: {reason}',
  },
  'FORM4_DUPLICATE_NUMBER': {
    'note': 'رقم استمارة 4 ({form4_number}) مسجل بالفعل بالمنظومة.',
  },
  'INS_DEFERRED_INSURER_REQUIRED': {
    'note': 'شركة التأمين مطلوبة لتسجيل أو تفعيل وثيقة التأمين المؤجل.',
  },
  'INS_DEFERRED_PREMIUM_REQUIRED': {
    'note': 'قسط التأمين مطلوب ويجب أن يكون أكبر من صفر.',
  },
  'INS_DEFERRED_STATUS_INVALID': {
    'note': 'لا يمكن تفعيل الوثيقة {certificate_code} لأن حالتها الحالية ({status}) ليست مؤجلة.',
  },
  'INS_TRANSITION_NOT_ALLOWED': {
    'note': 'انتقال حالة التأمين غير مسموح به ({from_status} -> {to_status}) للوثيقة {certificate_code}.',
  },
  'INS_DEFERRED_FILE_MISMATCH': {
    'note': 'وثيقة التأمين المحددة لا تتبع ملف الشحنة المطلوب.',
  },
  'INS_CIF_ZERO_OR_INVALID': {
    'note': 'لا يمكن حساب قيمة CIF أو نسبة القسط لأن قيمة الفاتورة أو CIF تساوي صفراً.',
  },
  'INS_FX_RATE_MISSING': {
    'note': 'لا يوجد سعر صرف مسجل للعملة {currency} بتاريخ {rate_date}. سجّل سعر الصرف في شاشة العملات.',
  },
  'INS_DEFERRED_SCHEDULED': {
    'note': 'تمت جدولة التأمين المؤجل {certificate_code} حتى {expected_date} (الشركة: {insurer_name}، نسبة القسط على CIF: {cif_pct}%).',
  },
  'INS_DEFERRED_ACTIVATED': {
    'note': 'تم تفعيل التأمين المؤجل {certificate_code} إلى صادر (نسبة القسط على CIF: {cif_pct}%).',
  },
  'INS_DEFERRED_ARRIVAL_ALERT': {
    'title': 'تنبيه تأمين مؤجل مستحق عند الوصول: {import_file_code}',
    'body': 'وصلت الشحنة {import_file_code} بتاريخ {arrival_date}. الوثيقة المؤجلة {certificate_code} تستوجب التفعيل الآن.',
  },
  'DOCUMENT_FIELDS_INCOMPLETE': {
    'note': 'بعض حقول المستند المستخرجة غير مكتملة وتستلزم مراجعة يدوية.',
  },
  'FALLBACK_PACKING_ROWS_SUPPRESSED': {
    'note': 'تم استبعاد صفوف تعبئة احتياطية غير منطقية وتستلزم مراجعة يدوية.',
  },
  'INCOMPLETE_INVOICE_LINES': {
    'note': 'بنود الفاتورة مفقودة أو غير مكتملة وتستلزم مراجعة يدوية.',
  },
  'INCOMPLETE_PACKING_LINES': {
    'note': 'صفوف قائمة التعبئة مفقودة أو غير مكتملة وتستلزم مراجعة يدوية.',
  },
  'ITEMS_TOTAL_MISMATCH': {
    'note': 'مجموع بنود الأصناف لا يطابق إجمالي المستند؛ يلزم المراجعة اليدوية.',
  },
  'NON_PREFERENTIAL_ORIGIN_DETECTED': {
    'note': 'تم رصد إقرار منشأ غير تفضيلي؛ يُحظر تطبيق الإعفاء الجمركي التفضيلي تلقائياً.',
  },
  'PREFERENTIAL_AGREEMENT_MISSING': {
    'note': 'لا توجد اتفاقية تفضيلية فعّالة لهذا البند وبلد المنشأ والتاريخ؛ تم تطبيق الفئة القياسية.',
  },
  'PREFERENTIAL_AGREEMENT_MISSING_ORIGIN': {
    'note': 'بلد المنشأ غير محدد للتحقق من الاتفاقية التفضيلية؛ تم تطبيق الفئة القياسية.',
  },
  'NUMBER_FORMAT_AMBIGUOUS': {
    'note': 'تنسيق الأرقام المستخرجة ملتبس ويستلزم مراجعة يدوية.',
  },
  'UNASSIGNED_PACKING_VARIANTS': {
    'note': 'تعذر ربط الألوان أو المقاسات بصفوف التعبئة بشكل قاطع.',
  },
  'UNRESOLVED_VARIANTS': {
    'note': 'متغيرات الأصناف المستخرجة غير محسومة وتستلزم مراجعة يدوية.',
  },
  'TABLE_DOCUMENT_TYPE_UNCLEAR': {
    'note': 'تعذر تصنيف الجدول المكتشف كفاتورة أو قائمة تعبئة.',
  },
  'DUPLICATE_TABLE_COLUMN': {
    'note': 'الجدول المكتشف يحتوي على عناوين أعمدة مكررة وتم تخطيه للمراجعة اليدوية.',
  },
  'TABLE_WITHOUT_ROWS': {
    'note': 'رأس الجدول المكتشف لا يحتوي على صفوف بيانات.',
  },
  'MIXED_TABLE_NUMBER_FORMAT': {
    'note': 'الجدول المكتشف يخلط بين تنسيقات أرقام غير متوافقة عبر الصفوف.',
  },
  'TABLE_ROW_WIDTH': {
    'note': 'عدد أعمدة صف الجدول لا يطابق الرأس وتم تخطيه.',
  },
  'UNRESOLVED_TABLE_NUMBER': {
    'note': 'تعذر قراءة خلية رقمية في الجدول المستخرج بشكل قاطع.',
  },
  'CONFLICTING_TABLE_TOTALS': {
    'note': 'تم رصد إجماليات متعارضة عبر أقسام الجدول المستخرجة.',
  },
  'TABLE_ROW_WITHOUT_IDENTITY': {
    'note': 'صف الجدول لا يحتوي على كود صنف أو وصف أو رقم طرد أو رقم بالتة.',
  },
  'DUPLICATE_DIMENSION': {
    'note': 'صف الجدول يحدد أعمدة أبعاد مكررة لنفس المحور.',
  },
  'TABLE_MISSING_QUANTITY': {
    'note': 'صف الجدول ينقصه قيمة الكمية.',
  },
  'TABLE_MISSING_PRICE': {
    'note': 'صف جدول الفاتورة ينقصه سعر الوحدة والسعر الإجمالي.',
  },
  'TABLE_ROW_UNREADABLE': {
    'note': 'تعذر تحليل صف الجدول وتم تخطيه للمراجعة اليدوية.',
  },
  'CARGOX_EXPORT_MISSING_REQUIRED_DATA': {
    'note': 'توجد بيانات مطلوبة ناقصة لتصدير حزمة CargoX؛ يرجى استكمال الحقول المفقودة قبل التصدير.',
  },
  'SDU_EXTRACTION_REVIEW_REQUIRED': {
    'note': 'تستلزم بيانات الفاتورة المستخرجة مراجعة يدوية قبل الاعتماد النهائي بسبب تعارضات أو إجماليات غير قابلة للتحقق.',
  },
  'FOB_INVOICE_DATE_CONFLICT': {
    'note': 'تم رصد تعارض بين حقول تاريخ الفاتورة أثناء تقييم قيمة FOB؛ يرجى مطابقة التاريخين قبل المتابعة.',
  },
  'MD_IMPORT_FILE_TYPE': {
    'note': 'نوع الملف غير مدعوم لاستيراد البيانات الأساسية. يُسمح بملفات .xlsx فقط.',
  },
  'MD_IMPORT_TOO_LARGE': {
    'note': 'حجم الملف المرفوع يتجاوز الحد الأقصى المسموح به لاستيراد البيانات الأساسية (5 ميجابايت).',
  },
  'MD_IMPORT_CORRUPT_FILE': {
    'note': 'ملف الإكسيل (.xlsx) غير صالح أو تالف.',
  },
  'MD_IMPORT_ROW_FAILED': {
    'note': 'حدث خطأ غير متوقع أثناء استيراد السطر {row_num}.',
  },
  'MD_IMPORT_FAILED': {
    'note': 'حدث خطأ غير متوقع أثناء استيراد البيانات الأساسية. تم التراجع عن جميع التغييرات.',
  },
  'RECORD_LOCKED_BY_ANOTHER_USER': {
    'note': 'هذا السجل ({entity_type}:{entity_id}) مقفول حالياً للتعديل بواسطة {locked_by_name}.',
  },
  'RECORD_LOCK_EXPIRED': {
    'note': 'انتهت صلاحية قفل التعديل للسجل ({entity_type}:{entity_id}) أو تم فكه. يرجى إعادة فتح السجل للحصول على قفل جديد.',
  },
  'RECORD_LOCK_REQUIRED': {
    'note': 'يجب الحصول على قفل تعديل نشط قبل حفظ التغييرات على السجل ({entity_type}:{entity_id}).',
  },
  'RECORD_FORCE_UNLOCKED': {
    'note': 'تم فك قفل التعديل للسجل ({entity_type}:{entity_id}) قسرياً بواسطة {unlocked_by}. السبب: {reason}',
  },
  'RECORD_LOCK_IDLE_WARNING': {
    'note': 'سينتهي قفل التعديل للسجل ({entity_type}:{entity_id}) قريباً بسبب عدم النشاط (متبقٍ {remaining_seconds} ثانية).',
  },
  'INVALID_ENTITY_TYPE': {
    'note': 'معرّف نوع الكيان غير صالح.',
  },
  'INVALID_ENTITY_ID': {
    'note': 'معرّف السجل غير صالح.',
  },
  'INVALID_REASON': {
    'note': 'يرجى إدخال سبب صالح لفك القفل قسرياً.',
  },
  'LOCK_SERVICE_UNAVAILABLE': {
    'note': 'خدمة قفل التعديل غير متاحة مؤقتاً. يرجى المحاولة مرة أخرى.',
  },
  'GAFTA_OWNER_APPROVAL_REQUIRED': {
    'note': 'يتطلب اعتماد المالك لترقية السجل من حالة مؤقت (TEMPORARY) إلى مؤكد (CONFIRMED).',
  },
  'DOC_VALIDITY_RULE_NOT_FOUND': {
    'note': 'قاعدة صلاحية المستند غير موجودة.',
  },
  'DOC_VALIDITY_RULE_EXISTS': {
    'note': 'توجد قاعدة صلاحية مستند بهذا الكود بالفعل.',
  },
  'GAFTA_COUNTRY_NOT_FOUND': {
    'note': 'الدولة العضو في اتفاقية GAFTA غير موجودة.',
  },
  'INSPECTION_REQUEST_ID_REQUIRED': {
    'note': 'يجب ربط مراجعة شهادة الفحص الجديدة برقم طلب فحص أصلي.',
  },
  'INVALID_OPEN_POLICY_DATE_RANGE': {
    'note': 'تاريخ انتهاء البوليصة المفتوحة يجب أن يكون مساويًا أو لاحقًا لتاريخ بدايتها.',
  },
  'SUPPLIER_DOC_NOT_FOUND': {
    'note': 'مستند المورد غير موجود.',
  },
  'SUPPLIER_DOC_UID_EXISTS': {
    'note': 'يوجد مستند مورد بنفس المعرّف الفريد (UID) بالفعل.',
  },
  'SUPPLIER_DOC_INVALID_REF': {
    'note': 'المورد أو ملف الاستيراد أو بند الكتالوج أو الصنف المرجعي غير موجود.',
  },
  'SUPPLIER_DOC_VERSION_SHA_INVALID': {
    'note': 'قيمة البصمة file_sha256 يجب أن تكون 64 حرفاً ست عشرياً صالحاً.',
  },
  'SUPPLIER_DOC_SUPERSEDES_INVALID': {
    'note': 'يجب أن يشير supersedes_version_id إلى إصدار قائم لنفس المستند.',
  },
  'SUPPLIER_CODE_ALIAS_NOT_FOUND': {
    'note': 'الكود البديل للمورد غير موجود.',
  },
  'SUPPLIER_CODE_ALIAS_EXISTS': {
    'note': 'يوجد كود بديل نشط بنفس القيمة الموحّدة لهذا المورد بالفعل.',
  },
  'SUPPLIER_MATERIAL_CODE_NOT_FOUND': {
    'note': 'كود الخامة للمورد غير موجود.',
  },
  'SUPPLIER_MATERIAL_CODE_EXISTS': {
    'note': 'يوجد كود خامة نشط بنفس القيمة الموحّدة لهذا المورد بالفعل.',
  },
  'ITEM_UOM_CONVERSION_NOT_FOUND': {
    'note': 'معامل تحويل وحدة القياس غير موجود.',
  },
  'ITEM_UOM_CONVERSION_FACTOR_INVALID': {
    'note': 'يجب أن يكون معامل تحويل وحدة القياس أكبر من الصفر.',
  },
  'SUPPLIER_INVOICE_NOT_FOUND': {
    'note': 'فاتورة المورد غير موجودة.',
  },
  'SUPPLIER_INVOICE_LINE_NOT_FOUND': {
    'note': 'بند فاتورة المورد غير موجود.',
  },
  'SUPPLIER_INVOICE_CHARGE_NOT_FOUND': {
    'note': 'رسوم فاتورة المورد غير موجودة.',
  },
  'SUPPLIER_INVOICE_ALLOCATION_NOT_FOUND': {
    'note': 'تخصيص بند أمر الشراء على الفاتورة غير موجود.',
  },
  'SUPPLIER_INVOICE_INVALID_REF': {
    'note': 'المورد أو ملف الاستيراد أو المستند أو أمر الشراء أو بند أمر الشراء أو الصنف أو الكتالوج غير موجود.',
  },
  'SUPPLIER_INVOICE_DUPLICATE_NUMBER': {
    'note': 'توجد فاتورة مورد نشطة بنفس النوع ورقم الفاتورة الموحّد لهذا المورد بالفعل.',
  },
  'SUPPLIER_INVOICE_LOCKED': {
    'note': 'لا يمكن تعديل الفاتورة المعتمدة أو المستبدلة أو الملغاة في مكانها؛ أنشئ مراجعة جديدة بدلاً من ذلك.',
  },
  'SUPPLIER_INVOICE_PROFORMA_IMMUTABLE': {
    'note': 'الفاتورة المبدئية (Proforma) خط أساس غير قابل للاستبدال أو التحويل في مكانه.',
  },
  'SUPPLIER_INVOICE_PROFORMA_REF_INVALID': {
    'note': 'يجب أن يشير parent_proforma_invoice_id إلى فاتورة مبدئية (PROFORMA) نشطة.',
  },
  'SUPPLIER_INVOICE_CURRENCY_INVALID': {
    'note': 'يجب أن يكون currency_code رمز عملة ISO 4217 صالحاً من 3 أحرف.',
  },
  'SUPPLIER_INVOICE_LINE_DUPLICATE_NO': {
    'note': 'يوجد بند بنفس الرقم line_no على هذه الفاتورة بالفعل.',
  },
  'SUPPLIER_INVOICE_ALLOCATION_DUPLICATE': {
    'note': 'يوجد تخصيص مسبق بين بند أمر الشراء وبند الفاتورة هذا.',
  },
  'MISSING_DOCUMENT_SPLIT': {
    'note': 'فاتورة CIF/DDP تفتقر لبنود منفصلة للشحن (FREIGHT) أو التأمين (INSURANCE)؛ محتاج مستند ولا يتم تخمين التقسيم.',
  },
  'SUPPLIER_INVOICE_EXCEEDS_SWIFT': {
    'note': 'إجمالي الفاتورة {invoice_number} ({invoice_amount} {currency_code}) يتجاوز تحويلات السويفت المرتبطة ({swift_amount} {currency_code}) بفارق {difference_amount}؛ تم إبقاؤها كمسودة مع تنبيه مستمر ومهمة.',
  },
  'SUPPLIER_INVOICE_SWIFT_MISMATCH_ALERT': {
    'title': 'فاتورة مورد تتجاوز تحويلات السويفت المرتبطة: {invoice_number}',
    'body': 'الفاتورة {invoice_number} ({invoice_amount} {currency_code}) تتجاوز تحويلات السويفت المرتبطة ({swift_amount} {currency_code}) بفارق {difference_amount} {currency_code}. يظل التنبيه نشطاً حتى التسوية.',
  },
  'SUPPLIER_INVOICE_SWIFT_MISMATCH_TASK': {
    'title': 'طلب تحويل بنكي لفرق الفاتورة عن السويفت ({invoice_number})',
    'body': 'تتجاوز الفاتورة {invoice_number} تحويلات السويفت المرتبطة بمبلغ {difference_amount} {currency_code}. اطلب تحويلاً بنكياً لتغطية الفرق.',
  },
  'SUPPLIER_INVOICE_OVERRIDE_SOD_VIOLATION': {
    'note': 'فصل المهام: لا يجوز لمنشئ الفاتورة اعتماد استثناء تنفيذي لفارق السويفت على فاتورته.',
  },
  'SUPPLIER_INVOICE_OVERRIDE_EVIDENCE_REQUIRED': {
    'note': 'الاستثناء التنفيذي لفارق السويفت يتطلب سبباً غير فارغ ومسار مرفق إلزامياً.',
  },
  'SUPPLIER_INVOICE_PROFORMA_INCREASE_DOCS_REQUIRED': {
    'note': 'إجمالي الفاتورة النهائية أكبر من الفاتورة المبدئية؛ رقم طلب المشتريات ومرفق المراسلات إلزاميان.',
  },
  'SUPPLIER_INVOICE_SHORTFALL_RESOLUTION_REQUIRED': {
    'note': 'إجمالي الفاتورة النهائية أقل من الفاتورة المبدئية؛ سبب الفرق ونوع المعالجة (REFUND أو SECOND_SHIPMENT) إلزاميان.',
  },
  'SUPPLIER_INVOICE_SHORTFALL_NOT_FOUND': {
    'note': 'الفاتورة لا تمثل نقصاً عن فاتورة مبدئية مرتبطة.',
  },
  'SUPPLIER_INVOICE_REFUND_CREATED': {
    'note': 'تم تسجيل مستحق استرداد من المورد {refund_code} لنقص الفاتورة ({amount} {currency_code}).',
  },
  'SUPPLIER_INVOICE_REVISION_CREATED': {
    'note': 'تم إنشاء المراجعة رقم {revision_no} للفاتورة؛ وتم وسم النسخة السابقة كـ SUPERSEDED.',
  },
  'PACKING_LIST_NOT_FOUND': {
    'note': 'قائمة التعبئة غير موجودة.',
  },
  'PACKING_LIST_LOCKED': {
    'note': 'لا يمكن تعديل أو حذف قائمة تعبئة مؤكدة أو مستبدلة أو ملغاة.',
  },
  'PACKING_LIST_INVALID_REF': {
    'note': 'أحد المراجع المرتبطة (مستند، إصدار، مورد، ملف استيراد، فاتورة، حاوية، بند أمر شراء، صنف رئيسي، أو بند فاتورة) غير موجود.',
  },
  'PACKING_LIST_WEIGHT_INVALID': {
    'note': 'لا يمكن أن يتجاوز الوزن الصافي الوزن الإجمالي.',
  },
  'HANDLING_UNIT_NOT_FOUND': {
    'note': 'وحدة المناولة غير موجودة.',
  },
  'HANDLING_UNIT_DUPLICATE_CODE': {
    'note': 'توجد وحدة مناولة بنفس الكود بالفعل في قائمة التعبئة.',
  },
  'HANDLING_UNIT_PARENT_INVALID': {
    'note': 'يجب أن تشير الوحدة الأم إلى وحدة مناولة نشطة داخل نفس قائمة التعبئة.',
  },
  'HANDLING_UNIT_CYCLE_DETECTED': {
    'note': 'تعيين هذه الوحدة الأم سيؤدي إلى حلقة دائرية في هيكل وحدات المناولة.',
  },
  'HANDLING_UNIT_HAS_ACTIVE_CHILDREN': {
    'note': 'لا يمكن حذف وحدة المناولة طالما تحتوي على وحدات فرعية نشطة.',
  },
  'HANDLING_UNIT_CONTENT_NOT_FOUND': {
    'note': 'بند محتوى وحدة المناولة غير موجود.',
  },
  'PACKING_LOT_RECORD_NOT_FOUND': {
    'note': 'سجل الدفعة في قائمة التعبئة غير موجود.',
  },
  'PACKING_LOT_EVIDENCE_REQUIRED': {
    'note': 'ربط سجل الدفعة بوحدة مناولة يتطلب دليلاً صريحاً (لا يمكن استخدام UNLINKED_NO_EVIDENCE)، كما يجب أن تستخدم السجلات غير المرتبطة UNLINKED_NO_EVIDENCE.',
  },
  'PACKING_LOT_UNIT_INVALID': {
    'note': 'يجب أن يشير سجل الدفعة إلى وحدة مناولة نشطة داخل نفس قائمة التعبئة.',
  },
  'DELIVERY_NOTE_NOT_FOUND': {
    'note': 'إشعار التسليم غير موجود.',
  },
  'DELIVERY_NOTE_LOCKED': {
    'note': 'لا يمكن تعديل أو حذف إشعارات التسليم المؤكدة أو المستبدلة أو الملغاة.',
  },
  'DELIVERY_NOTE_INVALID_REF': {
    'note': 'المستند أو الإصدار أو المورد أو ملف الاستيراد أو سطر الفاتورة أو سطر أمر الشراء المرجعي غير موجود.',
  },
  'DELIVERY_NOTE_LINE_NOT_FOUND': {
    'note': 'سطر إشعار التسليم غير موجود.',
  },
  'DELIVERY_NOTE_DUPLICATE_LINE_NO': {
    'note': 'يوجد بالفعل سطر بنفس الرقم (line_no) في إشعار التسليم.',
  },
  'DELIVERY_NOTE_HANDLING_UNIT_INVALID': {
    'note': 'يجب أن يشير معرّف وحدة المناولة (handling_unit_id) إلى وحدة مناولة موجودة ونشطة.',
  },
  'EGS_MAPPING_NOT_FOUND': {
    'note': 'سجل ربط كود EGS غير موجود.',
  },
  'EGS_MAPPING_DUPLICATE': {
    'note': 'يوجد سجل ربط EGS نشط بالفعل لنفس شركة الاستيراد والمورد وكود الصنف.',
  },
  'EGS_MAPPING_INVALID_REF': {
    'note': 'شركة الاستيراد أو المورد أو ملف الاستيراد المرجعي غير موجود.',
  },
  'EGS_UPLOAD_INVALID_XLSX': {
    'note': 'يجب أن يكون الملف المرفوع بصيغة .xlsx صالحة.',
  },
  'EGS_UPLOAD_TOO_LARGE': {
    'note': 'يتجاوز حجم ملف .xlsx المرفوع الحد الأقصى المسموح به (5 ميجابايت).',
  },
  'EGS_UPLOAD_INVALID_HEADERS': {
    'note': 'ملف .xlsx المرفوع يفتقد أعمدة EGS المطلوبة: {missing_headers}.',
  },
  'ARABIC_FIELD_MISSING_ARABIC_CHARS': {
    'note': 'قيمة الحقل العربي لا تحتوي على أحرف عربية.',
  },
  'COUNTRY_CODE_MALFORMED': {
    'note': 'كود دولة المورد ليس كود ISO مكوناً من حرفين.',
  },
  'INVALID_DATE_FORMAT': {
    'note': 'صيغة التاريخ غير صالحة (المطلوب YYYY-MM-DD).',
  },
  'ITEM_CODE_DUPLICATE_FORMAT': {
    'note': 'كود الصنف بعد التطبيع يطابق ربطاً نشطاً آخر لنفس الشركة والمورد.',
  },
  'ITEM_CODE_WHITESPACE': {
    'note': 'كود الصنف الأصلي يحتوي على مسافات إضافية.',
  },
  'MISSING_SEGMENTS': {
    'note': 'بعض أجزاء قالب كود EGS ناقصة وتم ترك الكود دون تخمين.',
  },
  'REG_TYPE_UNVERIFIED_FORMAT': {
    'note': 'نوع تسجيل المورد نص حر غير موثق.',
  },
  'SUPPLIER_REFUND_SETTLEMENT_TYPE_INVALID': {
    'note': "نوع التسوية '{settlement_type}' غير صالح. القيم المسموحة: REFUND، CREDIT_NOTE، CARRY_FORWARD.",
  },
  'SUPPLIER_REFUND_SETTLEMENT_REQUIRED': {
    'note': 'يجب اقتراح نوع التسوية قبل اعتماد المالية.',
  },
  'SUPPLIER_REFUND_ATTACHMENT_REQUIRED': {
    'note': 'المرفق الداعم إلزامي لاقتراح أو اعتماد تسوية فائض المورد.',
  },
  'SUPPLIER_REFUND_ATTACHMENT_INVALID': {
    'note': 'مسار مرفق التسوية غير صالح أو خارج مجلد مرفقات مرتجعات الموردين المسموح به.',
  },
  'SUPPLIER_REFUND_ATTACHMENT_INVALID_TYPE': {
    'note': 'صيغة المرفق غير مدعومة. الصيغ المسموحة: .pdf، .png، .jpg، .jpeg.',
  },
  'SUPPLIER_REFUND_ATTACHMENT_TOO_LARGE': {
    'note': 'حجم المرفق المرفوع يتجاوز الحد الأقصى المسموح به.',
  },
  'SUPPLIER_REFUND_CREDIT_NOTE_REQUIRED': {
    'note': 'معرّف فاتورة الإشعار الدائن (credit_note_invoice_id) إلزامي عند اختيار تسوية CREDIT_NOTE.',
  },
  'SUPPLIER_REFUND_CREDIT_NOTE_INVALID': {
    'note': 'فاتورة الإشعار الدائن المرجعية يجب أن تكون نشطة ومن نوع CREDIT_NOTE وبنفس المورد والعملة وبقيمة موجبة.',
  },
  'SUPPLIER_REFUND_CARRY_FORWARD_REQUIRED': {
    'note': 'معرّف ملف الاستيراد المرحّل إليه (carried_to_import_file_id) إلزامي عند اختيار تسوية CARRY_FORWARD.',
  },
  'SUPPLIER_REFUND_CARRY_FORWARD_INVALID': {
    'note': 'ملف الاستيراد المستهدف للترحيل يجب أن يكون نشطاً ومختلفاً عن الملف المصدر وتابعاً لنفس المورد.',
  },
  'SUPPLIER_REFUND_ALREADY_CLOSED': {
    'note': 'مرتجع المورد {refund_code} مغلق بالفعل ولا يمكن تعديله.',
  },
  'SUPPLIER_REFUND_APPROVAL_REQUIRED': {
    'note': 'تسوية المورد {refund_code} لها نوع تسوية مقترح ويجب إغلاقها عبر اعتماد المالية.',
  },
  'SUPPLIER_REFUND_APPROVAL_SOD_VIOLATION': {
    'note': 'فصل المهام: لا يجوز لمعتمد المالية أن يكون نفس المستخدم الذي أنشأ أو طلب أو اقترح تسوية الفائض.',
  },
  'SUPPLIER_REFUND_RECEIVED_AMOUNT_REQUIRED': {
    'note': 'يجب تسجيل مبلغ مستلم أكبر من الصفر لاعتماد تسوية الاسترداد النقدي (REFUND).',
  },
  'NOTIF_SUPPLIER_REFUND_OPEN': {
    'title': 'فائض مورد مفتوح: {refund_code}',
    'body': 'يوجد فائض مورد غير مسوّى ({refund_code}) بقيمة {amount} {currency} على الملف {import_file_code} (سويفت {swift_reference_no}) يتطلب تسوية بمرفق وموافقة مالية.',
  },
  'TASK_SUPPLIER_REFUND_SETTLE': {
    'title': 'تسوية فائض المورد ({refund_code})',
    'body': 'تسوية فائض المورد {refund_code} ({amount} {currency}) على الملف {import_file_code}: ارفع مرفق الإثبات واقترح نوع التسوية (REFUND / CREDIT_NOTE / CARRY_FORWARD) ثم احصل على موافقة المالية.',
  },
  'FA_THIRD_PARTY_AUTH_REQUIRED': {
    'note': 'الدفع لطرف ثالث يتطلب تفويضاً مكتوباً معتمداً ونشطاً مربوطاً بطلب الصرف {payment_code}.',
  },
  'FA_THIRD_PARTY_AUTH_EXPIRED': {
    'note': 'تفويض الدفع لطرف ثالث {auth_code} منتهي الصلاحية أو لم يبدأ سريانه بعد.',
  },
  'FA_THIRD_PARTY_NAME_MISMATCH': {
    'note': "اسم المستفيد '{beneficiary_name}' لا يطابق الطرف الثالث المفوّض '{third_party_name}' في التفويض {auth_code}.",
  },
  'FA_THIRD_PARTY_DOC_REQUIRED': {
    'note': 'يجب رفع مستند التفويض المكتوب قبل اعتماد التفويض {auth_code}.',
  },
  'FA_THIRD_PARTY_DOC_INVALID': {
    'note': 'مسار مستند التفويض غير صالح أو خارج مجلد تفويضات الدفع لطرف ثالث المسموح به.',
  },
  'FA_THIRD_PARTY_DOC_INVALID_TYPE': {
    'note': 'صيغة مستند التفويض غير مدعومة. الصيغ المسموحة: .pdf، .png، .jpg، .jpeg.',
  },
  'FA_THIRD_PARTY_DOC_TOO_LARGE': {
    'note': 'حجم مستند التفويض المرفوع يتجاوز الحد الأقصى المسموح به.',
  },
  'FA_THIRD_PARTY_SOD_VIOLATION': {
    'note': 'فصل المهام: لا يجوز لمعتمد التفويض أن يكون نفس المستخدم الذي سجّل أو أنشأ أو رفع مستند التفويض.',
  },
  'FA_THIRD_PARTY_AUTH_LOCKED': {
    'note': "لا يمكن تعديل تفويض الدفع لطرف ثالث {auth_code} أو تحويله من الحالة '{status}'.",
  },
  'FA_THIRD_PARTY_DATE_RANGE_INVALID': {
    'note': 'لا يمكن أن يكون تاريخ انتهاء الصلاحية (valid_until) أقدم من تاريخ بدء الصلاحية (valid_from).',
  },
  'FA_THIRD_PARTY_REASON_REQUIRED': {
    'note': 'يجب ذكر سبب مكتوب لرفض أو إلغاء التفويض {auth_code}.',
  },
  'FORM4_D16_CLASSIFICATION_INVALID': {
    'note': 'تصنيف نموذج 4 غير صالح. القيم المسموحة: SUBJECT أو EXEMPT أو EXCEPTED.',
  },
  'FORM4_D16_RULE_REQUIRED': {
    'note': 'يجب تحديد كود قاعدة إعفاء نموذج 4 نشطة (rule_code) عند اختيار التصنيف EXEMPT.',
  },
  'FORM4_D16_RULE_NOT_FOUND': {
    'note': 'قاعدة إعفاء نموذج 4 غير موجودة أو غير نشطة.',
  },
  'FORM4_D16_RULE_EXISTS': {
    'note': 'توجد بالفعل قاعدة إعفاء نموذج 4 بنفس الكود (rule_code).',
  },
  'FORM4_D16_REASON_REQUIRED': {
    'note': 'يجب إدخال سبب مكتوب لا يقل عن 5 أحرف.',
  },
  'FORM4_D16_AMOUNT_REQUIRED': {
    'note': 'يجب توفر قيمة الشحنة بالدولار لتقييم حد إعفاء نموذج 4.',
  },
  'FORM4_D16_UNDER_2000_EXCEEDED': {
    'note': 'قيمة الشحنة ({amount} دولار) تتجاوز الحد الأقصى للإعفاء غير المجزأ ({limit} دولار).',
  },
  'FORM4_D16_SPLIT_LIMIT_EXCEEDED': {
    'note': 'إجمالي الشحنات المرتبطة/المجزأة ({combined_amount} دولار) يتجاوز الحد الأقصى للإعفاء غير المجزأ ({limit} دولار).',
  },
  'FORM4_D16_COMPANY_REQUIRED': {
    'note': 'يجب ربط ملف الاستيراد بشركة نشطة لحساب سقف الاستخدام الخاص التراكمي.',
  },
  'FORM4_D16_PRIVATE_USE_CAP_EXCEEDED': {
    'note': 'إجمالي الاستخدام الخاص خلال آخر {window_months} أشهر ({rolling_total} دولار) يتجاوز سقف الشركة البالغ {limit} دولار.',
  },
  'FORM4_D16_ORIGINAL_SHIPMENT_REQUIRED': {
    'note': 'يتطلب هذا الإعفاء ربط الشحنة بملف شحنة أصلية نشط ومختلف عن الشحنة الحالية (original_import_file_id).',
  },
  'FORM4_D16_ATTACHMENT_REQUIRED': {
    'note': 'يجب رفع مستند إثبات الإعفاء قبل اعتماد طلب الإعفاء {exemption_code}.',
  },
  'FORM4_D16_ATTACHMENT_INVALID': {
    'note': 'مسار مرفق الإعفاء غير صالح أو خارج مجلد مرفقات إعفاءات نموذج 4 المسموح به.',
  },
  'FORM4_D16_ATTACHMENT_INVALID_TYPE': {
    'note': 'صيغة مرفق الإعفاء غير مدعومة. الصيغ المسموحة: .pdf، .png، .jpg، .jpeg.',
  },
  'FORM4_D16_ATTACHMENT_TOO_LARGE': {
    'note': 'حجم مرفق الإعفاء المرفوع يتجاوز الحد الأقصى المسموح به.',
  },
  'FORM4_D16_SOD_VIOLATION': {
    'note': 'فصل المهام: لا يجوز لمعتمد الإعفاء أن يكون نفس المستخدم الذي أنشأ طلب الإعفاء أو رفع مرفقه.',
  },
  'FORM4_D16_EXEMPTION_LOCKED': {
    'note': "لا يمكن تعديل طلب إعفاء نموذج 4 ({exemption_code}) أو تحويله من الحالة '{status}'.",
  },
  'FORM4_D16_CLASSIFICATION_REQUIRED': {
    'note': 'يجب تصنيف ملف الاستيراد {import_file_code} في نموذج 4 (SUBJECT أو EXEMPT أو EXCEPTED) قبل التخليص الجمركي أو قيد 46.',
  },
  'FORM4_D16_FORM4_REQUIRED': {
    'note': 'ملف الاستيراد {import_file_code} مصنف خاضعاً (SUBJECT) ويتطلب رقم نموذج 4 صادراً قبل التخليص الجمركي أو قيد 46.',
  },
  'FORM4_D16_EXEMPTION_APPROVAL_REQUIRED': {
    'note': 'ملف الاستيراد {import_file_code} مصنف ({classification}) ويتطلب موافقة مدير معتمدة على الإعفاء قبل التخليص الجمركي أو قيد 46.',
  },
  'FORM4_FOC_WARNING': {
    'title': 'تنبيه وارد مجاني نموذج 4 ({import_file_code})',
    'body': 'تم رصد مؤشرات وارد مجاني أو فاتورة بقيمة صفر على الملف {import_file_code}: {details}.',
  },
  'FORM4_D17_HOLIDAY_EXISTS': {
    'note': 'توجد عطلة بنكية مسجلة بالفعل بتاريخ {holiday_date}.',
  },
  'FORM4_D17_HOLIDAY_STATUS_INVALID': {
    'note': 'حالة التحقق من العطلة غير صالحة. القيم المسموحة: TEMPORARY أو CONFIRMED.',
  },
  'FORM4_D17_SLA_PAUSE_INVALID_RANGE': {
    'note': 'تاريخ انتهاء الإيقاف ({pause_end_date}) لا يمكن أن يسبق تاريخ البدء ({pause_start_date}).',
  },
  'FORM4_D17_SLA_PAUSE_REASON_REQUIRED': {
    'note': 'يجب إدخال سبب واضح لإيقاف مهلة البنك لنموذج 4.',
  },
  'FORM4_D17_SLA_PAUSE_ALREADY_RESUMED': {
    'note': 'تم استئناف فترة الإيقاف رقم #{pause_id} بالفعل.',
  },
  'FORM4_D17_SLA_LINK_MISMATCH': {
    'note': 'السجل المرتبط ({link_type} #{link_id}) لا يخص ملف الشحنة {import_file_code}.',
  },
  'FORM4_D17_PRE_SEND_CONFIRMATION_REQUIRED': {
    'note': 'يجب تأكيد المنفذ لمطابقة المستندات الورقية مع بيانات نافذة قبل اعتماد الإقرار للملف {import_file_code}.',
  },
  'FORM4_D17_PRE_SEND_MISMATCH': {
    'note': 'لا يمكن إقرار أو إرسال نموذج 4 للملف {import_file_code} لوجود اختلافات غير محلولة في المطابقة الثلاثية: {details}.',
  },
  'FORM4_D17_ATTESTATION_REQUIRED': {
    'note': 'مطلوب إقرار منفذ سارٍ قبل الإرسال إلى البنك للملف {import_file_code}.',
  },
  'FORM4_D17_ATTESTATION_INVALIDATED': {
    'note': 'تم إلغاء إقرار ما قبل الإرسال للملف {import_file_code} بسبب تغيير في بصمة الحزمة ({reason}). يرجى إعادة الإقرار قبل الإرسال.',
  },
  'FORM4_BANK_SLA_BREACH': {
    'title': 'تجاوز مهلة البنك لنموذج 4 ({import_file_code})',
    'body': 'تجاوز صافي أيام العمل بتوقيت القاهرة ({net_elapsed_days}) مهلة البنك المحددة ({sla_days} يوم عمل) للملف {import_file_code} (تاريخ التقديم: {submitted_date}).',
  },
  'EUR1_NON_PREF_INCLUDED': {
    'note': 'لا يمكن اعتماد مراجعة شهادة EUR.1 لأن بنداً غير تفضيلي (بند {hs_code}) محدد كمشمول (INCLUDED).',
  },
  'EUR1_TOTALS_MISMATCH': {
    'note': 'إجمالي {field} المعلن في EUR.1 ({declared}) يختلف عن مجموع البنود المشمولة فقط ({included_sum}).',
  },
  'EUR1_REVISED_RULES_MISSING': {
    'note': 'شهادة EUR.1 الأوروبية لبلد المنشأ \'{origin_country}\' تفتقد تأكيد القواعد المعدلة (REVISED RULES).',
  },
  'COO_ITEM_NOT_FOUND': {
    'note': 'بند شهادة المنشأ رقم #{item_id} غير موجود.',
  },
  'COO_ITEM_INVALID_LINK': {
    'note': 'السجل المرتبط ({field} #{ref_id}) غير موجود.',
  },
  'EXPECTED_EXEMPTION_BROKER_TASK': {
    'title': 'التحقق من استحقاق الاتفاقية التفضيلية ({ref_code})',
    'body': 'تم رصد إعفاء متوقع بموجب \'{agreement_name}\' للبند {hs_code} (منشأ {origin_country}) في {ref_code}. يرجى التحقق من شروط الاتفاقية ومستند المنشأ مع الجمارك.',
  },
  'EXPECTED_EXEMPTION_SUPPLIER_TASK': {
    'title': 'متابعة المورد لطلب شهادة المنشأ ({ref_code})',
    'body': 'تم رصد إعفاء متوقع بموجب \'{agreement_name}\' للبند {hs_code} (منشأ {origin_country}) في {ref_code}. يرجى طلب شهادة المنشأ التفضيلية من المورد يدوياً (دون إرسال آلي).',
  },
  'WHITE_LIST_BRAND_MISMATCH': {
    'note': 'البند الجمركي {hs_code}: العلامة التجارية \'{brand_name}\' غير مدرجة ضمن العلامات المعتمدة بالقائمة البيضاء للشركة (تحذير فقط؛ لا يمنع المتابعة).',
  },
  'CC_CONSULTATION_APPROVED': {
    'note': 'تم اعتماد الاستشارة الجمركية {consultation_code} بواسطة {approved_by}.',
  },
  'CC_DECLARATION_LOCKED': {
    'note': 'الإقرار الجمركي {declaration_ref} مقفول ولا يمكن تعديله مباشرة. يرجى إنشاء قيد تعديل لاحق بدلاً من ذلك.',
  },
  'CC_EXEMPTION_REASON_REQUIRED': {
    'note': 'حالة حسم الإعفاء \'{resolution_status}\' تتطلب سبباً غير فارغ وقيمة فرق الإعفاء ومهمة متابعة قبل سداد الرسوم.',
  },
  'CC_EXEMPTION_RESOLUTION_TASK': {
    'title': 'حسم فرق الإعفاء من مطالبة نافذة ({clearance_code})',
    'body': 'حالة حسم الإعفاء بمطالبة نافذة النهائية هي {resolution_status} بفرق {difference_amount} ج.م على {clearance_code}. السبب: {reason}. يرجى المتابعة يدوياً (دون إرسال آلي).',
  },
  'CC_ADJUSTMENT_NOT_FOUND': {
    'note': 'قيد تعديل الإقرار الجمركي رقم #{adjustment_id} غير موجود.',
  },
  'CC_ADJUSTMENT_APPROVAL_REQUIRED': {
    'note': 'يتطلب صلاحية اعتماد ({required_role}) لاعتماد أو رفض قيد تعديل الإقرار {adjustment_code}.',
  },
  'CC_ADJUSTMENT_SOD_DENIED': {
    'note': 'مخالفة فصل المهام على قيد تعديل الإقرار {adjustment_code}: {reason}.',
  },
  'CC_ADJUSTMENT_INVALID_STATUS': {
    'note': 'لا يمكن تنفيذ \'{action}\' على قيد تعديل الإقرار {adjustment_code} في الحالة \'{current_status}\'.',
  },
  'CC_ADJUSTMENT_INVALID_TYPE': {
    'note': 'نوع قيد تعديل الإقرار الجمركي غير صالح.',
  },
  'CC_ADJUSTMENT_REASON_REQUIRED': {
    'note': 'يجب إدخال سبب غير فارغ لإنشاء قيد تعديل الإقرار الجمركي.',
  },
  'CC_ADJUSTMENT_REJECTION_REASON_REQUIRED': {
    'note': 'يجب إدخال سبب رفض (3 أحرف على الأقل) لرفض قيد تعديل الإقرار الجمركي.',
  },
  'CC_ADJUSTMENT_CREATED_NOTIFY': {
    'title': 'قيد تعديل إقرار جمركي جديد بانتظار المراجعة ({adjustment_code})',
    'body': 'تم إنشاء قيد تعديل الإقرار الجمركي {adjustment_code} ({adjustment_type}، {amount_delta_egp} ج.م) بواسطة {created_by} ويتطلب اعتماد المرحلة الأولى.',
  },
  'CC_ADJUSTMENT_FINANCE_APPROVED_NOTIFY': {
    'title': 'قيد تعديل إقرار جمركي بانتظار اعتماد المدير العام ({adjustment_code})',
    'body': 'تم اعتماد المرحلة الأولى لقيد تعديل الإقرار الجمركي {adjustment_code} بواسطة {finance_approved_by} ويتطلب الآن الاعتماد النهائي من المدير العام.',
  },
  'CC_ADJUSTMENT_FINAL_APPROVED_NOTIFY': {
    'title': 'تم الاعتماد النهائي لقيد تعديل الإقرار الجمركي ({adjustment_code})',
    'body': 'حصل قيد تعديل الإقرار الجمركي {adjustment_code} على الاعتماد النهائي من {gm_approved_by}.',
  },
  'CC_ADJUSTMENT_REJECTED_NOTIFY': {
    'title': 'تم رفض قيد تعديل الإقرار الجمركي ({adjustment_code})',
    'body': 'تم رفض قيد تعديل الإقرار الجمركي {adjustment_code} بواسطة {rejected_by}. السبب: {reason}.',
  },
  'CC_ADJUSTMENT_LEGACY_IDENTITY_UNMAPPED': {
    'note': 'قيد تعديل الإقرار الجمركي {adjustment_code} يحتوي على هوية مستخدم قديمة غير مربوطة ({missing_field}) ولا يمكن اعتماده قبل ربطها.',
  },
  'CC_CLEARANCE_NOT_FOUND': {
    'note': 'سجل التخليص الجمركي غير موجود.',
  },
  'DOC_READINESS_CLEARANCE_ISSUED': {
    'title': 'تم إصدار إذن جاهزية المستندات: {clearance_code}',
    'body': 'تم اعتماد جميع المستندات المطلوبة نهائياً للملف {import_file_code}. صدر إذن الرفع للمورد {clearance_code} بدون استثناء.',
  },
  'DOC_READINESS_CLEARANCE_EXCEPTION_ISSUED': {
    'title': 'تم إصدار إذن جاهزية المستندات باستثناء: {clearance_code}',
    'body': 'تم إصدار استثناء جاهزية {clearance_code} للملف {import_file_code} بموافقة المديرين {approved_by_1} و {approved_by_2}. السبب: {reason}.',
  },
  'DOC_READINESS_CLEARANCE_REVOKED': {
    'title': 'تم إلغاء إذن جاهزية المستندات: {clearance_code}',
    'body': 'تم إلغاء الإذن {clearance_code} للملف {import_file_code} بسبب تعديل بعد الاعتماد: {reason}.',
  },
  'DOC_READINESS_CLEARANCE_BLOCKED': {
    'note': 'إذن جاهزية المستندات محظور للملف {import_file_code}. مستندات ناقصة أو غير معتمدة: {blocking_docs}.',
  },
  'DOC_READINESS_WAIVER_REASON_REQUIRED': {
    'note': 'يلزم إدخال سبب لا يقل عن 5 أحرف لتعليم المستند {doc_key} كـ غير منطبق.',
  },
  'DOC_READINESS_WAIVER_MANAGER_REQUIRED': {
    'note': 'يتطلب إعفاء المستند {doc_key} موافقة مدير بصلاحية التجاوز لأن النظام يعتبره مطلوباً.',
  },
  'DOC_READINESS_DUAL_MANAGER_REQUIRED': {
    'note': 'إصدار إذن الجاهزية بالاستثناء يتطلب مديرين نشطين مختلفين بصلاحية التجاوز وسبباً لا يقل عن 5 أحرف.',
  },
  'D25_ACTION_BLOCKED_BY_POLICY': {
    'note': 'الإجراء {action_type} محظور بسياسة الحوكمة على الملف {import_file_code}. أسباب المنع: {blocking_reasons}.',
  },
  'D25_OVERRIDE_REASON_REQUIRED': {
    'note': 'يلزم إدخال مبرر لا يقل عن 5 أحرف لتجاوز حظر السياسة للإجراء {action_type}.',
  },
  'D25_FOLLOW_UP_TASK': {
    'title': 'استكمال متطلبات تجاوز السياسة: {action_type} ({import_file_code})',
    'body': 'قام المدير {approved_by} بتجاوز حظر السياسة للإجراء {action_type} على الملف {import_file_code}. السبب: {reason}. البنود المعلّقة: {blocking_reasons}.',
    'note': 'مهمة استكمال تلقائية لتجاوز السياسة D25 للإجراء {action_type}.',
  },
  'CBE_MANUAL_RATE_CONFLICT': {
    'note': 'توجد أسعار صرف مُدخلة يدوياً لنفس التاريخ للعملات: {manual_conflict_codes}. يرجى مراجعة المعاينة وتأكيد الاستبدال صراحةً من نافذة المعاينة قبل الاعتماد.',
  },
};
