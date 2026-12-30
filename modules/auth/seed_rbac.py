"""
Seed RBAC Catalog & Standard Roles
==================================
Idempotently seeds:
1. Complete system permissions catalog (~38 atomic permissions).
2. Standard 6 system roles:
   - ADMIN
   - GENERAL_MANAGER
   - LOGISTICS_OPERATOR
   - CUSTOMS_OFFICER
   - FINANCE_OFFICER
   - AUDITOR_VIEWER
3. Assigns corresponding role_permissions to each role.
4. Migrates existing system users to link them to their standard role_id.
"""
from typing import Any, Dict, List, Tuple
from sqlalchemy.orm import Session
from modules.common.system_parameters import SystemParameter
from modules.users.model import User, Role, Permission, RolePermission, UserPermission


PERMISSIONS_CATALOG = [
    # 1. Import Files
    {"code": "import_files.view", "module": "import_files", "action": "view", "en": "View Import Files", "ar": "عرض ملفات الاستيراد", "desc": "Can view import files list, filters, and full file overview"},
    {"code": "import_files.create", "module": "import_files", "action": "create", "en": "Create Import File", "ar": "إنشاء ملف استيراد جديد", "desc": "Can create new import operation files"},
    {"code": "import_files.edit", "module": "import_files", "action": "edit", "en": "Edit Import File", "ar": "تعديل بيانات ملف الاستيراد", "desc": "Can update import file metadata, link POs, and change parameters"},
    {"code": "import_files.close", "module": "import_files", "action": "close", "en": "Close Import File", "ar": "إغلاق ملف الاستيراد نهائياً", "desc": "Can perform final administrative closure and lock the import file"},

    # 2. Lifecycle Board
    {"code": "lifecycle_board.view", "module": "lifecycle_board", "action": "view", "en": "View Lifecycle Board", "ar": "عرض لوحة دورة حياة الشحنات", "desc": "Can view 6-phase / 21-step operational board"},
    {"code": "lifecycle_board.advance", "module": "lifecycle_board", "action": "advance", "en": "Advance Lifecycle Step", "ar": "تحريك خطوة الشحنة يدوياً", "desc": "Can manually transition shipment phases and steps"},

    # 3. Purchase Orders
    {"code": "purchase_orders.view", "module": "purchase_orders", "action": "view", "en": "View Purchase Orders", "ar": "عرض أوامر الشراء", "desc": "Can view purchase orders and line item items"},
    {"code": "purchase_orders.create", "module": "purchase_orders", "action": "create", "en": "Create Purchase Order", "ar": "إنشاء أمر شراء", "desc": "Can issue new purchase orders"},
    {"code": "purchase_orders.edit", "module": "purchase_orders", "action": "edit", "en": "Edit Purchase Order", "ar": "تعديل أمر شراء", "desc": "Can modify line items, quantities, and terms in POs"},
    {"code": "purchase_orders.delete", "module": "purchase_orders", "action": "delete", "en": "Delete / Restore Purchase Order", "ar": "حذف واستعادة أمر شراء", "desc": "Can soft-delete purchase orders and restore deleted ones"},

    # 3b. Import planning tools (Phase 1)
    {"code": "cbm.manage", "module": "cbm_calculator", "action": "manage", "en": "Manage CBM Calculations", "ar": "إدارة حسابات الحجم والأوزان (CBM)", "desc": "Can create, edit, delete and link CBM calculations to purchase orders"},
    {"code": "shipping_scenarios.manage", "module": "shipping_scenarios", "action": "manage", "en": "Manage Shipping Scenarios", "ar": "إدارة سيناريوهات الشحن", "desc": "Can create, edit, delete and select shipping scenario evaluations"},
    {"code": "customs_consultation.manage", "module": "customs_consultation", "action": "manage", "en": "Manage Customs Consultations", "ar": "إدارة الاستشارات الجمركية", "desc": "Can create and edit customs consultation sessions, broker quotes and price lists"},
    {"code": "import_requirements.manage", "module": "import_requirements", "action": "manage", "en": "Manage Import Requirements", "ar": "إدارة متطلبات الاستيراد", "desc": "Can create and edit import requirement assessments"},

    # 4. Freight Booking
    {"code": "freight_booking.view", "module": "freight_booking", "action": "view", "en": "View Freight Bookings", "ar": "عرض حجوزات الشحن", "desc": "Can view freight booking requests and reservations"},
    {"code": "freight_booking.create", "module": "freight_booking", "action": "create", "en": "Create Freight Booking", "ar": "طلب وحجز الشحن", "desc": "Can initiate freight bookings with forwarders"},
    {"code": "freight_booking.confirm", "module": "freight_booking", "action": "confirm", "en": "Confirm Freight Booking", "ar": "تأكيد حجز الشحن واعتماد البوليصة", "desc": "Can confirm booking and register Master/House Bill of Lading"},

    # 5. Cargo Shipping & Tracking
    {"code": "cargo_shipping.view", "module": "cargo_shipping", "action": "view", "en": "View Cargo Shipping", "ar": "عرض حركة الشحن وتتبع البواخر", "desc": "Can view vessel schedules and tracking waypoints"},
    {"code": "cargo_shipping.update", "module": "cargo_shipping", "action": "update", "en": "Update Shipping Status", "ar": "تحديث حالة السفينة وتتبع المسار", "desc": "Can log arrival notices, vessel discharge, and milestones"},
    {"code": "cargo_shipping.approve", "module": "cargo_shipping", "action": "approve", "en": "Approve Shipping Documents (Level 2)", "ar": "الاعتماد الثاني لمستندات الشحن وتقدم CargoX", "desc": "Can grant level-2 approval of cargo shipping documents and advance CargoX stages"},
    {"code": "cargo_insurance.view", "module": "cargo_insurance", "action": "view", "en": "View Cargo Insurance", "ar": "عرض وثائق تأمين البضائع", "desc": "Can view cargo insurance certificates and premium calculations"},
    {"code": "cargo_insurance.manage", "module": "cargo_insurance", "action": "manage", "en": "Manage Cargo Insurance", "ar": "إصدار وتعديل وثائق تأمين البضائع", "desc": "Can create, edit, issue and cancel cargo insurance certificates"},

    # 6. Customs Clearance
    {"code": "customs_clearance.view", "module": "customs_clearance", "action": "view", "en": "View Customs Files", "ar": "عرض ملفات التخليص الجمركي", "desc": "Can view customs clearance records, 46 forms, and declarations"},
    {"code": "customs_clearance.update", "module": "customs_clearance", "action": "update", "en": "Update Customs Status", "ar": "تحديث الكشف ونموذج 46", "desc": "Can record inspection dates, tariff reviews, and clearance stages"},
    {"code": "customs_clearance.release", "module": "customs_clearance", "action": "release", "en": "Issue Customs Release", "ar": "إصدار الإفراج الجمركي النهائي", "desc": "Can finalize clearance and register formal release certificate"},
    {"code": "customs_clearance.reconcile_components", "module": "customs_clearance", "action": "reconcile_components", "en": "Reconcile Customs Duty Components", "ar": "تسوية وتفصيل مكونات الرسوم الجمركية", "desc": "Can reconcile the seven customs duty components after payment/release without changing the approved total"},

    # 7. Customs Tariff & HS Codes
    {"code": "customs_tariff.view", "module": "customs_tariff", "action": "view", "en": "View Customs Tariff", "ar": "استعراض جدول التعريفة الجمركية", "desc": "Can browse Egyptian HS codes, duties, and taxes schedule"},
    {"code": "customs_tariff.edit", "module": "customs_tariff", "action": "edit", "en": "Edit Customs Tariff", "ar": "تعديل بنود التعريفة والضرائب", "desc": "Can update duty percentages, VAT, fees, and trade agreements"},

    # 8. CargoX & Nafeza ACID
    {"code": "cargox_nafeza.view", "module": "cargox_nafeza", "action": "view", "en": "View CargoX & ACID", "ar": "عرض بيانات كارجو إكس ورقم ACID", "desc": "Can view ACID registration numbers, envelopes, and dispatch logs"},
    {"code": "cargox_nafeza.manage", "module": "cargox_nafeza", "action": "manage", "en": "Manage CargoX & ACID", "ar": "إدارة ورفع مستندات كارجو إكس ونافذة", "desc": "Can request ACID numbers and transmit digital envelopes on CargoX"},

    # 9. Import Documentation
    {"code": "import_documentation.view", "module": "import_documentation", "action": "view", "en": "View Shipping Documents", "ar": "استعراض مستندات الشحن والمطابقة", "desc": "Can view packing lists, commercial invoices, and certificates of origin"},
    {"code": "import_documentation.upload", "module": "import_documentation", "action": "upload", "en": "Upload & Approve Docs", "ar": "رفع واعتماد مستندات الشحنة", "desc": "Can upload original documents and execute reconciliation"},
    {"code": "import_documentation.approve", "module": "import_documentation", "action": "approve", "en": "Approve Shipping Documents", "ar": "اعتماد مستندات الشحن (البوليصة المسودة)", "desc": "Can approve draft B/L reviews and sign off shipping documents"},

    # 10. Financial Approval
    {"code": "financial_approval.view", "module": "financial_approval", "action": "view", "en": "View Payment Requests", "ar": "عرض طلبات الصرف وموازنات الاستيراد", "desc": "Can review budget requests, customs duty vouchers, and payments"},
    {"code": "financial_approval.approve", "module": "financial_approval", "action": "approve", "en": "Approve Payments", "ar": "اعتماد طلبات الصرف المالي", "desc": "Can grant financial approval for customs duties, freight, and invoices"},
    {"code": "financial_approval.manage", "module": "financial_approval", "action": "manage", "en": "Create & Edit Payment Requests", "ar": "إنشاء وتعديل طلبات الصرف والموازنات", "desc": "Can create, edit and delete draft payment requests and import budgets (approval needs financial_approval.approve)"},
    {"code": "budget.sync_variance", "module": "financial_approval", "action": "sync_variance", "en": "Sync Budget Variance", "ar": "مزامنة فوارق الميزانية بالتكاليف الحية", "desc": "Can synchronize live upstream variances, override hard blocks with justification, and manage budget revisions"},

    # 11. Financial Settlement & Landed Cost
    {"code": "financial_settlement.view", "module": "financial_settlement", "action": "view", "en": "View Landed Cost", "ar": "عرض تسويات التكلفة الكلية", "desc": "Can view landed cost calculations and cost breakdowns"},
    {"code": "financial_settlement.calculate", "module": "financial_settlement", "action": "calculate", "en": "Calculate Landed Cost", "ar": "حساب واعتماد تكلفة الوصول", "desc": "Can execute and lock final per-unit landed cost settlement"},

    # 12. Warehouse Receiving
    {"code": "warehouse_receiving.view", "module": "warehouse_receiving", "action": "view", "en": "View Warehouse Receiving", "ar": "عرض استلامات المخازن", "desc": "Can view delivery vouchers and warehouse receipts"},
    {"code": "warehouse_receiving.receive", "module": "warehouse_receiving", "action": "receive", "en": "Receive Goods", "ar": "فحص وتسجيل الاستلام بالمستودع", "desc": "Can log physical inspection, container de-stuffing, and damages"},

    # 13. Demurrage & Detention
    {"code": "demurrage_detention.view", "module": "demurrage_detention", "action": "view", "en": "View Demurrage", "ar": "متابعة غرامات الأرضيات والحاويات", "desc": "Can view container free time countdowns and demurrage penalties"},
    {"code": "demurrage_detention.manage", "module": "demurrage_detention", "action": "manage", "en": "Manage Demurrage", "ar": "إدارة سياسات وتتبع الأرضيات", "desc": "Can configure free time tiers and calculate demurrage accruals"},

    # 14. Quotations
    {"code": "quotations.view", "module": "quotations", "action": "view", "en": "View Quotations", "ar": "عرض عروض أسعار الشحن والتخليص", "desc": "Can view shipping and clearance rate comparisons"},
    {"code": "quotations.manage", "module": "quotations", "action": "manage", "en": "Manage Quotations", "ar": "إنشاء ومقارنة وترسية عروض الأسعار", "desc": "Can request RFQs, record freight quotes, and award shipments"},

    # 15. Master Data
    {"code": "master_data.view", "module": "master_data", "action": "view", "en": "View Master Data", "ar": "عرض البيانات المرجعية والشركات والموانئ", "desc": "Can view companies, suppliers, ports, currencies, and incoterms"},
    {"code": "master_data.create", "module": "master_data", "action": "create", "en": "Create Master Data", "ar": "إضافة سجلات البيانات المرجعية الأساسية", "desc": "Can create companies, suppliers, partners, currencies, incoterms, and expense catalog entries"},
    {"code": "master_data.edit", "module": "master_data", "action": "edit", "en": "Edit Master Data", "ar": "تعديل البيانات المرجعية الأساسية", "desc": "Can modify companies, suppliers, ports, currencies, incoterms, and expense catalog entries"},
    {"code": "master_data.delete", "module": "master_data", "action": "delete", "en": "Delete / Restore Master Data", "ar": "حذف واستعادة البيانات المرجعية الأساسية", "desc": "Can soft-delete and restore companies, suppliers, partners, currencies, incoterms, and expense catalog entries"},
    {"code": "business_partners.manage", "module": "master_data", "action": "manage", "en": "Manage Business Partners", "ar": "إدارة الشركات المستوردة والموردين ومقدمي الخدمات", "desc": "Create, edit, deactivate and restore importing companies, foreign suppliers and external service providers"},

    # 16. Users & Security
    {"code": "users.view", "module": "users_and_security", "action": "view", "en": "View Users & Roles", "ar": "استعراض قائمة المستخدمين والأدوار", "desc": "Can view users list and role assignments"},
    {"code": "users.manage", "module": "users_and_security", "action": "manage", "en": "Manage Users & Permissions", "ar": "إدارة المستخدمين والأدوار والصلاحيات", "desc": "Can create, modify, deactivate users and assign permissions"},

    # 17. Audit Logs
    {"code": "audit_logs.view", "module": "audit_logs", "action": "view", "en": "View Audit Logs", "ar": "استعراض سجل العمليات والرقابة", "desc": "Can view full system audit trails and user activity logs"},

    # 18. Reports & Analytics
    {"code": "reports.view", "module": "reports_and_analytics", "action": "view", "en": "View Reports & Dashboards", "ar": "استعراض التقارير الإدارية والتحليلات", "desc": "Can view operational KPIs and summary dashboards"},
    {"code": "reports.export", "module": "reports_and_analytics", "action": "export", "en": "Export Reports", "ar": "تصدير التقارير المالية والتشغيلية", "desc": "Can export reports to Excel, PDF, or CSV"},

    # 19. System Updates (granted to ADMIN only, through the "*" wildcard)
    {"code": "system.update", "module": "system", "action": "update", "en": "Install System Updates", "ar": "تنزيل وتثبيت تحديثات النظام", "desc": "Can download, install and roll back application updates"},

    # 21. Customs Special Regimes (Wave 3)
    {"code": "customs_regimes.view", "module": "customs_regimes", "action": "view", "en": "View Customs Special Regimes", "ar": "عرض النظم الجمركية المعلقة", "desc": "View customs suspended duty regimes, guarantees, and re-export deadlines"},
    {"code": "customs_regimes.manage", "module": "customs_regimes", "action": "manage", "en": "Manage Customs Special Regimes", "ar": "إدارة النظم الجمركية وخطابات الضمان", "desc": "Create and update suspended duty regimes and bank guarantees"},
    {"code": "customs_regimes.settle", "module": "customs_regimes", "action": "settle", "en": "Settle Customs Regimes", "ar": "تسوية النظم المعلقة والدروباك", "desc": "Reconcile drawback refunds and finalize re-export closures"},

    # 22. Preferential Trade Agreements (Wave 3)
    {"code": "trade_agreements.view", "module": "trade_agreements", "action": "view", "en": "View Preferential Agreements", "ar": "عرض الاتفاقيات التفضيلية وشهادات المنشأ", "desc": "View trade agreements, origin certificates, and provisional escrow status"},
    {"code": "trade_agreements.manage", "module": "trade_agreements", "action": "manage", "en": "Manage Preferential Agreements", "ar": "إدارة الاتفاقيات والأمانات الجمركية", "desc": "Register origin certificates and manage provisional customs escrows"},
    {"code": "trade_agreements.verify", "module": "trade_agreements", "action": "verify", "en": "Verify Preferential Origin", "ar": "التحقق من صحة أصل شهادة المنشأ", "desc": "Record verification of original certificates and approve escrow refunds"},

    # 23. Cargo Claims & Legal Reservations (Wave 3)
    {"code": "legal_claims.view", "module": "legal_claims", "action": "view", "en": "View Cargo Claims and Reservations", "ar": "عرض رادار المطالبات والتحفظات القانونية", "desc": "Monitor time-bar countdowns, latent damage deadlines, and recovery claims"},
    {"code": "legal_claims.manage", "module": "legal_claims", "action": "manage", "en": "Manage Cargo Claims and Reservations", "ar": "إدارة خطابات التحفظ والمعاينات المشتركة", "desc": "Issue official reservation letters and schedule joint surveys"},
    {"code": "legal_claims.settle", "module": "legal_claims", "action": "settle", "en": "Settle Cargo Claims", "ar": "تسوية المطالبات والتعويضات القانونية والتأمينية", "desc": "Finalize settlements and record compensation amounts from carriers and insurers"},

    # 20. Logistics Operational Rules
    {"code": "logistics_rules.view", "module": "logistics_rules", "action": "view", "en": "View Logistics Rules", "ar": "عرض القواعد التشغيلية", "desc": "View operational rules and effective values"},
    {"code": "logistics_rules.create", "module": "logistics_rules", "action": "create", "en": "Create / Update Logistics Rule", "ar": "إنشاء وتحديث القاعدة التشغيلية", "desc": "Create new rules and submit version updates"},
    {"code": "logistics_rules.verify", "module": "logistics_rules", "action": "verify", "en": "Verify Logistics Rule", "ar": "توثيق وتحقق القاعدة التشغيلية", "desc": "Mark a rule as VERIFIED after review (Maker-Checker)"},
    {"code": "logistics_rules.admin", "module": "logistics_rules", "action": "admin", "en": "Admin Logistics Rules", "ar": "إدارة كاملة للقواعد التشغيلية", "desc": "Full admin: archive, force-verify, export"},

    # 24. Container Tracking & Demurrage (Wave 2)
    {"code": "container_tracking.view", "module": "container_tracking", "action": "view", "en": "View Container Tracking", "ar": "عرض دورة حياة الحاويات والغرامات", "desc": "View container status, milestones, and demurrage calculations"},
    {"code": "container_tracking.manage", "module": "container_tracking", "action": "manage", "en": "Manage Container Tracking", "ar": "إدارة الحاويات واحتساب الغرامات", "desc": "Create and update containers, milestones, and demurrage charges"},

    # 25. Split Shipments & Allocations (Wave 2)
    {"code": "split_shipments.view", "module": "split_shipments", "action": "view", "en": "View Split Shipments", "ar": "عرض تجزئة الشحنات والبوالص", "desc": "View split B/L allocations and multi-PO distributions"},
    {"code": "split_shipments.manage", "module": "split_shipments", "action": "manage", "en": "Manage Split Shipments", "ar": "إدارة تجزئة البوالص واحتساب التكاليف", "desc": "Create and edit split B/L allocations and calculate prorated costs"},

    # 26. Multimodal Freight (Wave 2)
    {"code": "multimodal_freight.view", "module": "multimodal_freight", "action": "view", "en": "View Multimodal Freight", "ar": "عرض تفاصيل الشحن المتعدد", "desc": "View Air, LCL, Ro-Ro, and Bulk freight details and charges"},
    {"code": "multimodal_freight.manage", "module": "multimodal_freight", "action": "manage", "en": "Manage Multimodal Freight", "ar": "إدارة وسائط الشحن المتعدد", "desc": "Manage Air, LCL, Ro-Ro, and Bulk freight records and cost breakdowns"},
    {"code": "multimodal_freight.approve", "module": "multimodal_freight", "action": "approve", "en": "Approve Multimodal Freight Reviews", "ar": "اعتماد مراجعات الشحن متعدد الوسائط", "desc": "Approve or reject draft AWB and multimodal freight review sessions"},
    # 27. Regulatory Matrix (Wave 1)
    {"code": "regulatory_matrix.view", "module": "regulatory_matrix", "action": "view", "en": "View Regulatory Matrix", "ar": "عرض مصفوفة المتطلبات الرقابية", "desc": "View HS code regulatory agencies and requirements"},
    {"code": "regulatory_matrix.manage", "module": "regulatory_matrix", "action": "manage", "en": "Manage Regulatory Matrix", "ar": "إدارة مصفوفة المتطلبات الرقابية", "desc": "Create and update regulatory agencies and requirements"},

    # 28. Trade Finance & Payments (Wave 1)
    {"code": "trade_finance.view", "module": "trade_finance", "action": "view", "en": "View Trade Finance", "ar": "عرض اعتمادات وتمويل الاستيراد", "desc": "View letters of credit, CAD, bank charges, and FX hedging"},
    {"code": "trade_finance.manage", "module": "trade_finance", "action": "manage", "en": "Manage Trade Finance", "ar": "إدارة تمويل الاستيراد والاعتمادات", "desc": "Create and update LC, bank charges, and FX variance records"},

    # 29. Broker Custody & Settlement (Wave 1)
    {"code": "broker_custody.view", "module": "broker_custody", "action": "view", "en": "View Broker Custody", "ar": "عرض عهد وتسويات المخلصين", "desc": "View customs broker advances and official settlement receipts"},
    {"code": "broker_custody.manage", "module": "broker_custody", "action": "manage", "en": "Manage Broker Custody", "ar": "إدارة عهد وتسويات المخلصين", "desc": "Issue advances, log receipts, and execute custody settlements"},

    # 30. Logistics Exceptions (Wave 4)
    {"code": "logistics_exceptions.view", "module": "logistics_exceptions", "action": "view", "en": "View Logistics Exceptions", "ar": "عرض استثناءات واضطرابات الشحن", "desc": "View vessel roll-overs, blank sailings, and valuation disputes"},
    {"code": "logistics_exceptions.manage", "module": "logistics_exceptions", "action": "manage", "en": "Manage Logistics Exceptions", "ar": "إدارة استثناءات واضطرابات الشحن", "desc": "Log exceptions, align ACID validity, and file valuation appeals"},

    # 31. Deposits Recovery (Wave 4)
    {"code": "deposits_recovery.view", "module": "deposits_recovery", "action": "view", "en": "View Refundable Deposits", "ar": "عرض تأمينات الحاويات والضمانات", "desc": "View refundable container deposits, customs securities, and bank LGs"},
    {"code": "deposits_recovery.manage", "module": "deposits_recovery", "action": "manage", "en": "Manage Refundable Deposits", "ar": "إدارة استرداد التأمينات والضمانات", "desc": "Track EIR returns, claim deposit refunds, and release bank LGs"},

    # 32. Vendor Quality & PSI (Wave 4)
    {"code": "vendor_quality.view", "module": "vendor_quality", "action": "view", "en": "View Vendor Quality & PSI", "ar": "عرض فحص ما قبل الشحن وتقييم الموردين", "desc": "View pre-shipment inspection certificates and vendor performance ratings"},
    {"code": "vendor_quality.manage", "module": "vendor_quality", "action": "manage", "en": "Manage Vendor Quality & PSI", "ar": "إدارة فحص الجودة وتقييم الموردين", "desc": "Upload PSI inspection reports and calculate vendor scorecards"},

    # 33. W1.5 RBAC Gap Closures (G-28..G-32)
    {"code": "bank_form4.view", "module": "bank_form4", "action": "view", "en": "View Bank Form 4 Records", "ar": "عرض نماذج 4 البنكية", "desc": "View bank Form 4 records, FX allotments, financing delay costs, and Nafeza transmission status"},
    {"code": "bank_form4.manage", "module": "bank_form4", "action": "manage", "en": "Manage Bank Form 4 Records", "ar": "إدارة نماذج 4 البنكية", "desc": "Create, update, calculate delay costs, transmit to Nafeza, and soft-delete bank Form 4 records"},
    {"code": "air_freight.view", "module": "air_freight", "action": "view", "en": "View Air Freight & Draft AWB", "ar": "عرض الشحن الجوي ومسودات بوليصة الطيران", "desc": "View air shipment records and Draft AWB dual-approval sessions"},
    {"code": "air_freight.manage", "module": "air_freight", "action": "manage", "en": "Manage Air Freight & Draft AWB", "ar": "إدارة الشحن الجوي ومسودات بوليصة الطيران", "desc": "Create, update, and soft-delete air shipment records and Draft AWB review sessions"},
    {"code": "air_freight.approve", "module": "air_freight", "action": "approve", "en": "Approve Draft AWB", "ar": "اعتماد أو رفض مسودة بوليصة الشحن الجوي", "desc": "Submit broker or importer approval/rejection on Draft AWB sessions to lift clearance blocks"},
    {"code": "compliance.view", "module": "compliance", "action": "view", "en": "Run Pre-ACID Compliance Check", "ar": "تشغيل فحص الامتثال قبل رقم ACID", "desc": "Evaluate Decree 43/2016 and GOEIC white-list compliance prior to issuing ACID numbers"},
    {"code": "container_loader.view", "module": "container_loader", "action": "view", "en": "Use Container Loader & View Specs", "ar": "استخدام محاكي تحميل الحاويات وعرض المواصفات", "desc": "View container specifications and run non-persisting 2D/3D container loading evaluations"},
    {"code": "smart_checklists.view", "module": "smart_checklists", "action": "view", "en": "View Smart Checklists & Gates", "ar": "عرض قوائم التحقق الذكية وبوابات المراحل", "desc": "View file checklist items, readiness metrics, and gatekeeper transition status"},
    {"code": "smart_checklists.manage", "module": "smart_checklists", "action": "manage", "en": "Manage Smart Checklists", "ar": "إدارة قوائم التحقق الذكية", "desc": "Auto-sync checklist items, manually toggle statuses, and batch-resolve checklist gates"},
    {"code": "smart_checklists.override", "module": "smart_checklists", "action": "override", "en": "Override Mandatory Checklist Items", "ar": "تجاوز بنود قائمة التحقق الإلزامية", "desc": "Grant conditional waivers for mandatory checklist items with justification and audit logging"},
    {"code": "vessel_tracking.view", "module": "vessel_tracking", "action": "view", "en": "View Vessel Tracking Radar", "ar": "عرض رادار تتبع البواخر المباشر", "desc": "View live AIS radar overview, shipment tracking sessions, and vessel position history"},
    {"code": "vessel_tracking.manage", "module": "vessel_tracking", "action": "manage", "en": "Manage Vessel Tracking", "ar": "إدارة تتبع البواخر وتأكيد الوصول", "desc": "Record follow-ups, confirm port arrival, ingest AIS telemetry, simulate voyages, register vessels, and sync demurrage clocks"},

    # 34. Pessimistic Edit Locks (ADMIN-only via "*" wildcard)
    {"code": "records.force_unlock", "module": "record_locks", "action": "force_unlock", "en": "Force Unlock Edit Lock", "ar": "فك قفل التعديل قسرياً", "desc": "Can force-release another user's active edit lock with a mandatory reason and audit log"},

    # 35. Supplier Invoices (DEC-EXT-06/07 Stage 2 / PR-1B)
    {"code": "supplier_invoices.view", "module": "supplier_invoices", "action": "view", "en": "View Supplier Invoices", "ar": "عرض فواتير الموردين", "desc": "Can view relational supplier invoices, lines, charges, allocations, and open-balances aging reports"},
    {"code": "supplier_invoices.manage", "module": "supplier_invoices", "action": "manage", "en": "Manage Supplier Invoices", "ar": "إدارة فواتير الموردين", "desc": "Can create, edit draft, revise, and allocate supplier invoices, lines, and charges"},
    {"code": "supplier_invoices.approve", "module": "supplier_invoices", "action": "approve", "en": "Approve Supplier Invoices", "ar": "اعتماد فواتير الموردين", "desc": "Can approve supplier invoices after SWIFT, incoterm split, and Proforma variance checks"},
    {"code": "supplier_invoices.swift_override", "module": "supplier_invoices", "action": "swift_override", "en": "Executive SWIFT Mismatch Override", "ar": "استثناء تنفيذي لفارق الفاتورة عن السويفت", "desc": "Independent executive override (ADMIN and GENERAL_MANAGER only, with SoD) to approve an invoice exceeding linked SWIFT transfers without clearing the persistent alert"},

    # 36. Third-Party Payment Authorization (Batch 2 Stage 4 / PR-2D / D21)
    {"code": "payment_third_party.approve", "module": "financial_approval", "action": "approve_third_party", "en": "Approve Third-Party Payment Authorizations", "ar": "اعتماد تفويضات الدفع لطرف ثالث", "desc": "Can approve, reject, or revoke written third-party payment authorizations with strict segregation of duties (ADMIN, GENERAL_MANAGER, and FINANCE_OFFICER only)"},
]


ROLES_CONFIG = [
    {
        "code": "ADMIN",
        "name_en": "System Administrator",
        "name_ar": "مدير النظام",
        "desc": "Full unrestricted system access with superuser privileges",
        "is_system": True,
        "permissions": ["*"],  # All permissions
    },
    {
        "code": "GENERAL_MANAGER",
        "name_en": "General Logistics Manager",
        "name_ar": "مدير عام اللوجستيات",
        "desc": "Comprehensive oversight, approvals, reports export, and closure rights",
        "is_system": True,
        "permissions": [
            "import_files.view", "import_files.close",
            "lifecycle_board.view", "lifecycle_board.advance",
            "purchase_orders.view", "purchase_orders.create", "purchase_orders.edit",
            "purchase_orders.delete", "cbm.manage", "shipping_scenarios.manage",
            "customs_consultation.manage", "import_requirements.manage",
            "freight_booking.view", "freight_booking.confirm",
            "cargo_insurance.view",
            "cargo_shipping.view", "cargo_shipping.approve",
            "customs_clearance.view", "customs_clearance.release", "customs_clearance.reconcile_components",
            "customs_tariff.view",
            "cargox_nafeza.view",
            "import_documentation.view", "import_documentation.approve",
            "financial_approval.view", "financial_approval.approve", "financial_approval.manage", "budget.sync_variance",
            "financial_settlement.view", "financial_settlement.calculate",
            "warehouse_receiving.view",
            "demurrage_detention.view",
            "quotations.view", "quotations.manage",
            "master_data.view", "master_data.create", "master_data.edit", "business_partners.manage",
            "users.view",
            "audit_logs.view",
            "reports.view",
            "reports.export",
            "logistics_rules.view", "logistics_rules.verify",
            "bank_form4.view", "bank_form4.manage",
            "air_freight.view", "air_freight.manage", "air_freight.approve",
            "compliance.view",
            "container_loader.view",
            "smart_checklists.view", "smart_checklists.manage", "smart_checklists.override",
            "vessel_tracking.view", "vessel_tracking.manage",
            "regulatory_matrix.view",
            "trade_finance.view",
            "container_tracking.view",
            "split_shipments.view",
            "multimodal_freight.view", "multimodal_freight.manage", "multimodal_freight.approve",
            "customs_regimes.view",
            "trade_agreements.view",
            "broker_custody.view",
            "legal_claims.view",
            "supplier_invoices.view", "supplier_invoices.manage", "supplier_invoices.approve", "supplier_invoices.swift_override",
            "payment_third_party.approve",
        ],
    },
    {
        "code": "LOGISTICS_OPERATOR",
        "name_en": "Logistics Operations Specialist",
        "name_ar": "أخصائي عمليات لوجستية",
        "desc": "Operational booking, tracking, receiving, and order coordination",
        "is_system": True,
        "permissions": [
            "import_files.view", "import_files.create", "import_files.edit",
            "lifecycle_board.view", "lifecycle_board.advance",
            "purchase_orders.view", "purchase_orders.create", "purchase_orders.edit",
            "cbm.manage", "shipping_scenarios.manage", "import_requirements.manage",
            "customs_clearance.view",  # requirements / shipment-update screens read GET /customs-consultations
            "financial_approval.view", "financial_approval.manage",  # advance / duty payment requests raised from operational screens
            "freight_booking.view", "freight_booking.create", "freight_booking.confirm",
            "cargo_insurance.view", "cargo_insurance.manage",
            "cargo_shipping.view", "cargo_shipping.update", "cargo_shipping.approve",
            "import_documentation.view", "import_documentation.upload", "import_documentation.approve",
            "warehouse_receiving.view", "warehouse_receiving.receive",
            "demurrage_detention.view", "demurrage_detention.manage",
            "quotations.view", "quotations.manage",
            "master_data.view", "master_data.create", "business_partners.manage",
            "reports.view",
            "logistics_rules.view", "logistics_rules.create",
            "bank_form4.view", "bank_form4.manage",
            "air_freight.view", "air_freight.manage", "air_freight.approve",
            "compliance.view",
            "container_loader.view",
            "smart_checklists.view", "smart_checklists.manage", "smart_checklists.override",
            "vessel_tracking.view", "vessel_tracking.manage",
            "regulatory_matrix.view",
            "container_tracking.view",
            "split_shipments.view",
            "multimodal_freight.view", "multimodal_freight.manage", "multimodal_freight.approve",
            "customs_regimes.view",
            "trade_agreements.view",
            "supplier_invoices.view", "supplier_invoices.manage",
        ],
    },
    {
        "code": "OPERATIONS_MANAGER",
        "name_en": "Operations Manager",
        "name_ar": "مدير العمليات",
        "desc": "Operations manager with logistics operations permissions and material exception override authority",
        "is_system": True,
        "has_override": True,
        "permissions": [
            "import_files.view", "import_files.create", "import_files.edit",
            "lifecycle_board.view", "lifecycle_board.advance",
            "purchase_orders.view", "purchase_orders.create", "purchase_orders.edit",
            "cbm.manage", "shipping_scenarios.manage", "import_requirements.manage",
            "customs_clearance.view",
            "financial_approval.view", "financial_approval.manage",
            "freight_booking.view", "freight_booking.create", "freight_booking.confirm",
            "cargo_insurance.view", "cargo_insurance.manage",
            "cargo_shipping.view", "cargo_shipping.update", "cargo_shipping.approve",
            "import_documentation.view", "import_documentation.upload", "import_documentation.approve",
            "warehouse_receiving.view", "warehouse_receiving.receive",
            "demurrage_detention.view", "demurrage_detention.manage",
            "quotations.view", "quotations.manage",
            "master_data.view", "master_data.create", "master_data.edit", "business_partners.manage",
            "reports.view",
            "logistics_rules.view", "logistics_rules.create",
            "bank_form4.view", "bank_form4.manage",
            "air_freight.view", "air_freight.manage", "air_freight.approve",
            "compliance.view",
            "container_loader.view",
            "smart_checklists.view", "smart_checklists.manage", "smart_checklists.override",
            "vessel_tracking.view", "vessel_tracking.manage",
            "regulatory_matrix.view",
            "container_tracking.view",
            "split_shipments.view",
            "multimodal_freight.view", "multimodal_freight.manage", "multimodal_freight.approve",
            "customs_regimes.view",
            "trade_agreements.view",
            "supplier_invoices.view", "supplier_invoices.manage",
        ],
    },
    {
        "code": "CUSTOMS_OFFICER",
        "name_en": "Customs Clearance Officer",
        "name_ar": "أخصائي تخليص جمركي",
        "desc": "Customs clearance, 46 forms, CargoX/Nafeza, and tariff classifications",
        "is_system": True,
        "permissions": [
            "import_files.view",
            "lifecycle_board.view", "lifecycle_board.advance",
            "customs_clearance.view", "customs_clearance.update", "customs_clearance.release",
            "customs_consultation.manage",
            "financial_approval.view", "financial_approval.manage",  # customs duty payment requests
            "quotations.view", "quotations.manage",  # consultation screen: shipping scenarios + broker RFQs / price lists
            "customs_tariff.view", "customs_tariff.edit",
            "cargox_nafeza.view", "cargox_nafeza.manage",
            "import_documentation.view", "import_documentation.upload", "import_documentation.approve",
            "demurrage_detention.view",
            "master_data.view",
            "reports.view",
            "bank_form4.view",
            "air_freight.view",
            "compliance.view",
            "smart_checklists.view", "smart_checklists.manage",
            "vessel_tracking.view",
            "regulatory_matrix.view",
            "container_tracking.view",
            "split_shipments.view",
            "multimodal_freight.view",
            "customs_regimes.view",
            "trade_agreements.view",
        ],
    },
    {
        "code": "FINANCE_MANAGER",
        "name_en": "Finance Manager",
        "name_ar": "المدير المالي",
        "desc": "Finance manager with financial approval, landed-cost settlement, and step-1 post-lock customs adjustment approval authority",
        "is_system": True,
        "permissions": [
            "import_files.view",
            "lifecycle_board.view",
            "purchase_orders.view",
            "customs_clearance.view",
            "customs_clearance.reconcile_components",
            "financial_approval.view",
            "financial_approval.approve",
            "financial_approval.manage",
            "budget.sync_variance",
            "financial_settlement.view",
            "financial_settlement.calculate",
            "quotations.view",
            "master_data.view",
            "master_data.create",
            "master_data.edit",
            "audit_logs.view",
            "reports.view",
            "reports.export",
            "bank_form4.view",
            "bank_form4.manage",
            "container_loader.view",
            "trade_finance.view",
            "broker_custody.view",
            "legal_claims.view",
            "supplier_invoices.view",
            "supplier_invoices.manage",
            "supplier_invoices.approve",
        ],
    },
    {
        "code": "FINANCE_OFFICER",
        "name_en": "Financial Officer",
        "name_ar": "مسؤول مالي",
        "desc": "Payment vouchers, budget approvals, and landed cost settlements",
        "is_system": True,
        "permissions": [
            "import_files.view",
            "lifecycle_board.view",
            "purchase_orders.view",
            "financial_approval.view", "financial_approval.approve", "financial_approval.manage", "budget.sync_variance",
            "financial_settlement.view", "financial_settlement.calculate",
            "customs_clearance.reconcile_components",
            "quotations.view",
            "master_data.view", "master_data.create", "master_data.edit",
            "reports.view", "reports.export",
            "bank_form4.view", "bank_form4.manage",
            "container_loader.view",
            "trade_finance.view",
            "broker_custody.view",
            "legal_claims.view",
            "supplier_invoices.view", "supplier_invoices.manage", "supplier_invoices.approve",
            "payment_third_party.approve",
        ],
    },
    {
        "code": "AUDITOR_VIEWER",
        "name_en": "Auditor / Read-Only Viewer",
        "name_ar": "مراجع ومشاهد",
        "desc": "Read-only access across operational modules, audit logs, and reports",
        "is_system": True,
        "permissions": [
            "import_files.view",
            "lifecycle_board.view",
            "purchase_orders.view",
            "freight_booking.view",
            "cargo_insurance.view",
            "cargo_shipping.view",
            "customs_clearance.view",
            "customs_tariff.view",
            "cargox_nafeza.view",
            "import_documentation.view",
            "financial_approval.view",
            "financial_settlement.view",
            "warehouse_receiving.view",
            "demurrage_detention.view",
            "quotations.view",
            "master_data.view",
            "users.view",
            "audit_logs.view",
            "reports.view",
            "bank_form4.view",
            "air_freight.view",
            "compliance.view",
            "container_loader.view",
            "smart_checklists.view",
            "vessel_tracking.view",
            "regulatory_matrix.view",
            "trade_finance.view",
            "container_tracking.view",
            "split_shipments.view",
            "multimodal_freight.view",
            "customs_regimes.view",
            "trade_agreements.view",
            "broker_custody.view",
            "legal_claims.view",
            "supplier_invoices.view",
        ],
    },
    {
        "code": "CUSTOMS_BROKER",
        "name_en": "Customs Broker",
        "name_ar": "مخلص جمركي",
        "desc": "Internal customs broker for ACID, customs docs review, Declaration 46, clearance updates, and demurrage tracking",
        "permissions": [
            "import_files.view",
            "lifecycle_board.view",
            "master_data.view",
            "freight_booking.view",
            "cargo_shipping.view",
            "vessel_tracking.view",
            "air_freight.view",
            "cargox_nafeza.view",
            "compliance.view",
            "import_documentation.view", "import_documentation.upload",
            "smart_checklists.view",
            "customs_tariff.view",
            "customs_clearance.view", "customs_clearance.update",
            "customs_consultation.manage",
            "demurrage_detention.view",
            "container_tracking.view",
            "multimodal_freight.view",
            "customs_regimes.view",
            "trade_agreements.view",
            "regulatory_matrix.view",
            "broker_custody.view",
        ],
    },
    {
        "code": "WAREHOUSE_KEEPER",
        "name_en": "Warehouse Keeper",
        "name_ar": "أمين مخزن",
        "desc": "Warehouse receiving, seal inspection, TR-04 inspection protocol, inland transport coordination, and container tracking",
        "permissions": [
            "import_files.view",
            "lifecycle_board.view",
            "master_data.view",
            "purchase_orders.view",
            "freight_booking.view",
            "cargo_shipping.view",
            "vessel_tracking.view",
            "demurrage_detention.view",
            "container_tracking.view",
            "warehouse_receiving.view", "warehouse_receiving.receive",
            "legal_claims.view",
        ],
    },
]


# Built-in roles: a code from ROLES_CONFIG is linked only when the role is created, or when the code itself is
# inserted into the catalog in the same run. Codes an admin removes from a built-in role stay removed after a
# restart. Grants added later to an existing code go through ONE_TIME_ROLE_GRANTS.

# New permission code -> the existing code whose holders get it ONCE, in the run that inserts the new code:
# every role (built-in or custom) holding the source code and every per-user override of it (a revoke is copied
# as a revoke). It never runs again, so removing the new code from any role afterwards sticks.
# purchase_orders.delete is deliberately absent: delete/restore is manager-level (ADMIN, GENERAL_MANAGER).
DERIVED_GRANTS: Dict[str, str] = {
    "cbm.manage": "purchase_orders.edit",
    "shipping_scenarios.manage": "quotations.manage",
    "customs_consultation.manage": "customs_clearance.update",
    "import_requirements.manage": "import_files.edit",
    "import_documentation.approve": "import_documentation.upload",
    "financial_approval.manage": "financial_approval.approve",
    "cargo_shipping.approve": "cargo_shipping.update",
    "cargo_insurance.view": "freight_booking.view",
    "cargo_insurance.manage": "freight_booking.create",
    "logistics_rules.view": "import_files.view",
    "logistics_rules.create": "import_files.edit",
    "logistics_rules.verify": "import_files.close",
    "customs_regimes.view": "customs_clearance.view",
    "customs_regimes.manage": "customs_clearance.update",
    "customs_regimes.settle": "customs_clearance.release",
    "trade_agreements.view": "customs_clearance.view",
    "trade_agreements.manage": "customs_clearance.update",
    "trade_agreements.verify": "customs_clearance.release",
    "legal_claims.view": "warehouse_receiving.view",
    "legal_claims.manage": "cargo_insurance.manage",
    "legal_claims.settle": "financial_approval.approve",
    "container_tracking.view": "import_files.view",
    "container_tracking.manage": "import_files.edit",
    "split_shipments.view": "import_files.view",
    "split_shipments.manage": "import_files.edit",
    "multimodal_freight.view": "import_files.view",
    "multimodal_freight.manage": "air_freight.manage",
    "multimodal_freight.approve": "air_freight.approve",
    "bank_form4.view": "import_files.view",
    "bank_form4.manage": "import_files.edit",
    "air_freight.view": "import_files.view",
    "air_freight.manage": "import_files.edit",
    "air_freight.approve": "import_documentation.approve",
    "compliance.view": "cargox_nafeza.view",
    "container_loader.view": "purchase_orders.view",
    "smart_checklists.view": "import_files.view",
    "smart_checklists.manage": "import_files.edit",
    "smart_checklists.override": "import_files.close",
    "vessel_tracking.view": "cargo_shipping.view",
    "vessel_tracking.manage": "cargo_shipping.update",

    # Partner master data was open to every logged-in user: custom roles that edit master data keep it.
    "business_partners.manage": "master_data.edit",
}


# Grants of EXISTING codes added to built-in roles after their creation: batch id -> {role code: codes}. Applied
# once per database (batch ids recorded in system_parameters[RBAC_GRANT_BATCHES_KEY]); fresh databases get the
# same links from ROLES_CONFIG and just record the batch.
RBAC_GRANT_BATCHES_KEY = "RBAC_ONE_TIME_GRANT_BATCHES"
ONE_TIME_ROLE_GRANTS: Dict[str, Dict[str, Tuple[str, ...]]] = {
    # Phase 1 read access for screens that read another module's list (lead decision 2026-10-05)
    "2026-10-05-phase1-read-grants": {
        "CUSTOMS_OFFICER": ("quotations.view",),
        "LOGISTICS_OPERATOR": ("customs_clearance.view",),
    },
    # Phase 2 review: operational roles raise payment requests and need the prefill / list reads
    "2026-10-05-phase2-financial-read-grants": {
        "LOGISTICS_OPERATOR": ("financial_approval.view",),
        "CUSTOMS_OFFICER": ("financial_approval.view",),
    },
    # Phase 6-7 review: the consultation screen embeds the broker RFQ / price-list tab (quotations.manage writes)
    "2026-10-05-phase67-customs-quotation-grants": {
        "CUSTOMS_OFFICER": ("quotations.manage",),
    },
    # Field report 2026-10-05: the General Logistics Manager raises purchase orders (403 on create since Phase 1)
    "2026-10-05-gm-purchase-order-grants": {
        "GENERAL_MANAGER": ("purchase_orders.create", "purchase_orders.edit"),
    },
    # W2.8: Grant pre-existing seeded non-admin roles read-only (.view) visibility for Wave 1-4 screens
    # so sidebar RBAC filtering does not hide read dashboards on existing deployments; financial views stay
    # restricted to FINANCE_OFFICER, GENERAL_MANAGER, and AUDITOR_VIEWER.
    "2026-12-13-wave14-view-grants": {
        "GENERAL_MANAGER": (
            "regulatory_matrix.view",
            "trade_finance.view",
            "container_tracking.view",
            "split_shipments.view",
            "multimodal_freight.view",
            "customs_regimes.view",
            "trade_agreements.view",
            "broker_custody.view",
            "legal_claims.view",
        ),
        "LOGISTICS_OPERATOR": (
            "regulatory_matrix.view",
            "container_tracking.view",
            "split_shipments.view",
            "multimodal_freight.view",
            "customs_regimes.view",
            "trade_agreements.view",
        ),
        "CUSTOMS_OFFICER": (
            "regulatory_matrix.view",
            "container_tracking.view",
            "split_shipments.view",
            "customs_regimes.view",
            "trade_agreements.view",
        ),
        "FINANCE_OFFICER": (
            "trade_finance.view",
            "broker_custody.view",
            "legal_claims.view",
        ),
        "AUDITOR_VIEWER": (
            "regulatory_matrix.view",
            "trade_finance.view",
            "container_tracking.view",
            "split_shipments.view",
            "multimodal_freight.view",
            "customs_regimes.view",
            "trade_agreements.view",
            "broker_custody.view",
            "legal_claims.view",
        ),
    },
    # RBAC-176 (owner decision 2026-12-14 / 2026-12-19): grant existing master_data.edit code to
    # GENERAL_MANAGER, OPERATIONS_MANAGER, and FINANCE_OFFICER on existing databases.
    # LOGISTICS_OPERATOR intentionally receives master_data.create only (no .edit, no .delete).
    "2026-12-19-rbac176-master-data-edit-grants": {
        "GENERAL_MANAGER": ("master_data.edit",),
        "OPERATIONS_MANAGER": ("master_data.edit",),
        "FINANCE_OFFICER": ("master_data.edit",),
    },
}


def _apply_one_time_role_grants(db: Session, roles: Dict[str, Role], perms: Dict[str, Permission]) -> int:
    """Link every not yet applied ONE_TIME_ROLE_GRANTS batch and record it. No commit (caller commits)."""
    marker = db.query(SystemParameter).filter(SystemParameter.param_key == RBAC_GRANT_BATCHES_KEY).first()
    applied = set(filter(None, (marker.param_value if marker else "").split(",")))
    linked = 0
    for batch_id, grants in ONE_TIME_ROLE_GRANTS.items():
        if batch_id in applied:
            continue
        for role_code, codes in grants.items():
            role = roles.get(role_code)
            if role is None:
                continue
            have = {rp.permission_id for rp in db.query(RolePermission).filter(RolePermission.role_id == role.role_id)}
            for code in codes:
                perm = perms.get(code)
                if perm is not None and perm.permission_id not in have:
                    db.add(RolePermission(role_id=role.role_id, permission_id=perm.permission_id))
                    linked += 1
        applied.add(batch_id)
    value = ",".join(sorted(applied))
    if marker is None:
        db.add(SystemParameter(param_key=RBAC_GRANT_BATCHES_KEY, param_value=value, created_by="system", updated_by="system",
                               description="One-time RBAC grant batches already applied (seed_rbac)"))
    elif marker.param_value != value:
        marker.param_value = value
        marker.updated_by = "system"
    return linked


def _copy_grants(db: Session, new_perm: Permission, source_perm: Permission) -> int:
    """Grant ``new_perm`` to every role holding ``source_perm`` and copy per-user overrides of it."""
    linked = 0
    role_ids = {rp.role_id for rp in db.query(RolePermission).filter(RolePermission.permission_id == source_perm.permission_id)}
    have = {rp.role_id for rp in db.query(RolePermission).filter(RolePermission.permission_id == new_perm.permission_id)}
    for role_id in sorted(role_ids - have):
        db.add(RolePermission(role_id=role_id, permission_id=new_perm.permission_id))
        linked += 1
    user_have = {up.user_id for up in db.query(UserPermission).filter(UserPermission.permission_id == new_perm.permission_id)}
    for up in db.query(UserPermission).filter(UserPermission.permission_id == source_perm.permission_id).all():
        if up.user_id not in user_have:
            db.add(UserPermission(user_id=up.user_id, permission_id=new_perm.permission_id,
                                  is_granted=up.is_granted, granted_by=up.granted_by))
            linked += 1
    return linked


def seed_rbac(db: Session) -> Dict[str, Any]:
    """
    Idempotent seeding of permissions, standard roles, role_permissions,
    and user role linkages. One transaction (flushes, single final commit): codes inserted in this run and their
    role links / grant copies are committed together, so a crash never leaves a "known" code without its links.
    """
    perms_added = 0
    roles_added = 0
    role_perms_linked = 0
    users_migrated = 0

    # 1. Upsert Permissions
    existing_perms = {p.permission_code: p for p in db.query(Permission).all()}
    new_codes = set()
    for item in PERMISSIONS_CATALOG:
        code = item["code"]
        if code not in existing_perms:
            perm = Permission(
                permission_code=code,
                module_name=item["module"],
                action=item["action"],
                name_en=item["en"],
                name_ar=item["ar"],
                description=item.get("desc"),
            )
            db.add(perm)
            perms_added += 1
            new_codes.add(code)
        else:
            # Update fields if modified
            perm = existing_perms[code]
            perm.module_name = item["module"]
            perm.action = item["action"]
            perm.name_en = item["en"]
            perm.name_ar = item["ar"]
            perm.description = item.get("desc")

    db.flush()

    # Re-fetch all permissions map
    all_perms_map = {p.permission_code: p for p in db.query(Permission).all()}

    # 1b. One-time grant copy for newly introduced dedicated codes (existing DBs only: the source code
    # must already exist, otherwise this is a fresh catalog and the role config below is authoritative).
    for new_code, source_code in DERIVED_GRANTS.items():
        if new_code in new_codes and source_code in existing_perms:
            role_perms_linked += _copy_grants(db, all_perms_map[new_code], all_perms_map[source_code])
    db.flush()

    # 2. Upsert Roles & Role Permissions
    existing_roles = {r.role_code: r for r in db.query(Role).all()}

    for role_data in ROLES_CONFIG:
        code = role_data["code"]
        role = existing_roles.get(code)
        role_created = role is None
        if not role:
            role = Role(
                role_code=code,
                name_en=role_data["name_en"],
                name_ar=role_data["name_ar"],
                description=role_data.get("desc"),
                is_system_role=role_data.get("is_system", False),
                is_active=True,
            )
            db.add(role)
            db.flush()
            db.refresh(role)
            roles_added += 1
            existing_roles[code] = role
        else:
            role.name_en = role_data["name_en"]
            role.name_ar = role_data["name_ar"]
            role.description = role_data.get("desc")
            role.is_system_role = role_data.get("is_system", False)
            db.flush()

        # Link permissions to the role: all of them for a new role, only codes inserted in this run otherwise
        target_perm_codes = role_data["permissions"]
        if "*" in target_perm_codes:
            target_perm_codes = list(all_perms_map)
        perm_ids = [
            all_perms_map[c].permission_id
            for c in target_perm_codes
            if c in all_perms_map and (role_created or c in new_codes)
        ]

        current_rp_perm_ids = {
            rp.permission_id for rp in db.query(RolePermission).filter(RolePermission.role_id == role.role_id).all()
        }

        for pid in perm_ids:
            if pid not in current_rp_perm_ids:
                rp = RolePermission(role_id=role.role_id, permission_id=pid)
                db.add(rp)
                role_perms_linked += 1

    db.flush()  # the one-time batches must see the links added above (no duplicate rows)
    role_perms_linked += _apply_one_time_role_grants(db, existing_roles, all_perms_map)
    db.flush()

    # 3. Migrate / Link Existing Users to their Roles
    admin_role = existing_roles.get("ADMIN")
    manager_role = existing_roles.get("GENERAL_MANAGER")
    operator_role = existing_roles.get("LOGISTICS_OPERATOR")

    users = db.query(User).all()
    for u in users:
        if u.role_id is None:
            if (u.role or "").upper() == "ADMIN" and admin_role:  # same case-insensitive rule as is_admin_user
                u.role_id = admin_role.role_id
                users_migrated += 1
            elif u.role == "MANAGER" and manager_role:
                u.role_id = manager_role.role_id
                users_migrated += 1
            elif u.role == "OPERATOR" and operator_role:
                u.role_id = operator_role.role_id
                users_migrated += 1

    db.commit()  # the whole seed is one transaction: a failure anywhere leaves nothing half-linked

    return {
        "permissions_catalog_total": len(PERMISSIONS_CATALOG),
        "permissions_added": perms_added,
        "roles_added": roles_added,
        "role_permissions_linked": role_perms_linked,
        "users_migrated": users_migrated,
    }
