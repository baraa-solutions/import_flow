export 'live_radar_overview_model.dart';
export 'tracking_sla_status.dart';
export 'transshipment_leg_model.dart';
export 'waypoint_model.dart';

import 'tracking_sla_status.dart';
import 'transshipment_leg_model.dart';
import 'waypoint_model.dart';

class ShipmentTrackingModel {
  final int trackingId;
  final String trackingCode;
  final int importFileId;
  final int? bookingId;
  final int vesselId;
  final String? vesselName;
  final String? vesselImo;
  final String? shippingLineName;
  final String? voyageNumber;
  final String polPortCode;
  final String polPortName;
  final String podPortCode;
  final String podPortName;
  final DateTime? scheduledDeparture;
  final DateTime? actualDeparture;
  final DateTime? scheduledArrival;
  final DateTime? estimatedArrival;
  final DateTime? actualArrival;
  final String trackingMilestone;
  final double voyageProgressPct;
  final double delayHours;
  final String delaySeverity;
  final double? currentLatitude;
  final double? currentLongitude;
  final double? currentSpeedKnots;
  final double? currentCourseDegrees;
  final String? currentNavStatus;
  final String? currentZone;
  final double? distanceRemainingNm;
  final List<WaypointModel> routeWaypoints;
  final DateTime? lastPolledAt;
  final int? demurrageTrackingId;
  final String? demurrageTrackingCode;
  final String? demurrageStatus;
  final String? demurrageDischargeDate;
  final bool demurrageClockStarted;

  // 72-Hour Periodic Review & Track and Trace Fields
  final String? importFileCode;
  final String? blNumber;
  final String? projectName;
  final String? currentLocationStatus;
  final String? handlingFacility;
  final String? latestMove;
  final DateTime? lastFollowUpDate;
  final DateTime? nextFollowUpDate;
  final DateTime? estimatedSiteDeliveryDate;
  final String? notes;

  // Multi-Leg Transshipment Sync & Baseline Schedule
  final List<TransshipmentLegModel> legs;
  final DateTime? baselinePodEta;

  // External Tracking Source & Sync Metadata (W2.5)
  final String trackingSourceMode;
  final bool isLiveTracking;
  final DateTime? lastSyncAt;
  final String lastSyncStatus;
  final String? syncError;

  ShipmentTrackingModel({
    required this.trackingId,
    required this.trackingCode,
    required this.importFileId,
    this.bookingId,
    required this.vesselId,
    this.vesselName,
    this.vesselImo,
    this.shippingLineName,
    this.voyageNumber,
    required this.polPortCode,
    required this.polPortName,
    required this.podPortCode,
    required this.podPortName,
    this.scheduledDeparture,
    this.actualDeparture,
    this.scheduledArrival,
    this.estimatedArrival,
    this.actualArrival,
    required this.trackingMilestone,
    required this.voyageProgressPct,
    required this.delayHours,
    required this.delaySeverity,
    this.currentLatitude,
    this.currentLongitude,
    this.currentSpeedKnots,
    this.currentCourseDegrees,
    this.currentNavStatus,
    this.currentZone,
    this.distanceRemainingNm,
    required this.routeWaypoints,
    this.lastPolledAt,
    this.demurrageTrackingId,
    this.demurrageTrackingCode,
    this.demurrageStatus,
    this.demurrageDischargeDate,
    this.demurrageClockStarted = false,
    this.importFileCode,
    this.blNumber,
    this.projectName,
    this.currentLocationStatus,
    this.handlingFacility,
    this.latestMove,
    this.lastFollowUpDate,
    this.nextFollowUpDate,
    this.estimatedSiteDeliveryDate,
    this.notes,
    this.legs = const [],
    this.baselinePodEta,
    this.trackingSourceMode = 'MOCK',
    this.isLiveTracking = false,
    this.lastSyncAt,
    this.lastSyncStatus = 'MOCK',
    this.syncError,
  });

  String get effectiveShipmentCode =>
      (importFileCode != null && importFileCode!.isNotEmpty)
          ? importFileCode!
          : (trackingCode.isNotEmpty
              ? trackingCode
              : 'IMP-${importFileId.toString().padLeft(4, '0')}');

  String get effectiveBlNumber => (blNumber != null && blNumber!.isNotEmpty)
      ? blNumber!
      : (voyageNumber != null && voyageNumber!.isNotEmpty
          ? voyageNumber!
          : 'MEDU${importFileId}8412');

  String get effectiveProjectName =>
      (projectName != null && projectName!.isNotEmpty)
          ? projectName!
          : 'مشروع التوريدات المركزي';

  String get effectiveLocationStatus =>
      (currentLocationStatus != null && currentLocationStatus!.isNotEmpty)
          ? currentLocationStatus!
          : trackingMilestone;

  DateTime get effectiveLastFollowUp =>
      lastFollowUpDate ??
      lastPolledAt ??
      DateTime.now().subtract(const Duration(hours: 18));

  DateTime get effectiveNextFollowUp =>
      nextFollowUpDate ?? effectiveLastFollowUp.add(const Duration(days: 3));

  // Multi-Leg Transshipment & Route Type Properties
  bool get isDirectRoute => legs.isEmpty || legs.length <= 1;

  int get transshipmentCount => isDirectRoute ? 0 : (legs.length - 1);

  List<String> get transshipmentHubNames {
    if (isDirectRoute) return const [];
    return [for (int i = 0; i < legs.length - 1; i++) legs[i].toPortName];
  }

  /// Cumulative delay variance in days across all legs
  int get totalDelayDays {
    if (legs.isEmpty) return (delayHours / 24).round();
    int maxDelay = 0;
    for (final leg in legs) {
      if (leg.delayDays > maxDelay) maxDelay = leg.delayDays;
    }
    return maxDelay > 0 ? maxDelay : (delayHours / 24).round();
  }

  /// Initial booking schedule as reference baseline
  DateTime get effectiveBaselinePodEta =>
      baselinePodEta ??
      (legs.isNotEmpty ? legs.last.plannedEta : (scheduledArrival ?? DateTime(2026, 12, 15)));

  /// Dynamically recalculated Final POD ETA based on cascading delay ripple
  DateTime? get effectivePodEta {
    if (estimatedArrival != null) return estimatedArrival;
    final base = effectiveBaselinePodEta;
    final delay = totalDelayDays;
    return delay > 0 ? base.add(Duration(days: delay)) : base;
  }

  /// Dynamic Site Delivery Date = POD ETA + 5 (Form 4) + 7 (Customs) + 1 (Inland) = POD ETA + 13 days
  DateTime? get effectiveSiteDelivery =>
      estimatedSiteDeliveryDate ??
      (effectivePodEta?.add(const Duration(days: 13)));

  TrackingSlaStatus get slaStatus {
    final now = DateTime.now();
    final next = effectiveNextFollowUp;
    if (now.isAfter(next)) return TrackingSlaStatus.overdue;
    if (next.difference(now).inHours <= 24) return TrackingSlaStatus.dueToday;
    return TrackingSlaStatus.upToDate;
  }

  ShipmentTrackingModel copyWithFollowUp({
    String? currentLocationStatus,
    String? handlingFacility,
    String? latestMove,
    DateTime? updatedPodEta,
    DateTime? lastFollowUpDate,
    DateTime? nextFollowUpDate,
    DateTime? estimatedSiteDeliveryDate,
    String? notes,
    List<TransshipmentLegModel>? updatedLegs,
  }) {
    return ShipmentTrackingModel(
      trackingId: trackingId,
      trackingCode: trackingCode,
      importFileId: importFileId,
      bookingId: bookingId,
      vesselId: vesselId,
      vesselName: vesselName,
      vesselImo: vesselImo,
      shippingLineName: shippingLineName,
      voyageNumber: voyageNumber,
      polPortCode: polPortCode,
      polPortName: polPortName,
      podPortCode: podPortCode,
      podPortName: podPortName,
      scheduledDeparture: scheduledDeparture,
      actualDeparture: actualDeparture,
      scheduledArrival: scheduledArrival,
      estimatedArrival: updatedPodEta ?? estimatedArrival,
      actualArrival: actualArrival,
      trackingMilestone: trackingMilestone,
      voyageProgressPct: voyageProgressPct,
      delayHours: delayHours,
      delaySeverity: delaySeverity,
      currentLatitude: currentLatitude,
      currentLongitude: currentLongitude,
      currentSpeedKnots: currentSpeedKnots,
      currentCourseDegrees: currentCourseDegrees,
      currentNavStatus: currentNavStatus,
      currentZone: currentZone,
      distanceRemainingNm: distanceRemainingNm,
      routeWaypoints: routeWaypoints,
      lastPolledAt: lastPolledAt,
      demurrageTrackingId: demurrageTrackingId,
      demurrageTrackingCode: demurrageTrackingCode,
      demurrageStatus: demurrageStatus,
      demurrageDischargeDate: demurrageDischargeDate,
      demurrageClockStarted: demurrageClockStarted,
      importFileCode: importFileCode,
      blNumber: blNumber,
      projectName: projectName,
      currentLocationStatus: currentLocationStatus ?? this.currentLocationStatus,
      handlingFacility: handlingFacility ?? this.handlingFacility,
      latestMove: latestMove ?? this.latestMove,
      lastFollowUpDate: lastFollowUpDate ?? this.lastFollowUpDate,
      nextFollowUpDate: nextFollowUpDate ?? this.nextFollowUpDate,
      estimatedSiteDeliveryDate: estimatedSiteDeliveryDate ?? this.estimatedSiteDeliveryDate,
      notes: notes ?? this.notes,
      legs: updatedLegs ?? legs,
      baselinePodEta: baselinePodEta,
      trackingSourceMode: trackingSourceMode,
      isLiveTracking: isLiveTracking,
      lastSyncAt: lastSyncAt,
      lastSyncStatus: lastSyncStatus,
      syncError: syncError,
    );
  }

  factory ShipmentTrackingModel.fromJson(Map<String, dynamic> json) {
    List<WaypointModel> waypoints = [];
    if (json['route_waypoints'] is List) {
      waypoints = (json['route_waypoints'] as List)
          .whereType<Map<String, dynamic>>()
          .map((w) => WaypointModel.fromJson(w))
          .toList();
    }

    List<TransshipmentLegModel> legs = [];
    final rawLegs = json['legs'] ?? json['transshipment_legs'];
    if (rawLegs is List) {
      legs = rawLegs
          .whereType<Map<String, dynamic>>()
          .map((l) => TransshipmentLegModel.fromJson(l))
          .toList();
    }

    final polledAt = _parseDate(json['last_polled_at']);
    final lastFollowUp = _parseDate(json['last_follow_up_date']) ??
        _parseDate(json['last_follow_up_at']) ??
        polledAt;
    final nextFollowUp = _parseDate(json['next_follow_up_due']) ??
        _parseDate(json['next_follow_up_date']) ??
        (lastFollowUp?.add(const Duration(days: 3)));
    final estArrival = _parseDate(json['estimated_arrival']) ??
        _parseDate(json['scheduled_arrival']);
    final siteDelivery = _parseDate(json['estimated_site_arrival']) ??
        _parseDate(json['estimated_site_delivery_date']) ??
        (estArrival?.add(const Duration(days: 13)));
    final baselineEta = _parseDate(json['baseline_pod_eta']) ??
        _parseDate(json['scheduled_arrival']);

    return ShipmentTrackingModel(
      trackingId: json['tracking_id'] as int? ?? 0,
      trackingCode: json['tracking_code'] as String? ?? '',
      importFileId: json['import_file_id'] as int? ?? 0,
      bookingId: json['booking_id'] as int?,
      vesselId: json['vessel_id'] as int? ?? 0,
      vesselName: json['vessel_name'] as String?,
      vesselImo: json['vessel_imo'] as String?,
      shippingLineName: json['shipping_line_name'] as String?,
      voyageNumber: json['voyage_number'] as String?,
      polPortCode: json['pol_port_code'] as String? ?? 'CNSHA',
      polPortName: json['pol_port_name'] as String? ?? 'Shanghai',
      podPortCode: json['pod_port_code'] as String? ?? 'EGALY',
      podPortName: json['pod_port_name'] as String? ?? 'Alexandria',
      scheduledDeparture: _parseDate(json['scheduled_departure']),
      actualDeparture: _parseDate(json['actual_departure']),
      scheduledArrival: _parseDate(json['scheduled_arrival']),
      estimatedArrival: estArrival,
      actualArrival: _parseDate(json['actual_arrival']),
      trackingMilestone: json['tracking_milestone'] as String? ?? 'In Transit',
      voyageProgressPct: (json['voyage_progress_pct'] as num?)?.toDouble() ?? 0.0,
      delayHours: (json['delay_hours'] as num?)?.toDouble() ?? 0.0,
      delaySeverity: json['delay_severity'] as String? ?? 'ON_TIME',
      currentLatitude: (json['current_latitude'] as num?)?.toDouble(),
      currentLongitude: (json['current_longitude'] as num?)?.toDouble(),
      currentSpeedKnots: (json['current_speed_knots'] as num?)?.toDouble(),
      currentCourseDegrees: (json['current_course_degrees'] as num?)?.toDouble(),
      currentNavStatus: json['current_nav_status'] as String?,
      currentZone: json['current_zone'] as String?,
      distanceRemainingNm: (json['distance_remaining_nm'] as num?)?.toDouble(),
      routeWaypoints: waypoints,
      lastPolledAt: polledAt,
      demurrageTrackingId: json['demurrage_tracking_id'] as int?,
      demurrageTrackingCode: json['demurrage_tracking_code'] as String?,
      demurrageStatus: json['demurrage_status'] as String?,
      demurrageDischargeDate: json['demurrage_discharge_date'] as String?,
      demurrageClockStarted: json['demurrage_clock_started'] as bool? ?? false,
      importFileCode: json['import_file_code'] as String?,
      blNumber: json['bl_number'] as String? ?? json['booking_no'] as String?,
      projectName: json['project_name'] as String? ?? json['cost_center'] as String?,
      currentLocationStatus: json['current_location_status'] as String? ??
          json['tracking_milestone'] as String?,
      handlingFacility: json['handling_facility'] as String? ??
          (json['equipment_handling_facility'] as String? ?? json['terminal_name'] as String?),
      latestMove: json['latest_move'] as String?,
      lastFollowUpDate: lastFollowUp,
      nextFollowUpDate: nextFollowUp,
      estimatedSiteDeliveryDate: siteDelivery,
      notes: json['notes'] as String?,
      legs: legs,
      baselinePodEta: baselineEta,
      trackingSourceMode: (json['tracking_source_mode'] as String? ?? 'MOCK').toUpperCase(),
      isLiveTracking: json['is_live_tracking'] as bool? ??
          ((json['tracking_source_mode'] as String? ?? 'MOCK').toUpperCase() == 'LIVE'),
      lastSyncAt: _parseDate(json['last_sync_at']),
      lastSyncStatus: json['last_sync_status'] as String? ??
          (json['tracking_source_mode'] as String? ?? 'MOCK').toUpperCase(),
      syncError: json['sync_error'] as String?,
    );
  }

  static DateTime? _parseDate(dynamic val) =>
      val != null ? DateTime.tryParse(val.toString()) : null;
}
