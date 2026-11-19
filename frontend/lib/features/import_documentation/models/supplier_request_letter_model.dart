class SupplierApprovedDocItemModel {
  final String documentType;
  final String documentName;
  final String? documentNumber;
  final String status;
  final String? approvedAt;
  final bool isMandatory;

  const SupplierApprovedDocItemModel({
    required this.documentType,
    required this.documentName,
    this.documentNumber,
    required this.status,
    this.approvedAt,
    this.isMandatory = true,
  });

  factory SupplierApprovedDocItemModel.fromJson(Map<String, dynamic> json) {
    return SupplierApprovedDocItemModel(
      documentType: json['document_type']?.toString() ?? '',
      documentName: json['document_name']?.toString() ?? '',
      documentNumber: json['document_number']?.toString(),
      status: json['status']?.toString() ?? 'APPROVED',
      approvedAt: json['approved_at']?.toString(),
      isMandatory: json['is_mandatory'] != false,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'document_type': documentType,
      'document_name': documentName,
      'document_number': documentNumber,
      'status': status,
      'approved_at': approvedAt,
      'is_mandatory': isMandatory,
    };
  }
}

class SupplierRequestStatusModel {
  final bool canGenerate;
  final String? cannotGenerateReason;
  final bool isApproved;
  final int importFileId;
  final String importFileCode;
  final String? supplierName;
  final String? supplierEmail;
  final String? acidNumber;
  final String? poNumber;
  final String? piNumber;
  final List<SupplierApprovedDocItemModel> approvedDocuments;
  final int? existingLetterId;
  final String? existingLetterCode;
  final bool requestSent;
  final String? sentDate;
  final String? sentMethod;
  final bool supplierResponded;
  final String? responseDate;
  final String? responseNotes;
  final String emailSubject;
  final String emailBody;
  final String mailtoLink;

  const SupplierRequestStatusModel({
    required this.canGenerate,
    this.cannotGenerateReason,
    required this.isApproved,
    required this.importFileId,
    required this.importFileCode,
    this.supplierName,
    this.supplierEmail,
    this.acidNumber,
    this.poNumber,
    this.piNumber,
    this.approvedDocuments = const [],
    this.existingLetterId,
    this.existingLetterCode,
    this.requestSent = false,
    this.sentDate,
    this.sentMethod,
    this.supplierResponded = false,
    this.responseDate,
    this.responseNotes,
    this.emailSubject = '',
    this.emailBody = '',
    this.mailtoLink = '',
  });

  factory SupplierRequestStatusModel.fromJson(Map<String, dynamic> json) {
    return SupplierRequestStatusModel(
      canGenerate: json['can_generate'] == true,
      cannotGenerateReason: json['cannot_generate_reason']?.toString(),
      isApproved: json['is_approved'] == true,
      importFileId: json['import_file_id'] is int ? json['import_file_id'] : int.tryParse(json['import_file_id']?.toString() ?? '0') ?? 0,
      importFileCode: json['import_file_code']?.toString() ?? '',
      supplierName: json['supplier_name']?.toString(),
      supplierEmail: json['supplier_email']?.toString(),
      acidNumber: json['acid_number']?.toString(),
      poNumber: json['po_number']?.toString(),
      piNumber: json['pi_number']?.toString(),
      approvedDocuments: (json['approved_documents'] as List<dynamic>? ?? [])
          .map((d) => SupplierApprovedDocItemModel.fromJson(d as Map<String, dynamic>))
          .toList(),
      existingLetterId: json['existing_letter_id'] is int ? json['existing_letter_id'] : int.tryParse(json['existing_letter_id']?.toString() ?? ''),
      existingLetterCode: json['existing_letter_code']?.toString(),
      requestSent: json['request_sent'] == true,
      sentDate: json['sent_date']?.toString(),
      sentMethod: json['sent_method']?.toString(),
      supplierResponded: json['supplier_responded'] == true,
      responseDate: json['response_date']?.toString(),
      responseNotes: json['response_notes']?.toString(),
      emailSubject: json['email_subject']?.toString() ?? '',
      emailBody: json['email_body']?.toString() ?? '',
      mailtoLink: json['mailto_link']?.toString() ?? '',
    );
  }
}

class MarkSupplierRequestSentModel {
  final int importFileId;
  final String sentDate;
  final String sentMethod;
  final String? followupDueDate;
  final bool supplierResponded;
  final String? responseDate;
  final String? responseNotes;
  final String? notes;

  const MarkSupplierRequestSentModel({
    required this.importFileId,
    required this.sentDate,
    this.sentMethod = 'Email',
    this.followupDueDate,
    this.supplierResponded = false,
    this.responseDate,
    this.responseNotes,
    this.notes,
  });

  Map<String, dynamic> toJson() {
    return {
      'import_file_id': importFileId,
      'sent_date': sentDate,
      'sent_method': sentMethod,
      'followup_due_date': followupDueDate,
      'supplier_responded': supplierResponded,
      'response_date': responseDate,
      'response_notes': responseNotes,
      'notes': notes,
    };
  }
}
