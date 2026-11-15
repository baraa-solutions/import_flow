class DemurrageExpiringAlertModel {
  final int trackingId;
  final String trackingCode;
  final int? importFileId;
  final String importFileCode;
  final String carrierName;
  final String billOfLadingNo;
  final String portName;
  final String deadlineDate;
  final int daysRemaining;

  const DemurrageExpiringAlertModel({
    required this.trackingId,
    required this.trackingCode,
    this.importFileId,
    required this.importFileCode,
    required this.carrierName,
    required this.billOfLadingNo,
    required this.portName,
    required this.deadlineDate,
    required this.daysRemaining,
  });

  factory DemurrageExpiringAlertModel.fromJson(Map<String, dynamic> json) {
    return DemurrageExpiringAlertModel(
      trackingId: (json['tracking_id'] as num?)?.toInt() ?? 0,
      trackingCode: json['tracking_code'] as String? ?? '',
      importFileId: (json['import_file_id'] as num?)?.toInt(),
      importFileCode: json['import_file_code'] as String? ?? '',
      carrierName: json['carrier_name'] as String? ?? '',
      billOfLadingNo: json['bill_of_lading_no'] as String? ?? '',
      portName: json['port_name'] as String? ?? '',
      deadlineDate: json['deadline_date'] as String? ?? '',
      daysRemaining: (json['days_remaining'] as num?)?.toInt() ?? 0,
    );
  }
}

class CostOverrunAlertModel {
  final int importFileId;
  final String importFileCode;
  final String supplierName;
  final double estimatedCostEgp;
  final double actualLandedCostEgp;
  final double variancePct;

  const CostOverrunAlertModel({
    required this.importFileId,
    required this.importFileCode,
    required this.supplierName,
    required this.estimatedCostEgp,
    required this.actualLandedCostEgp,
    required this.variancePct,
  });

  factory CostOverrunAlertModel.fromJson(Map<String, dynamic> json) {
    return CostOverrunAlertModel(
      importFileId: (json['import_file_id'] as num?)?.toInt() ?? 0,
      importFileCode: json['import_file_code'] as String? ?? '',
      supplierName: json['supplier_name'] as String? ?? '',
      estimatedCostEgp: (json['estimated_cost_egp'] as num?)?.toDouble() ?? 0.0,
      actualLandedCostEgp: (json['actual_landed_cost_egp'] as num?)?.toDouble() ?? 0.0,
      variancePct: (json['variance_pct'] as num?)?.toDouble() ?? 0.0,
    );
  }
}

class MissingDocAlertModel {
  final int documentId;
  final String documentCode;
  final int? importFileId;
  final String importFileCode;
  final String docName;
  final String status;

  const MissingDocAlertModel({
    required this.documentId,
    required this.documentCode,
    this.importFileId,
    required this.importFileCode,
    required this.docName,
    required this.status,
  });

  factory MissingDocAlertModel.fromJson(Map<String, dynamic> json) {
    return MissingDocAlertModel(
      documentId: (json['document_id'] as num?)?.toInt() ?? 0,
      documentCode: json['document_code'] as String? ?? '',
      importFileId: (json['import_file_id'] as num?)?.toInt(),
      importFileCode: json['import_file_code'] as String? ?? '',
      docName: json['doc_name'] as String? ?? '',
      status: json['status'] as String? ?? '',
    );
  }
}

class PulseActiveFileModel {
  final int importFileId;
  final String importFileCode;
  final String companyName;
  final String supplierName;
  final String currentStage;
  final String status;
  final double progressPercent;

  const PulseActiveFileModel({
    required this.importFileId,
    required this.importFileCode,
    required this.companyName,
    required this.supplierName,
    required this.currentStage,
    required this.status,
    required this.progressPercent,
  });

  factory PulseActiveFileModel.fromJson(Map<String, dynamic> json) {
    return PulseActiveFileModel(
      importFileId: (json['import_file_id'] as num?)?.toInt() ?? 0,
      importFileCode: json['import_file_code'] as String? ?? '',
      companyName: json['company_name'] as String? ?? '',
      supplierName: json['supplier_name'] as String? ?? '',
      currentStage: json['current_stage'] as String? ?? '',
      status: json['status'] as String? ?? '',
      progressPercent: (json['progress_percent'] as num?)?.toDouble() ?? 0.0,
    );
  }
}

class TodayPulseModel {
  final String date;
  final int activeFilesCount;
  final List<PulseActiveFileModel> activeFiles;
  final List<DemurrageExpiringAlertModel> demurrageAlerts;
  final List<CostOverrunAlertModel> costOverruns;
  final List<MissingDocAlertModel> missingDocs;
  final int criticalCount;
  final int warningCount;
  final int pendingClosureCount;

  const TodayPulseModel({
    required this.date,
    required this.activeFilesCount,
    required this.activeFiles,
    required this.demurrageAlerts,
    required this.costOverruns,
    required this.missingDocs,
    required this.criticalCount,
    required this.warningCount,
    required this.pendingClosureCount,
  });

  factory TodayPulseModel.fromJson(Map<String, dynamic> json) {
    final alerts = (json['alerts'] as Map<String, dynamic>?) ?? const {};
    final summary = (json['summary'] as Map<String, dynamic>?) ?? const {};
    return TodayPulseModel(
      date: json['date'] as String? ?? '',
      activeFilesCount: (json['active_files_count'] as num?)?.toInt() ?? 0,
      activeFiles: ((json['active_files'] as List<dynamic>?) ?? const [])
          .map((e) => PulseActiveFileModel.fromJson(e as Map<String, dynamic>))
          .toList(),
      demurrageAlerts: ((alerts['demurrage_expiring_48h'] as List<dynamic>?) ?? const [])
          .map((e) => DemurrageExpiringAlertModel.fromJson(e as Map<String, dynamic>))
          .toList(),
      costOverruns: ((alerts['cost_overruns'] as List<dynamic>?) ?? const [])
          .map((e) => CostOverrunAlertModel.fromJson(e as Map<String, dynamic>))
          .toList(),
      missingDocs: ((alerts['blocking_missing_docs'] as List<dynamic>?) ?? const [])
          .map((e) => MissingDocAlertModel.fromJson(e as Map<String, dynamic>))
          .toList(),
      criticalCount: (summary['critical'] as num?)?.toInt() ?? 0,
      warningCount: (summary['warning'] as num?)?.toInt() ?? 0,
      pendingClosureCount: (summary['pending_closure_files'] as num?)?.toInt() ?? 0,
    );
  }
}
