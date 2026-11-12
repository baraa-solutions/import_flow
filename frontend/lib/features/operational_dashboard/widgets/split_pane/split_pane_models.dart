import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';

/// 🎯 Data model representing an urgent operational action row in Zone 4.
class UrgentActionItem {
  final String fileNumber;
  final String vendorName;
  final String phaseStep;
  final String criticalCounter;
  final bool isOverdue;
  final String actionRequired;
  final AppButtonVariant actionVariant;
  final AppSeverity severity;

  const UrgentActionItem({
    required this.fileNumber,
    required this.vendorName,
    required this.phaseStep,
    required this.criticalCounter,
    this.isOverdue = false,
    required this.actionRequired,
    this.actionVariant = AppButtonVariant.outline,
    this.severity = AppSeverity.info,
  });

  UrgentActionItem copyWith({
    String? fileNumber,
    String? vendorName,
    String? phaseStep,
    String? criticalCounter,
    bool? isOverdue,
    String? actionRequired,
    AppButtonVariant? actionVariant,
    AppSeverity? severity,
  }) {
    return UrgentActionItem(
      fileNumber: fileNumber ?? this.fileNumber,
      vendorName: vendorName ?? this.vendorName,
      phaseStep: phaseStep ?? this.phaseStep,
      criticalCounter: criticalCounter ?? this.criticalCounter,
      isOverdue: isOverdue ?? this.isOverdue,
      actionRequired: actionRequired ?? this.actionRequired,
      actionVariant: actionVariant ?? this.actionVariant,
      severity: severity ?? this.severity,
    );
  }
}

/// 📋 Data model representing the focused shipment dossier card in Zone 4.
class FocusedShipmentDossier {
  final String fileNumber;
  final String stageLabel;
  final String vendor;
  final String poNumber;
  final String portOfLoading;
  final String portOfDischarge;
  final String partialShipmentText;
  final List<String> documentBadges;
  final int freeDaysConsumed;
  final int freeDaysTotal;
  final String acidValidity;
  final String sla46Text;
  final String nextPhase;
  final List<Map<String, dynamic>> gateConditions;
  final String financialImpactNote;
  final String primaryActionLabel;
  final String phaseNavigationLabel;

  const FocusedShipmentDossier({
    required this.fileNumber,
    required this.stageLabel,
    required this.vendor,
    required this.poNumber,
    required this.portOfLoading,
    required this.portOfDischarge,
    required this.partialShipmentText,
    this.documentBadges = const ['PO', 'B/L', 'نموذج 4'],
    required this.freeDaysConsumed,
    required this.freeDaysTotal,
    required this.acidValidity,
    required this.sla46Text,
    required this.nextPhase,
    required this.gateConditions,
    required this.financialImpactNote,
    required this.primaryActionLabel,
    this.phaseNavigationLabel = 'الانتقال إلى شاشة المرحلة 8 ←',
  });

  FocusedShipmentDossier copyWith({
    String? fileNumber,
    String? stageLabel,
    String? vendor,
    String? poNumber,
    String? portOfLoading,
    String? portOfDischarge,
    String? partialShipmentText,
    List<String>? documentBadges,
    int? freeDaysConsumed,
    int? freeDaysTotal,
    String? acidValidity,
    String? sla46Text,
    String? nextPhase,
    List<Map<String, dynamic>>? gateConditions,
    String? financialImpactNote,
    String? primaryActionLabel,
    String? phaseNavigationLabel,
  }) {
    return FocusedShipmentDossier(
      fileNumber: fileNumber ?? this.fileNumber,
      stageLabel: stageLabel ?? this.stageLabel,
      vendor: vendor ?? this.vendor,
      poNumber: poNumber ?? this.poNumber,
      portOfLoading: portOfLoading ?? this.portOfLoading,
      portOfDischarge: portOfDischarge ?? this.portOfDischarge,
      partialShipmentText: partialShipmentText ?? this.partialShipmentText,
      documentBadges: documentBadges ?? this.documentBadges,
      freeDaysConsumed: freeDaysConsumed ?? this.freeDaysConsumed,
      freeDaysTotal: freeDaysTotal ?? this.freeDaysTotal,
      acidValidity: acidValidity ?? this.acidValidity,
      sla46Text: sla46Text ?? this.sla46Text,
      nextPhase: nextPhase ?? this.nextPhase,
      gateConditions: gateConditions ?? this.gateConditions,
      financialImpactNote: financialImpactNote ?? this.financialImpactNote,
      primaryActionLabel: primaryActionLabel ?? this.primaryActionLabel,
      phaseNavigationLabel: phaseNavigationLabel ?? this.phaseNavigationLabel,
    );
  }
}

/// 📦 Mock initial list matching the blueprint in artifact media_1794321884501_ea4d6c07.jpg
const List<UrgentActionItem> mockUrgentActions = [
  UrgentActionItem(
    fileNumber: 'IMP-2026-089',
    vendorName: 'Steelcase',
    phaseStep: 'م8 • غرامات الأرضيات',
    criticalCounter: 'أرضيات: باقي يومان',
    isOverdue: false,
    actionRequired: 'سداد بيان 46 ك.م',
    actionVariant: AppButtonVariant.primary,
    severity: AppSeverity.warning,
  ),
  UrgentActionItem(
    fileNumber: 'IMP-2026-081',
    vendorName: 'Kinnarps',
    phaseStep: 'م8 • غرامات الأرضيات',
    criticalCounter: 'أرضيات: 21 يوماً (تجاوز)',
    isOverdue: true,
    actionRequired: 'التفاوض مع الخط الملاحي',
    actionVariant: AppButtonVariant.outline,
    severity: AppSeverity.danger,
  ),
  UrgentActionItem(
    fileNumber: 'IMP-2026-074',
    vendorName: 'Vitra',
    phaseStep: 'م3 • ACID',
    criticalCounter: 'ينتهي خلال 6 أيام',
    isOverdue: false,
    actionRequired: 'تجديد ACID',
    actionVariant: AppButtonVariant.outline,
    severity: AppSeverity.danger,
  ),
  UrgentActionItem(
    fileNumber: 'IMP-2026-092',
    vendorName: 'Haworth',
    phaseStep: 'م6 • مسودة B/L',
    criticalCounter: 'SLA: متبقي 18 ساعة',
    isOverdue: false,
    actionRequired: 'مراجعة مسودة B/L',
    actionVariant: AppButtonVariant.outline,
    severity: AppSeverity.warning,
  ),
  UrgentActionItem(
    fileNumber: 'IMP-2026-079',
    vendorName: 'Steelcase',
    phaseStep: 'م5 • استثناءات الشحن',
    criticalCounter: 'ETA متأخر 3 أيام',
    isOverdue: false,
    actionRequired: 'تحديث ETA وإخطار المستودع',
    actionVariant: AppButtonVariant.outline,
    severity: AppSeverity.warning,
  ),
  UrgentActionItem(
    fileNumber: 'IMP-2026-066',
    vendorName: 'Kinnarps',
    phaseStep: 'م9 • الإغلاق',
    criticalCounter: 'بوابة التدقيق: 2 ناقصة',
    isOverdue: false,
    actionRequired: 'استكمال النقص',
    actionVariant: AppButtonVariant.outline,
    severity: AppSeverity.info,
  ),
];

/// 🗂️ Default Dossier for 'IMP-2026-089' matching the blueprint specification.
const FocusedShipmentDossier defaultMockDossier = FocusedShipmentDossier(
  fileNumber: 'IMP-2026-089',
  stageLabel: 'المرحلة 8 • غرامات الأرضيات',
  vendor: 'Steelcase',
  poNumber: 'PO-4471',
  portOfLoading: 'مرسيليا',
  portOfDischarge: 'الإسكندرية',
  partialShipmentText: 'شحنة جزئية: متبقي 1 من 3',
  documentBadges: ['PO', 'B/L', 'نموذج 4'],
  freeDaysConsumed: 12,
  freeDaysTotal: 14,
  acidValidity: 'صالح • 28 يوماً',
  sla46Text: 'متبقي 6 ساعات',
  nextPhase: 'المرحلة 9 - النقل والاستلام المخزني (مستودع 6 أكتوبر)',
  gateConditions: [
    {'label': 'مسودة بيان 46 ك.م جاهزة', 'checked': true},
    {'label': 'سداد الرسوم والضرائب', 'checked': false},
    {'label': 'شهادة الإفراج', 'checked': false},
  ],
  financialImpactNote:
      'اعتماد البيان يجدد الرسوم الفعلية ويغذي محرك التكلفة الشاملة (Landed Cost).',
  primaryActionLabel: 'سداد رسوم بيان 46 ك.م',
  phaseNavigationLabel: 'الانتقال إلى شاشة المرحلة 8 ←',
);

/// 🗄️ Full Mock Dossiers Directory for all 6 urgent items.
final Map<String, FocusedShipmentDossier> mockDossiersMap = {
  'IMP-2026-089': defaultMockDossier,
  'IMP-2026-081': const FocusedShipmentDossier(
    fileNumber: 'IMP-2026-081',
    stageLabel: 'المرحلة 8 • غرامات الأرضيات',
    vendor: 'Kinnarps',
    poNumber: 'PO-4390',
    portOfLoading: 'هامبورغ',
    portOfDischarge: 'دمياط',
    partialShipmentText: 'شحنة مكتملة: 2 من 2',
    documentBadges: ['PO', 'B/L', 'شهادة منشأ'],
    freeDaysConsumed: 35,
    freeDaysTotal: 14,
    acidValidity: 'صالح • 15 يوماً',
    sla46Text: 'متجاوز 72 ساعة',
    nextPhase: 'المرحلة 9 - النقل والاستلام المخزني (مستودع السادات)',
    gateConditions: [
      {'label': 'مسودة بيان 46 ك.م جاهزة', 'checked': true},
      {'label': 'تسوية غرامات الخط الملاحي', 'checked': false},
      {'label': 'سداد الرسوم الجمركية', 'checked': false},
    ],
    financialImpactNote:
        'التفاوض على الإعفاء الجزئي يخفض التكلفة الفعلية للأرضيات بنسبة تصل إلى 40%.',
    primaryActionLabel: 'التفاوض مع الخط الملاحي',
    phaseNavigationLabel: 'الانتقال إلى شاشة المرحلة 8 ←',
  ),
  'IMP-2026-074': const FocusedShipmentDossier(
    fileNumber: 'IMP-2026-074',
    stageLabel: 'المرحلة 3 • التسجيل المسبق ACID',
    vendor: 'Vitra',
    poNumber: 'PO-4482',
    portOfLoading: 'روتردام',
    portOfDischarge: 'الدخيلة',
    partialShipmentText: 'شحنة عادية',
    documentBadges: ['PO', 'فاتورة أولية'],
    freeDaysConsumed: 0,
    freeDaysTotal: 14,
    acidValidity: 'ينتهي خلال 6 أيام',
    sla46Text: 'لم يصدر بعد',
    nextPhase: 'المرحلة 4 - حجز الشحن والنولون',
    gateConditions: [
      {'label': 'طلب تمديد ACID عبر نافذة', 'checked': false},
      {'label': 'موافقة الهيئة العامة للرقابة', 'checked': false},
      {'label': 'تحديث بوليصة الشحن', 'checked': false},
    ],
    financialImpactNote:
        'تجديد ACID يمنع حظر الشحنة في ميناء الشحن وتفادي غرامات الشحن العكسي.',
    primaryActionLabel: 'تجديد ACID',
    phaseNavigationLabel: 'الانتقال إلى شاشة المرحلة 3 ←',
  ),
  'IMP-2026-092': const FocusedShipmentDossier(
    fileNumber: 'IMP-2026-092',
    stageLabel: 'المرحلة 6 • مراجعة وتدقيق المستندات',
    vendor: 'Haworth',
    poNumber: 'PO-4510',
    portOfLoading: 'شنغهاي',
    portOfDischarge: 'السخنة',
    partialShipmentText: 'شحنة بحرية: 40ft HQ',
    documentBadges: ['PO', 'مسودة B/L'],
    freeDaysConsumed: 0,
    freeDaysTotal: 21,
    acidValidity: 'صالح • 45 يوماً',
    sla46Text: 'متبقي 18 ساعة',
    nextPhase: 'المرحلة 7 - التوثيق الرقمي والبنكي CargoX',
    gateConditions: [
      {'label': 'تطابق بيانات B/L مع الفاتورة', 'checked': true},
      {'label': 'اعتماد المستخلص الجمركي', 'checked': false},
      {'label': 'رفع المسودة إلى CargoX', 'checked': false},
    ],
    financialImpactNote:
        'المراجعة الاستباقية للـ B/L تضمن عدم وجود أخطاء وتفادي رسوم تعديل المنافستو.',
    primaryActionLabel: 'مراجعة مسودة B/L',
    phaseNavigationLabel: 'الانتقال إلى شاشة المرحلة 6 ←',
  ),
  'IMP-2026-079': const FocusedShipmentDossier(
    fileNumber: 'IMP-2026-079',
    stageLabel: 'المرحلة 5 • التتبع الميداني والاستثناءات',
    vendor: 'Steelcase',
    poNumber: 'PO-4399',
    portOfLoading: 'أنتويرب',
    portOfDischarge: 'الإسكندرية',
    partialShipmentText: 'حاويتان 20ft',
    documentBadges: ['PO', 'B/L', 'تتبع AIS'],
    freeDaysConsumed: 0,
    freeDaysTotal: 14,
    acidValidity: 'صالح • 32 يوماً',
    sla46Text: 'غير منطبق حالياً',
    nextPhase: 'المرحلة 8 - الميناء والتخليص الجمركي',
    gateConditions: [
      {'label': 'تعديل موعد الوصول المتوقع ETA', 'checked': true},
      {'label': 'إخطار المستودع بالجدول الجديد', 'checked': false},
      {'label': 'إعادة جدولة الشاحنات البرية', 'checked': false},
    ],
    financialImpactNote:
        'إخطار المستودع المبكر يلغي تكاليف انتظار الشاحنات ورسوم التخزين الإضافية.',
    primaryActionLabel: 'تحديث ETA وإخطار المستودع',
    phaseNavigationLabel: 'الانتقال إلى شاشة المرحلة 5 ←',
  ),
  'IMP-2026-066': const FocusedShipmentDossier(
    fileNumber: 'IMP-2026-066',
    stageLabel: 'المرحلة 9 • الاستلام والتسوية والإغلاق',
    vendor: 'Kinnarps',
    poNumber: 'PO-4288',
    portOfLoading: 'غوتنبرغ',
    portOfDischarge: 'الإسكندرية',
    partialShipmentText: 'شحنة كاملة مفرغة',
    documentBadges: ['GRN', 'إذن إفراج', 'فاتورة مخلص'],
    freeDaysConsumed: 14,
    freeDaysTotal: 14,
    acidValidity: 'منتهي (تم الإفراج)',
    sla46Text: 'مكتمل',
    nextPhase: 'إغلاق الملف المالي والأرشيف',
    gateConditions: [
      {'label': 'مطابقة محضر الفحص الفني', 'checked': true},
      {'label': 'استلام أصل إيصال تفريغ الحاويات', 'checked': false},
      {'label': 'استرداد تأمين الحاويات', 'checked': false},
    ],
    financialImpactNote:
        'استكمال المستندات الناقصة يتيح استرداد تأمين الحاويات البالغ 35,000 ج.م لدى التوكيل.',
    primaryActionLabel: 'استكمال النقص',
    phaseNavigationLabel: 'الانتقال إلى شاشة المرحلة 9 ←',
  ),
};

/// 🔍 Retrieve a focused shipment dossier by file number with safe fallback.
FocusedShipmentDossier getDossierForFile(String fileNumber) {
  return mockDossiersMap[fileNumber] ??
      defaultMockDossier.copyWith(fileNumber: fileNumber);
}
