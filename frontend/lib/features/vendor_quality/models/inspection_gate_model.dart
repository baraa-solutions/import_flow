class CustomsPrecedentModel {
  final int importFileId;
  final String importFileCode;
  final String supplierName;
  final String? hsCode;
  final String? declaration46No;
  final String? declaration46Date;
  final String? psiAgency;
  final String? psiCertificateNumber;
  final String? psiResult;
  final bool isSampleDrawn;
  final String? samplingRecordNo;
  final String? sampleTestStatus;
  final String? releaseDate;

  const CustomsPrecedentModel({
    required this.importFileId,
    required this.importFileCode,
    required this.supplierName,
    this.hsCode,
    this.declaration46No,
    this.declaration46Date,
    this.psiAgency,
    this.psiCertificateNumber,
    this.psiResult,
    this.isSampleDrawn = false,
    this.samplingRecordNo,
    this.sampleTestStatus,
    this.releaseDate,
  });

  factory CustomsPrecedentModel.fromJson(Map<String, dynamic> json) {
    return CustomsPrecedentModel(
      importFileId: json['import_file_id'] as int? ?? 0,
      importFileCode: json['import_file_code'] as String? ?? '',
      supplierName: json['supplier_name'] as String? ?? '',
      hsCode: json['hs_code'] as String?,
      declaration46No: json['declaration_46_no'] as String?,
      declaration46Date: json['declaration_46_date'] as String?,
      psiAgency: json['psi_agency'] as String?,
      psiCertificateNumber: json['psi_certificate_number'] as String?,
      psiResult: json['psi_result'] as String?,
      isSampleDrawn: json['is_sample_drawn'] as bool? ?? false,
      samplingRecordNo: json['sampling_record_no'] as String?,
      sampleTestStatus: json['sample_test_status'] as String?,
      releaseDate: json['release_date'] as String?,
    );
  }

  Map<String, dynamic> toJson() => {
    'import_file_id': importFileId,
    'import_file_code': importFileCode,
    'supplier_name': supplierName,
    'hs_code': hsCode,
    'declaration_46_no': declaration46No,
    'declaration_46_date': declaration46Date,
    'psi_agency': psiAgency,
    'psi_certificate_number': psiCertificateNumber,
    'psi_result': psiResult,
    'is_sample_drawn': isSampleDrawn,
    'sampling_record_no': samplingRecordNo,
    'sample_test_status': sampleTestStatus,
    'release_date': releaseDate,
  };
}

class InspectionItemDecisionModel {
  final String hsCode;
  final String? description;
  final String? factoryName;
  final String? countryOfOrigin;
  final bool requiresPsiRegulatory;
  final String scopeStatus;
  final bool requiresIlac;
  final String reasonAr;
  final String reasonEn;

  const InspectionItemDecisionModel({
    required this.hsCode,
    this.description,
    this.factoryName,
    this.countryOfOrigin,
    required this.requiresPsiRegulatory,
    required this.scopeStatus,
    required this.requiresIlac,
    required this.reasonAr,
    required this.reasonEn,
  });

  factory InspectionItemDecisionModel.fromJson(Map<String, dynamic> json) {
    return InspectionItemDecisionModel(
      hsCode: json['hs_code']?.toString() ?? '',
      description: json['description']?.toString(),
      factoryName: json['factory_name']?.toString(),
      countryOfOrigin: json['country_of_origin']?.toString(),
      requiresPsiRegulatory: json['requires_psi_regulatory'] as bool? ?? false,
      scopeStatus: json['scope_status']?.toString() ?? '',
      requiresIlac: json['requires_ilac'] as bool? ?? false,
      reasonAr: json['reason_ar']?.toString() ?? '',
      reasonEn: json['reason_en']?.toString() ?? '',
    );
  }
}

class InspectionGateResultModel {
  final String decision;
  final String decisionBadge;
  final String action;
  final String reasonAr;
  final String reasonEn;
  final int? importFileId;
  final String? importFileCode;
  final int? purchaseOrderId;
  final String? poNumber;
  final int? supplierId;
  final String? supplierName;
  final bool isDecree43;
  final bool isWhiteList;
  final bool hasIso;
  final bool isIsoValid;
  final String? isoStatus;
  final String? isoNumber;
  final bool requiresIlac;
  final List<InspectionItemDecisionModel> itemDecisions;
  final List<String> hsCodes;
  final bool requiresPsiRegulatory;
  final String? regulatoryAgency;
  final String? regulatoryNotes;
  final bool precedentFound;
  final CustomsPrecedentModel? precedentDetails;
  final int precedentsCount;

  const InspectionGateResultModel({
    required this.decision,
    required this.decisionBadge,
    required this.action,
    required this.reasonAr,
    required this.reasonEn,
    this.importFileId,
    this.importFileCode,
    this.purchaseOrderId,
    this.poNumber,
    this.supplierId,
    this.supplierName,
    required this.isDecree43,
    required this.isWhiteList,
    required this.hasIso,
    this.isIsoValid = false,
    this.isoStatus,
    this.isoNumber,
    this.requiresIlac = false,
    this.itemDecisions = const [],
    required this.hsCodes,
    required this.requiresPsiRegulatory,
    this.regulatoryAgency,
    this.regulatoryNotes,
    required this.precedentFound,
    this.precedentDetails,
    required this.precedentsCount,
  });

  factory InspectionGateResultModel.fromJson(Map<String, dynamic> json) {
    return InspectionGateResultModel(
      decision: json['decision'] as String? ?? 'MANDATORY_PSI',
      decisionBadge: json['decision_badge'] as String? ?? 'MANDATORY',
      action: json['action'] as String? ?? 'REQUIRE_PSI_CERTIFICATE',
      reasonAr: json['reason_ar'] as String? ?? '',
      reasonEn: json['reason_en'] as String? ?? '',
      importFileId: json['import_file_id'] as int?,
      importFileCode: json['import_file_code'] as String?,
      purchaseOrderId: json['purchase_order_id'] as int?,
      poNumber: json['po_number'] as String?,
      supplierId: json['supplier_id'] as int?,
      supplierName: json['supplier_name'] as String?,
      isDecree43: json['is_decree_43'] as bool? ?? false,
      isWhiteList: json['is_white_list'] as bool? ?? false,
      hasIso: json['has_iso'] as bool? ?? false,
      isIsoValid: json['is_iso_valid'] as bool? ?? (json['has_iso'] as bool? ?? false),
      isoStatus: json['iso_status'] as String?,
      isoNumber: json['iso_number'] as String?,
      requiresIlac: json['requires_ilac'] as bool? ?? false,
      itemDecisions: (json['item_decisions'] as List<dynamic>?)
              ?.whereType<Map<String, dynamic>>()
              .map(InspectionItemDecisionModel.fromJson)
              .toList() ??
          const [],
      hsCodes: (json['hs_codes'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? [],
      requiresPsiRegulatory: json['requires_psi_regulatory'] as bool? ?? false,
      regulatoryAgency: json['regulatory_agency'] as String?,
      regulatoryNotes: json['regulatory_notes'] as String?,
      precedentFound: json['precedent_found'] as bool? ?? false,
      precedentDetails: json['precedent_details'] != null
          ? CustomsPrecedentModel.fromJson(json['precedent_details'] as Map<String, dynamic>)
          : null,
      precedentsCount: json['precedents_count'] as int? ?? 0,
    );
  }

  bool get isExemptOrWaived =>
      decision == 'EXEMPT_NON_REGULATED' ||
      decision == 'EXEMPT_WHITE_LIST' ||
      decision == 'VALID_PRECEDENT_EXISTS';
}

class ApplyInspectionDecisionResponseModel {
  final bool success;
  final String messageAr;
  final String messageEn;
  final int? assessmentId;
  final String? assessmentCode;
  final String psiResult;
  final bool stageUpdated;

  const ApplyInspectionDecisionResponseModel({
    required this.success,
    required this.messageAr,
    required this.messageEn,
    this.assessmentId,
    this.assessmentCode,
    required this.psiResult,
    required this.stageUpdated,
  });

  factory ApplyInspectionDecisionResponseModel.fromJson(Map<String, dynamic> json) {
    return ApplyInspectionDecisionResponseModel(
      success: json['success'] as bool? ?? false,
      messageAr: json['message_ar'] as String? ?? '',
      messageEn: json['message_en'] as String? ?? '',
      assessmentId: json['assessment_id'] as int?,
      assessmentCode: json['assessment_code'] as String?,
      psiResult: json['psi_result'] as String? ?? '',
      stageUpdated: json['stage_updated'] as bool? ?? false,
    );
  }
}
