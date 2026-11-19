import 'package:flutter/foundation.dart';

/// Represents a Pre-Shipment Inspection Request (Step 7 / Step 22 linkage).
@immutable
class InspectionRequestModel {
  final int requestId;
  final String requestCode;
  final int importFileId;
  final String? importFileCode;
  final int? assessmentId;
  final bool isOverridden;
  final String? overrideReason;
  final int inspectionBodyId;
  final String inspectionBodyName;
  final String? inspectionAccreditationNumber;
  final String? inspectionScope;
  final List<int> poIds;
  final String? productSummary;
  final String? hsCode;
  final String? supplierName;
  final String? factoryName;
  final String? factoryCountry;
  final String? inspectionLocation;
  final String? requestedInspectionDate;
  final String? cargoReadyDate;
  final String? expectedLoadingDate;
  final String? standardSpecification;
  final String requestedCertificateType;
  final String? contactPersonName;
  final String? contactPersonPhone;
  final String? contactPersonEmail;
  final String status;
  final String? requestDate;
  final String? sentDate;
  final String? sendingMethod;
  final String? recipientEmail;
  final String? scheduledInspectionDate;
  final String? actualInspectionDate;
  final String? certificateNumber;
  final String? certificateIssueDate;
  final String? certificateExpiryDate;
  final int? formalLetterId;
  final String? formalLetterCode;
  final String? notes;
  final bool isActive;
  final String? createdAt;
  final String? createdBy;

  const InspectionRequestModel({
    required this.requestId,
    required this.requestCode,
    required this.importFileId,
    this.importFileCode,
    this.assessmentId,
    this.isOverridden = false,
    this.overrideReason,
    required this.inspectionBodyId,
    required this.inspectionBodyName,
    this.inspectionAccreditationNumber,
    this.inspectionScope,
    this.poIds = const [],
    this.productSummary,
    this.hsCode,
    this.supplierName,
    this.factoryName,
    this.factoryCountry,
    this.inspectionLocation,
    this.requestedInspectionDate,
    this.cargoReadyDate,
    this.expectedLoadingDate,
    this.standardSpecification,
    this.requestedCertificateType = 'COC',
    this.contactPersonName,
    this.contactPersonPhone,
    this.contactPersonEmail,
    this.status = 'Draft',
    this.requestDate,
    this.sentDate,
    this.sendingMethod,
    this.recipientEmail,
    this.scheduledInspectionDate,
    this.actualInspectionDate,
    this.certificateNumber,
    this.certificateIssueDate,
    this.certificateExpiryDate,
    this.formalLetterId,
    this.formalLetterCode,
    this.notes,
    this.isActive = true,
    this.createdAt,
    this.createdBy,
  });

  factory InspectionRequestModel.fromJson(Map<String, dynamic> json) {
    return InspectionRequestModel(
      requestId: json['request_id'] as int? ?? 0,
      requestCode: json['request_code'] as String? ?? '',
      importFileId: json['import_file_id'] as int? ?? 0,
      importFileCode: json['import_file_code'] as String?,
      assessmentId: json['assessment_id'] as int?,
      isOverridden: json['is_overridden'] as bool? ?? false,
      overrideReason: json['override_reason'] as String?,
      inspectionBodyId: json['inspection_body_id'] as int? ?? 0,
      inspectionBodyName: json['inspection_body_name'] as String? ?? '',
      inspectionAccreditationNumber: json['inspection_accreditation_number'] as String?,
      inspectionScope: json['inspection_scope'] as String?,
      poIds: (json['po_ids'] as List<dynamic>?)?.map((e) => e as int).toList() ?? const [],
      productSummary: json['product_summary'] as String?,
      hsCode: json['hs_code'] as String?,
      supplierName: json['supplier_name'] as String?,
      factoryName: json['factory_name'] as String?,
      factoryCountry: json['factory_country'] as String?,
      inspectionLocation: json['inspection_location'] as String?,
      requestedInspectionDate: json['requested_inspection_date'] as String?,
      cargoReadyDate: json['cargo_ready_date'] as String?,
      expectedLoadingDate: json['expected_loading_date'] as String?,
      standardSpecification: json['standard_specification'] as String?,
      requestedCertificateType: json['requested_certificate_type'] as String? ?? 'COC',
      contactPersonName: json['contact_person_name'] as String?,
      contactPersonPhone: json['contact_person_phone'] as String?,
      contactPersonEmail: json['contact_person_email'] as String?,
      status: json['status'] as String? ?? 'Draft',
      requestDate: json['request_date'] as String?,
      sentDate: json['sent_date'] as String?,
      sendingMethod: json['sending_method'] as String?,
      recipientEmail: json['recipient_email'] as String?,
      scheduledInspectionDate: json['scheduled_inspection_date'] as String?,
      actualInspectionDate: json['actual_inspection_date'] as String?,
      certificateNumber: json['certificate_number'] as String?,
      certificateIssueDate: json['certificate_issue_date'] as String?,
      certificateExpiryDate: json['certificate_expiry_date'] as String?,
      formalLetterId: json['formal_letter_id'] as int?,
      formalLetterCode: json['formal_letter_code'] as String?,
      notes: json['notes'] as String?,
      isActive: json['is_active'] as bool? ?? true,
      createdAt: json['created_at'] as String?,
      createdBy: json['created_by'] as String?,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'import_file_id': importFileId,
      'inspection_body_id': inspectionBodyId,
      'assessment_id': assessmentId,
      'is_overridden': isOverridden,
      'override_reason': overrideReason,
      'po_ids': poIds,
      'product_summary': productSummary,
      'hs_code': hsCode,
      'factory_name': factoryName,
      'factory_country': factoryCountry,
      'inspection_location': inspectionLocation,
      'requested_inspection_date': requestedInspectionDate,
      'cargo_ready_date': cargoReadyDate,
      'expected_loading_date': expectedLoadingDate,
      'standard_specification': standardSpecification,
      'requested_certificate_type': requestedCertificateType,
      'contact_person_name': contactPersonName,
      'contact_person_phone': contactPersonPhone,
      'contact_person_email': contactPersonEmail,
      'notes': notes,
    };
  }
}

/// Accredited inspection provider choice for dropdowns.
@immutable
class InspectionProviderOption {
  final int providerId;
  final String partnerName;
  final String? partnerCode;
  final String? accreditationNumber;
  final String? scope;
  final String? email;
  final String? contactPerson;

  const InspectionProviderOption({
    required this.providerId,
    required this.partnerName,
    this.partnerCode,
    this.accreditationNumber,
    this.scope,
    this.email,
    this.contactPerson,
  });

  factory InspectionProviderOption.fromJson(Map<String, dynamic> json) {
    return InspectionProviderOption(
      providerId: json['provider_id'] as int? ?? 0,
      partnerName: json['partner_name'] as String? ?? '',
      partnerCode: json['partner_code'] as String?,
      accreditationNumber: json['accreditation_number'] as String?,
      scope: json['scope'] as String?,
      email: json['email'] as String?,
      contactPerson: json['contact_person'] as String?,
    );
  }
}

/// Pre-fill payload gathered from study stage models.
@immutable
class InspectionRequestPrefill {
  final int importFileId;
  final String importFileCode;
  final bool inspectionRequiredMandated;
  final String? mandateNotes;
  final int? assessmentId;
  final String? supplierName;
  final String? supplierCountry;
  final List<int> poIds;
  final String? productSummary;
  final String? hsCode;
  final String? standardSpecification;
  final String? cargoReadyDate;
  final String? expectedLoadingDate;
  final List<InspectionProviderOption> accreditedAgencies;

  const InspectionRequestPrefill({
    required this.importFileId,
    required this.importFileCode,
    required this.inspectionRequiredMandated,
    this.mandateNotes,
    this.assessmentId,
    this.supplierName,
    this.supplierCountry,
    this.poIds = const [],
    this.productSummary,
    this.hsCode,
    this.standardSpecification,
    this.cargoReadyDate,
    this.expectedLoadingDate,
    this.accreditedAgencies = const [],
  });

  factory InspectionRequestPrefill.fromJson(Map<String, dynamic> json) {
    return InspectionRequestPrefill(
      importFileId: json['import_file_id'] as int? ?? 0,
      importFileCode: json['import_file_code'] as String? ?? '',
      inspectionRequiredMandated: json['inspection_required_mandated'] as bool? ?? false,
      mandateNotes: json['mandate_notes'] as String?,
      assessmentId: json['assessment_id'] as int?,
      supplierName: json['supplier_name'] as String?,
      supplierCountry: json['supplier_country'] as String?,
      poIds: (json['po_ids'] as List<dynamic>?)?.map((e) => e as int).toList() ?? const [],
      productSummary: json['product_summary'] as String?,
      hsCode: json['hs_code'] as String?,
      standardSpecification: json['standard_specification'] as String?,
      cargoReadyDate: json['cargo_ready_date'] as String?,
      expectedLoadingDate: json['expected_loading_date'] as String?,
      accreditedAgencies: (json['accredited_agencies'] as List<dynamic>?)
              ?.map((e) => InspectionProviderOption.fromJson(e as Map<String, dynamic>))
              .toList() ??
          const [],
    );
  }
}

/// Readiness assessment for release and study stages.
@immutable
class InspectionReadinessResult {
  final int importFileId;
  final bool inspectionMandated;
  final bool hasActiveRequest;
  final int? requestId;
  final String? requestCode;
  final String? status;
  final bool isReady;
  final List<String> blockers;
  final List<String> warnings;

  const InspectionReadinessResult({
    required this.importFileId,
    required this.inspectionMandated,
    required this.hasActiveRequest,
    this.requestId,
    this.requestCode,
    this.status,
    required this.isReady,
    this.blockers = const [],
    this.warnings = const [],
  });

  factory InspectionReadinessResult.fromJson(Map<String, dynamic> json) {
    return InspectionReadinessResult(
      importFileId: json['import_file_id'] as int? ?? 0,
      inspectionMandated: json['inspection_mandated'] as bool? ?? false,
      hasActiveRequest: json['has_active_request'] as bool? ?? false,
      requestId: json['request_id'] as int?,
      requestCode: json['request_code'] as String?,
      status: json['status'] as String?,
      isReady: json['is_ready'] as bool? ?? false,
      blockers: (json['blockers'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? const [],
      warnings: (json['warnings'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? const [],
    );
  }
}
