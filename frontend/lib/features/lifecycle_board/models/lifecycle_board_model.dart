export 'live_logistics_tracking_model.dart';

import '../../../core/localization/system_messages/system_message_renderer.dart';
import '../../../core/localization/app_localizations.dart';

class PhaseSummaryModel {
  final int phaseId;
  final String titleEn;
  final String titleAr;
  final String colorHex;
  final List<String> stepCodes;
  final int totalActiveShipments;
  final Map<String, int> stepCounts;
  final int pendingShipmentsCount;
  final int delayedShipmentsCount;

  PhaseSummaryModel({
    required this.phaseId,
    required this.titleEn,
    required this.titleAr,
    required this.colorHex,
    required this.stepCodes,
    required this.totalActiveShipments,
    required this.stepCounts,
    this.pendingShipmentsCount = 0,
    this.delayedShipmentsCount = 0,
  });

  factory PhaseSummaryModel.fromJson(Map<String, dynamic> json) {
    return PhaseSummaryModel(
      phaseId: json['phase_id'] ?? 1,
      titleEn: json['title_en'] ?? '',
      titleAr: json['title_ar'] ?? '',
      colorHex: json['color_hex'] ?? '#3498DB',
      stepCodes: List<String>.from(json['step_codes'] ?? []),
      totalActiveShipments: json['total_active_shipments'] ?? 0,
      stepCounts: Map<String, int>.from(json['step_counts'] ?? {}),
      pendingShipmentsCount: json['pending_shipments_count'] ?? 0,
      delayedShipmentsCount: json['delayed_shipments_count'] ?? 0,
    );
  }
}

class ShipmentKpiMetricsModel {
  final double healthScore;
  final double freeTimeBurnPct;
  final int? freeDaysRemaining;
  final int overdueStepsCount;
  final double? costVariancePct;
  final String riskLevel;

  ShipmentKpiMetricsModel({
    required this.healthScore,
    required this.freeTimeBurnPct,
    this.freeDaysRemaining,
    required this.overdueStepsCount,
    this.costVariancePct,
    required this.riskLevel,
  });

  factory ShipmentKpiMetricsModel.fromJson(Map<String, dynamic> json) {
    return ShipmentKpiMetricsModel(
      healthScore: (json['health_score'] as num?)?.toDouble() ?? 0.0,
      freeTimeBurnPct: (json['free_time_burn_pct'] as num?)?.toDouble() ?? 0.0,
      freeDaysRemaining: json['free_days_remaining'] as int?,
      overdueStepsCount: json['overdue_steps_count'] as int? ?? 0,
      costVariancePct: (json['cost_variance_pct'] as num?)?.toDouble(),
      riskLevel: json['risk_level'] as String? ?? 'SAFE',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'health_score': healthScore,
      'free_time_burn_pct': freeTimeBurnPct,
      if (freeDaysRemaining != null) 'free_days_remaining': freeDaysRemaining,
      'overdue_steps_count': overdueStepsCount,
      if (costVariancePct != null) 'cost_variance_pct': costVariancePct,
      'risk_level': riskLevel,
    };
  }
}

class ShipmentStageCardModel {
  final String importFileCode;
  final String companyName;
  final String supplierName;
  final String? poNumber;
  final String? shipmentMode;
  final String? incotermCode;
  final String? priority;
  final double? estimatedCost;
  final String? estimatedCostCurrency;
  final String stepCode;
  final String stepNameEn;
  final String stepNameAr;
  final String? previousStepCode;
  final String? previousStepNameEn;
  final String? previousStepNameAr;
  final String? nextStepCode;
  final String? nextStepNameEn;
  final String? nextStepNameAr;
  final String status;
  final String? startedAt;
  final String? notes;
  /// System message code of [notes] (null for legacy rows / user notes).
  final String? msgCode;
  final Map<String, dynamic>? msgParams;
  final ShipmentKpiMetricsModel? kpiMetrics;
  final List<String> pendingStepCodes;
  final List<String> skippedStepCodes;

  ShipmentStageCardModel({
    required this.importFileCode,
    required this.companyName,
    required this.supplierName,
    this.poNumber,
    this.shipmentMode,
    this.incotermCode,
    this.priority,
    this.estimatedCost,
    this.estimatedCostCurrency,
    required this.stepCode,
    required this.stepNameEn,
    required this.stepNameAr,
    this.previousStepCode,
    this.previousStepNameEn,
    this.previousStepNameAr,
    this.nextStepCode,
    this.nextStepNameEn,
    this.nextStepNameAr,
    required this.status,
    this.startedAt,
    this.notes,
    this.msgCode,
    this.msgParams,
    this.kpiMetrics,
    this.pendingStepCodes = const [],
    this.skippedStepCodes = const [],
  });

  /// [notes] in the user's language; the stored text when there is no usable code.
  String? localizedNotes(AppLocalizations l10n) =>
      SystemMessageRenderer.tryRender(code: msgCode, params: msgParams, part: SystemMessagePart.note, l10n: l10n) ??
      notes;

  factory ShipmentStageCardModel.fromJson(Map<String, dynamic> json) {
    return ShipmentStageCardModel(
      importFileCode: json['import_file_code'] ?? '',
      companyName: json['company_name'] ?? '',
      supplierName: json['supplier_name'] ?? '',
      poNumber: json['po_number'],
      shipmentMode: json['shipment_mode'],
      incotermCode: json['incoterm_code'],
      priority: json['priority'],
      estimatedCost: (json['estimated_cost'] as num?)?.toDouble(),
      estimatedCostCurrency: json['estimated_cost_currency'],
      stepCode: json['step_code'] ?? '',
      stepNameEn: json['step_name_en'] ?? '',
      stepNameAr: json['step_name_ar'] ?? '',
      previousStepCode: json['previous_step_code'],
      previousStepNameEn: json['previous_step_name_en'],
      previousStepNameAr: json['previous_step_name_ar'],
      nextStepCode: json['next_step_code'],
      nextStepNameEn: json['next_step_name_en'],
      nextStepNameAr: json['next_step_name_ar'],
      status: json['status'] ?? 'In-Progress',
      startedAt: json['started_at'],
      notes: json['notes'],
      msgCode: SystemMessageRenderer.parseCode(json['msg_code']),
      msgParams: SystemMessageRenderer.parseParams(json['msg_params']),
      kpiMetrics: json['kpi_metrics'] != null && json['kpi_metrics'] is Map<String, dynamic>
          ? ShipmentKpiMetricsModel.fromJson(json['kpi_metrics'] as Map<String, dynamic>)
          : null,
      pendingStepCodes: (json['pending_step_codes'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? const [],
      skippedStepCodes: (json['skipped_step_codes'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? const [],
    );
  }
}

class LifecycleBoardSummaryModel {
  final List<PhaseSummaryModel> phases;
  final int totalActiveFiles;
  final List<ShipmentStageCardModel> allShipments;

  LifecycleBoardSummaryModel({
    required this.phases,
    required this.totalActiveFiles,
    required this.allShipments,
  });

  LifecycleBoardSummaryModel copyWith({
    List<PhaseSummaryModel>? phases,
    int? totalActiveFiles,
    List<ShipmentStageCardModel>? allShipments,
  }) {
    return LifecycleBoardSummaryModel(
      phases: phases ?? this.phases,
      totalActiveFiles: totalActiveFiles ?? this.totalActiveFiles,
      allShipments: allShipments ?? this.allShipments,
    );
  }

  factory LifecycleBoardSummaryModel.fromJson(Map<String, dynamic> json) {
    return LifecycleBoardSummaryModel(
      phases: (json['phases'] as List<dynamic>?)
              ?.map((e) => PhaseSummaryModel.fromJson(e as Map<String, dynamic>))
              .toList() ??
          [],
      totalActiveFiles: json['total_active_files'] ?? 0,
      allShipments: (json['all_shipments'] as List<dynamic>?)
              ?.map((e) => ShipmentStageCardModel.fromJson(e as Map<String, dynamic>))
              .toList() ??
          [],
    );
  }
}
