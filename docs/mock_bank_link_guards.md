# حوكمة المحاكاة في تأكيد الربط البنكي (Nafeza Bank Link Mock Guards)

**الفرع:** `fix/mock-bank-link`
**الهدف:** منع أي نتيجة محاكاة (`MOCK` / `is_mock=True`) من تغيير حالة شحنة حقيقية أو فتح مرحلة جمركية في الإنتاج، واشتراط تفعيل صريح على الخادم في بيئات التطوير/غير الإنتاج.

---

## 1. الإعدادات المطلوبة (مهم لبيئات التطوير)

**تغيير سلوكي:** بيئات التطوير والاختبار **لم تعد** تقبل تأكيدات الربط البنكي المحاكاة تلقائياً (`bank-link-sync` و`bank-link-message` و`integrations/nafeza/bank-link-message`).

لتشغيل المحاكاة في بيئة **غير إنتاجية** فقط، يجب ضبط متغير البيئة التالي على الخادم صراحةً:

```env
ALLOW_MOCK_BANK_LINK=true
```

### جميع الإعدادات المؤثرة في القرار

| الإعداد | المصدر | الأثر |
|---|---|---|
| `IS_PRODUCTION_BUILD` | `settings.py` (مبني على PyInstaller frozen build) | عند `True` يُرفض كل ربط بنكي محاكى دائماً (HTTP `503` / `CC_BANK_LINK_MOCK_DISABLED`). |
| `CARGOX_MOCK_MODE` | متغير بيئة (الافتراضي `true`) | أي قيمة غير `true` / `1` / `yes` تُعدّ إشارة إنتاج وترفض المحاكاة دائماً. |
| `NAFEZA_INTEGRATION_MODE` | متغير بيئة | إذا كان `PRODUCTION` أو `LIVE` تُعدّ إشارة إنتاج وترفض المحاكاة دائماً. |
| `EXTERNAL_TRACKING_MODE` | متغير بيئة أو جدول `system_parameters` | إذا كان `LIVE` أو `PRODUCTION` تُعدّ إشارة إنتاج وترفض المحاكاة دائماً، وتختار `LiveHttpExternalTrackingClient`. **غير مضاف** إلى `DEFAULT_PARAMETERS` حفاظاً على عدد المعاملات الافتراضية (32) وعدم حقن صف جديد في القواعد القائمة. |
| `ALLOW_MOCK_BANK_LINK` | متغير بيئة على الخادم فقط (افتراضيًا معطّل) | يسمح بالمحاكاة في غير الإنتاج فقط (`true` / `1` / `yes`). **لا** يُلغي حجب الإنتاج، **ولا** يتجاوز حراس W2.5 (`_authorize_bank_link_actor`، `_validate_bank_link_file_eligible`، `_evaluate_bank_link_preconditions`). |
| `NAFEZA_WEBHOOK_SECRET` | متغير بيئة | مطلوب للتحقق من توقيع HMAC-SHA256 على الـwebhook في الإنتاج. |
| `NAFEZA_API_URL` / `NAFEZA_API_KEY` | متغيرات بيئة | مطلوبان لاستدعاء بوابة نافذة الحية في `LiveHttpExternalTrackingClient`. |

> **فشل آمن (Fail-Closed):** عند حدوث أي خطأ أثناء قراءة `EXTERNAL_TRACKING_MODE` من `system_parameters`، يُسجَّل تحذير في السجل (`logger.warning`) وتُعامَل البيئة كإنتاجية وتُرفض المحاكاة حتى لو كان `ALLOW_MOCK_BANK_LINK=true`.

---

## 2. الوسم بدون ترحيل Alembic

عند قبول تأكيد محاكى في غير الإنتاج مع `ALLOW_MOCK_BANK_LINK=true`:
- يُوسَم `CustomsClearanceRecord.bank_link_message_source` بلاحقة `_MOCK` (مثل `NAFEZA_MTS_MOCK`) إن لم يكن يحمل `MOCK` أو `SIMULAT`.
- يُضمَّن `is_simulated: true` و`integration_mode: "MOCK"` داخل `AuditLog.new_values` للحدث `BANK_LINK_CONFIRMED`.
- يُضاف الوسم `[SIMULATED / MOCK]` إلى `ShipmentUpdateLog.note`.
- يُترَك سجل `BankingDocumentSession` **دون أي تعديل** (الخيار أ: لا تُكتَب `"Linked & Verified"` ولا تاريخ ولا بنك مرتبط).

---

## 3. رمز الخطأ

- `CC_BANK_LINK_MOCK_DISABLED` (HTTP `503`) مسجّل في:
  - `modules/common/system_messages.py`
  - `docs/system_message_codes.json`
  - `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart`
  - `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart`
  - `frontend/lib/core/localization/api_error_text.dart`

---

## 4. استعلام `SELECT` للتحقيق في تأكيدات ربط بنكي محاكاة قديمة (للمراجعة دون تنفيذ)

```sql
SELECT
    c.customs_clearance_id,
    c.clearance_code,
    c.import_file_id,
    c.bank_link_accepted_date,
    c.bank_link_message_source,
    c.bank_link_external_ref,
    a.log_id AS audit_log_id,
    a.performed_at,
    a.performed_by,
    a.new_values
FROM customs_clearance_records AS c
LEFT JOIN audit_logs AS a
  ON a.entity_type = 'CustomsClearanceRecord'
 AND a.entity_id = c.customs_clearance_id
 AND a.action = 'BANK_LINK_CONFIRMED'
WHERE c.bank_link_message_source = 'NAFEZA_MTS_MOCK'
   OR c.bank_link_external_ref LIKE 'NAF-BNK-MOCK-%'
   OR (
        a.action = 'BANK_LINK_CONFIRMED'
        AND json_extract(a.new_values, '$.external_ref') LIKE 'NAF-BNK-MOCK-%'
      );
```

### ما لا يمكن لهذا الاستعلام التقاطه
تأكيدات الـwebhook القديمة التي وصلت عبر `/bank-link-message` بـ `is_mock=True` مع بقاء `source` على القيمة الافتراضية `"NAFEZA_MTS"` ومرجع خارجي لا يبدأ بـ `NAF-BNK-MOCK-`؛ لأن الإصدار السابق لم يخزّن `is_mock` أو `is_simulated` في `customs_clearance_records` أو في `audit_logs.new_values`.
