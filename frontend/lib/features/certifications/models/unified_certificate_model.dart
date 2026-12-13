class UnifiedCertificateItemModel {
  final String uid;
  final String sourceTable;
  final int sourceId;
  final int? recordId;
  final String certificateType;
  final String? certificateNumber;
  final String title;
  final String? issuingBody;
  final String holderType;
  final String holderName;
  final int? companyId;
  final int? supplierId;
  final int? importFileId;
  final String? importFileCode;
  final String? issueDate;
  final String? expiryDate;
  final int? daysRemaining;
  final String expiryStatus;
  final String? sourceStatus;
  final String? documentUrl;
  final String? notes;
  final bool isEditable;

  const UnifiedCertificateItemModel({
    required this.uid,
    required this.sourceTable,
    required this.sourceId,
    this.recordId,
    required this.certificateType,
    this.certificateNumber,
    required this.title,
    this.issuingBody,
    required this.holderType,
    required this.holderName,
    this.companyId,
    this.supplierId,
    this.importFileId,
    this.importFileCode,
    this.issueDate,
    this.expiryDate,
    this.daysRemaining,
    required this.expiryStatus,
    this.sourceStatus,
    this.documentUrl,
    this.notes,
    this.isEditable = false,
  });

  DateTime? get parsedExpiryDate =>
      expiryDate != null && expiryDate!.isNotEmpty ? DateTime.tryParse(expiryDate!) : null;

  DateTime? get parsedIssueDate =>
      issueDate != null && issueDate!.isNotEmpty ? DateTime.tryParse(issueDate!) : null;

  factory UnifiedCertificateItemModel.fromJson(Map<String, dynamic> json) {
    return UnifiedCertificateItemModel(
      uid: json['uid']?.toString() ?? '',
      sourceTable: json['source_table']?.toString() ?? '',
      sourceId: (json['source_id'] as num?)?.toInt() ?? 0,
      recordId: (json['record_id'] as num?)?.toInt(),
      certificateType: json['certificate_type']?.toString() ?? '',
      certificateNumber: json['certificate_number']?.toString(),
      title: json['title']?.toString() ?? '',
      issuingBody: json['issuing_body']?.toString(),
      holderType: json['holder_type']?.toString() ?? 'COMPANY',
      holderName: json['holder_name']?.toString() ?? '',
      companyId: (json['company_id'] as num?)?.toInt(),
      supplierId: (json['supplier_id'] as num?)?.toInt(),
      importFileId: (json['import_file_id'] as num?)?.toInt(),
      importFileCode: json['import_file_code']?.toString(),
      issueDate: json['issue_date']?.toString(),
      expiryDate: json['expiry_date']?.toString(),
      daysRemaining: (json['days_remaining'] as num?)?.toInt(),
      expiryStatus: json['expiry_status']?.toString() ?? 'NO_EXPIRY',
      sourceStatus: json['source_status']?.toString(),
      documentUrl: json['document_url']?.toString(),
      notes: json['notes']?.toString(),
      isEditable: json['is_editable'] == true,
    );
  }
}

class UnifiedCertificatesSummaryModel {
  final int totalCount;
  final int validCount;
  final int expiringSoonCount;
  final int expiredCount;
  final int noExpiryCount;
  final Map<String, int> byType;

  const UnifiedCertificatesSummaryModel({
    this.totalCount = 0,
    this.validCount = 0,
    this.expiringSoonCount = 0,
    this.expiredCount = 0,
    this.noExpiryCount = 0,
    this.byType = const {},
  });

  factory UnifiedCertificatesSummaryModel.fromJson(Map<String, dynamic> json) {
    final rawByType = json['by_type'] as Map<String, dynamic>? ?? const {};
    return UnifiedCertificatesSummaryModel(
      totalCount: (json['total_count'] as num?)?.toInt() ?? 0,
      validCount: (json['valid_count'] as num?)?.toInt() ?? 0,
      expiringSoonCount: (json['expiring_soon_count'] as num?)?.toInt() ?? 0,
      expiredCount: (json['expired_count'] as num?)?.toInt() ?? 0,
      noExpiryCount: (json['no_expiry_count'] as num?)?.toInt() ?? 0,
      byType: rawByType.map((k, v) => MapEntry(k, (v as num?)?.toInt() ?? 0)),
    );
  }
}

class UnifiedCertificatesCenterModel {
  final UnifiedCertificatesSummaryModel summary;
  final List<UnifiedCertificateItemModel> items;

  const UnifiedCertificatesCenterModel({
    required this.summary,
    required this.items,
  });

  factory UnifiedCertificatesCenterModel.fromJson(Map<String, dynamic> json) {
    final rawSummary = json['summary'] as Map<String, dynamic>? ?? const {};
    final rawItems = json['items'] as List<dynamic>? ?? const [];
    return UnifiedCertificatesCenterModel(
      summary: UnifiedCertificatesSummaryModel.fromJson(rawSummary),
      items: rawItems
          .map((e) => UnifiedCertificateItemModel.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
    );
  }
}
