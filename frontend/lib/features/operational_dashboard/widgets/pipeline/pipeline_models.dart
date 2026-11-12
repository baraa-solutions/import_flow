import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';

/// Health status indicators for operational steps in the pipeline track.
enum StepHealthStatus {
  normal, // طبيعي (green)
  approaching, // يقترب الموعد (orange)
  delayed, // متأخر / متجاوز الحد (red)
}

/// Representation of a single operational step within a lifecycle phase.
class PipelineStepItem {
  final String code;
  final String title;
  final String? titleEn;
  final int fileCount;
  final StepHealthStatus status;
  final String? description;
  final String? descriptionEn;

  const PipelineStepItem({
    required this.code,
    required this.title,
    this.titleEn,
    this.fileCount = 0,
    this.status = StepHealthStatus.normal,
    this.description,
    this.descriptionEn,
  });

  String localizedTitle(bool isArabic) => (isArabic ? title : titleEn) ?? title;

  bool get hasFiles => fileCount > 0;
}

/// Representation of a canonical operational phase (Phases 1 to 9).
class PipelinePhaseItem {
  final int phaseId;
  final String title;
  final String? titleEn;
  final Color headerColor;
  final List<PipelineStepItem> steps;

  const PipelinePhaseItem({
    required this.phaseId,
    required this.title,
    this.titleEn,
    required this.headerColor,
    required this.steps,
  });

  String localizedTitle(bool isArabic) => (isArabic ? title : titleEn) ?? title;

  int get totalFiles => steps.fold<int>(0, (sum, step) => sum + step.fileCount);
  int get activeStepsCount => steps.where((s) => s.hasFiles).length;
  int get inactiveStepsCount => steps.where((s) => !s.hasFiles).length;
  List<PipelineStepItem> get activeSteps => steps.where((s) => s.hasFiles).toList(growable: false);
  List<PipelineStepItem> get inactiveSteps => steps.where((s) => !s.hasFiles).toList(growable: false);
}

/// Categorical types for out-of-track exceptions (Column 10).
enum ExceptionCategoryType {
  demurrageExceeded, // أرضيات تجاوزت الحد
  acidExpiredOrMissing, // ACID منتهٍ أو غائب
  heldShipments, // شحنات موقوفة
  openClaims, // مطالبات مفتوحة
  openGateClosure, // بوابة إغلاق مفتوحة
}

/// Representation of a single exception item in the 10th column.
class PipelineExceptionItem {
  final ExceptionCategoryType category;
  final String title;
  final String? titleEn;
  final int count;
  final String subtitle;
  final String? subtitleEn;
  final IconData icon;

  const PipelineExceptionItem({
    required this.category,
    required this.title,
    this.titleEn,
    required this.count,
    required this.subtitle,
    this.subtitleEn,
    required this.icon,
  });

  String localizedTitle(bool isArabic) => (isArabic ? title : titleEn) ?? title;
  String localizedSubtitle(bool isArabic) => (isArabic ? subtitle : subtitleEn) ?? subtitle;
}

/// Complete canonical dataset containing 9 phases and 37 operational steps with full bilingual support.
const List<PipelinePhaseItem> kDefaultCanonicalPipelinePhases = [
  PipelinePhaseItem(
    phaseId: 1,
    title: 'المرحلة 1: التخطيط ودراسة الشحن',
    titleEn: 'Phase 1: Planning & Studies',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_01',
        title: 'دراسة النولون والجدول الزمني',
        titleEn: 'Freight Studies & Timeline',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_02',
        title: 'الاستشارات الجمركية',
        titleEn: 'Customs Consultation',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_03',
        title: 'اشتراطات الاستيراد',
        titleEn: 'Import Requirements',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_01_INS',
        title: 'تأمين البضائع والوثائق المبدئية',
        titleEn: 'Cargo Insurance & Preliminary Docs',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 2,
    title: 'المرحلة 2: الحجز المالي والتعاقد',
    titleEn: 'Phase 2: Budget & Contracting',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_04',
        title: 'اعتماد الميزانية وصرف الدفعة',
        titleEn: 'Budget Approval & Down Payment',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_04_LC',
        title: 'التمويل التجاري والاعتمادات المستندية',
        titleEn: 'Trade Finance & LC',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_04_PO',
        title: 'إصدار وتأكيد أمر الشراء والتعاقد',
        titleEn: 'PO Issuance & Supplier Contract',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 3,
    title: 'المرحلة 3: التسجيل المسبق والتصاريح',
    titleEn: 'Phase 3: Pre-Registration & Permits',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_05',
        title: 'إصدار الرقم المسبق نافذة',
        titleEn: 'Nafeza ACID Number Issuance',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_05_REG',
        title: 'الموافقات الرقابية والتصاريح المسبقة',
        titleEn: 'Regulatory Approvals & Pre-Permits',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 4,
    title: 'المرحلة 4: حجز الشحن والخط الملاحي',
    titleEn: 'Phase 4: Freight Booking & Carrier',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_06',
        title: 'تأكيد الحجز الملاحي والنولون',
        titleEn: 'Carrier Booking Confirmation',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_06_SPLIT',
        title: 'إدارة الشحنات المقسمة والجزئية',
        titleEn: 'Split & Partial Shipment Control',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_06_EQUIP',
        title: 'تجهيز الحاويات وفحص الحجز',
        titleEn: 'Container Preparation & Inspection',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 5,
    title: 'المرحلة 5: التتبع والعمليات الحية',
    titleEn: 'Phase 5: Live Tracking & Operations',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_07',
        title: 'تتبع الشحن والإبحار الحي',
        titleEn: 'Live Vessel Tracking & Sailing',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_07_RADAR',
        title: 'رادار السفن وتتبع الملاحة الحية',
        titleEn: 'Vessel Radar & Navigation Telemetry',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_07_PORT',
        title: 'تتبع محطات الترانزيت والوصول',
        titleEn: 'Transshipment Hubs & ETA Tracking',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 6,
    title: 'المرحلة 6: مراجعة المستندات الواردة',
    titleEn: 'Phase 6: Inbound Document Review',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_08_PO',
        title: 'مطابقة الفاتورة وقائمة التعبئة',
        titleEn: 'PO & Packing List Reconciliation',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_08_BL',
        title: 'مراجعة مسودة بوليصة الشحن',
        titleEn: 'Draft Bill of Lading (B/L) Review',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_08_MATCH',
        title: 'المطابقة الذكية بين الفاتورة والبوليصة',
        titleEn: 'Smart Invoice vs B/L Match',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_08_COO',
        title: 'مسودة شهادة المنشأ والاتفاقيات',
        titleEn: 'Draft COO & Trade Agreements',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_08_COC',
        title: 'شهادات الفحص والمطابقة النوعية',
        titleEn: 'COC & Inspection Review',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_09',
        title: 'مركز اعتماد المستندات وتعديلات المورد',
        titleEn: 'Customs Docs Approval Hub',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 7,
    title: 'المرحلة 7: التوثيق والاعتماد البنكي',
    titleEn: 'Phase 7: Digital Filing & Bank Approval',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_10',
        title: 'رفع التوثيق الإلكتروني كارجو إكس',
        titleEn: 'CargoX Digital Filing',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_11',
        title: 'استلام وتدقيق أصول المستندات',
        titleEn: 'Original Document Audit',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_12',
        title: 'استخراج واعتماد نموذج 4 البنكي',
        titleEn: 'Bank Form 4 Issuance & Approval',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_12_LETTERS',
        title: 'الخطابات والمراسلات الرسمية والبنكية',
        titleEn: 'Official & Bank Correspondence',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 8,
    title: 'المرحلة 8: الميناء والتخليص الجمركي',
    titleEn: 'Phase 8: Port & Customs Clearance',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_13',
        title: 'قيد إقرار 46 ك.م جمركي',
        titleEn: 'Form 46 KM Customs Declaration',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_14',
        title: 'الكشف والمعاينة والتثمين',
        titleEn: 'Inspection & Valuation',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_15',
        title: 'سحب العينات للجهات الرقابية',
        titleEn: 'Regulatory Sample Drawing',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_16',
        title: 'تحرير محضر المعاينة الجمركية',
        titleEn: 'Customs Inspection Report',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_17',
        title: 'سداد الضرائب والرسوم الجمركية',
        titleEn: 'Customs Duties & Tax Payment',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_18',
        title: 'تسوية الأرضيات وفترات السماح',
        titleEn: 'Demurrage & Detention Settlement',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_18_REGIMES',
        title: 'النظم الجمركية والإفراج المؤقت',
        titleEn: 'Special Regimes & Temporary Release',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 9,
    title: 'المرحلة 9: الاستلام والتسوية والإغلاق',
    titleEn: 'Phase 9: Inbound, Settlement & Closure',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_19',
        title: 'إذن التسليم وتكليف النقل',
        titleEn: 'Delivery Order & Inland Haulage',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_20',
        title: 'الاستلام المخزني وإذن الإضافة',
        titleEn: 'Warehouse Receiving & GRN',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_21_INV',
        title: 'فواتير ومطالبات الخدمات اللوجستية',
        titleEn: 'Logistics Service Invoices',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_21_COST',
        title: 'تسوية التكلفة الاستيرادية الشاملة',
        titleEn: 'Landed Cost Final Settlement',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_21_CLOSE',
        title: 'الإغلاق النهائي للملف الاستيرادي',
        titleEn: 'Final File Closure & Archival',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
];

/// Canonical exception categories with default counts (all 0 in pristine state).
const List<PipelineExceptionItem> kDefaultCanonicalPipelineExceptions = [
  PipelineExceptionItem(
    category: ExceptionCategoryType.demurrageExceeded,
    title: 'أرضيات تجاوزت الحد',
    titleEn: 'Demurrage Exceeded',
    count: 0,
    subtitle: 'حاويات تجاوزت فترة السماح بالميناء',
    subtitleEn: 'Containers past free demurrage period',
    icon: Icons.hourglass_bottom_rounded,
  ),
  PipelineExceptionItem(
    category: ExceptionCategoryType.acidExpiredOrMissing,
    title: 'ACID منتهٍ أو غائب',
    titleEn: 'ACID Expired or Missing',
    count: 0,
    subtitle: 'شحنة بلا رقم مسبق نافذة ساري',
    subtitleEn: 'Shipments without valid ACID number',
    icon: Icons.warning_amber_rounded,
  ),
  PipelineExceptionItem(
    category: ExceptionCategoryType.heldShipments,
    title: 'شحنات موقوفة',
    titleEn: 'Held Shipments',
    count: 0,
    subtitle: 'موقوفة بقرار جهات رقابية أو أمنية',
    subtitleEn: 'Held by customs or regulatory authority',
    icon: Icons.pan_tool_rounded,
  ),
  PipelineExceptionItem(
    category: ExceptionCategoryType.openClaims,
    title: 'مطالبات مفتوحة',
    titleEn: 'Open Claims',
    count: 0,
    subtitle: 'مطالبات تأمينية وخصومات لم تُسوَّ',
    subtitleEn: 'Pending insurance & carrier claims',
    icon: Icons.assignment_late_outlined,
  ),
  PipelineExceptionItem(
    category: ExceptionCategoryType.openGateClosure,
    title: 'بوابة إغلاق مفتوحة',
    titleEn: 'Pending Gate Closure',
    count: 0,
    subtitle: 'شحنات مستلمة لم يُغلق ملفها مالياً',
    subtitleEn: 'Received shipments pending financial close',
    icon: Icons.door_sliding_outlined,
  ),
];
