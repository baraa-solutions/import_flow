class WaypointModel {
  final String name;
  final double latitude;
  final double longitude;
  final bool passed;
  final DateTime? estimatedPassAt;

  WaypointModel({
    required this.name,
    required this.latitude,
    required this.longitude,
    required this.passed,
    this.estimatedPassAt,
  });

  factory WaypointModel.fromJson(Map<String, dynamic> json) {
    return WaypointModel(
      name: json['name'] as String? ?? '',
      latitude: (json['latitude'] as num?)?.toDouble() ?? 0.0,
      longitude: (json['longitude'] as num?)?.toDouble() ?? 0.0,
      passed: json['passed'] as bool? ?? false,
      estimatedPassAt: json['estimated_pass_at'] != null
          ? DateTime.tryParse(json['estimated_pass_at'] as String)
          : null,
    );
  }

  Map<String, dynamic> toJson() => {
        'name': name,
        'latitude': latitude,
        'longitude': longitude,
        'passed': passed,
        'estimated_pass_at': estimatedPassAt?.toIso8601String(),
      };
}
