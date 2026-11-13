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

/// Complete canonical dataset containing 6 phases and 25 operational steps with full bilingual support.
const List<PipelinePhaseItem> kDefaultCanonicalPipelinePhases = [
  PipelinePhaseItem(
    phaseId: 1,
    title: 'المرحلة 1: التخطيط والدراسات المسبقة',
    titleEn: '1. Pre-Planning & Studies',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_01',
        title: 'دراسات ومفاضلة نولون الشحن',
        titleEn: 'Freight Studies',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_02',
        title: 'الدراسات والاستشارات الجمركية',
        titleEn: 'Customs Studies',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_03',
        title: 'متطلبات واشتراطات الاستيراد للشحنة',
        titleEn: 'Import Regulatory Requirements',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 2,
    title: 'المرحلة 2: بداية الشحنة والتسجيل المسبق',
    titleEn: '2. Shipment Initiation',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_04',
        title: 'اعتمادات الميزانية وسداد الموردين',
        titleEn: 'Finance Approvals & Budget',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_05',
        title: 'الرقم التعريفي المبدئي للشحنة ACID',
        titleEn: 'ACID Operations',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 3,
    title: 'المرحلة 3: حجز الشحن والتدقيق المستندي المبدئي',
    titleEn: '3. Booking & Doc Prep',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_06',
        title: 'حجز النولون وتأكيد الخط الملاحي',
        titleEn: 'Freight Booking',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_07',
        title: 'تخصيص وتوزيع الحاويات والبضائع',
        titleEn: 'Container Allocation',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_08_PO',
        title: 'مطابقة الفاتورة وقائمة التعبئة مع أمر الشراء',
        titleEn: 'PO & Packing Reconciliation',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_08_BL',
        title: 'مراجعة واعتماد مسودة بوليصة الشحن',
        titleEn: 'Draft B/L Review & Approval',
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
        title: 'مسودة شهادة المنشأ و EUR.1',
        titleEn: 'Draft COO & EUR.1 Review',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_08_COC',
        title: 'شهادات الفحص والتفتيش والمطابقة',
        titleEn: 'Draft Inspection Review',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_09',
        title: 'الاعتماد النهائي للمستندات الجمركية وتعديلات المورد',
        titleEn: 'Docs Customs Approval',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 4,
    title: 'المرحلة 4: التوثيق الرقمي والاعتماد البنكي',
    titleEn: '4. Digital & Banking',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_10',
        title: 'رفع ومتابعة مستندات CargoX',
        titleEn: 'CargoX Follow-up / Upload',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_11',
        title: 'تحصيل واستلام أصول المستندات',
        titleEn: 'Originals Collection',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_12',
        title: 'استخراج واعتماد نموذج 4 البنكي',
        titleEn: 'Bank Form 4',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 5,
    title: 'المرحلة 5: الميناء والتخليص الجمركي',
    titleEn: '5. Port & Clearance',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_13',
        title: 'قيد ومطابقة إقرار 46 ك.م',
        titleEn: 'Customs Declaration 46',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_14',
        title: 'متابعة الكشف والتثمين',
        titleEn: 'Clearance Follow-up',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_15',
        title: 'سحب العينات / محاضر العجز',
        titleEn: 'Drawing Samples / Shortage',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_16',
        title: 'محاضر المعاينة والأضرار',
        titleEn: 'Cargo Discrepancy / Damage',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_17',
        title: 'الحساب والسداد الجمركي النهائي',
        titleEn: 'Final Customs Calculation',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_18',
        title: 'إدارة الغرامات وفترات السماح',
        titleEn: 'Demurrage & Detention',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
    ],
  ),
  PipelinePhaseItem(
    phaseId: 6,
    title: 'المرحلة 6: الاستلام المخزني والتسوية المالية',
    titleEn: '6. Inbound & Closure',
    headerColor: AppTheme.charcoal,
    steps: [
      PipelineStepItem(
        code: 'STEP_19',
        title: 'إذن الإضافة والاستلام المخزني',
        titleEn: 'Warehouse Receiving GRN',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_20',
        title: 'تسوية التكلفة الاستيرادية الشاملة',
        titleEn: 'Landed Cost Settlement',
        fileCount: 0,
        status: StepHealthStatus.normal,
      ),
      PipelineStepItem(
        code: 'STEP_21',
        title: 'الإغلاق النهائي للملف الاستيرادي',
        titleEn: 'Import File Final Closure',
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
