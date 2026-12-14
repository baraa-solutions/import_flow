import 'vessel_tracking_model.dart';

class LiveRadarOverviewModel {
  final int totalActiveShipments;
  final int underwayCount;
  final int approachingPortCount;
  final int inPortCount;
  final int delayedCount;
  final int onTimeCount;
  final String trackingSourceMode;
  final bool isLiveTracking;
  final DateTime? lastSyncAt;
  final String lastSyncStatus;
  final String? syncError;
  final List<ShipmentTrackingModel> shipments;

  LiveRadarOverviewModel({
    required this.totalActiveShipments,
    required this.underwayCount,
    required this.approachingPortCount,
    required this.inPortCount,
    required this.delayedCount,
    required this.onTimeCount,
    this.trackingSourceMode = 'MOCK',
    this.isLiveTracking = false,
    this.lastSyncAt,
    this.lastSyncStatus = 'MOCK',
    this.syncError,
    required this.shipments,
  });

  factory LiveRadarOverviewModel.fromJson(Map<String, dynamic> json) {
    var rawShipments = json['shipments'];
    List<ShipmentTrackingModel> list = [];
    if (rawShipments is List) {
      list = rawShipments
          .whereType<Map<String, dynamic>>()
          .map((s) => ShipmentTrackingModel.fromJson(s))
          .toList();
    }

    final mode = (json['tracking_source_mode'] as String? ?? 'MOCK').toUpperCase();
    final rawSyncAt = json['last_sync_at'];

    return LiveRadarOverviewModel(
      totalActiveShipments: json['total_active_shipments'] as int? ?? 0,
      underwayCount: json['underway_count'] as int? ?? 0,
      approachingPortCount: json['approaching_port_count'] as int? ?? 0,
      inPortCount: json['in_port_count'] as int? ?? 0,
      delayedCount: json['delayed_count'] as int? ?? 0,
      onTimeCount: json['on_time_count'] as int? ?? 0,
      trackingSourceMode: mode,
      isLiveTracking: json['is_live_tracking'] as bool? ?? (mode == 'LIVE' || mode == 'PRODUCTION'),
      lastSyncAt: rawSyncAt != null ? DateTime.tryParse(rawSyncAt.toString()) : null,
      lastSyncStatus: json['last_sync_status'] as String? ?? mode,
      syncError: json['sync_error'] as String?,
      shipments: list,
    );
  }
}
