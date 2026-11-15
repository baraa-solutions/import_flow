/// 72-Hour Periodic Tracking SLA Pulse Model
class PeriodicTrackingSummaryModel {
  final String reviewStatus;
  final String? lastAuditTimestamp;
  final String? lastAuditedBy;
  final String? nextAuditDue;
  final int hoursSinceLastAudit;
  final int totalScheduleDriftDays;
  final String? containerNumber;
  final String? containerType;
  final String? currentLocationStatus;
  final String? facilityName;
  final String? carrierDeepLinkUrl;
  final String? carrierName;
  final String? vesselName;
  final String? voyageNumber;

  const PeriodicTrackingSummaryModel({
    this.reviewStatus = 'UP_TO_DATE',
    this.lastAuditTimestamp,
    this.lastAuditedBy,
    this.nextAuditDue,
    this.hoursSinceLastAudit = 0,
    this.totalScheduleDriftDays = 0,
    this.containerNumber,
    this.containerType,
    this.currentLocationStatus,
    this.facilityName,
    this.carrierDeepLinkUrl,
    this.carrierName,
    this.vesselName,
    this.voyageNumber,
  });

  bool get isUpToDate =>
      reviewStatus.toUpperCase() == 'UP_TO_DATE' || hoursSinceLastAudit < 48;
  bool get isDueToday =>
      reviewStatus.toUpperCase() == 'DUE_TODAY' ||
      (hoursSinceLastAudit >= 48 && hoursSinceLastAudit <= 72);
  bool get isOverdue =>
      reviewStatus.toUpperCase() == 'OVERDUE' || hoursSinceLastAudit > 72;

  factory PeriodicTrackingSummaryModel.fromJson(Map<String, dynamic> json) {
    return PeriodicTrackingSummaryModel(
      reviewStatus: json['review_status']?.toString() ?? 'UP_TO_DATE',
      lastAuditTimestamp: json['last_audit_timestamp']?.toString() ??
          json['last_audit_date']?.toString(),
      lastAuditedBy: json['last_audited_by']?.toString() ??
          json['audited_by']?.toString(),
      nextAuditDue: json['next_audit_due']?.toString(),
      hoursSinceLastAudit:
          (json['hours_since_last_audit'] as num?)?.toInt() ?? 0,
      totalScheduleDriftDays:
          (json['total_schedule_drift_days'] as num?)?.toInt() ??
              (json['drift_days'] as num?)?.toInt() ??
              0,
      containerNumber: json['container_number']?.toString() ??
          json['container_no']?.toString(),
      containerType: json['container_type']?.toString(),
      currentLocationStatus: json['current_location_status']?.toString() ??
          json['location_status']?.toString(),
      facilityName: json['facility_name']?.toString(),
      carrierDeepLinkUrl: json['carrier_deep_link_url']?.toString() ??
          json['tracking_url']?.toString(),
      carrierName: json['carrier_name']?.toString(),
      vesselName: json['vessel_name']?.toString(),
      voyageNumber: json['voyage_number']?.toString(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'review_status': reviewStatus,
      if (lastAuditTimestamp != null)
        'last_audit_timestamp': lastAuditTimestamp,
      if (lastAuditedBy != null) 'last_audited_by': lastAuditedBy,
      if (nextAuditDue != null) 'next_audit_due': nextAuditDue,
      'hours_since_last_audit': hoursSinceLastAudit,
      'total_schedule_drift_days': totalScheduleDriftDays,
      if (containerNumber != null) 'container_number': containerNumber,
      if (containerType != null) 'container_type': containerType,
      if (currentLocationStatus != null)
        'current_location_status': currentLocationStatus,
      if (facilityName != null) 'facility_name': facilityName,
      if (carrierDeepLinkUrl != null)
        'carrier_deep_link_url': carrierDeepLinkUrl,
      if (carrierName != null) 'carrier_name': carrierName,
      if (vesselName != null) 'vessel_name': vesselName,
      if (voyageNumber != null) 'voyage_number': voyageNumber,
    };
  }
}
