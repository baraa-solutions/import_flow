/// Section summary model for CLO-03 Comprehensive Shipment Dossier Export
class DossierSectionSummaryModel {
  final String sectionCode;
  final String sectionNameEn;
  final String sectionNameAr;
  final String status;
  final String statusAr;
  final Map<String, dynamic> details;

  DossierSectionSummaryModel({
    required this.sectionCode,
    required this.sectionNameEn,
    required this.sectionNameAr,
    required this.status,
    required this.statusAr,
    this.details = const {},
  });

  factory DossierSectionSummaryModel.fromJson(Map<String, dynamic> json) {
    return DossierSectionSummaryModel(
      sectionCode: json['section_code'] ?? '',
      sectionNameEn: json['section_name_en'] ?? '',
      sectionNameAr: json['section_name_ar'] ?? '',
      status: json['status'] ?? 'PENDING',
      statusAr: json['status_ar'] ?? '',
      details: json['details'] as Map<String, dynamic>? ?? {},
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'section_code': sectionCode,
      'section_name_en': sectionNameEn,
      'section_name_ar': sectionNameAr,
      'status': status,
      'status_ar': statusAr,
      'details': details,
    };
  }
}
