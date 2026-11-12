import '../../features/import_files/models/import_file_model.dart';
import 'display_name_resolver.dart';

/// Helper service for resolving and localizing task titles, action titles,
/// descriptions, and operational metadata.
class TaskDisplayResolver {
  // ── 1. Task Title Cleaner ──────────────────────────────────────────────────

  /// Cleans task titles by stripping internal codes and replacing (STEP_XX) tags.
  static String cleanTaskTitle(String rawTitle, {bool isArabic = true}) {
    var cleaned = rawTitle.trim();
    cleaned = cleaned.replaceAll(RegExp(r'\[IMP-\d{4}-\d{4}\]\s*'), '');
    cleaned = cleaned.replaceAll(RegExp(r'\[ACID:\s*\d+\]\s*'), '');
    cleaned = cleaned.replaceAll(RegExp(r'^[—–\-:]\s*'), '');
    cleaned = cleaned.replaceAll(RegExp(r'^\(?STEP_0?\d+\)?\s*[-—–:]*\s*', caseSensitive: false), '');

    if (cleaned.isEmpty || RegExp(r'^\(?STEP_0?\d+\)?$', caseSensitive: false).hasMatch(cleaned)) {
      return DisplayNameResolver.resolveStepName(rawTitle, isArabic: isArabic);
    }

    if (!isArabic) {
      if (cleaned.contains('شهادة المنشأ') || cleaned.contains('COO') || cleaned.contains('Origin')) {
        return 'Authentication of Certificate of Origin (COO)';
      }
      if (cleaned.contains('إصدار شهادة الفحص المسبق') || cleaned.contains('GOEIC')) {
        return 'Pre-shipment Inspection Certificate (GOEIC)';
      }
      if (cleaned.contains('شحن البضائع') || cleaned.contains('تتبع الإبحار') || cleaned.contains('in-transit')) {
        return 'Cargo Shipping & In-Transit Tracking';
      }
      if (cleaned.contains('VGM') || (cleaned.contains('تخصيص') && cleaned.contains('VGM'))) {
        return 'Container Allocation & VGM Verification';
      }
      if (cleaned.contains('تخصيص وتوزيع الحاويات') || cleaned.contains('تخصيص الحاويات')) {
        return 'Container Allocation & Cargo Distribution';
      }
      if (cleaned.contains('اشتراطات الاستيراد') || cleaned.contains('الموافقات الرقابية')) {
        return 'Review Import Requirements & Regulatory Approvals';
      }
      if (cleaned.contains('نولون الشحن') || cleaned.contains('دراسات ومفاضلة النولون')) {
        return 'Freight Studies & Shipping Quotations';
      }
      if (cleaned.contains('الاستشارة الجمركية') || cleaned.contains('الدراسات والاستشارات الجمركية')) {
        return 'Customs Consultation & Tariff Studies';
      }
      if (cleaned.contains('الميزانية') || cleaned.contains('صرف الدفعة')) {
        return 'Budget Approval & Advance Payment';
      }
      if (cleaned.contains('التسجيل المسبق') || cleaned.contains('نافذة') || cleaned.contains('ACID')) {
        return 'Nafeza Advance Registration (ACID)';
      }
      if (cleaned.contains('الحجز الملاحي') || cleaned.contains('حجز الشحنة')) {
        return 'Freight Booking Confirmation';
      }
      if (cleaned.contains('مسودات المستندات') || cleaned.contains('مسودة')) {
        return 'Review Draft Shipping Documents';
      }
      if (cleaned.contains('CargoX') || cleaned.contains('التوثيق الإلكتروني')) {
        return 'CargoX Document Upload';
      }
      if (cleaned.contains('نموذج 4')) return 'Bank Form 4 Issuance';
      if (cleaned.contains('إقرار 46')) return 'Customs Declaration Form 46';
      if (cleaned.contains('الكشف والمعاينة') || cleaned.contains('المعاينة الجمركية')) {
        return 'Customs Inspection & Valuation';
      }
      if (cleaned.contains('سحب العينات')) return 'Regulatory Sample Drawing';
      if (cleaned.contains('سداد الضرائب') || cleaned.contains('الرسوم الجمركية')) {
        return 'Customs Duties & Taxes Settlement';
      }
      if (cleaned.contains('الأرضيات') || cleaned.contains('الحراسات')) {
        return 'Demurrage & Storage Settlement';
      }
      if (cleaned.contains('إذن إضافة') || cleaned.contains('استلام المخازن')) {
        return 'Warehouse GRN & Physical Receiving';
      }
      if (cleaned.contains('تكلفة الاستيراد')) return 'Landed Cost Settlement';
      if (cleaned.contains('أرشفة الملف') || cleaned.contains('إغلاق')) {
        return 'Import File Archival & Closure';
      }
    }

    cleaned = cleaned.replaceAllMapped(RegExp(r'\(STEP_0?(\d+)\)', caseSensitive: false), (m) {
      final num = int.tryParse(m.group(1)!);
      if (num != null) {
        final stepKey = 'STEP_${num.toString().padLeft(2, '0')}';
        final stepData = DisplayNameResolver.stepDisplayNames[stepKey];
        final stepName = stepData != null ? (isArabic ? stepData['ar'] : stepData['en']) : null;
        if (stepName != null) {
          return cleaned.contains(stepName) ? '' : '($stepName)';
        }
      }
      return '';
    });

    cleaned = cleaned.replaceAll('((', '(').replaceAll('))', ')');

    if (isArabic) {
      cleaned = cleaned.replaceAll('(COO)', '').replaceAll('COO', '');
      cleaned = cleaned.replaceAll('GOEIC - ', '').replaceAll('(GOEIC)', '').replaceAll('GOEIC', '');
      cleaned = cleaned.replaceAll(RegExp(r'\s+'), ' ').trim();
      if (cleaned.contains('شهادة المنشأ')) {
        cleaned = 'استيفاء وتوثيق شهادة المنشأ المعتمدة رسمياً';
      } else if (cleaned.contains('إصدار شهادة الفحص المسبق')) {
        cleaned = 'إصدار شهادة الفحص المسبق قبل الشحن (الهيئة العامة للرقابة على الصادرات والواردات)';
      } else if (cleaned.contains('شحن البضائع وتتبع الإبحار الحي')) {
        cleaned = 'شحن البضائع وتتبع الإبحار الحي';
      } else if (cleaned.contains('تخصيص وتوزيع الحاويات والـ VGM') || cleaned.contains('تخصيص وتوزيع الحاويات والـ - VGM') || cleaned.contains('VGM')) {
        cleaned = 'تخصيص وتوزيع الحاويات والتحقق من الأوزان المعتمدة';
      } else if (cleaned.contains('تخصيص وتوزيع الحاويات والبضائع')) {
        cleaned = 'تخصيص وتوزيع الحاويات والبضائع';
      } else if (cleaned.contains('مراجعة اشتراطات الاستيراد')) {
        cleaned = 'مراجعة اشتراطات الاستيراد والموافقات الرقابية';
      }
    }

    return cleaned.replaceAll(RegExp(r'^[—–\-:]\s*'), '').replaceAll(RegExp(r'\s*[—–\-:]$'), '').trim();
  }

  // ── 2. Action / Next Step Title Cleaner ─────────────────────────────────────

  /// Resolves an action string that might contain a STEP_XX prefix or stage code.
  static String resolveActionTitle(String? actionText, {bool isArabic = true}) {
    if (actionText == null || actionText.trim().isEmpty) return '-';
    var s = actionText.trim();

    if (RegExp(r'^STEP_0?\d+$', caseSensitive: false).hasMatch(s)) {
      return DisplayNameResolver.resolveStepName(s, isArabic: isArabic);
    }

    final lower = s.toLowerCase();
    if (lower.contains('إبحار') || lower.contains('in-transit') || lower.contains('شحن البضائع')) {
      return isArabic
          ? 'متابعة شحن البضائع وتتبع الإبحار الحي والوصول للميناء'
          : 'Cargo Shipping & Live In-Transit Sailing Tracking';
    }
    if (lower.contains('vgm') || (lower.contains('تخصيص') && lower.contains('تدقيق'))) {
      return isArabic
          ? 'تدقيق بيانات تخصيص الحاويات وأوزان VGM ومراجعة مسودات الشحن'
          : 'VGM Verification & Shipping Drafts Review';
    }
    if (lower.contains('freight') || lower.contains('نولون') || lower.contains('scenarios') || lower.contains('bp-007') || lower.contains('bp-008')) {
      return isArabic
          ? 'تقييم سيناريوهات الشحن وطلب عروض أسعار النولون'
          : 'Evaluate Shipping Scenarios & Request Freight Quotes';
    }
    if (lower.contains('booking') || lower.contains('حجز')) {
      return isArabic
          ? 'تأكيد الحجز الملاحي ومتابعة إصدار إذن الشحن'
          : 'Confirm Freight Booking & Follow Shipping Order';
    }
    if (lower.contains('cargox') || lower.contains('توثيق')) {
      return isArabic ? 'رفع المستندات على منصة كارجو إكس (CargoX)' : 'Upload Documents via CargoX Platform';
    }
    if (lower.contains('customs') || lower.contains('جمرك') || lower.contains('46')) {
      return isArabic
          ? 'قيد الإقرار الجمركي رقم 46 ك.م والبدء في إجراءات الكشف'
          : 'Register Customs Form 46 & Initiate Clearance';
    }

    s = s.replaceAll(RegExp(r'^STEP_0?\d+[:\s—–-]*', caseSensitive: false), '').trim();
    return s.isEmpty ? DisplayNameResolver.resolveStepName(actionText, isArabic: isArabic) : s;
  }

  // ── 3. Task Metadata & Description Resolvers ───────────────────────────────

  /// Localizes task type to active language.
  static String resolveTaskType(String? taskType, {bool isArabic = true}) {
    if (taskType == null || taskType.trim().isEmpty) return '-';
    final t = taskType.trim();
    if (!isArabic) {
      if (t == 'توليد آلي من النظام' || t == 'آلي') return 'System Generated';
      if (t == 'اشتراطات رقابية' || t == 'رقابي') return 'Regulatory Compliance';
      if (t == 'مهمة يدوية' || t == 'يدوي') return 'Manual Task';
      if (t == 'تدقيق المستندات') return 'Document Review';
      if (t == 'سداد مالي') return 'Payment';
      if (t == 'تخليص جمركي') return 'Customs Clearance';
      if (t == 'متابعة تشغيلية') return 'Follow-up';
      if (t == 'عام') return 'General';
      return t;
    }
    switch (t.toLowerCase()) {
      case 'system generated': return 'توليد آلي من النظام';
      case 'regulatory compliance': return 'اشتراطات رقابية';
      case 'manual to-do':
      case 'manual task': return 'مهمة يدوية';
      case 'document review': return 'تدقيق المستندات';
      case 'customs clearance': return 'تخليص جمركي';
      case 'payment': return 'سداد مالي';
      case 'general': return 'عام';
      case 'follow-up': return 'متابعة تشغيلية';
      case 'reminder': return 'تذكير ومتابعة';
      default: return t;
    }
  }

  /// Localizes task status to active language.
  static String resolveTaskStatus(String? status, {bool isArabic = true}) {
    if (status == null || status.trim().isEmpty) return '-';
    final s = status.trim();
    if (!isArabic) {
      if (s == 'معلقة' || s == 'معلق') return 'Pending';
      if (s == 'قيد التنفيذ' || s == 'جاري') return 'In Progress';
      if (s == 'مكتملة' || s == 'منجز') return 'Completed';
      if (s == 'ملغاة' || s == 'ملغي') return 'Cancelled';
      return s;
    }
    switch (s.toLowerCase()) {
      case 'pending': return 'معلقة';
      case 'in progress':
      case 'in-progress': return 'قيد التنفيذ';
      case 'completed': return 'مكتملة';
      case 'cancelled':
      case 'canceled': return 'ملغاة';
      default: return s;
    }
  }

  /// Resolves and cleans a task description:
  /// 1. Replaces internal codes like IMP-YYYY-NNNN with resolved human-readable shipment name.
  /// 2. If English mode, localizes known operational task descriptions from Arabic to natural English.
  /// 3. If Arabic mode, ensures internal step codes (STEP_XX) are replaced with plain Arabic names.
  static String resolveTaskDescription(
    String? description, {
    bool isArabic = true,
    String? shipmentCode,
    List<ImportFileModel>? shipments,
  }) {
    if (description == null || description.trim().isEmpty) {
      return isArabic ? 'متابعة إنهاء المهمة المعلقة' : 'Follow up pending task execution';
    }
    var text = description.trim();
    final targetCode = shipmentCode ?? RegExp(r'IMP-\d{4}-\d{4}').firstMatch(text)?.group(0);
    final shipmentTitle = targetCode != null
        ? DisplayNameResolver.resolveShipmentNameByCode(targetCode, shipments: shipments, isArabic: isArabic)
        : null;

    if (!isArabic) {
      final lower = text.toLowerCase();
      final shipStr = shipmentTitle != null ? ' for shipment $shipmentTitle' : '';
      if (text.contains('الاستشارة الجمركية') || text.contains('دراسة جمركية') || text.contains('اشتراطات') || lower.contains('regulatory')) {
        return 'Review import requirements and regulatory approvals$shipStr.';
      }
      if (text.contains('دراسات النولون') || text.contains('نولون') || text.contains('سيناريوهات')) {
        return 'Freight studies completed$shipStr. Proceeding to customs studies and tariff analysis.';
      }
      if (text.contains('اعتماد الميزانية') || text.contains('الميزانية التقديرية') || text.contains('صرف الدفعة')) {
        return 'Import budget approved$shipStr. Proceeding to advance payment and Nafeza ACID registration.';
      }
      if (text.contains('تسجيل مسبق') || text.contains('نافذة') || lower.contains('acid')) {
        return 'Nafeza advance registration (ACID) completed$shipStr. Proceeding to freight booking and document review.';
      }
      if (text.contains('حجز') || text.contains('إبحار') || text.contains('شحن البضائع') || text.contains('رص الحاويات') || text.contains('تخصيص')) {
        return 'Freight booking confirmed$shipStr. Reviewing shipping drafts and tracking cargo in-transit.';
      }
      if (lower.contains('cargox') || text.contains('توثيق إلكتروني') || text.contains('أصول المستندات')) {
        return 'Documents uploaded to CargoX platform$shipStr. Proceeding to original documents receipt and bank Form 4.';
      }
      if (text.contains('نموذج 4') || text.contains('البنكي')) {
        return 'Bank Form 4 issued$shipStr. Registering customs declaration Form 46 KM.';
      }
      if (text.contains('46') || text.contains('إقرار 46')) {
        return 'Customs declaration Form 46 KM registered$shipStr. Initiating customs inspection and valuation.';
      }
      if (text.contains('معاينة') || text.contains('كشف') || text.contains('عينات') || text.contains('محضر')) {
        return 'Customs inspection and sampling completed$shipStr. Settling customs duties and taxes.';
      }
      if (text.contains('سداد الضرائب') || text.contains('رسوم') || text.contains('أرضيات') || text.contains('إفراج')) {
        return 'Customs duties settled and release obtained$shipStr. Scheduling inland transport.';
      }
      if (text.contains('إذن إضافة') || text.contains('مخازن') || lower.contains('grn')) {
        return 'Warehouse GRN issued$shipStr. Finalizing landed cost settlement.';
      }
      if (text.contains('تكلفة الاستيراد') || lower.contains('landed') || text.contains('أرشفة') || text.contains('إغلاق')) {
        return 'Landed cost settlement completed$shipStr. Archiving and closing import file.';
      }
      if (text.contains('مهمة توليد آلي') || text.contains('توليد تلقائي')) {
        return 'Automated system task to follow up operational procedures$shipStr.';
      }
      if (RegExp(r'[\u0600-\u06FF]').hasMatch(text)) {
        return 'Follow up pending operational requirements$shipStr.';
      }
      return text;
    }

    if (shipmentTitle != null && targetCode != null) {
      text = text.replaceAll(targetCode, shipmentTitle);
    }
    return text.replaceAllMapped(RegExp(r'\(?STEP_0?(\d+)\)?', caseSensitive: false), (m) {
      final num = int.tryParse(m.group(1)!);
      if (num != null) {
        final key = 'STEP_${num.toString().padLeft(2, '0')}';
        return DisplayNameResolver.stepDisplayNames[key]?['ar'] ?? m.group(0)!;
      }
      return m.group(0)!;
    });
  }

  /// Resolves shipment update categories into cleanly localized Arabic/English labels.
  static String resolveUpdateCategory(String? category, {bool isArabic = true}) {
    if (category == null || category.trim().isEmpty) return '-';
    final s = category.trim();
    final lower = s.toLowerCase();
    if (lower.contains('cost') || lower.contains('تكلف')) {
      return isArabic ? 'تعديل تكلفة المرحلة' : 'Phase Cost Adjustment';
    }
    if (lower.contains('alert') || lower.contains('تنبيه')) {
      return isArabic ? 'تنبيه مرحلة مستقبلية' : 'Future Phase Alert';
    }
    if (lower.contains('follow') || lower.contains('note') || lower.contains('متابع') || lower.contains('ملاحظ')) {
      return isArabic ? 'متابعة وملاحظات' : 'Follow-up & Notes';
    }
    return s;
  }
}
