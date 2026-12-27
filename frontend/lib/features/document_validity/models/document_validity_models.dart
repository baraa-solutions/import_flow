class DocumentValidityRuleModel {
  final int ruleId;
  final String ruleCode;
  final String documentType;
  final String ruleNameAr;
  final String ruleNameEn;
  final int? validityDays;
  final int? validityMonths;
  final String? basisEvent;
  final int? warningDaysBefore;
  final String? sourceReference;
  final String? effectiveDate;
  final String verificationStatus;
  final String? notes;
  final bool isActive;
  final String? createdAt;
  final String? updatedAt;
  final String? createdBy;
  final String? updatedBy;

  const DocumentValidityRuleModel({
    required this.ruleId,
    required this.ruleCode,
    required this.documentType,
    required this.ruleNameAr,
    required this.ruleNameEn,
    this.validityDays,
    this.validityMonths,
    this.basisEvent,
    this.warningDaysBefore,
    this.sourceReference,
    this.effectiveDate,
    this.verificationStatus = 'TEMPORARY',
    this.notes,
    this.isActive = true,
    this.createdAt,
    this.updatedAt,
    this.createdBy,
    this.updatedBy,
  });

  String displayName(bool isArabic) => isArabic ? ruleNameAr : ruleNameEn;

  String get effectiveDateDisplay =>
      (effectiveDate != null && effectiveDate!.trim().isNotEmpty)
          ? effectiveDate!
          : '—';

  DateTime? get parsedEffectiveDate =>
      (effectiveDate != null && effectiveDate!.trim().isNotEmpty)
          ? DateTime.tryParse(effectiveDate!)
          : null;

  String validityDurationDisplay(bool isArabic) {
    final parts = <String>[];
    if (validityMonths != null) {
      parts.add(isArabic ? '$validityMonths شهر' : '$validityMonths mo');
    }
    if (validityDays != null) {
      parts.add(isArabic ? '$validityDays يوم' : '$validityDays d');
    }
    return parts.isEmpty ? '—' : parts.join(' / ');
  }

  factory DocumentValidityRuleModel.fromJson(Map<String, dynamic> json) {
    return DocumentValidityRuleModel(
      ruleId: (json['rule_id'] as num?)?.toInt() ?? 0,
      ruleCode: json['rule_code']?.toString() ?? '',
      documentType: json['document_type']?.toString() ?? '',
      ruleNameAr: json['rule_name_ar']?.toString() ?? '',
      ruleNameEn: json['rule_name_en']?.toString() ?? '',
      validityDays: (json['validity_days'] as num?)?.toInt(),
      validityMonths: (json['validity_months'] as num?)?.toInt(),
      basisEvent: json['basis_event']?.toString(),
      warningDaysBefore: (json['warning_days_before'] as num?)?.toInt(),
      sourceReference: json['source_reference']?.toString(),
      effectiveDate: json['effective_date']?.toString(),
      verificationStatus:
          json['verification_status']?.toString().toUpperCase() ?? 'TEMPORARY',
      notes: json['notes']?.toString(),
      isActive: json['is_active'] != false,
      createdAt: json['created_at']?.toString(),
      updatedAt: json['updated_at']?.toString(),
      createdBy: json['created_by']?.toString(),
      updatedBy: json['updated_by']?.toString(),
    );
  }
}

class GaftaMemberCountryModel {
  final int id;
  final String countryCode;
  final String countryNameAr;
  final String countryNameEn;
  final String applicationStatus;
  final String? effectiveDate;
  final String? source;
  final String? sourceTag;
  final String? verifiedAt;
  final String ruleStatus;
  final bool freeZoneWarning;
  final bool requiresArabCooAndRoo;
  final String? notes;
  final bool isActive;
  final String? updatedAt;
  final String? updatedBy;

  const GaftaMemberCountryModel({
    required this.id,
    required this.countryCode,
    required this.countryNameAr,
    required this.countryNameEn,
    required this.applicationStatus,
    this.effectiveDate,
    this.source,
    this.sourceTag,
    this.verifiedAt,
    this.ruleStatus = 'TEMPORARY',
    this.freeZoneWarning = true,
    this.requiresArabCooAndRoo = true,
    this.notes,
    this.isActive = true,
    this.updatedAt,
    this.updatedBy,
  });

  String displayName(bool isArabic) => isArabic ? countryNameAr : countryNameEn;

  String get effectiveDateDisplay =>
      (effectiveDate != null && effectiveDate!.trim().isNotEmpty)
          ? effectiveDate!
          : '—';

  DateTime? get parsedEffectiveDate =>
      (effectiveDate != null && effectiveDate!.trim().isNotEmpty)
          ? DateTime.tryParse(effectiveDate!)
          : null;

  bool get isNewsSource {
    final code = countryCode.trim().toUpperCase();
    return code == 'SY' ||
        code == 'DZ' ||
        (sourceTag != null && sourceTag!.contains('خبري'));
  }

  factory GaftaMemberCountryModel.fromJson(Map<String, dynamic> json) {
    return GaftaMemberCountryModel(
      id: (json['id'] as num?)?.toInt() ?? 0,
      countryCode: json['country_code']?.toString().toUpperCase() ?? '',
      countryNameAr: json['country_name_ar']?.toString() ?? '',
      countryNameEn: json['country_name_en']?.toString() ?? '',
      applicationStatus:
          json['application_status']?.toString().toUpperCase() ?? 'NOT_APPLIED',
      effectiveDate: json['effective_date']?.toString(),
      source: json['source']?.toString(),
      sourceTag: json['source_tag']?.toString(),
      verifiedAt: json['verified_at']?.toString(),
      ruleStatus:
          json['rule_status']?.toString().toUpperCase() ?? 'TEMPORARY',
      freeZoneWarning: json['free_zone_warning'] != false,
      requiresArabCooAndRoo: json['requires_arab_coo_and_roo'] != false,
      notes: json['notes']?.toString(),
      isActive: json['is_active'] != false,
      updatedAt: json['updated_at']?.toString(),
      updatedBy: json['updated_by']?.toString(),
    );
  }
}

class DocumentValidityReportSummaryModel {
  final int total;
  final int valid;
  final int expiringSoon;
  final int expired;
  final int missingDate;
  final int unspecifiedLegacyInspection;

  const DocumentValidityReportSummaryModel({
    this.total = 0,
    this.valid = 0,
    this.expiringSoon = 0,
    this.expired = 0,
    this.missingDate = 0,
    this.unspecifiedLegacyInspection = 0,
  });

  factory DocumentValidityReportSummaryModel.fromJson(
    Map<String, dynamic> json,
  ) {
    int readInt(String key, [String? fallbackKey]) {
      final raw = json[key] ?? (fallbackKey != null ? json[fallbackKey] : null);
      return (raw as num?)?.toInt() ?? 0;
    }

    return DocumentValidityReportSummaryModel(
      total: readInt('total', 'total_count'),
      valid: readInt('valid', 'valid_count'),
      expiringSoon: readInt('expiring_soon', 'expiring_soon_count'),
      expired: readInt('expired', 'expired_count'),
      missingDate: readInt('missing_date', 'missing_date_count'),
      unspecifiedLegacyInspection: readInt(
        'unspecified_legacy_inspection',
        'unspecified_count',
      ),
    );
  }
}

class DocumentValidityReportItemModel {
  final String itemKey;
  final String documentType;
  final String? documentNumber;
  final String title;
  final int? importFileId;
  final String? importFileCode;
  final String? stageCode;
  final String? issueDate;
  final String? expiryDate;
  final int? daysRemaining;
  final String validityStatus;
  final String? ruleCode;
  final String verificationStatus;
  final String? sourceTable;
  final int? sourceId;
  final bool isLegacyUnlinkedInspection;
  final String? notes;

  const DocumentValidityReportItemModel({
    required this.itemKey,
    required this.documentType,
    this.documentNumber,
    required this.title,
    this.importFileId,
    this.importFileCode,
    this.stageCode,
    this.issueDate,
    this.expiryDate,
    this.daysRemaining,
    required this.validityStatus,
    this.ruleCode,
    this.verificationStatus = 'TEMPORARY',
    this.sourceTable,
    this.sourceId,
    this.isLegacyUnlinkedInspection = false,
    this.notes,
  });

  String get stageLabel {
    if (isLegacyUnlinkedInspection) return 'غير محدد';
    final code = stageCode?.trim() ?? '';
    if (code.isEmpty || code.toUpperCase() == 'UNSPECIFIED') {
      return 'غير محدد';
    }
    return code;
  }

  String get issueDateDisplay =>
      (issueDate != null && issueDate!.trim().isNotEmpty) ? issueDate! : '—';

  String get expiryDateDisplay =>
      (expiryDate != null && expiryDate!.trim().isNotEmpty) ? expiryDate! : '—';

  factory DocumentValidityReportItemModel.fromJson(Map<String, dynamic> json) {
    final rawStage = json['stage_code']?.toString() ?? json['stage']?.toString();
    final rawLegacy = json['is_legacy_unlinked_inspection'] == true ||
        rawStage == null ||
        rawStage.trim().isEmpty ||
        rawStage.trim().toUpperCase() == 'UNSPECIFIED' ||
        rawStage.trim() == 'غير محدد';

    return DocumentValidityReportItemModel(
      itemKey: json['item_key']?.toString() ??
          '${json['source_table'] ?? 'doc'}_${json['source_id'] ?? json['document_number'] ?? ''}',
      documentType: json['document_type']?.toString() ?? '',
      documentNumber: json['document_number']?.toString(),
      title: json['title']?.toString() ?? json['document_name']?.toString() ?? '—',
      importFileId: (json['import_file_id'] as num?)?.toInt(),
      importFileCode: json['import_file_code']?.toString(),
      stageCode: rawStage,
      issueDate: json['issue_date']?.toString(),
      expiryDate: json['expiry_date']?.toString(),
      daysRemaining: (json['days_remaining'] as num?)?.toInt(),
      validityStatus:
          (json['validity_status'] ?? json['status'])?.toString().toUpperCase() ??
              'MISSING_DATE',
      ruleCode: json['rule_code']?.toString(),
      verificationStatus:
          json['verification_status']?.toString().toUpperCase() ?? 'TEMPORARY',
      sourceTable: json['source_table']?.toString(),
      sourceId: (json['source_id'] as num?)?.toInt(),
      isLegacyUnlinkedInspection: rawLegacy,
      notes: json['notes']?.toString(),
    );
  }
}

class DocumentValidityReportModel {
  final DocumentValidityReportSummaryModel summary;
  final List<DocumentValidityReportItemModel> items;

  const DocumentValidityReportModel({
    required this.summary,
    required this.items,
  });

  factory DocumentValidityReportModel.fromJson(Map<String, dynamic> json) {
    final summaryRaw = json['summary'] is Map
        ? Map<String, dynamic>.from(json['summary'] as Map)
        : const <String, dynamic>{};
    final itemsRaw = json['items'] is List ? (json['items'] as List) : const [];
    return DocumentValidityReportModel(
      summary: DocumentValidityReportSummaryModel.fromJson(summaryRaw),
      items: itemsRaw
          .whereType<Map>()
          .map(
            (e) => DocumentValidityReportItemModel.fromJson(
              Map<String, dynamic>.from(e),
            ),
          )
          .toList(),
    );
  }
}
