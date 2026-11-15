/// Data models for Air Freight Shipments & Draft AWB Review Sessions.
class AirShipmentRecordModel {
  final int recordId;
  final String recordCode;
  final int importFileId;
  final int? bookingId;
  final String? masterAwb;
  final String? houseAwb;
  final String? airlineName;
  final String? airlineCode;
  final String? flightNumber;
  final String? originAirport;
  final String? destinationAirport;
  final String? departureDate;
  final String? arrivalDate;
  final double actualWeightKg;
  final double chargeableWeightKg;
  final double ratePerKg;
  final double freightTotalAmount;
  final String currency;
  final String? airportTerminalName;
  final int freeStorageDays;
  final double dailyStorageRate;
  final double handlingFee;
  final double xrayFee;
  final String? airReleaseNumber;
  final double airReleaseFee;
  final String status;
  final String? notes;

  const AirShipmentRecordModel({
    required this.recordId,
    required this.recordCode,
    required this.importFileId,
    this.bookingId,
    this.masterAwb,
    this.houseAwb,
    this.airlineName,
    this.airlineCode,
    this.flightNumber,
    this.originAirport,
    this.destinationAirport,
    this.departureDate,
    this.arrivalDate,
    required this.actualWeightKg,
    required this.chargeableWeightKg,
    required this.ratePerKg,
    required this.freightTotalAmount,
    required this.currency,
    this.airportTerminalName,
    required this.freeStorageDays,
    required this.dailyStorageRate,
    required this.handlingFee,
    required this.xrayFee,
    this.airReleaseNumber,
    required this.airReleaseFee,
    required this.status,
    this.notes,
  });

  factory AirShipmentRecordModel.fromJson(Map<String, dynamic> json) {
    return AirShipmentRecordModel(
      recordId: json['record_id'] as int,
      recordCode: json['record_code'] as String? ?? '',
      importFileId: json['import_file_id'] as int? ?? 0,
      bookingId: json['booking_id'] as int?,
      masterAwb: json['master_awb'] as String?,
      houseAwb: json['house_awb'] as String?,
      airlineName: json['airline_name'] as String?,
      airlineCode: json['airline_code'] as String?,
      flightNumber: json['flight_number'] as String?,
      originAirport: json['origin_airport'] as String?,
      destinationAirport: json['destination_airport'] as String?,
      departureDate: json['departure_date'] as String?,
      arrivalDate: json['arrival_date'] as String?,
      actualWeightKg: (json['actual_weight_kg'] as num?)?.toDouble() ?? 0.0,
      chargeableWeightKg: (json['chargeable_weight_kg'] as num?)?.toDouble() ?? 0.0,
      ratePerKg: (json['rate_per_kg'] as num?)?.toDouble() ?? 0.0,
      freightTotalAmount: (json['freight_total_amount'] as num?)?.toDouble() ?? 0.0,
      currency: json['currency'] as String? ?? 'USD',
      airportTerminalName: json['airport_terminal_name'] as String?,
      freeStorageDays: (json['free_storage_days'] as num?)?.toInt() ?? 0,
      dailyStorageRate: (json['daily_storage_rate'] as num?)?.toDouble() ?? 0.0,
      handlingFee: (json['handling_fee'] as num?)?.toDouble() ?? 0.0,
      xrayFee: (json['xray_fee'] as num?)?.toDouble() ?? 0.0,
      airReleaseNumber: json['air_release_number'] as String?,
      airReleaseFee: (json['air_release_fee'] as num?)?.toDouble() ?? 0.0,
      status: json['status'] as String? ?? 'DRAFT',
      notes: json['notes'] as String?,
    );
  }
}

class DraftAwbReviewSessionModel {
  final int sessionId;
  final String sessionCode;
  final int importFileId;
  final int? airRecordId;
  final String? draftAwbNumber;
  final String awbType;
  final String? shipperName;
  final String? consigneeName;
  final String? flightInfo;
  final double grossWeightKg;
  final double chargeableWeightKg;
  final String status;
  final String? notes;

  const DraftAwbReviewSessionModel({
    required this.sessionId,
    required this.sessionCode,
    required this.importFileId,
    this.airRecordId,
    this.draftAwbNumber,
    required this.awbType,
    this.shipperName,
    this.consigneeName,
    this.flightInfo,
    required this.grossWeightKg,
    required this.chargeableWeightKg,
    required this.status,
    this.notes,
  });

  factory DraftAwbReviewSessionModel.fromJson(Map<String, dynamic> json) {
    return DraftAwbReviewSessionModel(
      sessionId: json['session_id'] as int,
      sessionCode: json['session_code'] as String? ?? '',
      importFileId: json['import_file_id'] as int? ?? 0,
      airRecordId: json['air_record_id'] as int?,
      draftAwbNumber: json['draft_awb_number'] as String?,
      awbType: json['awb_type'] as String? ?? 'MASTER',
      shipperName: json['shipper_name'] as String?,
      consigneeName: json['consignee_name'] as String?,
      flightInfo: json['flight_info'] as String?,
      grossWeightKg: (json['gross_weight_kg'] as num?)?.toDouble() ?? 0.0,
      chargeableWeightKg: (json['chargeable_weight_kg'] as num?)?.toDouble() ?? 0.0,
      status: json['status'] as String? ?? 'PENDING_REVIEW',
      notes: json['notes'] as String?,
    );
  }
}
