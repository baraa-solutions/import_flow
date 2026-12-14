# الخطة النهائية لحوكمة الـ 176 مساراً وصلاحيات البيانات الرئيسية (`RBAC-176-PLAN`)

- **Task ID:** `RBAC-176-PLAN`
- **الفرع / Worktree:** `docs/rbac-plan` في `F:\wt\rbac-plan` (الأساس: `main` عند `b8d8b8ee`)
- **الوضع:** تخطيط وتحليل `Read-Only` للكود والاختبارات (بدون تعديل كود أو تشغيل اختبارات أو لمس `sorour_logistics.db`)
- **المرجع الأساسي للـ 176 مساراً:** [`docs/reports/rbac_legacy_routes_triage.md`](file:///F:/Sorour_Logistics/docs/reports/rbac_legacy_routes_triage.md) (175 HTTP + 1 WebSocket = **176 مساراً** عبر 22 موديولاً)
- **مرجع الأدوار والصلاحيات الفعلي في الكود الحالي (`b8d8b8ee`):** [`modules/auth/seed_rbac.py`](file:///F:/wt/rbac-plan/modules/auth/seed_rbac.py) يضم **9 أدوار** معتمدة في `ROLES_CONFIG` (`187–461`):
  1. `ADMIN` (مدير النظام — يمتلك `*` دائماً)
  2. `GENERAL_MANAGER` (مدير عام اللوجستيات)
  3. `OPERATIONS_MANAGER` (مدير العمليات — أُضيف في `W2.9-OVR`، يختلف الآن بحق التعديل في البيانات الرئيسية وفق [`DECISIONS.md`](file:///F:/sorour_program/COORD/DECISIONS.md#L60))
  4. `LOGISTICS_OPERATOR` (أخصائي عمليات لوجستية)
  5. `CUSTOMS_OFFICER` (أخصائي تخليص جمركي)
  6. `FINANCE_OFFICER` (مسؤول مالي)
  7. `AUDITOR_VIEWER` (مراجع ومشاهد)
  8. `CUSTOMS_BROKER` (مخلص جمركي — أُضيف في `W2.8`)
  9. `WAREHOUSE_KEEPER` (أمين مخزن — أُضيف في `W2.8`)

> **تصحيح مهم مقارنة بتقرير الجرد الأقدم:** يمتلك `GENERAL_MANAGER` و`FINANCE_OFFICER` و`AUDITOR_VIEWER` حالياً صلاحية `trade_finance.view` في `ROLES_CONFIG` (`seed_rbac.py:233,366,404`) و`ONE_TIME_ROLE_GRANTS["2026-12-13-wave14-view-grants"]` (`541-584`). وفي المقابل، **لا يمتلك أي دور غير `ADMIN` صلاحية `master_data.edit` حالياً في `seed_rbac.py`**.

---

## 1. المصفوفة النهائية لجميع الـ 176 مساراً (المسار، الصلاحية، الأدوار قبل وبعد)

### 1.1 اختصارات الأدوار المستخدمة في الجدول
- `ALL9`: الأدوار الـ 9 كلها (`ADMIN, GENERAL_MANAGER, OPERATIONS_MANAGER, LOGISTICS_OPERATOR, CUSTOMS_OFFICER, FINANCE_OFFICER, AUDITOR_VIEWER, CUSTOMS_BROKER, WAREHOUSE_KEEPER`)
- `MD_CREATE_5`: الخمسة المحددة بقرار المالك (`ADMIN, GENERAL_MANAGER, OPERATIONS_MANAGER, LOGISTICS_OPERATOR, FINANCE_OFFICER`)
- `MD_EDIT_4`: الأربعة المحددة بقرار المالك (`ADMIN, GENERAL_MANAGER, OPERATIONS_MANAGER, FINANCE_OFFICER` — بدون `LOGISTICS_OPERATOR`)
- `ADMIN_ONLY`: `ADMIN` فقط (إلا عبر منح فردي في `user_permissions` لصلاحيات غير محظورة بـ `require_admin`)
- `GM`: `GENERAL_MANAGER` | `OM`: `OPERATIONS_MANAGER` | `LO`: `LOGISTICS_OPERATOR` | `CO`: `CUSTOMS_OFFICER` | `FO`: `FINANCE_OFFICER` | `AV`: `AUDITOR_VIEWER` | `CB`: `CUSTOMS_BROKER` | `WK`: `WAREHOUSE_KEEPER`

### 1.2 قاعدة "عدم التضييق على المسار التشغيلي اليومي"
فُحصت جميع استدعاءات `frontend/lib/` للتأكد من عدم تعطيل أي شاشة/حوار تشغيلي يومي عن الدور الذي يستخدمه:
1. **قراءات وتصدير البيانات المرجعية:** `POFormDialog`, `ImportFileForm`, `ProjectFormDialog`, `CurrenciesScreen`, `SuppliersScreen`, `ImportCompaniesScreen`, `IncotermsScreen`, `TransportLocationsScreen` تستدعي `GET` و`export-*` لكل من يفتح الشاشة؛ وبما أن الأدوار الـ 9 كلها تملك `master_data.view` (`seed_rbac.py:220,263,301,335,362,393,422,450`)، فإن ربط القراءة والتصدير الأساسي بـ `master_data.view` لا يكسر أي دور.
2. **محاكي الأزمات (`WhatIfSimulatorDialog`):** يُفتح من شاشة `ImportFilesScreen` (`import_files.view` متاحة لـ `ALL9`) و`CurrenciesScreen` و`FinancialApprovalScreen`؛ لذا يُربط `/simulation/what-if` بـ `import_files.view` (أو `reports.view`) كي لا ينكسر على `LO`/`OM`/`CO`، بينما يقتصر `/fx-exposure` على `financial_approval.view` (يحجب فقط `CB`/`WK`) و`/saved-scenarios` (`POST`) على `financial_settlement.calculate` (`ADMIN, GM, FO`).
3. **الخطابات الرسمية (`FormalLetterGeneratorDialog` و`SupplierRequestLetterDialog`):** تُفتح يومياً من شاشات مستندات الاستيراد (`import_documentation.upload` لدى `LO, OM, CO, CB`) ومن شاشة `BankForm4` (`bank_form4.manage` لدى `ADMIN, GM, LO, OM, FO`)؛ ربط `POST /formal-letters/generate` بـ `require_any_permission("import_documentation.upload", "import_documentation.approve", "bank_form4.manage")` يحمي من `AV/WK` دون كسر `LO/OM/CO/CB/GM/FO`، بينما يقتصر `POST /mark-supplier-request-sent` على `import_documentation.upload` (`ADMIN, LO, OM, CO, CB`).
4. **استخراج كيانات البيانات الرئيسية الذكي (`EntityExtractor` → `/api/v1/smart-upload/*`):** في `modules/smart_document_upload/router.py:38,97-108` يفرض `check_module_extract_permission` صلاحية `master_data.edit` لو كان `module_name in MASTER_DATA_MODULES`؛ ومع منح `LOGISTICS_OPERATOR` صلاحية `master_data.create` دون `.edit` يجب قبول `(master_data.create OR master_data.edit)` في دالة التحقق تلك كي لا يتعطل الاستخراج الذكي للمورد/الشركة الجديدة على `LO`.
5. **الإشعارات (`notifications`) ونبضة اليوم (`pulse/today`):** تُستدعى يومياً لكل مستخدم داخل شريط التطبيق ولوحة اليوم؛ `/notifications` تبقى مفتوحة عبر `get_current_user` للقراءة مع تصفية `target_role` برمجياً، و`/pulse/today` تُربط بـ `import_files.view` (مع `ALL9`).

### 1.3 الجدول الكامل للـ 176 مساراً (#1 إلى #176)

| # | الموديول | Method & Path | المرجع في الكود | الصلاحية قبل | الأدوار قبل | الصلاحية بعد (النهائية) | الأدوار بعد | ملاحظة التشغيل اليومي |
|---:|---|---|---|---|---|---|---|---|
| 1 | `main` | `GET /` | `main.py:616` | لا يوجد (Public) | عام بدون توكن | عام بالتصميم (`PUBLIC_ROUTES`) | عام بدون توكن | مسار liveness/dashboard؛ لا تغيير |
| 2 | `main` | `GET /health` | `main.py:630` | لا يوجد (Public) | عام بدون توكن | عام بالتصميم (`PUBLIC_ROUTES`) | عام بدون توكن | فحص صحة الخادم؛ لا تغيير |
| 3 | `main` | `GET /api/v1/health` | `main.py:630` | لا يوجد (Public) | عام بدون توكن | عام بالتصميم (`PUBLIC_ROUTES`) | عام بدون توكن | فحص صحة الخادم؛ لا تغيير |
| 4 | `main` | `GET /api/v1/system/version-check` | `main.py:662` | لا يوجد (Public) | عام بدون توكن | عام بالتصميم (`PUBLIC_ROUTES`) | عام بدون توكن | فحص إصدار التطبيق؛ لا تغيير |
| 5 | `main` | `GET /api/v1/system/version` | `main.py:662` | لا يوجد (Public) | عام بدون توكن | عام بالتصميم (`PUBLIC_ROUTES`) | عام بدون توكن | فحص إصدار التطبيق؛ لا تغيير |
| 6 | `auth` | `POST /api/v1/auth/login` | `modules/auth/router.py:87` | لا يوجد (Public) | عام بدون توكن | عام بالتصميم (`PUBLIC_ROUTES`) | عام بدون توكن | تسجيل الدخول؛ محمي بـ `login_limiter` |
| 7 | `auth` | `POST /api/v1/auth/refresh` | `modules/auth/router.py:122` | لا يوجد (Public) | عام بدون توكن | عام بالتصميم (`PUBLIC_ROUTES`) | عام بدون توكن | تدوير التوكن؛ لا تغيير |
| 8 | `auth` | `GET /api/v1/auth/me` | `modules/auth/router.py:153` | `get_current_user` | `ALL9` | `get_current_user` (عام بالتصميم) | `ALL9` | خدمة ذاتية + `PASSWORD_CHANGE_EXEMPT_ROUTES` |
| 9 | `auth` | `POST /api/v1/auth/me/change-password` | `modules/auth/router.py:158` | `get_current_user` | `ALL9` | `get_current_user` (عام بالتصميم) | `ALL9` | خدمة ذاتية + `PASSWORD_CHANGE_EXEMPT_ROUTES` |
| 10 | `auth` | `POST /api/v1/auth/logout` | `modules/auth/router.py:177` | لا يوجد (Public/Token) | عام/توكن | عام بالتصميم (`PUBLIC_ROUTES`) | عام/توكن | تسجيل الخروج؛ لا تغيير |
| 11 | `auth` | `GET /api/v1/auth/me/permissions` | `modules/auth/router.py:213` | `get_current_user` | `ALL9` | `get_current_user` (عام بالتصميم) | `ALL9` | تغذية `currentPermissionsProvider` لكل الأدوار |
| 12 | `import_companies` | `POST /api/v1/import-companies` | `modules/import_companies/router.py:43` | `get_current_user` | `ALL9` | `master_data.create` | `MD_CREATE_5` | الإضافة للخمسة المحددين بقرار المالك |
| 13 | `import_companies` | `GET /api/v1/import-companies/paginated` | `modules/import_companies/router.py:62` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة يومية متاحة للجميع |
| 14 | `import_companies` | `GET /api/v1/import-companies` | `modules/import_companies/router.py:86` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قوائم منسدلة في ملفات الاستيراد والنماذج |
| 15 | `import_companies` | `GET /api/v1/import-companies/excel-template` | `modules/import_companies/router.py:111` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تحميل القالب لا يكتب بالقاعدة |
| 16 | `import_companies` | `POST /api/v1/import-companies/import-excel` | `modules/import_companies/router.py:131` | `get_current_user` | `ALL9` | `master_data.create` *(أو `.edit` — انظر §2.د/تنبيه الاستيراد)* | `MD_CREATE_5` *(أو `MD_EDIT_4`)* | إنشاء جماعي؛ يُنصح بحسم `.create` vs `.edit` (في الجدول موصى بـ `.edit` للأمان أو `.create` للاتساق مع الإضافة) |
| 17 | `import_companies` | `GET /api/v1/import-companies/export-csv` | `modules/import_companies/router.py:173` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | لا يضيّق على عارضي الشاشة |
| 18 | `import_companies` | `GET /api/v1/import-companies/export-excel` | `modules/import_companies/router.py:204` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | لا يضيّق على عارضي الشاشة |
| 19 | `import_companies` | `GET /api/v1/import-companies/export-pdf` | `modules/import_companies/router.py:235` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | لا يضيّق على عارضي الشاشة |
| 20 | `import_companies` | `GET /api/v1/import-companies/{company_id}` | `modules/import_companies/router.py:270` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة بطاقة شركة مستوردة |
| 21 | `import_companies` | `PUT /api/v1/import-companies/{company_id}` | `modules/import_companies/router.py:297` | `get_current_user` | `ALL9` | `master_data.edit` | `MD_EDIT_4` | مستبعد منه `LOGISTICS_OPERATOR` بقرار المالك |
| 22 | `import_companies` | `DELETE /api/v1/import-companies/{company_id}` | `modules/import_companies/router.py:326` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | الحذف لـ `ADMIN` فقط |
| 23 | `import_companies` | `PATCH /api/v1/import-companies/{company_id}/restore` | `modules/import_companies/router.py:353` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | الاستعادة تبع الحذف (`purchase_orders.delete`) |
| 24 | `suppliers` | `POST /api/v1/suppliers` | `modules/suppliers/router.py:64` | `get_current_user` | `ALL9` | `master_data.create` | `MD_CREATE_5` | الإضافة للخمسة المحددين بقرار المالك |
| 25 | `suppliers` | `GET /api/v1/suppliers/paginated` | `modules/suppliers/router.py:82` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | عرض جدول الموردين |
| 26 | `suppliers` | `GET /api/v1/suppliers` | `modules/suppliers/router.py:106` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قوائم الموردين في PO وACID والملفات |
| 27 | `suppliers` | `GET /api/v1/suppliers/excel-template` | `modules/suppliers/router.py:121` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تحميل قالب Excel |
| 28 | `suppliers` | `POST /api/v1/suppliers/import-excel` | `modules/suppliers/router.py:153` | `get_current_user` | `ALL9` | `master_data.edit` *(موصى به لوجود حقول Decree 43 / White List، أو `.create`)* | `MD_EDIT_4` *(أو `MD_CREATE_5`)* | يتضمن حقول `registered_decree_43` و`white_list_registered` |
| 29 | `suppliers` | `GET /api/v1/suppliers/export-csv` | `modules/suppliers/router.py:201` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير قائمة الموردين |
| 30 | `suppliers` | `GET /api/v1/suppliers/export-excel` | `modules/suppliers/router.py:243` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير قائمة الموردين |
| 31 | `suppliers` | `GET /api/v1/suppliers/export-pdf` | `modules/suppliers/router.py:285` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير قائمة الموردين |
| 32 | `suppliers` | `GET /api/v1/suppliers/{supplier_id}` | `modules/suppliers/router.py:415` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تفاصيل المورد |
| 33 | `suppliers` | `PUT /api/v1/suppliers/{supplier_id}` | `modules/suppliers/router.py:433` | `get_current_user` | `ALL9` | `master_data.edit` | `MD_EDIT_4` | مستبعد منه `LOGISTICS_OPERATOR` |
| 34 | `suppliers` | `DELETE /api/v1/suppliers/{supplier_id}` | `modules/suppliers/router.py:455` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | الحذف لـ `ADMIN` فقط |
| 35 | `suppliers` | `PATCH /api/v1/suppliers/{supplier_id}/restore` | `modules/suppliers/router.py:473` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | الاستعادة تبع الحذف |
| 36 | `suppliers` | `GET /api/v1/suppliers/{supplier_id}/scorecard` | `modules/suppliers/router.py:491` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | يستدعى من بطاقة تفاصيل المورد (`suppliers_provider.dart:109`) |
| 37 | `external_service_providers` | `GET /api/v1/external-service-providers/paginated` | `modules/external_service_providers/router.py:21` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | عرض الشركاء والمخلصين والبنوك |
| 38 | `external_service_providers` | `GET /api/v1/external-service-providers` | `modules/external_service_providers/router.py:32` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قوائم منسدلة للمخلصين والخطوط الملاحية والبنوك |
| 39 | `external_service_providers` | `POST /api/v1/external-service-providers` | `modules/external_service_providers/router.py:42` | `get_current_user` | `ALL9` | `master_data.create` | `MD_CREATE_5` | إضافة شريك/مخلص/خط ملاحي/بنك/شركة تأمين |
| 40 | `external_service_providers` | `GET /api/v1/external-service-providers/excel-template` | `modules/external_service_providers/router.py:58` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تحميل قالب Excel |
| 41 | `external_service_providers` | `POST /api/v1/external-service-providers/import-excel` | `modules/external_service_providers/router.py:85` | `get_current_user` | `ALL9` | `master_data.edit` *(أو `.create`)* | `MD_EDIT_4` *(أو `MD_CREATE_5`)* | استيراد جماعي للشركاء والبنوك |
| 42 | `external_service_providers` | `GET /api/v1/external-service-providers/export-csv` | `modules/external_service_providers/router.py:128` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير دليل الشركاء |
| 43 | `external_service_providers` | `GET /api/v1/external-service-providers/export-excel` | `modules/external_service_providers/router.py:180` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير دليل الشركاء |
| 44 | `external_service_providers` | `GET /api/v1/external-service-providers/export-pdf` | `modules/external_service_providers/router.py:232` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير دليل الشركاء |
| 45 | `external_service_providers` | `GET /api/v1/external-service-providers/{provider_id}` | `modules/external_service_providers/router.py:268` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تفاصيل الشريك |
| 46 | `external_service_providers` | `GET /api/v1/external-service-providers/{provider_id}/statement-of-account` | `modules/external_service_providers/router.py:277` | `get_current_user` | `ALL9` | `trade_finance.view` | `ADMIN, GM, FO, AV` | كشف حساب مالي؛ متطابق مع كشف حساب المورد (`suppliers/router.py:327`) |
| 47 | `external_service_providers` | `GET /api/v1/external-service-providers/{provider_id}/scorecard` | `modules/external_service_providers/router.py:286` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | بطاقة أداء الشريك اللوجستي |
| 48 | `external_service_providers` | `PUT /api/v1/external-service-providers/{provider_id}` | `modules/external_service_providers/router.py:296` | `get_current_user` | `ALL9` | `master_data.edit` | `MD_EDIT_4` | تعديل بيانات الشريك/البنك |
| 49 | `external_service_providers` | `DELETE /api/v1/external-service-providers/{provider_id}` | `modules/external_service_providers/router.py:306` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | الحذف لـ `ADMIN` فقط |
| 50 | `external_service_providers` | `PATCH /api/v1/external-service-providers/{provider_id}/restore` | `modules/external_service_providers/router.py:315` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | الاستعادة تبع الحذف |
| 51 | `incoterms` | `POST /api/v1/incoterms` | `modules/incoterms/router.py:56` | `get_current_user` | `ALL9` | `master_data.create` | `MD_CREATE_5` | إضافة شرط تسليم |
| 52 | `incoterms` | `POST /api/v1/incoterms/` *(compat)* | `modules/incoterms/router.py:56` | `get_current_user` | `ALL9` | `master_data.create` | `MD_CREATE_5` | نفس الـ handler (توحيد التغطية) |
| 53 | `incoterms` | `GET /api/v1/incoterms` | `modules/incoterms/router.py:67` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة يومية في PO والملفات والمشاريع |
| 54 | `incoterms` | `GET /api/v1/incoterms/` *(compat)* | `modules/incoterms/router.py:67` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | نفس الـ handler |
| 55 | `incoterms` | `GET /api/v1/incoterms/export-csv` | `modules/incoterms/router.py:78` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير مرجعي |
| 56 | `incoterms` | `GET /api/v1/incoterms/export-excel` | `modules/incoterms/router.py:100` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير مرجعي |
| 57 | `incoterms` | `GET /api/v1/incoterms/export-pdf` | `modules/incoterms/router.py:122` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير مرجعي |
| 58 | `incoterms` | `GET /api/v1/incoterms/{incoterm_id}` | `modules/incoterms/router.py:144` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة شرط تسليم |
| 59 | `incoterms` | `PUT /api/v1/incoterms/{incoterm_id}` | `modules/incoterms/router.py:149` | `get_current_user` | `ALL9` | `master_data.edit` | `MD_EDIT_4` | تعديل شرط التسليم |
| 60 | `incoterms` | `DELETE /api/v1/incoterms/{incoterm_id}` | `modules/incoterms/router.py:159` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | حذف شرط التسليم |
| 61 | `incoterms` | `PATCH /api/v1/incoterms/{incoterm_id}/restore` | `modules/incoterms/router.py:166` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | استعادة شرط التسليم |
| 62 | `incoterms` | `POST /api/v1/cost-items` | `modules/incoterms/router.py:178` | `get_current_user` | `ALL9` | `master_data.create` | `MD_CREATE_5` | إضافة بند تكلفة |
| 63 | `incoterms` | `POST /api/v1/cost-items/` *(compat)* | `modules/incoterms/router.py:178` | `get_current_user` | `ALL9` | `master_data.create` | `MD_CREATE_5` | نفس الـ handler |
| 64 | `incoterms` | `GET /api/v1/cost-items` | `modules/incoterms/router.py:187` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة بنود التكلفة |
| 65 | `incoterms` | `GET /api/v1/cost-items/` *(compat)* | `modules/incoterms/router.py:187` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | نفس الـ handler |
| 66 | `incoterms` | `GET /api/v1/cost-items/{cost_item_id}` | `modules/incoterms/router.py:198` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة بند تكلفة |
| 67 | `incoterms` | `PUT /api/v1/cost-items/{cost_item_id}` | `modules/incoterms/router.py:203` | `get_current_user` | `ALL9` | `master_data.edit` | `MD_EDIT_4` | تعديل بند تكلفة |
| 68 | `incoterms` | `DELETE /api/v1/cost-items/{cost_item_id}` | `modules/incoterms/router.py:213` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | حذف بند تكلفة |
| 69 | `incoterms` | `PATCH /api/v1/cost-items/{cost_item_id}/restore` | `modules/incoterms/router.py:220` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | استعادة بند تكلفة |
| 70 | `incoterms` | `POST /api/v1/incoterm-responsibilities` | `modules/incoterms/router.py:236` | `get_current_user` | `ALL9` | `master_data.create` | `MD_CREATE_5` | إضافة سطر في مصفوفة المسؤوليات |
| 71 | `incoterms` | `POST /api/v1/incoterm-responsibilities/` *(compat)* | `modules/incoterms/router.py:236` | `get_current_user` | `ALL9` | `master_data.create` | `MD_CREATE_5` | نفس الـ handler |
| 72 | `incoterms` | `GET /api/v1/incoterm-responsibilities` | `modules/incoterms/router.py:253` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة مصفوفة المسؤوليات |
| 73 | `incoterms` | `GET /api/v1/incoterm-responsibilities/` *(compat)* | `modules/incoterms/router.py:253` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | نفس الـ handler |
| 74 | `incoterms` | `GET /api/v1/incoterm-responsibilities/matrix/{incoterm_id}` | `modules/incoterms/router.py:267` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | عرض مصفوفة شرط محدد |
| 75 | `incoterms` | `PUT /api/v1/incoterm-responsibilities/{responsibility_id}` | `modules/incoterms/router.py:278` | `get_current_user` | `ALL9` | `master_data.edit` | `MD_EDIT_4` | تعديل مصفوفة المسؤوليات |
| 76 | `incoterms` | `DELETE /api/v1/incoterm-responsibilities/{responsibility_id}` | `modules/incoterms/router.py:295` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | حذف سطر مسؤولية |
| 77 | `transport_locations` | `GET /api/v1/transport-locations/paginated` | `modules/transport_locations/router.py:22` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة الموانئ والمنافذ |
| 78 | `transport_locations` | `GET /api/v1/transport-locations` | `modules/transport_locations/router.py:39` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قوائم منسدلة للموانئ يومياً |
| 79 | `transport_locations` | `GET /api/v1/transport-locations/excel-template` | `modules/transport_locations/router.py:74` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تحميل القالب |
| 80 | `transport_locations` | `GET /api/v1/transport-locations/export-csv` | `modules/transport_locations/router.py:121` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير المواقع |
| 81 | `transport_locations` | `GET /api/v1/transport-locations/export-excel` | `modules/transport_locations/router.py:147` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير المواقع |
| 82 | `transport_locations` | `GET /api/v1/transport-locations/export-pdf` | `modules/transport_locations/router.py:173` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير المواقع |
| 83 | `transport_locations` | `GET /api/v1/transport-locations/{location_id}` | `modules/transport_locations/router.py:198` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة موقع محدد |
| 84 | `currencies` | `POST /api/v1/currencies/convert` | `modules/currencies/router.py:30` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | حاسبة تحويل العملة غير مقيّدة؛ قراءة فقط |
| 85 | `currencies` | `POST /api/v1/currencies/gain-loss` | `modules/currencies/router.py:45` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | حساب فروق العملة لحظياً بدون كتابة DB |
| 86 | `currencies` | `GET /api/v1/currencies/rate` | `modules/currencies/router.py:62` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة سعر صرف تاريخي في العقود والفواتير |
| 87 | `currencies` | `GET /api/v1/currencies` | `modules/currencies/router.py:73` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قوائم العملات اليومية |
| 88 | `currencies` | `GET /api/v1/currencies/export-csv` | `modules/currencies/router.py:83` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير جدول العملات |
| 89 | `currencies` | `GET /api/v1/currencies/export-excel` | `modules/currencies/router.py:109` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير جدول العملات |
| 90 | `currencies` | `GET /api/v1/currencies/export-pdf` | `modules/currencies/router.py:135` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تصدير جدول العملات |
| 91 | `currencies` | `GET /api/v1/currencies/{currency_id}` | `modules/currencies/router.py:162` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تفاصيل عملة |
| 92 | `currencies` | `POST /api/v1/currencies` | `modules/currencies/router.py:171` | `get_current_user` | `ALL9` | `master_data.create` | `MD_CREATE_5` | إنشاء عملة جديدة |
| 93 | `currencies` | `PUT /api/v1/currencies/{currency_id}` | `modules/currencies/router.py:180` | `get_current_user` | `ALL9` | `master_data.edit` | `MD_EDIT_4` | تعديل بيانات العملة/الكسور العشرية |
| 94 | `currencies` | `DELETE /api/v1/currencies/{currency_id}` | `modules/currencies/router.py:190` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | تعطيل/حذف عملة |
| 95 | `currencies` | `POST /api/v1/currencies/{currency_id}/restore` | `modules/currencies/router.py:199` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | استعادة عملة محذوفة |
| 96 | `projects` | `GET /api/v1/projects` | `modules/projects/router.py:17` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة المشاريع ومراكز التكلفة |
| 97 | `projects` | `GET /api/v1/projects/export-csv` | `modules/projects/router.py:40` | `get_current_user` | `ALL9` | `financial_approval.view` أو `reports.view` *(اقتراح: `reports.view`)* | `ADMIN, GM, LO, OM, CO, FO, AV` | يتضمن `budget`؛ يتطابق مع قاعدة شاشة #31 في السايدبار (`home_sidebar_nav_list.dart:55`) |
| 98 | `projects` | `GET /api/v1/projects/export-excel` | `modules/projects/router.py:70` | `get_current_user` | `ALL9` | `reports.view` | `ADMIN, GM, LO, OM, CO, FO, AV` | يتضمن `budget`؛ لا يضيّق على عارضي شاشة #31 |
| 99 | `projects` | `GET /api/v1/projects/export-pdf` | `modules/projects/router.py:100` | `get_current_user` | `ALL9` | `reports.view` | `ADMIN, GM, LO, OM, CO, FO, AV` | يتضمن `budget` |
| 100 | `projects` | `GET /api/v1/projects/excel-template` | `modules/projects/router.py:129` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تحميل قالب المشاريع |
| 101 | `projects` | `GET /api/v1/projects/{project_id}` | `modules/projects/router.py:182` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تفاصيل مشروع |
| 102 | `projects` | `GET /api/v1/projects/{project_id}/financial-commitments` | `modules/projects/router.py:191` | `get_current_user` | `ALL9` | `financial_approval.view` | `ADMIN, GM, LO, OM, CO, FO, AV` | يحجب غير المخوّلين مالياً (`CB, WK`) ويبقي الشاشة سليمة لمن يشاهدها |
| 103 | `notifications` | `GET /api/v1/notifications/paginated` | `modules/notifications/router.py:41` | `get_current_user` | `ALL9` | `get_current_user` + تصفية إجبارية بدور المستخدم (`repository.py`) لغير `ADMIN` | `ALL9` (نطاق الدور فقط) | الإشعارات يومية لكل دور؛ التصفية الإلزامية تمنع تسريب تنبيهات أدوار أخرى عبر `target_role` |
| 104 | `notifications` | `GET /api/v1/notifications` | `modules/notifications/router.py:62` | `get_current_user` | `ALL9` | `get_current_user` + تصفية إجبارية بدور المستخدم لغير `ADMIN` | `ALL9` (نطاق الدور فقط) | يغذي `NotificationBellWidget`؛ لا يُضيَّق على أحد |
| 105 | `notifications` | `GET /api/v1/notifications/summary` | `modules/notifications/router.py:74` | `get_current_user` | `ALL9` | `get_current_user` + تصفية إجبارية بدور المستخدم لغير `ADMIN` | `ALL9` (نطاق الدور فقط) | ملخص الجرس لكل دور |
| 106 | `notifications` | `PATCH /api/v1/notifications/{notification_id}/read` | `modules/notifications/router.py:108` | `get_current_user` | `ALL9` | `get_current_user` + فحص ملكية/مطابقة `target_role in ("ALL", user_role)` لغير `ADMIN` | `ALL9` (على تنبيهات دوره و`ALL` فقط) | يمنع تعليم تنبيهات أدوار أخرى كمقروءة دون كسر جرس التنبيهات |
| 107 | `notifications` | `POST /api/v1/notifications/mark-all-read` | `modules/notifications/router.py:118` | `get_current_user` | `ALL9` | `get_current_user` + حصر التحديث على `target_role in ("ALL", user_role)` لغير `ADMIN` | `ALL9` (على تنبيهات دوره و`ALL` فقط) | يمنع مسح تنبيهات كل الأدوار بضغطة واحدة |
| 108 | `notifications` | `WS /api/v1/notifications/ws` | `modules/notifications/router.py:159` | JWT في أول إطار (`authenticate_ws_token`) | `ALL9` | JWT أول إطار + تصفية البث لغير `ADMIN` (مستحسن لاحقاً) | `ALL9` | عام HTTP بالتصميم (WebSocket لا يحمل header) |
| 109 | `smart_document_upload` | `POST /api/v1/smart-upload/upload` | `modules/smart_document_upload/router.py:136` | `EXTRACT` (`require_any_permission`) + `check_module_extract_permission` | حسب الموديول (`ADMIN, GM, LO, OM, CO, CB, FO` لبعض) | توثيق `EXTRACT` في الحارس + قبول `master_data.create \| master_data.edit` لوحدات البيانات الرئيسية | نفسه + إضافة `LO` لاستخراج البيانات الرئيسية | تصحيح حارس الفحص وتوافق `EntityExtractor` لـ `LO` |
| 110 | `smart_document_upload` | `POST /api/v1/smart-upload/upload/{module}` | `modules/smart_document_upload/router.py:164` | `EXTRACT` + `check_module_extract_permission` | نفسه | نفسه (توثيق + `master_data.create \| .edit` لكيانات البيانات) | نفسه + `LO` لكيانات البيانات | مستخدم في `ExtractorService` |
| 111 | `smart_document_upload` | `POST /api/v1/smart-upload/parse/{module}` | `modules/smart_document_upload/router.py:192` | `EXTRACT` + `check_module_extract_permission` | نفسه | نفسه | نفسه | مستخدم في `SmartUploadButton` |
| 112 | `smart_document_upload` | `POST /api/v1/smart-upload/parse-multi/{module}` | `modules/smart_document_upload/router.py:245` | `EXTRACT` + `check_module_extract_permission` | نفسه | نفسه | نفسه | مستخدم في `SmartUploadButton` |
| 113 | `smart_document_upload` | `POST /api/v1/smart-upload/parse-text/{module}` | `modules/smart_document_upload/router.py:285` | `EXTRACT` + `check_module_extract_permission` | نفسه | نفسه | نفسه | مستخدم في `ExtractorService` و`FreightQuotations` |
| 114 | `smart_document_upload` | `GET /api/v1/smart-upload/sessions` | `modules/smart_document_upload/router.py:324` | `SESSIONS_READ` (`VIEW + OPERATIONAL_EXTRACT_CODES`) | `ADMIN, GM, LO, OM, CO, FO*, AV, CB` | توثيق `SESSIONS_READ` في حارس التغطية | نفسه (لا تغيير) | محمي فعلياً منذ قبل (`router.py:119`) |
| 115 | `smart_document_upload` | `GET /api/v1/smart-upload/sessions/{session_id}` | `modules/smart_document_upload/router.py:341` | `SESSIONS_READ` | نفسه | توثيق `SESSIONS_READ` في حارس التغطية | نفسه (لا تغيير) | محمي فعلياً منذ قبل |
| 116 | `smart_document_upload` | `GET /api/v1/smart-upload/modules` | `modules/smart_document_upload/router.py:373` | `get_current_user` | `ALL9` | `get_current_user` (قائمة ثابتة `SUPPORTED_MODULES` لتهيئة الواجهة) | `ALL9` | لا يقرأ DB ولا بيانات حساسة |
| 117 | `smart_document_upload` | `POST /api/v1/smart-upload/extract/commercial-invoice` | `modules/smart_document_upload/router.py:387` | `OPERATIONAL_EXTRACT` | `ADMIN, GM, LO, OM, CO, CB` (`GM` عبر `quotations.manage`) | توثيق `OPERATIONAL_EXTRACT` في الحارس | نفسه | محمي فعلياً منذ قبل |
| 118 | `smart_document_upload` | `POST /api/v1/smart-upload/extract/bill-of-lading` | `modules/smart_document_upload/router.py:415` | `OPERATIONAL_EXTRACT` | `ADMIN, GM, LO, OM, CO, CB` | توثيق `OPERATIONAL_EXTRACT` في الحارس | نفسه | محمي فعلياً منذ قبل |
| 119 | `smart_document_upload` | `POST /api/v1/smart-upload/extract/packing-list` | `modules/smart_document_upload/router.py:443` | `EXTRACT` | نفسه | توثيق `EXTRACT` في الحارس | نفسه | محمي فعلياً منذ قبل |
| 120 | `smart_document_upload` | `POST /api/v1/smart-upload/cross-check/invoice-vs-bl` | `modules/smart_document_upload/router.py:470` | `OPERATIONAL_EXTRACT` | `ADMIN, GM, LO, OM, CO, CB` | توثيق `OPERATIONAL_EXTRACT` في الحارس | نفسه | محمي فعلياً منذ قبل |
| 121 | `production_sync` | `GET /api/v1/production-sync/version-info` | `modules/production_sync/router.py:36` | `get_current_user` | `ALL9` | `require_permission("system.update")` *(أو `require_admin` ليتطابق مع شاشة #59 و`/compare` و`/backups`)* | `ADMIN_ONLY` | شاشة #59 محجوبة على `ADMIN` فقط في السايدبار (`home_sidebar_nav_list.dart:81`)؛ ويكشف مسار DB والنسخ |
| 122 | `production_sync` | `GET /api/v1/production-sync/check-updates` | `modules/production_sync/router.py:49` | `get_current_user` | `ALL9` | `get_current_user` (عام بالتصميم — مرجعي محلي) | `ALL9` | يعيد معلومات إصدار محلي بدون اتصال خارجي |
| 123 | `production_sync` | `GET /api/v1/production-sync/check-update` | `modules/production_sync/router.py:152` | `get_current_user` | `ALL9` | `get_current_user` (عام بالتصميم — مرجعي محلي) | `ALL9` | يعيد معلومات إصدار محلي بدون اتصال خارجي |
| 124 | `production_sync` | `GET /api/v1/production-sync/installer-info` | `modules/production_sync/router.py:165` | `get_current_user` | `ALL9` | `get_current_user` (عام بالتصميم — مرجعي محلي) | `ALL9` | يعيد بيانات المثبت من manifest |
| 125 | `route_intelligence` | `GET /api/v1/route-intelligence/supplier/{supplier_id}` | `modules/route_intelligence/router.py:30` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | يُستدعى من تفاصيل المورد (`suppliers_provider.dart:114`) |
| 126 | `route_intelligence` | `POST /api/v1/route-intelligence/notes` | `modules/route_intelligence/router.py:40` | `get_current_user` | `ALL9` | `require_any_permission("master_data.edit", "import_files.edit")` *(أو `master_data.edit` فقط؛ الأول يُبقي `LO/OM` في ملفاتهم)* | `ADMIN, GM, OM, LO, FO` | يمنع `CO, AV, CB, WK` من كتابة ملاحظات تفاوضية على الموردين |
| 127 | `route_intelligence` | `GET /api/v1/route-intelligence/supplier/{supplier_id}/notes` | `modules/route_intelligence/router.py:49` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | قراءة ملاحظات المورد |
| 128 | `simulation` | `POST /api/v1/simulation/what-if` | `modules/simulation/router.py:33` | `get_current_user` | `ALL9` | `require_any_permission("import_files.view", "financial_settlement.view")` | `ALL9` | يُفتح `WhatIfSimulatorDialog` من `import_files_screen.dart:268` و`currencies_screen.dart:309` بدون حفظ DB |
| 129 | `simulation` | `GET /api/v1/simulation/fx-exposure` | `modules/simulation/router.py:53` | `get_current_user` | `ALL9` | `financial_approval.view` | `ADMIN, GM, LO, OM, CO, FO, AV` | يمنع `CB, WK` عن انكشاف الشركة للعملات؛ ولا يكسر فاتح الحوار من العملات/الاعتمادات/الملفات |
| 130 | `simulation` | `POST /api/v1/simulation/saved-scenarios` | `modules/simulation/router.py:69` | `get_current_user` | `ALL9` | `financial_settlement.calculate` | `ADMIN, GM, FO` | حفظ السيناريو التنفيذي الاستراتيجي لمتخذي القرار المالي |
| 131 | `simulation` | `GET /api/v1/simulation/saved-scenarios` | `modules/simulation/router.py:83` | `get_current_user` | `ALL9` | `reports.view` | `ADMIN, GM, LO, OM, CO, FO, AV` | يحجب `CB, WK` |
| 132 | `smart_email_listener` | `POST /api/v1/smart-email/incoming` | `modules/smart_email_listener/router.py:54` | `get_current_user` | `ALL9` | `import_files.edit` | `ADMIN, LO, OM` | يحقن إيميل ويكتب `SmartTask`؛ يطابق المشغلين ومدير العمليات |
| 133 | `smart_email_listener` | `POST /api/v1/smart-email/parse-preview` | `modules/smart_email_listener/router.py:67` | `get_current_user` | `ALL9` | `import_files.view` | `ALL9` | معاينة في الذاكرة بدون DB؛ متطابق مع `/logs` (`import_files.view` في `router.py:75`) |
| 134 | `smart_email_listener` | `GET /api/v1/smart-email/local-outlook-status` | `modules/smart_email_listener/router.py:117` | `get_current_user` | `ALL9` | `import_files.view` | `ALL9` | يُستدعى تلقائياً من `EmailSettingsNotifier` عند فتح الحوار |
| 135 | `smart_email_listener` | `POST /api/v1/smart-email/fetch-inbox` | `modules/smart_email_listener/router.py:177` | `get_current_user` | `ALL9` | `import_files.edit` | `ADMIN, LO, OM` | يسحب IMAP ببيانات السيرفر ويولد مهاماً؛ لا يجوز لـ `AV/CB/WK/CO/FO` |
| 136 | `smart_email_listener` | `POST /api/v1/smart-email/approve-and-route-tasks` | `modules/smart_email_listener/router.py:218` | `get_current_user` | `ALL9` | `import_files.edit` | `ADMIN, LO, OM` | يعتمد ويوجه مهام بالبريد؛ يتبعه `EmailSyncReviewDialog` |
| 137 | `smart_email_listener` | `POST /smart-email/incoming` *(compat)* | `modules/smart_email_listener/router.py:54` | `get_current_user` | `ALL9` | `import_files.edit` | `ADMIN, LO, OM` | نفس الـ handler لـ #132 |
| 138 | `smart_email_listener` | `POST /smart-email/parse-preview` *(compat)* | `modules/smart_email_listener/router.py:67` | `get_current_user` | `ALL9` | `import_files.view` | `ALL9` | نفس الـ handler لـ #133 |
| 139 | `smart_email_listener` | `GET /smart-email/local-outlook-status` *(compat)* | `modules/smart_email_listener/router.py:117` | `get_current_user` | `ALL9` | `import_files.view` | `ALL9` | نفس الـ handler لـ #134 |
| 140 | `smart_email_listener` | `POST /smart-email/fetch-inbox` *(compat)* | `modules/smart_email_listener/router.py:177` | `get_current_user` | `ALL9` | `import_files.edit` | `ADMIN, LO, OM` | نفس الـ handler لـ #135 |
| 141 | `smart_email_listener` | `POST /smart-email/approve-and-route-tasks` *(compat)* | `modules/smart_email_listener/router.py:218` | `get_current_user` | `ALL9` | `import_files.edit` | `ADMIN, LO, OM` | نفس الـ handler لـ #136 |
| 142 | `formal_letters` | `GET /api/v1/formal-letters/templates` | `modules/formal_letters/router.py:35` | `get_current_user` | `ALL9` | `require_any_permission("import_documentation.view", "bank_form4.view")` | `ADMIN, GM, LO, OM, CO, FO, AV, CB` | يحجب `WK` ويُبقي الحوار صالحاً لمستخدمي الشحن والمستندات ونموذج 4 |
| 143 | `formal_letters` | `POST /api/v1/formal-letters/generate` | `modules/formal_letters/router.py:45` | `get_current_user` | `ALL9` | `require_any_permission("import_documentation.upload", "import_documentation.approve", "bank_form4.manage")` | `ADMIN, GM, LO, OM, CO, FO, CB` | يُبقي التشغيل اليومي للمستندات ونموذج 4 ويمنع `AV` و`WK` من إصدار خطابات رسمية |
| 144 | `formal_letters` | `GET /api/v1/formal-letters/history/{import_file_id}` | `modules/formal_letters/router.py:54` | `get_current_user` | `ALL9` | `require_any_permission("import_documentation.view", "bank_form4.view")` | `ADMIN, GM, LO, OM, CO, FO, AV, CB` | سجل الخطابات في الحوار |
| 145 | `formal_letters` | `GET /api/v1/formal-letters/supplier-request-status/{import_file_id}` | `modules/formal_letters/router.py:63` | `get_current_user` | `ALL9` | `import_documentation.view` | `ADMIN, GM, LO, OM, CO, AV, CB` | يُطلب من `OriginalDocsAndCargoXScreen` (شاشة 54، قاعدتها `import_documentation.view`) |
| 146 | `formal_letters` | `POST /api/v1/formal-letters/mark-supplier-request-sent` | `modules/formal_letters/router.py:72` | `get_current_user` | `ALL9` | `import_documentation.upload` | `ADMIN, LO, OM, CO, CB` | يعدّل حالة طلب الأصول والمهمة الذكية في CargoX |
| 147 | `freight_data_connector` | `GET /api/v1/freight-data/status` | `modules/freight_data_connector/router.py:32` | `get_current_user` | `ALL9` | `demurrage_detention.view` | `ADMIN, GM, LO, OM, CO, AV, CB, WK` | يُفتح من شاشة 44 (`demurrage_detention.view`؛ يحجب فقط `FO` المتوافق مع السايدبار) |
| 148 | `freight_data_connector` | `GET /api/v1/freight-data/snapshots/latest` | `modules/freight_data_connector/router.py:42` | `get_current_user` | `ALL9` | `demurrage_detention.view` | `ADMIN, GM, LO, OM, CO, AV, CB, WK` | قراءة مؤشرات الشحن |
| 149 | `freight_data_connector` | `POST /api/v1/freight-data/snapshots/sync` | `modules/freight_data_connector/router.py:57` | `get_current_user` | `ALL9` | `demurrage_detention.manage` | `ADMIN, LO, OM` | مزامنة خارجية وكتابة DB |
| 150 | `freight_data_connector` | `POST /api/v1/freight-data/sync-shaq-freight` | `modules/freight_data_connector/router.py:57` | `get_current_user` | `ALL9` | `demurrage_detention.manage` | `ADMIN, LO, OM` | نفس الـ handler لـ #149 |
| 151 | `freight_data_connector` | `GET /api/v1/freight-data/demurrage-rules` | `modules/freight_data_connector/router.py:75` | `get_current_user` | `ALL9` | `demurrage_detention.view` | `ADMIN, GM, LO, OM, CO, AV, CB, WK` | قراءة قواعد الأرضيات |
| 152 | `freight_data_connector` | `POST /api/v1/freight-data/demurrage-rules/sync` | `modules/freight_data_connector/router.py:85` | `get_current_user` | `ALL9` | `demurrage_detention.manage` | `ADMIN, LO, OM` | يستهلك حصة `ExternalApiQuotaLog` المدفوعة |
| 153 | `freight_data_connector` | `GET /api/v1/freight-data/port-tariffs` | `modules/freight_data_connector/router.py:99` | `get_current_user` | `ALL9` | `demurrage_detention.view` | `ADMIN, GM, LO, OM, CO, AV, CB, WK` | قراءة تعريفات الموانئ |
| 154 | `freight_data_connector` | `POST /api/v1/freight-data/port-tariffs` | `modules/freight_data_connector/router.py:110` | `get_current_user` | `ALL9` | `demurrage_detention.manage` | `ADMIN, LO, OM` | تسجيل مراسيم تعريفات الموانئ |
| 155 | `freight_data_connector` | `POST /api/v1/freight-data/calculate-dual-demurrage` | `modules/freight_data_connector/router.py:132` | `get_current_user` | `ALL9` | `demurrage_detention.view` | `ADMIN, GM, LO, OM, CO, AV, CB, WK` | حاسبة محلية بدون كتابة DB؛ مستخدمة في `FreightDataMonitorDialog` |
| 156 | `expense_catalog` | `GET /api/v1/expense-catalog` | `modules/expense_catalog/router.py:38` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | متسق مع `/broker-mappings/all` (`router.py:118`) |
| 157 | `expense_catalog` | `POST /api/v1/expense-catalog` | `modules/expense_catalog/router.py:55` | `get_current_user` | `ALL9` | `master_data.create` | `MD_CREATE_5` | إضافة كود مصروف جديد للكتالوج |
| 158 | `expense_catalog` | `GET /api/v1/expense-catalog/{code}` | `modules/expense_catalog/router.py:67` | `get_current_user` | `ALL9` | `master_data.view` | `ALL9` | تفاصيل بند مصروف |
| 159 | `expense_catalog` | `PUT /api/v1/expense-catalog/{code}` | `modules/expense_catalog/router.py:79` | `get_current_user` | `ALL9` | `master_data.edit` | `MD_EDIT_4` | تعديل بند مصروف (`LO` مستبعد) |
| 160 | `expense_catalog` | `POST /api/v1/expense-catalog/{code}/patterns` | `modules/expense_catalog/router.py:92` | `get_current_user` | `ALL9` | `master_data.edit` | `MD_EDIT_4` | تعديل بند قائم بإضافة نمط تعرف (`add_pattern`) |
| 161 | `expense_catalog` | `DELETE /api/v1/expense-catalog/{code}` | `modules/expense_catalog/router.py:105` | `get_current_user` | `ALL9` | `master_data.delete` | `ADMIN_ONLY` | تعطيل/حذف بند كتالوج المصروفات لـ `ADMIN` فقط |
| 162 | `recalculation` | `POST /api/v1/recalculation/preview` | `modules/recalculation/router.py:35` | `get_current_user` + `ensure_can_view` (`service.py:282`) | حسب الهدف: `financial_approval.view` أو `financial_settlement.view` | إضافة router-level `require_any_permission("financial_approval.view", "financial_settlement.view")` مع بقاء `ensure_can_view` | نفسه (لا تغيير وظيفي) | فحص صريح على مستوى الراوتر دون تضييق |
| 163 | `recalculation` | `GET /api/v1/recalculation/logs` | `modules/recalculation/router.py:78` | `get_current_user` + `ensure_can_view` (`service.py:1010`) | نفسه | إضافة router-level `require_any_permission("financial_approval.view", "financial_settlement.view")` مع بقاء `ensure_can_view` | نفسه | قراءة سجل إعادة الاحتساب |
| 164 | `recalculation` | `GET /api/v1/recalculation/dependencies` | `modules/recalculation/router.py:94` | `get_current_user` + فلتر `service.py:1019-1026` | حسب `TARGET_VIEW_PERMISSIONS` | إضافة router-level `require_any_permission("financial_approval.view", "financial_settlement.view")` مع بقاء فلتر الخدمة | نفسه | خريطة التبعيات |
| 165 | `system_observability` | `GET /api/v1/system/observability/metrics` | `modules/system_observability/router.py:36` | `get_current_user` | `ALL9` | `audit_logs.view` *(مع مطابقة `home_sidebar_nav_list.dart:86`)* | `ADMIN, GM, AV` | شاشة #69 في الواجهة مخفية عن غير المديرين؛ `audit_logs.view` يتيحها للمدير العام والمراجع دون البقية |
| 166 | `system_observability` | `GET /api/v1/system/observability/database` | `modules/system_observability/router.py:44` | `get_current_user` | `ALL9` | `audit_logs.view` | `ADMIN, GM, AV` | صحة DB وWAL والاستعلامات البطيئة |
| 167 | `system_observability` | `GET /api/v1/system/observability/domain-radar` | `modules/system_observability/router.py:52` | `get_current_user` | `ALL9` | `audit_logs.view` | `ADMIN, GM, AV` | رادار المخاطر الدوميني |
| 168 | `system_observability` | `GET /api/v1/system/observability/recent-traffic` | `modules/system_observability/router.py:69` | `get_current_user` | `ALL9` | `audit_logs.view` | `ADMIN, GM, AV` | سجل الطلبات الأخيرة |
| 169 | `system_observability` | `POST /api/v1/system/observability/alerts/evaluate` | `modules/system_observability/router.py:102` | `get_current_user` (`is_admin_user` فقط عند `force=True`) | `ALL9` عند `force=False`؛ `ADMIN` عند `force=True` | `require_admin` دائماً (أو `system.update`)، مع إبقاء المهام المجدولة داخلية في السيرفر | `ADMIN_ONLY` | يسد ثغرة إطلاق إرسال إيميلات/إشعارات تنبيهية لأي مستخدم عند `force=False` |
| 170 | `system_observability` | `GET /api/v1/system/observability/alerts/history` | `modules/system_observability/router.py:152` | `get_current_user` | `ALL9` | `audit_logs.view` | `ADMIN, GM, AV` | سجل التنبيهات والـ cooldown |
| 171 | `system_observability` | `GET /api/v1/system/observability/daily-report/latest` | `modules/system_observability/router.py:182` | `get_current_user` | `ALL9` | `audit_logs.view` | `ADMIN, GM, AV` | أحدث تقرير مراقبة يومي |
| 172 | `system_observability` | `GET /api/v1/system/observability/daily-report/history` | `modules/system_observability/router.py:201` | `get_current_user` | `ALL9` | `audit_logs.view` | `ADMIN, GM, AV` | أرشيف تقارير المراقبة اليومية |
| 173 | `app_update` | `GET /api/v1/app-update/check` | `modules/app_update/router.py:39` | `get_current_user` | `ALL9` | `get_current_user` *(تقييد `force=True` داخلياً بـ `system.update` مستحسن)* | `ALL9` | فحص توفر التحديثات من تطبيق سطح المكتب (عام بالتصميم) |
| 174 | `app_update` | `GET /api/v1/app-update/status` | `modules/app_update/router.py:47` | `get_current_user` | `ALL9` | `get_current_user` (عام بالتصميم) | `ALL9` | قراءة حالة التنزيل والتثبيت |
| 175 | `app_update` | `GET /api/v1/app-update/last-result` | `modules/app_update/router.py:108` | `get_current_user` + `caller_has_system_update` | `ALL9` | `get_current_user` (عام بالتصميم؛ الإقرار لـ `system.update`) | `ALL9` | موثق في `modules/app_update/router.py:99-105` |
| 176 | `pulse` | `GET /api/v1/pulse/today` | `modules/pulse/router.py:18` | `get_current_user` | `ALL9` | `import_files.view` | `ALL9` | يغذي شاشة #89 (`home_sidebar_nav_list.dart:114` rule = `import_files.view`) |

> **ملاحظة حول المسارات الشقيقة في البيانات الرئيسية (خارج الـ 176):** موديولات `projects/router.py` (`lines 145, 199-233`) و`transport_locations/router.py` (`lines 88, 206-248`) و`master_items/router.py` و`goeic/router.py` و`certifications/router.py` و`expense_catalog/router.py:132,152` (`/broker-mappings/*`) تحمي مسارات الإنشاء والحذف لديها حالياً بـ `master_data.edit`. عند منح `master_data.edit` للأدوار الـ 4 في خطة `RBAC-176`، ستحصل تلك الأدوار تلقائياً على الصلاحية في تلك المسارات أيضاً، بينما يوصى لاحقاً (أو ضمن الدفعة 3/4) بمواءمة `POST` و`DELETE` في `projects` و`transport_locations` مع `.create` و`.delete` لتوحيد القاعدة — وأما `certifications` و`goeic` فبقاؤها بـ `.edit` متروك لقرار المالك عند التوسيع.

---

## 2. الصلاحيات الجديدة وأثرها على كل دور + الإجابات الموثّقة بالدليل

### 2.1 الصلاحيات الجديدة في `PERMISSIONS_CATALOG` وأثرها على الأدوار الـ 9
تُضاف صلاحيتان ذريتان جديدتان إلى `PERMISSIONS_CATALOG` في [`modules/auth/seed_rbac.py:97-100`](file:///F:/wt/rbac-plan/modules/auth/seed_rbac.py#L97-L100):
1. **`master_data.create`** (`module="master_data"`, `action="create"`): إضافة سجلات البيانات الرئيسية (موردين، شركات مستوردة، شركاء/بنوك، عملات، شروط تسليم وبنود تكلفة، كتالوج مصروفات).
2. **`master_data.delete`** (`module="master_data"`, `action="delete"`): حذف/تعطيل واستعادة سجلات البيانات الرئيسية.

| الدور (من الـ 9 في `ROLES_CONFIG`) | `master_data.view` (قبل → بعد) | `master_data.create` (جديدة — بعد) | `master_data.edit` (قبل → بعد) | `master_data.delete` (جديدة — بعد) | الأثر الفعلي مقارنة بالوضع المفتوح الحالي |
|---|---|---|---|---|---|
| `ADMIN` | ✅ → ✅ (`*`) | ✅ (`*`) | ✅ (`*`) → ✅ (`*`) | ✅ (`*`) | لا يفقد أي صلاحية |
| `GENERAL_MANAGER` | ✅ → ✅ | ✅ | ❌ → ✅ | ❌ | يُقنَّن له الإنشاء والتعديل ويُمنع من الحذف/الاستعادة |
| `OPERATIONS_MANAGER` | ✅ → ✅ | ✅ | ❌ → ✅ | ❌ | يختلف عمداً عن `LOGISTICS_OPERATOR` بحق التعديل (`DECISIONS.md:60`) ويُمنع من الحذف |
| `LOGISTICS_OPERATOR` | ✅ → ✅ | ✅ | ❌ → ❌ | ❌ | يحتفظ بالإضافة (`create`) ويُمنع من التعديل (`PUT`/`patterns`) والحذف/الاستعادة |
| `FINANCE_OFFICER` | ✅ → ✅ | ✅ *(انظر 2.د)* | ❌ → ✅ *(انظر 2.د)* | ❌ | يملك الإضافة والتعديل (بدون حذف) حسب قرار المالك الأساسي |
| `CUSTOMS_OFFICER` | ✅ → ✅ | ❌ | ❌ → ❌ | ❌ | يفقد الإضافة/التعديل/الحذف في البيانات الرئيسية (يحتفظ بالقراءة) |
| `AUDITOR_VIEWER` | ✅ → ✅ | ❌ | ❌ → ❌ | ❌ | مراجع قراءة فقط (لا إضافة/تعديل/حذف) |
| `CUSTOMS_BROKER` | ✅ → ✅ | ❌ | ❌ → ❌ | ❌ | مخلص جمركي: قراءة فقط للبيانات الرئيسية |
| `WAREHOUSE_KEEPER` | ✅ → ✅ | ❌ | ❌ → ❌ | ❌ | أمين مخزن: قراءة فقط للبيانات الرئيسية |

> **نقطة تنفيذية حاسمة لـ `master_data.edit` على القواعد الموجودة:** في [`modules/auth/seed_rbac.py:715-719`](file:///F:/wt/rbac-plan/modules/auth/seed_rbac.py#L715-L719)، لا يضيف `seed_rbac` صلاحية من `ROLES_CONFIG` لدور موجود أصلاً إلا إذا كان الكود أُنشئ في نفس التشغيل (`role_created or c in new_codes`). لأن `master_data.edit` كود **قديم موجود بالفعل** في `PERMISSIONS_CATALOG`، فإن إضافته داخل `ROLES_CONFIG` لـ `GENERAL_MANAGER` و`OPERATIONS_MANAGER` و`FINANCE_OFFICER` وحدها **لن تمنحه لهم على قواعد البيانات الموجودة**؛ لذا يلزم دفعة في `ONE_TIME_ROLE_GRANTS` (`seed_rbac.py:519-585`) مع استثنائها صراحةً في اختبار [`tests/unit/test_w28_roles_and_warehouse_rbac.py:409-439`](file:///F:/wt/rbac-plan/tests/unit/test_w28_roles_and_warehouse_rbac.py#L409-L439) المقيِّد لـ `ONE_TIME_ROLE_GRANTS` بـ `.view` فقط، بالإضافة لتحديث اختبار التطابق في [`tests/unit/test_w29_override_role.py:151,164-166`](file:///F:/wt/rbac-plan/tests/unit/test_w29_override_role.py#L151).

---

### (أ) المنح والسحب لمستخدم عبر `PUT /users/{id}/permissions` و`user_permissions_dialog.dart`

- **الباك إند ([`modules/auth/router.py:301-310`](file:///F:/wt/rbac-plan/modules/auth/router.py#L301-L310) و[`modules/auth/service.py:879-989`](file:///F:/wt/rbac-plan/modules/auth/service.py#L879-L989)):**
  1. المسار `PUT /api/v1/auth/users/{user_id}/permissions` محمي بـ `require_permission("users.manage")`.
  2. يتحقق `AuthService.update_user_permissions` في `service.py:885-911` من حراس تصعيد الامتيازات لغير `ADMIN` (`_guard_admin_target`, `_guard_wider_target`, `_guard_role_assignment`, `_guard_permission_grant` — يمنع غير `ADMIN` من منح `users.manage` أو أي صلاحية لا يملكها).
  3. **استبدال كامل لقائمة التجاوزات (`service.py:900-957`):**
     - لكل عنصر في `payload.permissions` (`{permission_code, is_granted}`): يُحدَّث أو يُنشأ صف في جدول `UserPermission` (`is_granted=True` للمنح الاستثنائي، `is_granted=False` للسحب الصريح، مع تسجيل `granted_by=actor.user_id`).
     - أي صلاحية كانت موجودة في `UserPermission` للمستخدم ولم ترد في `payload.permissions` **تُحذف من `UserPermission`** (`lines 951-957`)، فتعود الصلاحية لوراثتها من الدور.
     - إذا تغيّر الدور (`role_changed`) تُرفع `token_version += 1` وتُلغى عائلة `RefreshToken` (`lines 916-920, 959-960`) وتُفصل اتصالات WebSocket؛ وإذا سُحبت صلاحية تُفصل اتصالات WebSocket (`966-967`)؛ ثم يُكتب سجل تدقيق `AuditLogService` (`970-986`) وتُمسح الذاكرة المخبأة `invalidate_permission_cache(user.user_id)` (`987`).
  4. حساب الصلاحية الفعلية في [`modules/auth/permissions.py:66-125`](file:///F:/wt/rbac-plan/modules/auth/permissions.py#L66-L125): أولاً صلاحيات الدور النشط `role_permissions`، ثم تطبيق `(code, is_granted)` من `UserPermission` (`True` يضيف الكود، `False` يزيله). وللمستخدم ذي دور `ADMIN` تُرجع جميع الصلاحيات + `*`.
- **الواجهة ([`user_permissions_dialog.dart:74-136, 335-363`](file:///F:/wt/rbac-plan/frontend/lib/features/auth/widgets/users_management/user_permissions_dialog.dart#L74-L136) و[`rbac_provider.dart:104-124`](file:///F:/wt/rbac-plan/frontend/lib/features/auth/providers/rbac_provider.dart#L104-L124) و[`permission_row.dart:41-68`](file:///F:/wt/rbac-plan/frontend/lib/features/auth/widgets/users_management/permission_row.dart#L41-L68)):**
  1. عند فتح الحوار، يجلب `GET /api/v1/auth/permissions` و`/roles` و`/users/{id}/permissions`، ويملأ خريطة `_permOverrides`: `true` من `customGrants` و`false` من `customRevocations` و`null` (غير موجودة بالخريطة) للموروث من الدور (`lines 85-91`).
  2. **آلية 3 حالات لكل صلاحية (`lines 347-360`):**
     - `onToggleGrant`: لو كانت `true` يُزيلها (عودة للوراثة `null`)، وإلا يضبطها `true` (منح فردي استثنائي حتى لو الدور لا يملكها).
     - `onToggleRevoke`: لو كانت `false` يُزيلها (عودة للوراثة `null`)، وإلا يضبطها `false` (سحب فردي صريح حتى لو الدور يملكها).
  3. عند الحفظ (`_handleSave`, `lines 99-115`) يرسل قائمة `_permOverrides` فقط إلى `PUT /api/v1/auth/users/{userId}/permissions`، ويعرض أي خطأ (بما فيه 403) في `SnackBar`. وبما أن الكودين الجديدين `master_data.create` و`master_data.delete` سيظهران تلقائياً من `/permissions` تحت مجموعة `master_data`، فلن يحتاج `user_permissions_dialog.dart` لأي تعديل ليصبح المنح والسحب الفردي متاحاً لهما فوراً.

---

### (ب) ماذا يفعل `seed_rbac` عند إعادة تشغيله مع تجاوزات `user_permissions` وصلاحيات دور عُدّلت يدوياً: يمسحها أم يتركها؟

- **تجاوزات `user_permissions` (`UserPermission`):**
  - **يتركها ولا يمسحها أبداً** — الدليل: دالة [`seed_rbac`](file:///F:/wt/rbac-plan/modules/auth/seed_rbac.py#L634-L761) لا تحوي أي `delete` أو تعديل على صفوف `UserPermission` القائمة.
  - الاستثناء **الإضافي غير الهدّام** الوحيد في [`_copy_grants`](file:///F:/wt/rbac-plan/modules/auth/seed_rbac.py#L617-L631) و`lines 678-680`: عند إدخال كود جديد مدرج في `DERIVED_GRANTS` وكان الكود المصدر موجوداً مسبقاً، **ينسخ فقط** سطر `UserPermission` (`is_granted`, `granted_by`) إلى الكود الجديد إن لم يكن لدى المستخدم صف على الكود الجديد (`if up.user_id not in user_have`). وإذا لم تُدرج `master_data.create`/`master_data.delete` في `DERIVED_GRANTS` (وهو المطلوب هنا لأن التوزيع مختلف)، فلن يُلمس جدول `UserPermission` مطلقاً.
- **صلاحيات دور عُدّلت يدوياً (`RolePermission`):**
  - ملاحظة التحقق في الكود: لا يوجد حالياً endpoint HTTP في [`modules/auth/router.py`](file:///F:/wt/rbac-plan/modules/auth/router.py) لتعديل `RolePermission` لدور؛ لكن لو عُدّل جدول `role_permissions` يدوياً في DB:
  1. **الربط الإضافي فقط (`lines 725-729`):** حلقة `for pid in perm_ids: if pid not in current_rp_perm_ids: db.add(RolePermission(...))` **لا تحذف أبداً** أي صلاحية أُضيفت يدوياً لدور (`RolePermission` موجود لا يُمسح).
  2. **إزالة يدوية لصلاحية قديمة تبقى ممسوحة (`lines 464-466, 718`):** الشرط `if c in all_perms_map and (role_created or c in new_codes)` يعني أن أي صلاحية **قديمة** حُذفت يدوياً من دور مدمج (`c not in new_codes`) **تبقى محذوفة** ولا يعيد `seed_rbac` إضافتها عند إعادة التشغيل.
  3. **صلاحية جديدة في `PERMISSIONS_CATALOG` (`c in new_codes`):** تُضاف في التشغيل الذي يدخل فيه الكود فقط للأدوار المذكورة في `ROLES_CONFIG`، ثم تصبح بعد ذلك `not in new_codes` فلا تعود لو حُذفت يدوياً.
  4. **دفعات `ONE_TIME_ROLE_GRANTS` (`lines 588-614`):** تُنفَّذ **مرة واحدة فقط** لكل `batch_id` غير مسجل في `system_parameters["RBAC_ONE_TIME_GRANT_BATCHES"]` وتضيف الصلاحيات الناقصة فقط ثم تسجل الـ `batch_id`؛ لذا إذا أُزيلت لاحقاً يدوياً لا يعيدها التشغيل التالي. *(تحذير: في [`modules/auth/seed_rbac.py:705-708`](file:///F:/wt/rbac-plan/modules/auth/seed_rbac.py#L705-L708) يُعيد `seed_rbac` فقط كتابة حقول `name_en, name_ar, description, is_system_role` على كائن `Role` نفسه لو عُدّلت نصوصها يدوياً).*

---

### (ج) هل يجب منع منح صلاحية تتجاوز قرار المالك؟

- **الجواب: لا — يجب إبقاء المنح الفردي متاحاً (`ADMIN` يملك `*`، والنظام قائم عليه)** للأسباب الثلاثة المثبتة في القرار والكود:
  1. **نص قرار المالك الصريح:** في الطلب وفي [`DECISIONS.md:60`](file:///F:/sorour_program/COORD/DECISIONS.md#L60): *"المنح الفردي لمستخدم عبر user_permissions يظل متاحاً"*. أي قفل برمجي يمنع منح `master_data.create`/`edit`/`delete` عبر `user_permissions` سيخالف قرار المالك صراحةً.
  2. **البنية الأمنية الحالية كافية لمنع التصعيد غير المخول ([`modules/auth/service.py:62-125,885-911`](file:///F:/wt/rbac-plan/modules/auth/service.py#L62-L125)):**
     - المسار `PUT /users/{id}/permissions` محصور بحاملي `users.manage` (وهي لدى `ADMIN` فقط في `ROLES_CONFIG`، ولا يستطيع غير `ADMIN` منح `users.manage` — `line 79`).
     - لو مُنح شخص غير `ADMIN` حق `users.manage` استثنائياً، يمنعه `_guard_permission_grant` (`lines 72-85`) و`_guard_wider_target` (`lines 99-117`) من منح أي صلاحية لا يملكها هو شخصياً أو تعديل مستخدم أوسع منه (مختبر في [`tests/unit/test_auth_privilege_escalation.py`](file:///F:/wt/rbac-plan/tests/unit/test_auth_privilege_escalation.py)).
  3. **التقييد الزائد يضر التشغيل الميداني:** لو احتاج موظف لوجستيات استثنائياً لصلاحية `master_data.edit` مؤقتاً بتصريح `ADMIN` دون ترقيته لـ `OPERATIONS_MANAGER` (الذي يملك أيضاً `smart_checklists.override` للاستثناء الجوهري)، فإن `UserPermission` هو الآلية الآمنة الوحيدة المسجلة في `AuditLog`.
  - **استثناء واحد فقط لا يمنح عبر `user_permissions`:** مسارات `require_admin` الصلبة (مثل حذف البيانات المالية/نظام المراقبة/إعدادات البريد) وفصل المهام (`SoD` في `recalculation`) وحق الاستثناء الجوهري (`MANAGER_OVERRIDE_ROLE_CODES` الذي يشترط الدور + الصلاحية معاً).

---

### (د) `FINANCE_OFFICER` في البيانات الرئيسية: عرض الخيارين والتوصية

- **الخيار 1 — منح `FINANCE_OFFICER` صلاحيتي `master_data.create` و`master_data.edit` على كل البيانات الرئيسية (النص الحرفي لقرار المالك):**
  - *التطبيق:* لا يحتاج تقسيم صلاحيات حسب الشاشة؛ تبقى صلاحية موحدة `master_data.create` و`master_data.edit`.
  - *المزايا:* (1) يطابق حرفياً قرار المالك في `DECISIONS.md:60`؛ (2) يمنع تعقيد كتالوج الصلاحيات وتكاثر الكودات (`currencies.edit`, `expense_catalog.edit`, `suppliers.edit`...)؛ (3) يتيح للمسؤول المالي تعديل البيانات الضريبية/البنكية للبنوك والشركاء والموردين (مثل `tax_id`, `swift_code`, `iban`) والشركات المستوردة ومراكز التكلفة عند المراجعة المالية.
  - *المخاطر:* يستطيع `FINANCE_OFFICER` أيضاً إضافة/تعديل `incoterms` و`suppliers.registered_decree_43` و`white_list_registered` (حقول امتثال جمركي حساسة) رغم أن دوره مالي لا تشغيلي/جمركي.
- **الخيار 2 — قصر `FINANCE_OFFICER` على العملات وكتالوج المصروفات فقط:**
  - *التطبيق:* يتطلب إنشاء كودات منفصلة إضافية (مثل `finance_master_data.create/edit` أو `currencies.manage` + `expense_catalog.manage`) وتعديل اختبارات الحراسة وبوابة البروفايدرات، بينما يُمنع من `suppliers`, `import_companies`, `incoterms`, `external_service_providers`.
  - *المزايا:* أضيق امتياز (`Least Privilege`) مالي بحت: يفصل التعديل على بيانات الامتثال الجمركي والشروط التجارية عن المالية.
  - *العيوب:* (1) يحتاج قرار مالك جديد لأن `DECISIONS.md:60` حدد `master_data.create` و`master_data.delete` صراحةً دون استثناء شاشات عن `FINANCE_OFFICER`؛ (2) يُضاعف عدد الصلاحيات في الكتالوج ويؤخر التنفيذ؛ (3) يحرم `FINANCE_OFFICER` من تعديل الشركاء والبنوك (`external_service_providers`) والضرائب/الحسابات البنكية للموردين والشركات المستوردة رغم تبعيتها لعمله.
- **التوصية الهندسية:** **اعتماد الخيار 1 الآن** التزاماً بنص `DECISIONS.md:60` وتوحيداً للمعمارية بـ `master_data.create` و`master_data.edit` و`master_data.delete`، مع إضافة تدقيق `AuditLog` لاحقاً (إن لم يكن موجوداً) عند تغيير حقول الامتثال الحساسة (`registered_decree_43`, `white_list_registered`, `vat_id`) — وإذا رغب المالك لاحقاً بفصل حقول الامتثال الجمركي فيمكن فصله في تذكرة مستقلة دون تعطيل إغلاق الـ 176 مساراً الآن.

---

## 3. خمس دفعات تنفيذ مرتبة بالخطورة (الربط الكامل مع الواجهة واختبارات القبول والرفض والتعارضات)

> **قاعدة التنفيذ المشتركة:** كل دفعة تُنفذ في فرع و`worktree` نظيف بعد دمج `W2.4` (أو بالتنسيق على الملفات المشتركة أدناه)، وتُختبر عبر `run_safe.ps1` بقاعدة بيانات مؤقتة، مع إضافة جدول المسار في مصفوفة الاختبار واختبارات 401 + قبول + رفض (403) لكل دور من الأدوار الـ 9.

---

### الدفعة 1 (خطورة قصوى): أتمتة البريد الذكي والمراقبة والإشعارات
- **المسارات المشمولة (24 مساراً من الـ 176):**
  - `smart_email_listener` (10 مسارات): `#132–#141` (`/api/v1/smart-email/*` و`/smart-email/*`: `incoming`, `parse-preview`, `local-outlook-status`, `fetch-inbox`, `approve-and-route-tasks`)
  - `system_observability` (8 مسارات): `#165–#172` (`/observability/metrics`, `/database`, `/domain-radar`, `/recent-traffic`, `POST /alerts/evaluate`, `/alerts/history`, `/daily-report/latest`, `/daily-report/history`)
  - `notifications` (6 مسارات): `#103–#108` (`/paginated`, `GET ""`, `/summary`, `PATCH /{id}/read`, `POST /mark-all-read`, `WS /ws` موثق عام بالتصميم)
- **الملفات المتأثرة:**
  - Backend: `modules/smart_email_listener/router.py`, `modules/system_observability/router.py`, `modules/notifications/router.py`, `modules/notifications/repository.py`, `modules/notifications/service.py`.
  - Frontend:
    - [`smart_email_listener_dialog.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/smart_tasks/widgets/smart_email_listener_dialog.dart), [`email_settings_provider.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/smart_tasks/providers/email_settings_provider.dart), [`smart_email_parse_tab.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/smart_tasks/widgets/smart_email_parse_tab.dart), [`smart_email_logs_tab.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/smart_tasks/widgets/smart_email_logs_tab.dart), [`email_sync_review_dialog.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/smart_tasks/widgets/email_sync_review_dialog.dart), [`smart_tasks_screen.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/smart_tasks/screens/smart_tasks_screen.dart), [`global_header_shortcuts_bar.dart`](file:///F:/wt/rbac-plan/frontend/lib/core/widgets/global_header_shortcuts_bar.dart), [`command_palette_registry.dart`](file:///F:/wt/rbac-plan/frontend/lib/core/services/command_palette_registry.dart)
    - [`system_observability_screen.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/system_observability/screens/system_observability_screen.dart), [`observability_header_toolbar.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/system_observability/widgets/observability_header_toolbar.dart), [`deep_health_tab.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/system_observability/widgets/deep_health_tab.dart), [`live_pulse_tab.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/system_observability/widgets/live_pulse_tab.dart), [`domain_radar_tab.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/system_observability/widgets/domain_radar_tab.dart), [`system_logs_tab.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/system_observability/widgets/system_logs_tab.dart), [`home_sidebar_nav_list.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/home/widgets/home_sidebar_nav_list.dart)
    - [`notifications_provider.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/notifications/providers/notifications_provider.dart), [`notification_bell_widget.dart`](file:///F:/wt/rbac-plan/frontend/lib/features/notifications/widgets/notification_bell_widget.dart)
  - Tests: `tests/unit/test_rbac_batch1_email_obs_notif.py` (جديد) + تحديث `test_route_auth_coverage.py`
- **تعديلات الواجهة لمعالجة 403 والأزرار غير المخولة:**
  1. **`SmartEmailListenerDialog` وملحقاته:**
     - `SmartEmailListenerDialog` (`lines 118-124`): إخفاء زر `EmailSettingsDialog` ما لم يكن `EmailSettingsDialog.canAccess(user)` صحيحاً (ممنوع لغير `ADMIN`)، وإخفاء/تعطيل زر `fetchInboxNow` وزر "معالجة وحفظ الإيميل" لغير حاملي `import_files.edit`.
     - `GlobalHeaderShortcutsBar` (`lines 97-108`) و`command_palette_registry.dart:813` و`smart_tasks_screen.dart:132`: ربط إظهار زر `SmartEmailListenerDialog` بـ `perms.can('import_files.view')` (أو `import_files.edit`) مثل `HomeSidebarNavList:238-245`.
     - `EmailSettingsNotifier` (`email_settings_provider.dart:72-75`): **لا يستدعي `fetchSettings()` تلقائياً في الـ constructor لغير `ADMIN`** (لتجنب 403 فوري عند فتح المستمع)، وفي `SmartEmailListenerDialog._fetchInboxLive()` (`lines 46-58`) و`EmailSyncReviewDialog._handleApproveAndRoute()` (`lines 129-133`) يُعرض `ApiErrorText.of(l, e)` أو `state.error` في `SnackBar` عند فشل 403 بدل الصمت أو الرسالة العامة.
     - `SmartEmailParseTab` (`lines 78-85, 123-130`): استبدال `e.toString()` بـ `ApiErrorText.of(l, e)`.
     - `SmartEmailLogsTab` (`lines 44-50`): إظهار رسالة 403 (`ApiErrorText.of(l, e)`) في الواجهة عند فشل الجلب بدل ابتلاع الاستثناء.
  2. **`SystemObservabilityScreen` وتبويباتها:**
     - مراجعة قاعدة السايدبار في `home_sidebar_nav_list.dart:86`: حالياً `69: _ScreenAccessRule(managerOrAdmin: true, anyOf: ['reports.view'])` — توحيدها إلى `anyOf: ['audit_logs.view']` (أو `managerOrAdmin` مع `audit_logs.view`) كي يتطابق `GM` و`AV` (أو `GM` فقط إن ظل `managerOrAdmin: true`) مع الباك إند دون 403 عند فتح التبويبات الـ 4.
     - `ObservabilityHeaderToolbar` (`lines 143-179`) و`DeepHealthTab`: إخفاء أزرار **"اختبار التنبيه"** (`/alerts/test-trigger`) و**"تصدير حزمة الدعم"** (`/export-bundle`) و**"تشغيل الفحص العميق"** (`/health/deep`) لغير `ADMIN` (`user?.isAdmin == true`) لأن مساراتها مقيدة بـ `require_admin` فتُظهر 403 للـ `GM` حالياً، مع إبقاء عرض `ApiErrorText.of(l, e)` في `_exportDiagnosticsBundle` و`_sendTestAlert` و`LivePulseTab`/`DomainRadarTab`/`SystemLogsTab`.
  3. **`NotificationsNotifier` و`NotificationBellWidget`:**
     - عدم ابتلاع 403 في `markAsRead` / `markAllAsRead` / `triggerExpiryCheck` (`notifications_provider.dart:32-51`) وإخفاء زر **"فحص الصلاحيات"** (`notification_bell_widget.dart:97-109` — الذي يضرب `POST /trigger-expiry-check` المحمي بـ `require_admin`!) عن غير `ADMIN`.
- **اختبارات القبول والرفض لكل دور (الدفعة 1):**
  - `smart-email` (`POST /incoming`, `/fetch-inbox`, `/approve-and-route-tasks`): قبول (`200/201`) لـ `ADMIN, LO, OM`؛ رفض (`403`) لـ `GM, CO, FO, AV, CB, WK`؛ بدون توكن `401`. (`parse-preview`, `local-outlook-status`: قبول للـ 9 كلهم لامتلاكهم `import_files.view`).
  - `system_observability` (`metrics, database, domain-radar, recent-traffic, alerts/history, daily-report/*`): قبول (`200`) لـ `ADMIN, GM, AV`؛ رفض (`403`) لـ `LO, OM, CO, FO, CB, WK`. `POST /alerts/evaluate` (سواء `force=False` أو `force=True`): قبول (`200`) لـ `ADMIN` فقط؛ رفض (`403`) لجميع الـ 8 الآخرين.
  - `notifications`: اختبار عزل الأدوار — مستخدم `LO` لا يستطيع قراءة إشعار `target_role="FINANCE_OFFICER"` ولا تعليمه كمقروء (`403` أو لا يؤثر على صفوف الدور الآخر)، بينما `ADMIN` يستطيع الكل.
- **تعارضات الملفات المشتركة (W2.4 م2 / F1 / F3):**
  - `global_header_shortcuts_bar.dart` و`command_palette_registry.dart` تقع ضمن `core/widgets` و`core/services` (تتبع **F1-T61**).
  - `home_sidebar_nav_list.dart` يتبع غلاف **المنسق في F1/F3** (محمي بـ `test_naming_freeze_guard.py`).
  - `smart_tasks/` تقع في **F3-B4**، و`notifications/` في **F3-B4**، و`system_observability/` في **F3-C4**.
  - **لا تعارض مع W2.4 المرحلة 2** (يُذكر أن W2.4 يلمس `system_observability/alert_dispatcher.py` وليس `router.py`).
  - *التنسيق المطلوب:* إما تنفيذ الدفعة 1 **قبل** انطلاق F1 (`P12`) فيدمج F1 فوقها، أو حصر تعديلات `core/widgets` و`core/services` و`home/` عبر المنسق.

---

### الدفعة 2 (خطورة عالية): الشركاء والبنوك والمشاريع والمحاكاة المالية
- **المسارات المشمولة (25 مساراً من الـ 176):**
  - `external_service_providers` (14 مساراً): `#37–#50` (`paginated`, `GET ""`, `POST`, `excel-template`, `import-excel`, `export-*`, `{id}`, `statement-of-account`, `scorecard`, `PUT`, `DELETE`, `PATCH /restore`)
  - `projects` (7 مسارات): `#96–#102` (`GET ""`, `export-*`, `excel-template`, `{id}`, `{id}/financial-commitments`)
  - `simulation` (4 مسارات): `#128–#131` (`POST /what-if`, `GET /fx-exposure`, `POST /saved-scenarios`, `GET /saved-scenarios`)
- **الملفات المتأثرة:**
  - Backend: `modules/auth/seed_rbac.py`, `modules/external_service_providers/router.py`, `modules/projects/router.py`, `modules/simulation/router.py`, `tests/unit/test_w28_roles_and_warehouse_rbac.py`, `tests/unit/test_w29_override_role.py`, `tests/unit/test_rbac_batch2_partners_projects_sim.py` (جديد)
  - Frontend:
    - `frontend/lib/features/external_service_providers/` (`screens/partners_screen.dart`, `providers/partners_provider.dart`, `widgets/partners_filter_toolbar.dart`, `widgets/partners_data_table.dart` / تفاصيل الشريك)
    - `frontend/lib/features/projects/` (`screens/projects_screen.dart`, `providers/projects_provider.dart`, `widgets/projects_screen/projects_actions_bar.dart`)
    - `frontend/lib/features/simulation/widgets/what_if_simulator_dialog.dart` (وسطحه في `what_if_exposure_radar_tab.dart` / `what_if_simulation_output_view.dart`)
    - `frontend/lib/core/widgets/entity_extractor/extractor_controllers.dart` و`frontend/lib/core/helpers/master_data_action_helper.dart` (التحقق من 403)
- **تعديلات الواجهة لمعالجة 403 والأزرار غير المخولة:**
  1. **في `PartnersScreen` و`partners_filter_toolbar.dart` وبطاقة الشريك:**
     - إظهار زر الإضافة (`+`) والاستيراد حسب `perms.can('master_data.create')` (وللاستيراد إن رُبط بـ `.edit`: `perms.can('master_data.edit')`)؛ وزر التعديل حسب `perms.can('master_data.edit')`؛ وزر التعطيل/الاستعادة حسب `perms.can('master_data.delete')`.
     - زر/تبويب كشف الحساب (`statement-of-account`) يُخفى أو يظهر غير مفعل ما لم يمتلك المستخدم `trade_finance.view`، ومعالجة 403 بـ `ApiErrorText.of(l, e)` داخل `partners_provider.dart` بدل رسائل خام.
  2. **في `ProjectsScreen` و`projects_provider.dart`:**
     - استدعاء `/{project_id}/financial-commitments` يعرض رسالة 403 مترجمة عبر `ApiErrorText.of(l, e)` إن فشل، والتصدير متاح لحاملي `reports.view`.
  3. **في `WhatIfSimulatorDialog` (`what_if_simulator_dialog.dart:144-224`):**
     - `_fetchExposure()` (`lines 158-170`): عدم ابتلاع الخطأ؛ عند 403 يعرض شريط تنبيه داخل تبويب Exposure بأن الانكشاف المالي يتطلب `financial_approval.view`.
     - إخفاء/تعطيل زر **"حفظ السيناريو"** (`_saveCurrentScenario`) إن لم يمتلك المستخدم `financial_settlement.calculate`، واستبدال `'$e'` في `lines 148, 218` بـ `ApiErrorText.of(context.l10n, e)`.
- **اختبارات القبول والرفض لكل دور (الدفعة 2):**
  - `seed_rbac` (ضمن الدفعة 2 لأنها أول دفعة تدخل `master_data.create` و`master_data.delete` ودفعة `.edit`): التحقق أن الكتالوج يحتوي `master_data.create` و`master_data.delete`، وأن `MD_CREATE_5` يملكون `.create`، و`MD_EDIT_4` يملكون `.edit` (والـ 5 الآخرون مرفوضون بما فيهم `LO`)، و`ADMIN` فقط يملك `.delete`.
  - `external_service_providers`: `POST` قبول `MD_CREATE_5` ورفض `CO, AV, CB, WK`؛ `PUT` قبول `MD_EDIT_4` ورفض `LO, CO, AV, CB, WK`؛ `DELETE/restore` قبول `ADMIN` ورفض الـ 8 الباقين؛ `statement-of-account` قبول `ADMIN, GM, FO, AV` ورفض `OM, LO, CO, CB, WK`؛ `GET/export/scorecard` قبول `ALL9`.
  - `projects`: `GET/template/{id}` قبول `ALL9`؛ `export-*` و`financial-commitments` قبول `ADMIN, GM, LO, OM, CO, FO, AV` ورفض `CB, WK`.
  - `simulation`: `POST /what-if` قبول `ALL9`؛ `GET /fx-exposure` و`GET /saved-scenarios` قبول `ADMIN, GM, LO, OM, CO, FO, AV` ورفض `CB, WK`؛ `POST /saved-scenarios` قبول `ADMIN, GM, FO` ورفض `OM, LO, CO, AV, CB, WK`.
- **تعارضات الملفات المشتركة (W2.4 م2 / F1 / F3):**
  - **ملاحظة:** يجب أن تدخل تغييرات `seed_rbac.py` قبل الدفعة 3 و4 (أو تُدمج الدفعة 2 قبل 3 و4).
  - `core/helpers/master_data_action_helper.dart` و`core/widgets/entity_extractor/extractor_controllers.dart` مشتركان مع **F1-T61**.
  - `external_service_providers/` و`projects/` في **F3-C3**؛ `simulation/` في **F3-A3**.
  - **لا تعارض مع W2.4 م2** (يتعامل W2.4 م2 مع `cargo_insurance` و`bank_form4` وكتالوج الرسائل فقط).

---

### الدفعة 3 (خطورة عالية): الموردون والشركات المستوردة والعملات والخطابات الرسمية
- **المسارات المشمولة (42 مساراً من الـ 176):**
  - `suppliers` (13 مساراً): `#24–#36`
  - `import_companies` (12 مساراً): `#12–#23`
  - `currencies` (12 مساراً): `#84–#95`
  - `formal_letters` (5 مسارات): `#142–#146`
- **الملفات المتأثرة:**
  - Backend: `modules/suppliers/router.py`, `modules/import_companies/router.py`, `modules/currencies/router.py`, `modules/formal_letters/router.py`, `tests/unit/test_rbac_batch3_master_core_letters.py` (جديد)
  - Frontend:
    - `frontend/lib/features/suppliers/` (`suppliers_screen.dart`, `suppliers_provider.dart`, `suppliers_filter_toolbar.dart`, `suppliers_data_table.dart`, `supplier_details_action_toolbar.dart`)
    - `frontend/lib/features/import_companies/` (`import_companies_screen.dart`, `import_companies_provider.dart`, `import_companies_filter_toolbar.dart`, `import_company_details_toolbar.dart`)
    - `frontend/lib/features/currencies/` (`currencies_screen.dart`, `currencies_provider.dart`, `currencies_exchange_rate_table.dart`)
    - `frontend/lib/features/import_documentation/widgets/formal_letter_generator_dialog.dart` & `supplier_request_letter_dialog.dart`
- **تعديلات الواجهة لمعالجة 403 والأزرار غير المخولة:**
  1. **`SuppliersScreen`, `ImportCompaniesScreen`, `CurrenciesScreen`:**
     - إظهار زر الإضافة حسب `perms.can('master_data.create')`؛ التعديل (وفي `CurrenciesScreen`: زر تحديث سعر الصرف ومزامنة CBE الذي يستدعي `/currencies/rates` و`/sync-cbe` المحميين بـ `master_data.edit`) حسب `perms.can('master_data.edit')`؛ الحذف/التعطيل/الاستعادة حسب `perms.can('master_data.delete')`.
     - معالجة 403 في `currencies_provider.dart:88-129` (`createCurrency`, `updateCurrency`, `toggleActive`) التي ترجع حالياً `bool false` وتبلع خطأ الـ `DioException`: تعديلها لإرجاع نص الخطأ من `ApiErrorText.of(l, err)` أو تمرير الخطأ لعرض SnackBar واضح عند 403! وكذلك في `suppliers_provider.dart:62-66,82-86,103-105` استخدام `ApiErrorText.of(l, e)` بدل `e.response?.data['detail']` الإنجليزية الخالصة عند 403.
  2. **`FormalLetterGeneratorDialog` و`SupplierRequestLetterDialog`:**
     - إخفاء/تعطيل زر "توليد الخطاب" إن افتقر المستخدم إلى `import_documentation.upload | import_documentation.approve | bank_form4.manage` (يخفيها عن `AV, WK`)؛ وإخفاء زر `markSent` في `SupplierRequestLetterDialog` لغير حاملي `import_documentation.upload` (`GM, FO, AV, WK`).
     - عرض `ApiErrorText.of(l, e)` عند 403 (موجود في `formal_letter_generator_dialog.dart:113`؛ يُؤكَّد وجوده في `supplier_request_letter_dialog.dart`).
- **اختبارات القبول والرفض لكل دور (الدفعة 3):**
  - `suppliers`, `import_companies`, `currencies`: `GET` / `export-*` / `scorecard` / `convert` / `gain-loss` / `rate` → `200` لـ `ALL9`؛ `POST` إنشاء → `201/200` لـ `MD_CREATE_5` و`403` لـ `CO, AV, CB, WK`؛ `PUT` (و`/import-excel`) → `200` لـ `MD_EDIT_4` و`403` لـ `LO, CO, AV, CB, WK`؛ `DELETE` و`restore` → `200` لـ `ADMIN` فقط و`403` للـ 8 الآخرين.
  - `formal_letters`: `templates` و`history` → `200` لـ 8 أدوار و`403` لـ `WK`؛ `POST /generate` → `201` لـ 7 أدوار و`403` لـ `AV, WK`؛ `GET /supplier-request-status` → `200` لـ 7 أدوار و`403` لـ `FO, WK`؛ `POST /mark-supplier-request-sent` → `200` لـ `ADMIN, LO, OM, CO, CB` و`403` لـ `GM, FO, AV, WK`.
- **تعارضات الملفات المشتركة (W2.4 م2 / F1 / F3):**
  - **تقاطع محتمل مع W2.4 المرحلة 2:** [`frontend/lib/features/import_documentation/`](file:///F:/wt/rbac-plan/frontend/lib/features/import_documentation) هو المجلد الذي يعيش فيه `bank_form4_dialogs.dart` و`material_exception_dialog.dart` وملفات W2.4، لكن الملفين `formal_letter_generator_dialog.dart` و`supplier_request_letter_dialog.dart` لم تظهر في `git diff main..fix/w2-4-insurance-bank-package`؛ ومع ذلك **تنفيذ الدفعة 3 بعد دمج W2.4 م2** يزيل أي احتمال تعارض في `import_documentation/`.
  - `suppliers/`, `import_companies/` في **F3-C3**؛ `currencies/` في **F3-C1**؛ `import_documentation/`, `formal_letters/` في **F3-B3**.

---

### الدفعة 4 (خطورة متوسطة-عالية): الشروط التجارية، كتالوج المصروفات، موصل الشحن، وذكاء المسار
- **المسارات المشمولة (44 مساراً من الـ 176):**
  - `incoterms` (26 مساراً — بما فيها `cost-items` و`incoterm-responsibilities` ومسارات compat `/`): `#51–#76`
  - `expense_catalog` (6 مسارات): `#156–#161`
  - `freight_data_connector` (9 مسارات): `#147–#155`
  - `route_intelligence` (3 مسارات): `#125–#127`
- **الملفات المتأثرة:**
  - Backend: `modules/incoterms/router.py`, `modules/expense_catalog/router.py`, `modules/freight_data_connector/router.py`, `modules/route_intelligence/router.py`, `tests/unit/test_rbac_batch4_incoterms_catalog_freight.py` (جديد)
  - Frontend:
    - `frontend/lib/features/incoterms/` (`incoterms_screen.dart`, `incoterms_provider.dart`, `incoterms_tab.dart`, `cost_items_tab.dart`, `responsibility_matrix_tab.dart`)
    - `frontend/lib/features/expense_catalog/` (`expense_catalog_screen.dart`, `providers/expense_catalog_provider.dart`, `widgets/expense_catalog_data_table.dart`)
    - `frontend/lib/features/demurrage_detention/widgets/freight_data_monitor_dialog.dart` (و`demurrage_detention_screen.dart`)
    - `frontend/lib/features/suppliers/widgets/route_intelligence_dialog.dart` *(غير مؤكد وجود زر إنشاء ملاحظة فيه — لم يُقرأ داخلياً بعد)*
- **تعديلات الواجهة لمعالجة 403 والأزرار غير المخولة:**
  1. **`IncotermsScreen` والتبويبات الثلاثة:**
     - زر إضافة Incoterm / CostItem / Responsibility حسب `perms.can('master_data.create')`؛ التعديل حسب `perms.can('master_data.edit')`؛ الحذف/الاستعادة حسب `perms.can('master_data.delete')`. عرض أخطاء 403 عبر `ApiErrorText.of(l, e)` في `incoterms_provider.dart`.
  2. **`ExpenseCatalogScreen` (`lines 199-219`):**
     - إخفاء زر **"إضافة كود مصروف"** لغير حاملي `master_data.create`؛ إظهار التعديل وإضافة النمط في `ExpenseCatalogDataTable` لحاملي `master_data.edit` فقط؛ إظهار التعطيل (`onDeactivate`) لحاملي `master_data.delete` (`ADMIN`) فقط! *(واستبدال الـ `DropdownButton` في `lines 170-185` فقط إذا تطلب حارس الواجهة عند لمس الملف — انظر معايير `strict_ui_standards_compliance_test.dart`)*.
  3. **`FreightDataMonitorDialog` (`freight_data_monitor_dialog.dart:118-165`):**
     - إخفاء/تعطيل زر **"مزامنة SFX"** (`_syncSfxNow`) وزر إضافة تعريفة ميناء لغير حاملي `demurrage_detention.manage` (`ADMIN, LO, OM`)، وعدم ابتلاع الخطأ في `_fetchPortTariffs()` (`line 162`).
  4. **`RouteIntelligenceDialog` (في `suppliers/`):** غير مؤكد داخلياً إن كان يستدعي `POST /route-intelligence/notes`؛ إن كان يضم زر إضافة ملاحظة فيُظهر لحاملي `master_data.edit | import_files.edit` ويعالج 403 بـ `ApiErrorText`.
- **اختبارات القبول والرفض لكل دور (الدفعة 4):**
  - `incoterms` (+ `cost-items` + `responsibilities` + مسارات `/` compat) و`expense_catalog`: `GET` / `export-*` → `200` لـ `ALL9`؛ `POST` إنشاء → `200/201` لـ `MD_CREATE_5` و`403` لـ `CO, AV, CB, WK`؛ `PUT` (و`POST /{code}/patterns`) → `200` لـ `MD_EDIT_4` و`403` لـ `LO, CO, AV, CB, WK`؛ `DELETE` / `restore` → `200` لـ `ADMIN` فقط و`403` للـ 8 الآخرين.
  - `freight_data_connector`: `status`, `snapshots/latest`, `demurrage-rules`, `port-tariffs`, `calculate-dual-demurrage` → `200` لـ 8 أدوار و`403` لـ `FO` فقط؛ `snapshots/sync`, `sync-shaq-freight`, `demurrage-rules/sync`, `POST /port-tariffs` → `200/201` لـ `ADMIN, LO, OM` و`403` لـ `GM, CO, FO, AV, CB, WK`.
  - `route_intelligence`: `GET` → `200` لـ `ALL9`؛ `POST /notes` → `201` لـ `ADMIN, GM, OM, LO, FO` و`403` لـ `CO, AV, CB, WK`.
- **تعارضات الملفات المشتركة (W2.4 م2 / F1 / F3):**
  - W2.4 يعدّل `modules/expense_catalog/broker_mapping_service.py` و`modules/incoterms/incoterms_matrix.py` (لا تعارض مع `router.py`).
  - `incoterms/` في **F3-B1**؛ `expense_catalog/` و`suppliers/` في **F3-C3**؛ `demurrage_detention/` في **F3-C2**.

---

### الدفعة 5 (توحيد التغطية واستكمال المتبقي وحارس الـ CI): المواقع، النبض، المزامنة، الرفع الذكي، وإعادة الاحتساب
- **المسارات المشمولة (41 مساراً متبقياً من الـ 176 = المجموع 24+25+42+44+41 = 176):**
  - `transport_locations` (7 مسارات): `#77–#83`
  - `pulse` (1 مسار): `#176`
  - `production_sync` (4 مسارات): `#121–#124` (`version-info` بـ `system.update`؛ الـ 3 المحلية تبقى `get_current_user`)
  - `smart_document_upload` (12 مساراً): `#109–#120` (11 محمية مسبقاً بـ `require_any_permission` + توسيع `check_module_extract_permission` لـ `master_data.create | .edit`؛ `/modules` يبقى `get_current_user`)
  - `recalculation` (3 مسارات): `#162–#164` (إضافة `require_any_permission` على مستوى الراوتر مع بقاء الحماية الديناميكية في `service.py`)
  - المسارات العامة بالتصميم والمصادقة (14 مساراً): `main` (`#1–#5`), `auth` (`#6–#11`), `app_update` (`#173–#175`) — تُوثَّق رسمياً في قائمة allow-list بحارس RBAC المستقبلي.
- **الملفات المتأثرة:**
  - Backend: `modules/transport_locations/router.py`, `modules/pulse/router.py`, `modules/production_sync/router.py`, `modules/smart_document_upload/router.py`, `modules/recalculation/router.py`, `tests/unit/test_route_auth_coverage.py` *(ترقية الفحص Static + HTTP ليدعم `require_any_permission` ويميز حراس الصلاحية عن `get_current_user` العاري بقائمة allow-list موثقة لـ 14+3+1 مسارات عامة بالتصميم!)*, `tests/unit/test_rbac_batch5_coverage_guard.py` (جديد)
  - Frontend:
    - `frontend/lib/features/transport_locations/` (التأكد من تفعيل أزرار Create/Edit/Delete بحسب `master_data.*` إن لزم)، `frontend/lib/features/pulse/` (التأكد من عرض 403 عبر `ApiErrorText`), `frontend/lib/features/production_sync/services/production_sync_service.dart` (عرض خطأ `ApiErrorText` عند 403 بدل `Exception`)
    - *(ملاحظة لـ `smart_document_upload`)*: `SmartUploadButton` (`core/widgets/smart_upload_button.dart`) و`EntityExtractor` (`core/widgets/entity_extractor/extractor_service.dart`) يعرضان رسالة الخطأ المرجعة من `ApiErrorText` — التحقق من عدم ابتلاع 403 فيهما.
- **اختبارات القبول والرفض لكل دور (الدفعة 5):**
  - `transport_locations` (القراءات والتصدير السبعة): `200` لـ `ALL9` (`401` بدون توكن).
  - `pulse/today`: `200` لـ `ALL9` (`401` بدون توكن، `403` لمستخدم بلا دور).
  - `production-sync/version-info`: `200` لـ `ADMIN` فقط، `403` لـ 8 الباقين؛ الـ 3 مسارات المحلية تظل `200` لـ `ALL9`.
  - `smart_document_upload` (لـ `supplier-entity` و`import-company`): `LO` و`OM` و`GM` و`FO` و`ADMIN` ينجحون (`master_data.create`), و`CO, AV, CB, WK` مرفوضون بـ `403`؛ والمسارات التشغيلية `EXTRACT` تنجح لـ `CO, CB, LO, OM, GM` وتُرفض لـ `AV, WK`.
  - `recalculation`: `preview`/`logs`/`dependencies` — رفض `403` لـ `CB, WK` على مستوى الراوتر، وقبول/رفض حسب `TARGET_VIEW_PERMISSIONS` من طبقة الخدمة.
  - **حارس التغطية (`test_route_auth_coverage.py`):** التحقق البرمجي من أن **صفر** مسار غير مُدرج في قائمة `RBAC_PUBLIC_OR_SELF_SERVICE_ROUTES` يعتمد على `get_current_user` وحده بعد إتمام الدفعة 5!
- **تعارضات الملفات المشتركة (W2.4 م2 / F1 / F3):**
  - `core/widgets/smart_upload_button.dart` و`core/widgets/entity_extractor/` مشتركة مع **F1-T61**.
  - `transport_locations/` في **F3-C2**؛ `pulse/` في **F3-A2**؛ `production_sync/` و`recalculation/` في **F3-B4 / F3-A1**؛ `smart_document_upload/` في **F3-B3**.
  - **لا تعارض مع W2.4 م2.**

---

## 4. قائمة "ماذا سيتغير على كل دور" (بلغة غير تقنية للمالك والإدارة)

| الدور | ما كان متاحاً له بالخطأ سابقاً | ما سيتغير عليه بعد تطبيق الدفعات الـ 5 |
|---|---|---|
| **مدير النظام (`ADMIN`)** | كل شيء بلا استثناء | لا يوجد أي تغيير — صلاحيات كاملة دائماً |
| **المدير العام (`GENERAL_MANAGER`)** | استعراض وتشغيل كل المسارات المفتوحة بدون قيود | • **يكسب رسمياً:** إضافة وتعديل البيانات الرئيسية (الموردين، الشركات المستوردة، العملات، الشروط التجارية، كتالوج المصروفات، الشركاء).<br>• **يُمنع من:** حذف أو استعادة سجلات البيانات الرئيسية (تقتصر على `ADMIN`)، تشغيل أدوات المستمع الذكي للبريد السحابية/الاستيراد أو تحديث حالة طلب أصول CargoX في الخطابات (إن بقيت مقتصرة على العمليات)، مزامنة قواعد الأرضيات الخارجية، وإرسال تنبيهات صحة النظام القسرية (يحتفظ بقراءة تقارير ومؤشرات مراقبة النظام والسيناريوهات وكشوف الحساب). |
| **مدير العمليات (`OPERATIONS_MANAGER`)** | مثل بقية الأدوار على المسارات الـ 176؛ ولم يكن يملك `master_data.edit` في الشاشات المحمية أصلاً | • **يمتاز الآن عن أخصائي العمليات:** يملك **إضافة وتعديل** البيانات الرئيسية (الموردين، الشركات المستوردة، العملات، الشروط التجارية، المصروفات، الشركاء) + صلاحيته السابقة في الاستثناء الجوهري.<br>• **يُمنع من:** حذف البيانات الرئيسية، مشاهدة كشوف حسابات الشركاء/البنوك المالية، حفظ السيناريوهات الاستراتيجية، والاطلاع على لوحة صحة النظام التقنية (`System Observability`) — وتظهر إشعاراته الخاصة بدوره فقط. |
| **أخصائي العمليات اللوجستية (`LOGISTICS_OPERATOR`)** | كان يستطيع تعديل وحذف الموردين والعملات والشركات المستوردة والاطلاع على صحة النظام وكشوف حساب البنوك | • **يحتفظ بكامل عمله اليومي:** استعراض كل الجداول المرجعية، **إضافة** مورد/شركة/شريك/بند جديد، المستمع الذكي للبريد وتوجيه المهام، الخطابات الرسمية، موصل الأرضيات وحاسبته، ومحاكاة What-If.<br>• **يُمنع من:** **تعديل** البيانات الرئيسية القائمة (`PUT`) أو **حذفها** (`DELETE`)، رؤية كشف حساب الشركاء/البنوك، حفظ السيناريوهات الاستراتيجية، وفتح بيانات صحة النظام التقنية. |
| **المسؤول المالي (`FINANCE_OFFICER`)** | كان يستطيع دخول مسارات البريد والأرضيات وصحة النظام، لكنه محروم برمجياً من `master_data.edit` في شاشات مثل أسعار العملات | • **يكسب رسمياً:** **إضافة وتعديل** البيانات الرئيسية (بما فيها العملات وكتالوج المصروفات والشركات والموردين والشركاء — حسب الخيار 1 الموصى به) مع احتفاظه بكشوف حساب الشركاء والمشاريع وحفظ السيناريوهات.<br>• **يُمنع من:** حذف البيانات الرئيسية، استخدام المستمع الذكي للبريد، شاشات موصل الأرضيات (ليست ضمن نطاقه في السايدبار)، أو فتح شاشة مراقبة النظام. |
| **أخصائي التخليص الجمركي (`CUSTOMS_OFFICER`)** | كان يستطيع من الخلفية إنشاء/تعديل/حذف الموردين والعملات والشركات والإنكوترمز وسحب البريد | • **يحتفظ بعمله اليومي:** قراءة البيانات الرئيسية، الخطابات الرسمية وطلبات الأصول، قراءة موصل الأرضيات، ومحاكاة What-If.<br>• **يُمنع من:** إضافة أو تعديل أو حذف البيانات الرئيسية، مزامنة/حفظ تعريفة الأرضيات، سحب البريد، حفظ السيناريوهات المالية، ورؤية كشف حساب الشركاء وصحة النظام. |
| **المراجع والمشاهد (`AUDITOR_VIEWER`)** | كان يستطيع نظرياً تنفيذ إضافات/حذف من الخلفية | • **تُضبط هويته كمراجع قراءة فقط 100%:** يحتفظ بقراءة كافة الجداول المرجعية وكشوف حساب الشركاء والالتزامات المالية ومراقبة وصحة النظام ومؤشراتها.<br>• **يُمنع من:** أي إنشاء أو تعديل أو حذف أو مزامنة أو توليد خطاب رسمي أو تعليم إشعارات أدوار أخرى. |
| **المخلص الجمركي (`CUSTOMS_BROKER`)** | كان يرى مسارات خارج اختصاصه | • **يحتفظ بعمله اليومي:** قراءة الموردين والشركات والموانئ والشروط التجارية، والخطابات الرسمية وطلب الأصول في المستندات، وقراءة موصل الأرضيات.<br>• **يُمنع من:** أي إضافة/تعديل/حذف للبيانات الرئيسية، المراقبة، المحاكاة المالية، التزامات المشاريع، وكشوف الحساب. |
| **أمين المخزن (`WAREHOUSE_KEEPER`)** | كان يرى مسارات خارج اختصاصه | • **يحتفظ بعمله اليومي:** قراءة البيانات المرجعية اللازمة (الشركات والموردين والموانئ) وقراءة موصل الأرضيات ونبضة اليوم والإشعارات الخاصة بدوره.<br>• **يُمنع من:** أي تعديل/إضافة/حذف في البيانات الرئيسية، الخطابات الرسمية، البريد الذكي، المحاكاة، كشوف الحساب، والمراقبة. |

---

## 5. الملفات المطلوب إضافتها لسطر `GO` (قبل تنفيذ الدفعات الـ 5)

لا يوجد حالياً في [`F:\sorour_program\COORD\DECISIONS.md`](file:///F:/sorour_program/COORD/DECISIONS.md) سطر `GO` مخصص لمهام `RBAC-176`. يلزم اعتماد سطر `GO RBAC-176` من المالك يشمل القائمة التالية (تُنفَّذ بعد دمج `W2.4` لتجنب تعارض `import_documentation/` وملفات الترجمة):

### أ. ملفات الباك إند والكتالوج والحراس والاختبارات
1. `modules/auth/seed_rbac.py` *(إضافة `master_data.create`, `master_data.delete`, تعديل `ROLES_CONFIG` للخمسة/الأربعة، وإضافة دفعة في `ONE_TIME_ROLE_GRANTS` لمنح `master_data.edit` للأدوار الـ 3 على القواعد الموجودة)*
2. `modules/smart_email_listener/router.py`
3. `modules/system_observability/router.py`
4. `modules/notifications/router.py`, `modules/notifications/repository.py`, `modules/notifications/service.py`
5. `modules/external_service_providers/router.py`
6. `modules/projects/router.py`
7. `modules/simulation/router.py`
8. `modules/suppliers/router.py`
9. `modules/import_companies/router.py`
10. `modules/currencies/router.py`
11. `modules/formal_letters/router.py`
12. `modules/incoterms/router.py`
13. `modules/expense_catalog/router.py`
14. `modules/freight_data_connector/router.py`
15. `modules/route_intelligence/router.py`
16. `modules/transport_locations/router.py`
17. `modules/pulse/router.py`
18. `modules/production_sync/router.py`
19. `modules/smart_document_upload/router.py`
20. `modules/recalculation/router.py`
21. الاختبارات: `tests/unit/test_route_auth_coverage.py`, `tests/unit/test_w28_roles_and_warehouse_rbac.py` *(استثناء دفعة `ONE_TIME_ROLE_GRANTS` المعتمدة لـ `master_data.edit`)*, `tests/unit/test_w29_override_role.py` *(تحديث فرق `OPERATIONS_MANAGER` vs `LOGISTICS_OPERATOR`)*, وملفات اختبارات الدفعات الـ 5 الجديدة (`tests/unit/test_rbac_batch1..5_*.py`)

### ب. ملفات الواجهة (`frontend/lib/` و`frontend/test/`)
1. **دفعة 1 (واجهة):**
   - `frontend/lib/features/smart_tasks/widgets/smart_email_listener_dialog.dart`, `smart_email_parse_tab.dart`, `smart_email_logs_tab.dart`, `email_sync_review_dialog.dart`, `frontend/lib/features/smart_tasks/providers/email_settings_provider.dart`, `frontend/lib/features/smart_tasks/screens/smart_tasks_screen.dart`
   - `frontend/lib/features/system_observability/screens/system_observability_screen.dart`, `widgets/observability_header_toolbar.dart`, `widgets/deep_health_tab.dart`, `widgets/live_pulse_tab.dart`, `widgets/domain_radar_tab.dart`, `widgets/system_logs_tab.dart`
   - `frontend/lib/features/notifications/providers/notifications_provider.dart`, `widgets/notification_bell_widget.dart`
   - **ملفات مشتركة ضمن F1/المنسق:** `frontend/lib/features/home/widgets/home_sidebar_nav_list.dart`, `frontend/lib/core/widgets/global_header_shortcuts_bar.dart`, `frontend/lib/core/services/command_palette_registry.dart`
2. **دفعة 2 (واجهة):**
   - `frontend/lib/features/external_service_providers/**` (`screens/`, `providers/`, `widgets/`)
   - `frontend/lib/features/projects/**` (`screens/`, `providers/`, `widgets/projects_screen/`)
   - `frontend/lib/features/simulation/widgets/what_if_simulator_dialog.dart` *(ومكونات التبويبات إن لزمت)*
3. **دفعة 3 (واجهة):**
   - `frontend/lib/features/suppliers/**`, `frontend/lib/features/import_companies/**`, `frontend/lib/features/currencies/**`
   - `frontend/lib/features/import_documentation/widgets/formal_letter_generator_dialog.dart`, `supplier_request_letter_dialog.dart` *(بعد دمج W2.4 م2)*
4. **دفعة 4 (واجهة):**
   - `frontend/lib/features/incoterms/**`, `frontend/lib/features/expense_catalog/**`
   - `frontend/lib/features/demurrage_detention/widgets/freight_data_monitor_dialog.dart`
5. **دفعة 5 (واجهة):**
   - `frontend/lib/features/transport_locations/**`, `frontend/lib/features/pulse/**`, `frontend/lib/features/production_sync/services/production_sync_service.dart`
   - **ملف مشترك (إن احتاج):** `frontend/lib/core/localization/**` *(لأي مفاتيح ترجمة جديدة لأخطاء أو قيود أزرار — مع استخدام `ApiErrorText.of` ومفتاح `apiNoPermission` الموجود أصلاً في أغلب الحالات)*
   - اختبارات الواجهة الجديدة تحت `frontend/test/` (مع التزام حارس الألوان والإيموجي `visual_tokens_ratchet_guard_test.dart`).
