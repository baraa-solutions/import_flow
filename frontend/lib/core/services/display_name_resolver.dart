import '../../features/import_files/models/import_file_model.dart';
import 'task_display_resolver.dart';

/// Single Central Service for Resolving Internal Codes to Human-Readable Names (Task D)
///
/// Used across:
/// 1. Screen UI (Dashboard cards, tables, escalation center, TO-DO lists, daily logs)
/// 2. Linked Outputs (TSV, CSV/Excel, Vector A4 PDF, Dossier clipboard export)
class DisplayNameResolver {
  // ── 1. Step / Operation Definitions ────────────────────────────────────────

  static const Map<String, Map<String, String>> _stepMap = {
    'STEP_01': {'ar': 'دراسات ومفاضلة النولون', 'en': 'Freight Studies'},
    'STEP_02': {'ar': 'الدراسات والاستشارات الجمركية', 'en': 'Customs Studies'},
    'STEP_03': {'ar': 'اشتراطات ومتطلبات الاستيراد', 'en': 'Import Requirements'},
    'STEP_04': {'ar': 'اعتماد الميزانية وصرف الدفعة', 'en': 'Budget Approval'},
    'STEP_05': {'ar': 'إصدار رقم التسجيل المسبق نافذة', 'en': 'Nafeza ACID Issue'},
    'STEP_06': {'ar': 'تأكيد الحجز الملاحي', 'en': 'Booking Confirmation'},
    'STEP_07': {'ar': 'شحن البضائع وتتبع الإبحار الحي', 'en': 'Cargo Shipping & In-Transit Tracking'},
    'STEP_08': {'ar': 'مراجعة مسودات المستندات', 'en': 'Draft Review'},
    'STEP_08_PO': {'ar': 'مطابقة الفاتورة وقائمة التعبئة', 'en': 'PO & Packing Reconciliation'},
    'STEP_08_BL': {'ar': 'مراجعة مسودة بوليصة الشحن', 'en': 'Draft B/L Review'},
    'STEP_08_MATCH': {'ar': 'المطابقة الذكية للفاتورة والبوليصة', 'en': 'Invoice vs B/L Match'},
    'STEP_08_COO': {'ar': 'مسودة شهادة المنشأ و EUR.1', 'en': 'Draft COO & EUR.1'},
    'STEP_08_COC': {'ar': 'شهادات الفحص والمطابقة COC', 'en': 'Inspection Review COC'},
    'STEP_09': {'ar': 'الاعتماد النهائي للمستندات', 'en': 'Final Approval'},
    'STEP_10': {'ar': 'رفع التوثيق الإلكتروني للشاحن', 'en': 'CargoX Upload'},
    'STEP_11': {'ar': 'استلام وتدقيق أصول المستندات', 'en': 'Original Docs'},
    'STEP_12': {'ar': 'استخراج نموذج 4 البنكي', 'en': 'Bank Form 4'},
    'STEP_13': {'ar': 'قيد إقرار 46 ك.م جمركي', 'en': 'Form 46 KM'},
    'STEP_14': {'ar': 'الكشف والمعاينة والتثمين', 'en': 'Inspection & Valuation'},
    'STEP_15': {'ar': 'سحب العينات للجهات الرقابية', 'en': 'Sample Drawing'},
    'STEP_16': {'ar': 'تحرير محضر المعاينة الجمركية', 'en': 'Inspection Report'},
    'STEP_17': {'ar': 'سداد الضرائب والرسوم الجمركية', 'en': 'Duty Payment'},
    'STEP_18': {'ar': 'تسوية الأرضيات والحراسات', 'en': 'Demurrage & Guard'},
    'STEP_19': {'ar': 'إذن إضافة المخازن', 'en': 'Warehouse GRN'},
    'STEP_20': {'ar': 'تسوية تكلفة الاستيراد الشاملة', 'en': 'Landed Cost Settlement'},
    'STEP_21': {'ar': 'إغلاق وأرشفة الملف نهائياً', 'en': 'File Archive & Close'},
  };

  /// Canonical accessor for the step display names dictionary.
  static Map<String, Map<String, String>> get stepDisplayNames => _stepMap;

  // ── 2. Phase Definitions ───────────────────────────────────────────────────

  static const Map<int, Map<String, String>> _phaseMap = {
    1: {'ar': 'المرحلة الأولى: التخطيط والدراسات المسبقة', 'en': 'Phase 1: Planning & Studies'},
    2: {'ar': 'المرحلة الثانية: الاعتمادات ورقم التسجيل المسبق', 'en': 'Phase 2: Approvals & ACID'},
    3: {'ar': 'المرحلة الثالثة: الحجز وتدقيق المستندات', 'en': 'Phase 3: Booking & Docs'},
    4: {'ar': 'المرحلة الرابعة: التوثيق الإلكتروني والنموذج البنكي', 'en': 'Phase 4: CargoX & Banking'},
    5: {'ar': 'المرحلة الخامسة: التخليص الجمركي والإفراج', 'en': 'Phase 5: Clearance & Release'},
    6: {'ar': 'المرحلة السادسة: المخازن والتسوية النهائية', 'en': 'Phase 6: Storage & Settlement'},
    7: {'ar': 'المرحلة السابعة: النقل الداخلي والتفريغ', 'en': 'Phase 7: Inland Transport & Delivery'},
    8: {'ar': 'المرحلة الثامنة: الاستلام والفحص المخزني', 'en': 'Phase 8: Warehouse Receiving & Inspection'},
    9: {'ar': 'المرحلة التاسعة: التسوية المالية وتكلفة الاستيراد', 'en': 'Phase 9: Financial Settlement & Landed Cost'},
    10: {'ar': 'المرحلة العاشرة: إغلاق وأرشفة الملف', 'en': 'Phase 10: Import File Closure & Archival'},
  };

  // ── 3. Shipment Name Resolvers ──────────────────────────────────────────────

  /// Resolves the primary commercial/human name of the shipment.
  static String resolveShipmentName(ImportFileModel file, {bool isArabic = true}) {
    if (file.customFileNumber != null &&
        file.customFileNumber!.trim().isNotEmpty &&
        file.customFileNumber!.trim() != file.importFileCode) {
      return file.customFileNumber!.trim();
    }
    return file.importFileCode;
  }

  /// Returns the human-readable shipment name with secondary internal code for traceability:
  /// e.g. "PET Stock (IMP-2026-0004)" or "IMP-2026-0004" if no custom name exists.
  static String resolveShipmentTitle(
    ImportFileModel file, {
    bool isArabic = true,
    bool includeCodeSecondary = true,
  }) {
    final humanName = resolveShipmentName(file, isArabic: isArabic);
    if (humanName != file.importFileCode) {
      return includeCodeSecondary ? '$humanName (${file.importFileCode})' : humanName;
    }
    return file.importFileCode;
  }

  /// Resolves a shipment title by its raw internal code via the active shipments collection.
  static String resolveShipmentTitleByCode(
    String? code, {
    List<ImportFileModel>? shipments,
    bool isArabic = true,
    bool includeCodeSecondary = true,
  }) {
    if (code == null || code.trim().isEmpty) return '-';
    final trimmed = code.trim();
    if (shipments != null && shipments.isNotEmpty) {
      for (final s in shipments) {
        if (s.importFileCode == trimmed || s.customFileNumber == trimmed) {
          return resolveShipmentTitle(s, isArabic: isArabic, includeCodeSecondary: includeCodeSecondary);
        }
      }
    }
    return trimmed;
  }

  /// Resolves just the commercial name (without secondary code) by code.
  static String resolveShipmentNameByCode(
    String? code, {
    List<ImportFileModel>? shipments,
    bool isArabic = true,
  }) {
    return resolveShipmentTitleByCode(
      code,
      shipments: shipments,
      isArabic: isArabic,
      includeCodeSecondary: false,
    );
  }

  // ── 4. Step / Operation Resolvers ──────────────────────────────────────────

  /// Normalizes and resolves a step code (e.g. "STEP_07", "step_7", "7")
  /// or legacy stage string into a clean, human-readable plain language operation title.
  static String resolveStepName(String? stepCodeOrName, {bool isArabic = true}) {
    if (stepCodeOrName == null || stepCodeOrName.trim().isEmpty) return '-';
    final s = stepCodeOrName.trim();

    final exact = _stepMap[s.toUpperCase()];
    if (exact != null) return isArabic ? exact['ar']! : exact['en']!;

    final match = RegExp(r'STEP_0?(\d+)', caseSensitive: false).firstMatch(s);
    if (match != null) {
      final num = int.tryParse(match.group(1)!);
      if (num != null) {
        final key = 'STEP_${num.toString().padLeft(2, '0')}';
        if (_stepMap.containsKey(key)) {
          return isArabic ? _stepMap[key]!['ar']! : _stepMap[key]!['en']!;
        }
      }
    }

    final lower = s.toLowerCase();
    if (lower.contains('freight') || lower.contains('نولون')) {
      return isArabic ? _stepMap['STEP_01']!['ar']! : _stepMap['STEP_01']!['en']!;
    }
    if (lower.contains('customs consult') || lower.contains('customs stud') || lower.contains('استشارة جمركية') || lower.contains('دراسة جمركية') || lower.contains('دراسات جمركية')) {
      return isArabic ? _stepMap['STEP_02']!['ar']! : _stepMap['STEP_02']!['en']!;
    }
    if (lower.contains('requirement') || lower.contains('اشتراطات')) {
      return isArabic ? _stepMap['STEP_03']!['ar']! : _stepMap['STEP_03']!['en']!;
    }
    if (lower.contains('budget') || lower.contains('ميزانية') || lower.contains('دفعة')) {
      return isArabic ? _stepMap['STEP_04']!['ar']! : _stepMap['STEP_04']!['en']!;
    }
    if (lower.contains('acid') || lower.contains('تسجيل مسبق')) {
      return isArabic ? _stepMap['STEP_05']!['ar']! : _stepMap['STEP_05']!['en']!;
    }
    if (lower.contains('booking') || lower.contains('حجز ملاحي')) {
      return isArabic ? _stepMap['STEP_06']!['ar']! : _stepMap['STEP_06']!['en']!;
    }
    if (lower.contains('container') || lower.contains('تخصيص الحاويات') || lower.contains('in-transit') || lower.contains('إبحار') || lower.contains('شحن البضائع')) {
      return isArabic ? _stepMap['STEP_07']!['ar']! : _stepMap['STEP_07']!['en']!;
    }
    if (lower.contains('draft') || lower.contains('مسودة') || lower.contains('مسودات')) {
      return isArabic ? _stepMap['STEP_08']!['ar']! : _stepMap['STEP_08']!['en']!;
    }
    if (lower.contains('final approval') || lower.contains('اعتماد نهائي')) {
      return isArabic ? _stepMap['STEP_09']!['ar']! : _stepMap['STEP_09']!['en']!;
    }
    if (lower.contains('cargox') || lower.contains('توثيق إلكتروني')) {
      return isArabic ? _stepMap['STEP_10']!['ar']! : _stepMap['STEP_10']!['en']!;
    }
    if (lower.contains('original doc') || lower.contains('أصول المستندات')) {
      return isArabic ? _stepMap['STEP_11']!['ar']! : _stepMap['STEP_11']!['en']!;
    }
    if (lower.contains('form 4') || lower.contains('نموذج 4')) {
      return isArabic ? _stepMap['STEP_12']!['ar']! : _stepMap['STEP_12']!['en']!;
    }
    if (lower.contains('46') || lower.contains('إقرار 46')) {
      return isArabic ? _stepMap['STEP_13']!['ar']! : _stepMap['STEP_13']!['en']!;
    }
    if (lower.contains('inspection') && !lower.contains('report') || lower.contains('كشف ومعاينة') || lower.contains('تثمين')) {
      return isArabic ? _stepMap['STEP_14']!['ar']! : _stepMap['STEP_14']!['en']!;
    }
    if (lower.contains('sample') || lower.contains('عينات') || lower.contains('سحب عينات')) {
      return isArabic ? _stepMap['STEP_15']!['ar']! : _stepMap['STEP_15']!['en']!;
    }
    if (lower.contains('report') || lower.contains('محضر')) {
      return isArabic ? _stepMap['STEP_16']!['ar']! : _stepMap['STEP_16']!['en']!;
    }
    if (lower.contains('duty') || lower.contains('رسوم') || lower.contains('سداد')) {
      return isArabic ? _stepMap['STEP_17']!['ar']! : _stepMap['STEP_17']!['en']!;
    }
    if (lower.contains('demurrage') || lower.contains('أرضيات') || lower.contains('حراسات')) {
      return isArabic ? _stepMap['STEP_18']!['ar']! : _stepMap['STEP_18']!['en']!;
    }
    if (lower.contains('grn') || lower.contains('إذن إضافة') || lower.contains('مخازن')) {
      return isArabic ? _stepMap['STEP_19']!['ar']! : _stepMap['STEP_19']!['en']!;
    }
    if (lower.contains('landed') || lower.contains('تكلفة الاستيراد')) {
      return isArabic ? _stepMap['STEP_20']!['ar']! : _stepMap['STEP_20']!['en']!;
    }
    if (lower.contains('archive') || lower.contains('إغلاق') || lower.contains('أرشفة')) {
      return isArabic ? _stepMap['STEP_21']!['ar']! : _stepMap['STEP_21']!['en']!;
    }

    return s.replaceAll(RegExp(r'^\d+\.\s*'), '');
  }

  // ── 5. Phase Resolvers ─────────────────────────────────────────────────────

  /// Normalizes and resolves a phase code (e.g. "Phase 1", "المرحلة 1", "P1:")
  /// into an official clean localized title without Latin abbreviations in Arabic.
  static String resolvePhaseName(String? phaseCodeOrName, {bool isArabic = true}) {
    if (phaseCodeOrName == null || phaseCodeOrName.trim().isEmpty) return '-';
    final s = phaseCodeOrName.trim();

    final match = RegExp(r'(?:phase|المرحلة|P)\s*:?\s*(\d+)', caseSensitive: false).firstMatch(s);
    int? phaseNum;
    if (match != null) {
      phaseNum = int.tryParse(match.group(1)!);
    } else {
      final lower = s.toLowerCase();
      if (lower.contains('planning') || lower.contains('تخطيط')) {
        phaseNum = 1;
      } else if (lower.contains('acid') || lower.contains('اعتماد')) {
        phaseNum = 2;
      } else if (lower.contains('booking') || lower.contains('حجز')) {
        phaseNum = 3;
      } else if (lower.contains('cargox') || lower.contains('bank')) {
        phaseNum = 4;
      } else if (lower.contains('clearance') || lower.contains('تخليص')) {
        phaseNum = 5;
      } else if (lower.contains('warehouse') || lower.contains('مخازن') || lower.contains('settlement')) {
        phaseNum = 6;
      } else if (lower.contains('transport') || lower.contains('نقل')) {
        phaseNum = 7;
      } else if (lower.contains('grn') || lower.contains('استلام')) {
        phaseNum = 8;
      } else if (lower.contains('landed') || lower.contains('تسوية')) {
        phaseNum = 9;
      } else if (lower.contains('closure') || lower.contains('إغلاق') || lower.contains('closed')) {
        phaseNum = 10;
      }
    }

    if (phaseNum != null && _phaseMap.containsKey(phaseNum)) {
      return isArabic ? _phaseMap[phaseNum]!['ar']! : _phaseMap[phaseNum]!['en']!;
    }

    return isArabic ? s.replaceAll('Phase', 'المرحلة').replaceAll('STEP_', 'خطوة ') : s;
  }

  /// Resolves an internal stage/step code into a human-readable business stage badge title.
  static String resolveStageBadge(String? stageCode, {bool isArabic = true}) {
    if (stageCode == null || stageCode.trim().isEmpty) return '';
    final code = stageCode.trim();

    if (code.contains('TAX')) return isArabic ? 'الرسوم الجمركية والضرائب' : 'Customs Duty & Taxes';
    if (code.contains('INS')) return isArabic ? 'التأمين البحري' : 'Marine Cargo Insurance';
    if (code.contains('MATCH')) return isArabic ? 'مطابقة الفاتورة والبوليصة' : 'Invoice vs B/L Match';
    if (code.contains('COC')) return isArabic ? 'شهادات الفحص COC' : 'Inspection Review COC';
    if (code.contains('_PO')) return isArabic ? 'مطابقة الفاتورة والتعبئة' : 'PO & Packing Match';
    if (code.contains('_BL')) return isArabic ? 'مسودة بوليصة الشحن' : 'Draft B/L Review';
    if (code.contains('_COO')) return isArabic ? 'مسودة شهادة المنشأ' : 'Draft COO & EUR.1';

    final stepMatch = RegExp(r'STEP[_-]0?(\d+)', caseSensitive: false).firstMatch(code);
    if (stepMatch != null) {
      final num = int.tryParse(stepMatch.group(1)!);
      if (num != null) {
        final key = 'STEP_${num.toString().padLeft(2, '0')}';
        if (_stepMap.containsKey(key)) {
          return isArabic ? _stepMap[key]!['ar']! : _stepMap[key]!['en']!;
        }
      }
    }

    if (_stepMap.containsKey(code)) {
      return isArabic ? _stepMap[code]!['ar']! : _stepMap[code]!['en']!;
    }

    final phaseMatch = RegExp(r'PHASE[_-]?(\d+)', caseSensitive: false).firstMatch(code);
    if (phaseMatch != null) {
      final pNum = int.tryParse(phaseMatch.group(1)!);
      if (pNum != null) {
        switch (pNum) {
          case 1: return isArabic ? 'التخطيط والدراسات المسبقة' : 'Planning & Studies';
          case 2: return isArabic ? 'الاعتمادات ورقم ACID' : 'Approvals & ACID';
          case 3: return isArabic ? 'الحجز وتدقيق المستندات' : 'Booking & Draft Docs';
          case 4: return isArabic ? 'كارجو إكس والنموذج البنكي' : 'CargoX & Banking';
          case 5: return isArabic ? 'التخليص الجمركي والإفراج' : 'Customs Clearance';
          case 6: return isArabic ? 'المخازن والتسوية النهائية' : 'Warehouse & Settlement';
          case 7: return isArabic ? 'النقل الداخلي والتفريغ' : 'Inland Transport & Delivery';
          case 8: return isArabic ? 'الاستلام والفحص المخزني' : 'Warehouse Receiving';
          case 9: return isArabic ? 'التسوية المالية وتكلفة الاستيراد' : 'Financial Settlement';
          case 10: return isArabic ? 'إغلاق وأرشفة الملف' : 'Closure & Archival';
          default: return resolvePhaseName(code, isArabic: isArabic);
        }
      }
    }

    return resolveStepName(code, isArabic: isArabic);
  }

  // ── 6. Task & Action Resolvers (Delegated to TaskDisplayResolver) ───────────

  /// Cleans task titles by stripping raw internal shipment/step codes
  /// and replacing embedded (STEP_XX) tags with plain-language operation names.
  static String cleanTaskTitle(String rawTitle, {bool isArabic = true}) =>
      TaskDisplayResolver.cleanTaskTitle(rawTitle, isArabic: isArabic);

  /// Resolves an action string that might contain a STEP_XX prefix or stage code.
  static String resolveActionTitle(String? actionText, {bool isArabic = true}) =>
      TaskDisplayResolver.resolveActionTitle(actionText, isArabic: isArabic);

  /// Localizes task type (e.g. "System Generated", "Regulatory Compliance") to active language.
  static String resolveTaskType(String? taskType, {bool isArabic = true}) =>
      TaskDisplayResolver.resolveTaskType(taskType, isArabic: isArabic);

  /// Localizes task status (e.g. "Pending", "In Progress", "Completed") to active language.
  static String resolveTaskStatus(String? status, {bool isArabic = true}) =>
      TaskDisplayResolver.resolveTaskStatus(status, isArabic: isArabic);

  /// Resolves and cleans a task description with proper human-readable shipment names.
  static String resolveTaskDescription(
    String? description, {
    bool isArabic = true,
    String? shipmentCode,
    List<ImportFileModel>? shipments,
  }) =>
      TaskDisplayResolver.resolveTaskDescription(
        description,
        isArabic: isArabic,
        shipmentCode: shipmentCode,
        shipments: shipments,
      );

  /// Resolves shipment update categories into cleanly localized Arabic/English labels.
  static String resolveUpdateCategory(String? category, {bool isArabic = true}) =>
      TaskDisplayResolver.resolveUpdateCategory(category, isArabic: isArabic);
}
