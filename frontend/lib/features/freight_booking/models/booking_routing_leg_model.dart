/// Multi-leg routing leg data structure for complex and multimodal freight routes.
class BookingRoutingLegModel {
  final int legSequence;
  final String legType;
  final String transportMode;
  final String? originPort;
  final String? destinationPort;
  final String? vesselName;
  final String? voyageNumber;
  final String? carrierName;
  final String? etd;
  final String? eta;
  final String? atd;
  final String? ata;
  final int transitDays;
  final String? notes;

  const BookingRoutingLegModel({
    this.legSequence = 1,
    this.legType = 'MAIN_CARRIAGE',
    this.transportMode = 'SEA',
    this.originPort,
    this.destinationPort,
    this.vesselName,
    this.voyageNumber,
    this.carrierName,
    this.etd,
    this.eta,
    this.atd,
    this.ata,
    this.transitDays = 0,
    this.notes,
  });

  factory BookingRoutingLegModel.fromJson(Map<String, dynamic> json) {
    return BookingRoutingLegModel(
      legSequence: (json['leg_sequence'] as num?)?.toInt() ?? 1,
      legType: json['leg_type']?.toString() ?? 'MAIN_CARRIAGE',
      transportMode: json['transport_mode']?.toString() ?? 'SEA',
      originPort: json['origin_port']?.toString() ??
          json['from_port']?.toString() ??
          json['pol_name']?.toString(),
      destinationPort: json['destination_port']?.toString() ??
          json['to_port']?.toString() ??
          json['pod_name']?.toString(),
      vesselName: json['vessel_name']?.toString(),
      voyageNumber: json['voyage_number']?.toString(),
      carrierName: json['carrier_name']?.toString(),
      etd: json['etd']?.toString(),
      eta: json['eta']?.toString(),
      atd: json['atd']?.toString(),
      ata: json['ata']?.toString(),
      transitDays: (json['transit_days'] as num?)?.toInt() ?? 0,
      notes: json['notes']?.toString(),
    );
  }

  Map<String, dynamic> toJson() {
    final map = <String, dynamic>{
      'leg_sequence': legSequence,
      'leg_type': legType,
      'transport_mode': transportMode,
      'transit_days': transitDays,
    };
    if (originPort != null) map['origin_port'] = originPort;
    if (destinationPort != null) map['destination_port'] = destinationPort;
    if (vesselName != null) map['vessel_name'] = vesselName;
    if (voyageNumber != null) map['voyage_number'] = voyageNumber;
    if (carrierName != null) map['carrier_name'] = carrierName;
    if (etd != null) map['etd'] = etd;
    if (eta != null) map['eta'] = eta;
    if (atd != null) map['atd'] = atd;
    if (ata != null) map['ata'] = ata;
    if (notes != null) map['notes'] = notes;
    return map;
  }
}
