/// Multi-Leg Sailing Schedule Item Model
class MultiLegScheduleItemModel {
  final int legSequence;
  final String legType;
  final String transportMode;
  final String originPort;
  final String destinationPort;
  final String vesselName;
  final String voyageNumber;
  final String? carrierName;
  final String? plannedDepartureDate;
  final String? plannedArrivalDate;
  final String? actualDepartureDate;
  final String? actualArrivalDate;
  final int transitDays;
  final int delayVarianceDays;
  final String status;
  final String? notes;

  const MultiLegScheduleItemModel({
    this.legSequence = 1,
    this.legType = 'MAIN_CARRIAGE',
    this.transportMode = 'SEA',
    this.originPort = '',
    this.destinationPort = '',
    this.vesselName = '',
    this.voyageNumber = '',
    this.carrierName,
    this.plannedDepartureDate,
    this.plannedArrivalDate,
    this.actualDepartureDate,
    this.actualArrivalDate,
    this.transitDays = 0,
    this.delayVarianceDays = 0,
    this.status = 'ON_SCHEDULE',
    this.notes,
  });

  bool get isDelayed => delayVarianceDays > 0;
  bool get isOnSchedule => delayVarianceDays <= 0;
  bool get isCompleted =>
      actualArrivalDate != null && actualArrivalDate!.isNotEmpty;

  factory MultiLegScheduleItemModel.fromJson(Map<String, dynamic> json) {
    final rawVariance = json['delay_variance_days'] ?? json['variance_days'];
    int variance = 0;
    if (rawVariance is num) {
      variance = rawVariance.toInt();
    } else if (rawVariance != null) {
      variance = int.tryParse(rawVariance.toString()) ?? 0;
    }

    return MultiLegScheduleItemModel(
      legSequence: (json['leg_sequence'] as num?)?.toInt() ?? 1,
      legType: json['leg_type']?.toString() ?? 'MAIN_CARRIAGE',
      transportMode: json['transport_mode']?.toString() ?? 'SEA',
      originPort: json['origin_port']?.toString() ??
          json['from_port']?.toString() ??
          json['pol_name']?.toString() ??
          '',
      destinationPort: json['destination_port']?.toString() ??
          json['to_port']?.toString() ??
          json['pod_name']?.toString() ??
          '',
      vesselName: json['vessel_name']?.toString() ?? '',
      voyageNumber: json['voyage_number']?.toString() ?? '',
      carrierName: json['carrier_name']?.toString(),
      plannedDepartureDate: json['planned_departure_date']?.toString() ??
          json['etd']?.toString(),
      plannedArrivalDate: json['planned_arrival_date']?.toString() ??
          json['eta']?.toString(),
      actualDepartureDate: json['actual_departure_date']?.toString() ??
          json['atd']?.toString(),
      actualArrivalDate: json['actual_arrival_date']?.toString() ??
          json['ata']?.toString(),
      transitDays: (json['transit_days'] as num?)?.toInt() ?? 0,
      delayVarianceDays: variance,
      status: json['status']?.toString() ?? (variance > 0 ? 'DELAYED' : 'ON_SCHEDULE'),
      notes: json['notes']?.toString(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'leg_sequence': legSequence,
      'leg_type': legType,
      'transport_mode': transportMode,
      'origin_port': originPort,
      'destination_port': destinationPort,
      'vessel_name': vesselName,
      'voyage_number': voyageNumber,
      if (carrierName != null) 'carrier_name': carrierName,
      if (plannedDepartureDate != null)
        'planned_departure_date': plannedDepartureDate,
      if (plannedArrivalDate != null)
        'planned_arrival_date': plannedArrivalDate,
      if (actualDepartureDate != null)
        'actual_departure_date': actualDepartureDate,
      if (actualArrivalDate != null) 'actual_arrival_date': actualArrivalDate,
      'transit_days': transitDays,
      'delay_variance_days': delayVarianceDays,
      'status': status,
      if (notes != null) 'notes': notes,
    };
  }
}
