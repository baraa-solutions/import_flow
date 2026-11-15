/// Transshipment leg model for carrier freight booking multi-leg routing.
class TransshipmentLegModel {
  final int legSequence;
  final String legType; // 'mother_vessel', 'connecting_vessel', 'feeder_vessel'
  final String fromPort;
  final String toPort;
  final String vesselName;
  final String voyageNumber;
  final String serviceLoopCode; // e.g. 'EMX', 'EM1'
  final int transitDays;
  final int dwellWindowDays;
  final DateTime? plannedEtd;
  final DateTime? plannedEta;

  const TransshipmentLegModel({
    required this.legSequence,
    this.legType = 'mother_vessel',
    this.fromPort = '',
    this.toPort = '',
    this.vesselName = '',
    this.voyageNumber = '',
    this.serviceLoopCode = '',
    this.transitDays = 0,
    this.dwellWindowDays = 0,
    this.plannedEtd,
    this.plannedEta,
  });

  TransshipmentLegModel copyWith({
    int? legSequence,
    String? legType,
    String? fromPort,
    String? toPort,
    String? vesselName,
    String? voyageNumber,
    String? serviceLoopCode,
    int? transitDays,
    int? dwellWindowDays,
    DateTime? plannedEtd,
    DateTime? plannedEta,
  }) {
    return TransshipmentLegModel(
      legSequence: legSequence ?? this.legSequence,
      legType: legType ?? this.legType,
      fromPort: fromPort ?? this.fromPort,
      toPort: toPort ?? this.toPort,
      vesselName: vesselName ?? this.vesselName,
      voyageNumber: voyageNumber ?? this.voyageNumber,
      serviceLoopCode: serviceLoopCode ?? this.serviceLoopCode,
      transitDays: transitDays ?? this.transitDays,
      dwellWindowDays: dwellWindowDays ?? this.dwellWindowDays,
      plannedEtd: plannedEtd ?? this.plannedEtd,
      plannedEta: plannedEta ?? this.plannedEta,
    );
  }

  factory TransshipmentLegModel.fromJson(Map<String, dynamic> json) {
    return TransshipmentLegModel(
      legSequence: json['leg_sequence'] as int? ?? 1,
      legType: json['leg_type'] as String? ?? 'mother_vessel',
      fromPort: json['from_port'] as String? ?? '',
      toPort: json['to_port'] as String? ?? '',
      vesselName: json['vessel_name'] as String? ?? '',
      voyageNumber: json['voyage_number'] as String? ?? '',
      serviceLoopCode: json['service_loop_code'] as String? ?? '',
      transitDays: json['transit_days'] as int? ?? 0,
      dwellWindowDays: json['dwell_window_days'] as int? ?? 0,
      plannedEtd: json['planned_etd'] != null ? DateTime.tryParse(json['planned_etd'].toString()) : null,
      plannedEta: json['planned_eta'] != null ? DateTime.tryParse(json['planned_eta'].toString()) : null,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'leg_sequence': legSequence,
      'leg_type': legType,
      'from_port': fromPort,
      'to_port': toPort,
      'vessel_name': vesselName,
      'voyage_number': voyageNumber,
      'service_loop_code': serviceLoopCode,
      'transit_days': transitDays,
      'dwell_window_days': dwellWindowDays,
      'planned_etd': plannedEtd?.toIso8601String(),
      'planned_eta': plannedEta?.toIso8601String(),
    };
  }
}
