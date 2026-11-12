/// Container state at multi-leg transit touchpoints
enum TransshipmentContainerState {
  exportLoaded,
  inTransit,
  transshipmentDischarged,
  transshipmentLoaded,
  podDischarged;

  String label(bool isArabic) => switch (this) {
        TransshipmentContainerState.exportLoaded => isArabic
            ? 'تم الشحن بميناء المنشأ (Export Loaded)'
            : 'Export Loaded on Vessel',
        TransshipmentContainerState.inTransit =>
          isArabic ? 'في البحر (In Transit)' : 'In Transit',
        TransshipmentContainerState.transshipmentDischarged => isArabic
            ? 'تفريغ ترانزيت (Full Transshipment Discharged)'
            : 'Full Transshipment Discharged',
        TransshipmentContainerState.transshipmentLoaded => isArabic
            ? 'شحن ترانزيت (Full Transshipment Loaded)'
            : 'Full Transshipment Loaded',
        TransshipmentContainerState.podDischarged => isArabic
            ? 'تفريغ ميناء الوصول (Discharged at POD)'
            : 'Discharged at POD',
      };
}

/// Delay variance severity categories per leg
enum LegDelaySeverity {
  onSchedule,
  minorDelay,
  criticalRollover;

  String label(bool isArabic, int days) => switch (this) {
        LegDelaySeverity.onSchedule =>
          isArabic ? 'منتظمة (On Schedule)' : 'On Schedule',
        LegDelaySeverity.minorDelay => isArabic
            ? 'تأخير طفيف (+$days يوم)'
            : 'Minor Delay (+$days Days)',
        LegDelaySeverity.criticalRollover => isArabic
            ? 'ترحيل حرج (+$days يوم)'
            : 'Critical Rollover (+$days Days Delay)',
      };
}

/// Represents one oceanic or feeder leg in a multi-leg shipment journey
class TransshipmentLegModel {
  final int legOrder;
  final String legName;
  final String fromPortCode;
  final String fromPortName;
  final String toPortCode;
  final String toPortName;
  final String vesselName;
  final String? vesselImo;
  final String? voyageNumber;
  final String serviceName;
  final DateTime plannedEtd;
  final DateTime plannedEta;
  final DateTime? actualAtd;
  final DateTime? actualAta;
  final int dwellWindowDays;
  final TransshipmentContainerState containerState;
  final String? delayReason;
  final bool isFeeder;

  const TransshipmentLegModel({
    required this.legOrder,
    required this.legName,
    required this.fromPortCode,
    required this.fromPortName,
    required this.toPortCode,
    required this.toPortName,
    required this.vesselName,
    this.vesselImo,
    this.voyageNumber,
    required this.serviceName,
    required this.plannedEtd,
    required this.plannedEta,
    this.actualAtd,
    this.actualAta,
    this.dwellWindowDays = 0,
    this.containerState = TransshipmentContainerState.inTransit,
    this.delayReason,
    this.isFeeder = false,
  });

  /// Planned transit duration in days for this leg
  int get plannedTransitDays => plannedEta.difference(plannedEtd).inDays;

  /// Delay variance in days: Actual ATD/ATA - Planned ETD/ETA
  int get delayDays {
    if (actualAta != null) {
      final diff = actualAta!.difference(plannedEta).inDays;
      return diff > 0 ? diff : 0;
    }
    if (actualAtd != null) {
      final diff = actualAtd!.difference(plannedEtd).inDays;
      return diff > 0 ? diff : 0;
    }
    return 0;
  }

  /// Severity category based on delay variance
  LegDelaySeverity get severity {
    if (delayDays <= 0) return LegDelaySeverity.onSchedule;
    if (delayDays <= 2) return LegDelaySeverity.minorDelay;
    return LegDelaySeverity.criticalRollover;
  }

  /// True if actual arrival or departure is completed
  bool get isCompleted => actualAta != null;

  TransshipmentLegModel copyWith({
    DateTime? actualAtd,
    DateTime? actualAta,
    TransshipmentContainerState? containerState,
    String? delayReason,
  }) {
    return TransshipmentLegModel(
      legOrder: legOrder,
      legName: legName,
      fromPortCode: fromPortCode,
      fromPortName: fromPortName,
      toPortCode: toPortCode,
      toPortName: toPortName,
      vesselName: vesselName,
      vesselImo: vesselImo,
      voyageNumber: voyageNumber,
      serviceName: serviceName,
      plannedEtd: plannedEtd,
      plannedEta: plannedEta,
      actualAtd: actualAtd ?? this.actualAtd,
      actualAta: actualAta ?? this.actualAta,
      dwellWindowDays: dwellWindowDays,
      containerState: containerState ?? this.containerState,
      delayReason: delayReason ?? this.delayReason,
      isFeeder: isFeeder,
    );
  }

  factory TransshipmentLegModel.fromJson(Map<String, dynamic> json) {
    return TransshipmentLegModel(
      legOrder: json['leg_order'] as int? ?? 1,
      legName: json['leg_name'] as String? ?? 'Leg',
      fromPortCode: json['from_port_code'] as String? ?? '',
      fromPortName: json['from_port_name'] as String? ?? '',
      toPortCode: json['to_port_code'] as String? ?? '',
      toPortName: json['to_port_name'] as String? ?? '',
      vesselName: json['vessel_name'] as String? ?? '',
      vesselImo: json['vessel_imo'] as String?,
      voyageNumber: json['voyage_number'] as String?,
      serviceName: json['service_name'] as String? ?? '',
      plannedEtd: DateTime.tryParse(json['planned_etd'] as String? ?? '') ??
          DateTime(2026, 11, 21),
      plannedEta: DateTime.tryParse(json['planned_eta'] as String? ?? '') ??
          DateTime(2026, 11, 28),
      actualAtd: json['actual_atd'] != null
          ? DateTime.tryParse(json['actual_atd'] as String)
          : null,
      actualAta: json['actual_ata'] != null
          ? DateTime.tryParse(json['actual_ata'] as String)
          : null,
      dwellWindowDays: json['dwell_window_days'] as int? ?? 0,
      containerState: TransshipmentContainerState.values.firstWhere(
        (e) => e.name == (json['container_state'] as String?),
        orElse: () => TransshipmentContainerState.inTransit,
      ),
      delayReason: json['delay_reason'] as String?,
      isFeeder: json['is_feeder'] as bool? ?? false,
    );
  }

  Map<String, dynamic> toJson() => {
        'leg_order': legOrder,
        'leg_name': legName,
        'from_port_code': fromPortCode,
        'from_port_name': fromPortName,
        'to_port_code': toPortCode,
        'to_port_name': toPortName,
        'vessel_name': vesselName,
        'vessel_imo': vesselImo,
        'voyage_number': voyageNumber,
        'service_name': serviceName,
        'planned_etd': plannedEtd.toIso8601String(),
        'planned_eta': plannedEta.toIso8601String(),
        'actual_atd': actualAtd?.toIso8601String(),
        'actual_ata': actualAta?.toIso8601String(),
        'dwell_window_days': dwellWindowDays,
        'container_state': containerState.name,
        'delay_reason': delayReason,
        'is_feeder': isFeeder,
      };

  /// Specimen 3-Leg Journey matching Booking Baseline & Transshipment Requirements:
  /// - Leg 1: Antwerp (BEANR) -> Piraeus (GRPIR) | TRAIGUEN | EMX | 2026-11-21 -> 2026-11-28 (7 days)
  /// - Hub 1 Dwell: Piraeus (10 days, 2026-11-28 to 2026-12-09)
  /// - Leg 2: Piraeus (GRPIR) -> Port Said (EGPSD) | MAERSK WAKAYAMA | EM1 | 2026-12-09 -> 2026-12-10 (1 day)
  /// - Hub 2 Dwell: Port Said (4 days, 2026-12-10 to 2026-12-14)
  /// - Leg 3 (Feeder): Port Said (EGPSD) -> Alexandria (EGALY) | PAN GG | 2026-12-14 -> 2026-12-15 (1 day)
  /// - Baseline POD ETA: 2026-12-15 | Total transit: 24 days.
  static List<TransshipmentLegModel> sampleMultiLegRoute() => [
        TransshipmentLegModel(
          legOrder: 1,
          legName: 'Leg 1: Ocean',
          fromPortCode: 'BEANR',
          fromPortName: 'Antwerp',
          toPortCode: 'GRPIR',
          toPortName: 'Piraeus',
          vesselName: 'TRAIGUEN',
          serviceName: 'EMX',
          plannedEtd: DateTime(2026, 11, 21),
          plannedEta: DateTime(2026, 11, 28),
          actualAtd: DateTime(2026, 11, 21),
          actualAta: DateTime(2026, 11, 28),
          dwellWindowDays: 10,
          containerState: TransshipmentContainerState.transshipmentDischarged,
        ),
        TransshipmentLegModel(
          legOrder: 2,
          legName: 'Leg 2: Connecting Ocean',
          fromPortCode: 'GRPIR',
          fromPortName: 'Piraeus',
          toPortCode: 'EGPSD',
          toPortName: 'Port Said',
          vesselName: 'MAERSK WAKAYAMA',
          serviceName: 'EM1',
          plannedEtd: DateTime(2026, 12, 9),
          plannedEta: DateTime(2026, 12, 10),
          actualAtd: DateTime(2026, 12, 9),
          actualAta: DateTime(2026, 12, 10),
          dwellWindowDays: 4,
          containerState: TransshipmentContainerState.transshipmentDischarged,
        ),
        TransshipmentLegModel(
          legOrder: 3,
          legName: 'Leg 3 (Feeder)',
          fromPortCode: 'EGPSD',
          fromPortName: 'Port Said',
          toPortCode: 'EGALY',
          toPortName: 'Alexandria',
          vesselName: 'PAN GG',
          serviceName: 'FEEDER-NORTH',
          plannedEtd: DateTime(2026, 12, 14),
          plannedEta: DateTime(2026, 12, 15),
          containerState: TransshipmentContainerState.transshipmentLoaded,
          isFeeder: true,
        ),
      ];

  /// Direct single-vessel route sample
  static List<TransshipmentLegModel> sampleDirectRoute() => [
        TransshipmentLegModel(
          legOrder: 1,
          legName: 'Direct Ocean',
          fromPortCode: 'CNSHA',
          fromPortName: 'Shanghai',
          toPortCode: 'EGALY',
          toPortName: 'Alexandria',
          vesselName: 'MSC OSCAR',
          serviceName: 'SILK-EXPRESS',
          plannedEtd: DateTime(2026, 11, 10),
          plannedEta: DateTime(2026, 12, 5),
          actualAtd: DateTime(2026, 11, 10),
          containerState: TransshipmentContainerState.inTransit,
        ),
      ];
}
