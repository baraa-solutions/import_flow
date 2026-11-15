/// Models for Dossier Export Confirmation
class DossierExportConfirmRequestModel {
  final int importFileId;
  final String exportedBy;
  final String exportFormat;
  final String? notes;

  DossierExportConfirmRequestModel({
    required this.importFileId,
    this.exportedBy = 'Finance & Logistics Controller',
    this.exportFormat = 'PDF & Excel Full Bundle',
    this.notes,
  });

  Map<String, dynamic> toJson() {
    return {
      'import_file_id': importFileId,
      'exported_by': exportedBy,
      'export_format': exportFormat,
      if (notes != null) 'notes': notes,
    };
  }
}

class DossierExportConfirmResponseModel {
  final bool success;
  final int importFileId;
  final String importFileCode;
  final String dossierExportedAt;
  final String dossierExportedBy;
  final double progressPercent;
  final String currentStage;
  final String currentModule;
  final String nextTaskCode;
  final String nextTaskTitle;
  final String message;

  DossierExportConfirmResponseModel({
    required this.success,
    required this.importFileId,
    required this.importFileCode,
    required this.dossierExportedAt,
    required this.dossierExportedBy,
    required this.progressPercent,
    required this.currentStage,
    required this.currentModule,
    required this.nextTaskCode,
    required this.nextTaskTitle,
    required this.message,
  });

  factory DossierExportConfirmResponseModel.fromJson(Map<String, dynamic> json) {
    return DossierExportConfirmResponseModel(
      success: json['success'] ?? false,
      importFileId: json['import_file_id'] ?? 0,
      importFileCode: json['import_file_code'] ?? '',
      dossierExportedAt: json['dossier_exported_at'] ?? '',
      dossierExportedBy: json['dossier_exported_by'] ?? '',
      progressPercent: (json['progress_percent'] as num?)?.toDouble() ?? 0.0,
      currentStage: json['current_stage'] ?? '',
      currentModule: json['current_module'] ?? '',
      nextTaskCode: json['next_task_code'] ?? '',
      nextTaskTitle: json['next_task_title'] ?? '',
      message: json['message'] ?? '',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'success': success,
      'import_file_id': importFileId,
      'import_file_code': importFileCode,
      'dossier_exported_at': dossierExportedAt,
      'dossier_exported_by': dossierExportedBy,
      'progress_percent': progressPercent,
      'current_stage': currentStage,
      'current_module': currentModule,
      'next_task_code': nextTaskCode,
      'next_task_title': nextTaskTitle,
      'message': message,
    };
  }
}
