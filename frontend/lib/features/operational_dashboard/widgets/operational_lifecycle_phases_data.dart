import '../../../../core/theme/app_theme.dart';

/// Static definition of the 9 canonical operational lifecycle phases and their 25 sub-steps.
/// Matches backend `PHASES_DEFINITION` in `modules.lifecycle_board.lifecycle_kanban_service`.
const List<Map<String, dynamic>> kLifecyclePhases = [
  {
    'phase_id': 1,
    'name_ar': 'المرحلة 1: التخطيط ودراسة الشحن',
    'name_en': 'Phase 1: Planning & Studies',
    'color': AppTheme.cobalt,
    'steps': [
      {'code': 'STEP_01', 'name_ar': 'دراسات ومفاضلة النولون', 'name_en': 'Freight Studies'},
      {'code': 'STEP_02', 'name_ar': 'الدراسات والاستشارات الجمركية', 'name_en': 'Customs Studies'},
      {'code': 'STEP_03', 'name_ar': 'اشتراطات ومتطلبات الاستيراد', 'name_en': 'Import Requirements'},
    ],
  },
  {
    'phase_id': 2,
    'name_ar': 'المرحلة 2: الحجز المالي والتعاقد',
    'name_en': 'Phase 2: Budget & Financial Lock',
    'color': AppTheme.emerald,
    'steps': [
      {'code': 'STEP_04', 'name_ar': 'اعتماد الميزانية وصرف الدفعة', 'name_en': 'Budget Approval'},
    ],
  },
  {
    'phase_id': 3,
    'name_ar': 'المرحلة 3: التسجيل المسبق والتصاريح',
    'name_en': 'Phase 3: Pre-Shipment Registration',
    'color': AppTheme.sorourDeepBlue,
    'steps': [
      {'code': 'STEP_05', 'name_ar': 'إصدار رقم التسجيل المسبق نافذة', 'name_en': 'Nafeza ACID Issue'},
    ],
  },
  {
    'phase_id': 4,
    'name_ar': 'المرحلة 4: حجز الشحن وتأكيد الخط الملاحي',
    'name_en': 'Phase 4: Freight Booking',
    'color': AppTheme.wcagOrange,
    'steps': [
      {'code': 'STEP_06', 'name_ar': 'تأكيد الحجز الملاحي', 'name_en': 'Freight Booking'},
    ],
  },
  {
    'phase_id': 5,
    'name_ar': 'المرحلة 5: التتبع الميداني والعمليات الحية',
    'name_en': 'Phase 5: Active Tracking & Field Operations',
    'color': AppTheme.sorourSky,
    'steps': [
      {'code': 'STEP_07', 'name_ar': 'تخصيص وتوزيع الحاويات وتتبع الشحن الحي', 'name_en': 'Cargo Shipping & In-Transit Tracking'},
    ],
  },
  {
    'phase_id': 6,
    'name_ar': 'المرحلة 6: مراجعة وتدقيق المستندات الواردة',
    'name_en': 'Phase 6: Document Review Hub',
    'color': AppTheme.orange,
    'steps': [
      {'code': 'STEP_08_PO', 'name_ar': 'مطابقة الفاتورة وقائمة التعبئة مع أمر الشراء', 'name_en': 'PO & Packing Reconciliation'},
      {'code': 'STEP_08_BL', 'name_ar': 'مراجعة مسودة بوليصة الشحن (B/L)', 'name_en': 'Draft B/L Review & Approval'},
      {'code': 'STEP_08_MATCH', 'name_ar': 'المطابقة الذكية بين الفاتورة والبوليصة', 'name_en': 'Smart Invoice vs B/L Match'},
      {'code': 'STEP_08_COO', 'name_ar': 'مسودة شهادة المنشأ و EUR.1', 'name_en': 'Draft COO & EUR.1 Review'},
      {'code': 'STEP_08_COC', 'name_ar': 'شهادات الفحص والتفتيش والمطابقة (COC)', 'name_en': 'Inspection Review & COC'},
      {'code': 'STEP_09', 'name_ar': 'مركز اعتماد المستندات وتعديلات المورد', 'name_en': 'Docs Customs Approval Hub'},
    ],
  },
  {
    'phase_id': 7,
    'name_ar': 'المرحلة 7: التوثيق الرقمي والاعتماد البنكي',
    'name_en': 'Phase 7: Digital & Banking Finalization',
    'color': AppTheme.crimson,
    'steps': [
      {'code': 'STEP_10', 'name_ar': 'رفع التوثيق الإلكتروني للشاحن', 'name_en': 'CargoX Upload'},
      {'code': 'STEP_11', 'name_ar': 'استلام وتدقيق أصول المستندات', 'name_en': 'Original Docs'},
      {'code': 'STEP_12', 'name_ar': 'استخراج نموذج 4 البنكي', 'name_en': 'Bank Form 4'},
    ],
  },
  {
    'phase_id': 8,
    'name_ar': 'المرحلة 8: الميناء والتخليص الجمركي',
    'name_en': 'Phase 8: Port Operations & Customs Clearance',
    'color': AppTheme.transitPurple,
    'steps': [
      {'code': 'STEP_13', 'name_ar': 'قيد إقرار 46 ك.م جمركي', 'name_en': 'Form 46 KM'},
      {'code': 'STEP_14', 'name_ar': 'الكشف والمعاينة والتثمين', 'name_en': 'Inspection & Valuation'},
      {'code': 'STEP_15', 'name_ar': 'سحب العينات للجهات الرقابية', 'name_en': 'Sample Drawing'},
      {'code': 'STEP_16', 'name_ar': 'تحرير محضر المعاينة الجمركية', 'name_en': 'Inspection Report'},
      {'code': 'STEP_17', 'name_ar': 'سداد الضرائب والرسوم الجمركية', 'name_en': 'Duty Payment'},
      {'code': 'STEP_18', 'name_ar': 'تسوية الأرضيات والحراسات', 'name_en': 'Demurrage & Guard'},
    ],
  },
  {
    'phase_id': 9,
    'name_ar': 'المرحلة 9: الاستلام المخزني والتسوية المالية والإغلاق',
    'name_en': 'Phase 9: Inbound Logistics & File Closure',
    'color': AppTheme.wcagEmerald,
    'steps': [
      {'code': 'STEP_19', 'name_ar': 'إذن الاستلام وتكليف النقل', 'name_en': 'Delivery Order & Haulage'},
      {'code': 'STEP_20', 'name_ar': 'الاستلام المخزني وإذن الإضافة GRN', 'name_en': 'Warehouse GRN'},
      {'code': 'STEP_21', 'name_ar': 'تسوية وحصر فواتير الخدمات والإغلاق', 'name_en': 'Invoices Settlement & Closure'},
    ],
  },
];
