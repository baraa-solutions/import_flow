import 'vessel_tracking_model.dart';

class LiveRadarOverviewModel {
  final int totalActiveShipments;
  final int underwayCount;
  final int approachingPortCount;
  final int inPortCount;
  final int delayedCount;
  final int onTimeCount;
  final List<ShipmentTrackingModel> shipments;

  LiveRadarOverviewModel({
    required this.totalActiveShipments,
    required this.underwayCount,
    required this.approachingPortCount,
    required this.inPortCount,
    required this.delayedCount,
    required this.onTimeCount,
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

    return LiveRadarOverviewModel(
      totalActiveShipments: json['total_active_shipments'] as int? ?? 0,
      underwayCount: json['underway_count'] as int? ?? 0,
      approachingPortCount: json['approaching_port_count'] as int? ?? 0,
      inPortCount: json['in_port_count'] as int? ?? 0,
      delayedCount: json['delayed_count'] as int? ?? 0,
      onTimeCount: json['on_time_count'] as int? ?? 0,
      shipments: list,
    );
  }
}
