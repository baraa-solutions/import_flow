/// Egyptian Site Delivery Engine Model
/// Formula: POD ETA + 5 (Form 4) + 7 (Customs) + 1 (Inland) = POD ETA + 13 days.
class SiteDeliveryEngineModel {
  final String? podEta;
  final int form4Days;
  final int customsDays;
  final int inlandDays;
  final int totalLeadTimeDays;
  final String? calculatedSiteArrivalDate;
  final String? plannedSiteArrivalDate;
  final int varianceDriftDays;
  final String driftSeverity;

  const SiteDeliveryEngineModel({
    this.podEta,
    this.form4Days = 5,
    this.customsDays = 7,
    this.inlandDays = 1,
    this.totalLeadTimeDays = 13,
    this.calculatedSiteArrivalDate,
    this.plannedSiteArrivalDate,
    this.varianceDriftDays = 0,
    this.driftSeverity = 'NORMAL',
  });

  bool get isDriftWarning => varianceDriftDays > 0;

  factory SiteDeliveryEngineModel.calculate({
    required String? podEtaStr,
    String? plannedDateStr,
    int form4Days = 5,
    int customsDays = 7,
    int inlandDays = 1,
  }) {
    final totalDays = form4Days + customsDays + inlandDays;
    String? calcDateStr;
    int drift = 0;

    if (podEtaStr != null && podEtaStr.isNotEmpty) {
      try {
        final etaDt = DateTime.parse(podEtaStr.split('T').first);
        final calcDt = etaDt.add(Duration(days: totalDays));
        calcDateStr =
            '${calcDt.year.toString().padLeft(4, '0')}-${calcDt.month.toString().padLeft(2, '0')}-${calcDt.day.toString().padLeft(2, '0')}';

        if (plannedDateStr != null && plannedDateStr.isNotEmpty) {
          final planDt = DateTime.parse(plannedDateStr.split('T').first);
          drift = calcDt.difference(planDt).inDays;
        }
      } catch (_) {
        calcDateStr = podEtaStr;
      }
    }

    final severity = drift > 3
        ? 'CRITICAL'
        : (drift > 0 ? 'WARNING' : 'NORMAL');

    return SiteDeliveryEngineModel(
      podEta: podEtaStr,
      form4Days: form4Days,
      customsDays: customsDays,
      inlandDays: inlandDays,
      totalLeadTimeDays: totalDays,
      calculatedSiteArrivalDate: calcDateStr,
      plannedSiteArrivalDate: plannedDateStr,
      varianceDriftDays: drift,
      driftSeverity: severity,
    );
  }

  factory SiteDeliveryEngineModel.fromJson(Map<String, dynamic> json) {
    return SiteDeliveryEngineModel(
      podEta: json['pod_eta']?.toString(),
      form4Days: (json['form4_days'] as num?)?.toInt() ?? 5,
      customsDays: (json['customs_days'] as num?)?.toInt() ?? 7,
      inlandDays: (json['inland_days'] as num?)?.toInt() ?? 1,
      totalLeadTimeDays: (json['total_lead_time_days'] as num?)?.toInt() ?? 13,
      calculatedSiteArrivalDate:
          json['calculated_site_arrival_date']?.toString(),
      plannedSiteArrivalDate: json['planned_site_arrival_date']?.toString(),
      varianceDriftDays: (json['variance_drift_days'] as num?)?.toInt() ?? 0,
      driftSeverity: json['drift_severity']?.toString() ?? 'NORMAL',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      if (podEta != null) 'pod_eta': podEta,
      'form4_days': form4Days,
      'customs_days': customsDays,
      'inland_days': inlandDays,
      'total_lead_time_days': totalLeadTimeDays,
      if (calculatedSiteArrivalDate != null)
        'calculated_site_arrival_date': calculatedSiteArrivalDate,
      if (plannedSiteArrivalDate != null)
        'planned_site_arrival_date': plannedSiteArrivalDate,
      'variance_drift_days': varianceDriftDays,
      'drift_severity': driftSeverity,
    };
  }
}
