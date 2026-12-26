import 'package:flutter/widgets.dart';

import '../localization/app_localizations.dart';

// ─────────────────────────────────────────────────────────────────────────────
// Supported module names (must match backend SUPPORTED_MODULES)
// ─────────────────────────────────────────────────────────────────────────────

enum SmartUploadModule {
  purchaseOrder('purchase-order'),
  commercialInvoice('commercial-invoice'),
  packingList('packing-list'),
  importFile('import-file'),
  cargoShipping('cargo-shipping'),
  customsClearance('customs-clearance'),
  nafezaDeclaration('nafeza-declaration'),
  freightQuotation('freight-quotation'),
  freightBooking('freight-booking'),
  customsConsultation('customs-consultation'),
  cooCertificate('coo-certificate'),
  inspectionCertificate('inspection-certificate'),
  financialDocument('financial-document'),
  warehouseReceiving('warehouse-receiving'),
  demurrage('demurrage');

  const SmartUploadModule(this.apiValue);
  final String apiValue;

  /// Returns the localized display label for this module using [context.l10n].
  String label(BuildContext context) {
    final l = context.l10n;
    return switch (this) {
      SmartUploadModule.purchaseOrder => l.smartUploadModulePurchaseOrder,
      SmartUploadModule.commercialInvoice => l.smartUploadModuleCommercialInvoice,
      SmartUploadModule.packingList => l.smartUploadModulePackingList,
      SmartUploadModule.importFile => l.smartUploadModuleImportFile,
      SmartUploadModule.cargoShipping => l.smartUploadModuleCargoShipping,
      SmartUploadModule.customsClearance => l.smartUploadModuleCustomsClearance,
      SmartUploadModule.nafezaDeclaration => l.smartUploadModuleNafezaDeclaration,
      SmartUploadModule.freightQuotation => l.smartUploadModuleFreightQuotation,
      SmartUploadModule.freightBooking => l.smartUploadModuleFreightBooking,
      SmartUploadModule.customsConsultation => l.smartUploadModuleCustomsConsultation,
      SmartUploadModule.cooCertificate => l.smartUploadModuleCooCertificate,
      SmartUploadModule.inspectionCertificate => l.smartUploadModuleInspectionCertificate,
      SmartUploadModule.financialDocument => l.smartUploadModuleFinancialDocument,
      SmartUploadModule.warehouseReceiving => l.smartUploadModuleWarehouseReceiving,
      SmartUploadModule.demurrage => l.smartUploadModuleDemurrage,
    };
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Result model
// ─────────────────────────────────────────────────────────────────────────────

class SmartUploadResult {
  final int? sessionId;
  final String? sessionRef;
  final String moduleName;
  final String filename;
  final String fileType;
  final String extractionStatus;
  final double confidenceScore;
  final Map<String, dynamic> extractedFields;
  final List<String> missingFields;
  final String? extractionNotes;
  final String? rawTextPreview;

  // ── Entity Verification ─────────────────────────────────────────────────
  final bool? supplierVerified;
  final int? supplierId;
  final String? supplierCode;
  final bool? importerVerified;
  final int? importerDbId;
  final String? importerCode;

  // ── Verification & Warning Fields (1B-01 / 1B-04) ───────────────────────
  final bool requiresReview;
  final String? verificationStatus;
  final Map<String, dynamic>? sumMismatchWarning;
  final List<Map<String, dynamic>> extractionWarnings;
  final bool numberFormatAmbiguous;

  const SmartUploadResult({
    this.sessionId,
    this.sessionRef,
    required this.moduleName,
    required this.filename,
    required this.fileType,
    required this.extractionStatus,
    required this.confidenceScore,
    required this.extractedFields,
    required this.missingFields,
    this.extractionNotes,
    this.rawTextPreview,
    // verification
    this.supplierVerified,
    this.supplierId,
    this.supplierCode,
    this.importerVerified,
    this.importerDbId,
    this.importerCode,
    // warnings
    this.requiresReview = false,
    this.verificationStatus,
    this.sumMismatchWarning,
    this.extractionWarnings = const [],
    this.numberFormatAmbiguous = false,
  });

  factory SmartUploadResult.fromJson(Map<String, dynamic> json) {
    final fields = Map<String, dynamic>.from(json['extracted_fields'] ?? {});
    final rawMismatch = json['sum_mismatch_warning'] ?? fields['sum_mismatch_warning'];
    final rawWarnings = json['extraction_warnings'] ?? fields['extraction_warnings'];
    final parsedWarnings = <Map<String, dynamic>>[];
    if (rawWarnings is List) {
      for (final w in rawWarnings) {
        if (w is Map) {
          parsedWarnings.add(Map<String, dynamic>.from(w));
        } else if (w != null && w.toString().trim().isNotEmpty) {
          parsedWarnings.add({'message': w.toString()});
        }
      }
    }
    return SmartUploadResult(
      sessionId: json['session_id'],
      sessionRef: json['session_ref'],
      moduleName: json['module_name'] ?? '',
      filename: json['filename'] ?? '',
      fileType: json['file_type'] ?? '',
      extractionStatus: json['extraction_status'] ?? 'FAILED',
      confidenceScore: (json['confidence_score'] ?? 0.0).toDouble(),
      extractedFields: fields,
      missingFields: List<String>.from(json['missing_fields'] ?? []),
      extractionNotes: json['extraction_notes'],
      rawTextPreview: json['raw_text_preview'],
      // verification
      supplierVerified: json['supplier_verified'] as bool?,
      supplierId: json['supplier_id'] as int?,
      supplierCode: json['supplier_code'] as String?,
      importerVerified: json['importer_verified'] as bool?,
      importerDbId: json['importer_id'] as int?,
      importerCode: json['importer_code'] as String?,
      // warnings
      requiresReview: (json['requires_review'] ?? fields['requires_review']) == true,
      verificationStatus: (json['verification_status'] ?? fields['verification_status'])?.toString(),
      sumMismatchWarning: rawMismatch is Map ? Map<String, dynamic>.from(rawMismatch) : null,
      extractionWarnings: parsedWarnings,
      numberFormatAmbiguous: (json['number_format_ambiguous'] ?? fields['number_format_ambiguous']) == true,
    );
  }

  bool get isSuccess => extractionStatus == 'SUCCESS';
  bool get isPartial => extractionStatus == 'PARTIAL';
  bool get isFailed => extractionStatus == 'FAILED';
  bool get hasExtractionWarnings =>
      requiresReview ||
      sumMismatchWarning != null ||
      numberFormatAmbiguous ||
      extractionWarnings.isNotEmpty ||
      verificationStatus == 'mismatch' ||
      verificationStatus == 'unverifiable';
  int get confidencePercent => (confidenceScore * 100).round();

  SmartUploadResult copyWith({
    int? sessionId,
    String? sessionRef,
    String? moduleName,
    String? filename,
    String? fileType,
    String? extractionStatus,
    double? confidenceScore,
    Map<String, dynamic>? extractedFields,
    List<String>? missingFields,
    String? extractionNotes,
    String? rawTextPreview,
    bool? supplierVerified,
    int? supplierId,
    String? supplierCode,
    bool? importerVerified,
    int? importerDbId,
    String? importerCode,
    bool? requiresReview,
    String? verificationStatus,
    Map<String, dynamic>? sumMismatchWarning,
    List<Map<String, dynamic>>? extractionWarnings,
    bool? numberFormatAmbiguous,
  }) {
    return SmartUploadResult(
      sessionId: sessionId ?? this.sessionId,
      sessionRef: sessionRef ?? this.sessionRef,
      moduleName: moduleName ?? this.moduleName,
      filename: filename ?? this.filename,
      fileType: fileType ?? this.fileType,
      extractionStatus: extractionStatus ?? this.extractionStatus,
      confidenceScore: confidenceScore ?? this.confidenceScore,
      extractedFields: extractedFields ?? this.extractedFields,
      missingFields: missingFields ?? this.missingFields,
      extractionNotes: extractionNotes ?? this.extractionNotes,
      rawTextPreview: rawTextPreview ?? this.rawTextPreview,
      supplierVerified: supplierVerified ?? this.supplierVerified,
      supplierId: supplierId ?? this.supplierId,
      supplierCode: supplierCode ?? this.supplierCode,
      importerVerified: importerVerified ?? this.importerVerified,
      importerDbId: importerDbId ?? this.importerDbId,
      importerCode: importerCode ?? this.importerCode,
      requiresReview: requiresReview ?? this.requiresReview,
      verificationStatus: verificationStatus ?? this.verificationStatus,
      sumMismatchWarning: sumMismatchWarning ?? this.sumMismatchWarning,
      extractionWarnings: extractionWarnings ?? this.extractionWarnings,
      numberFormatAmbiguous: numberFormatAmbiguous ?? this.numberFormatAmbiguous,
    );
  }
}
