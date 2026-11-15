import 'package:flutter/material.dart';

/// Available view modes for the Operational Dashboard.
enum DashboardViewMode {
  /// التشغيل: Operational dashboard view (lifecycle stages, urgent action cards, daily operations)
  operational,

  /// التحليلات: Executive analytics & reporting view
  analytics,
}

/// Scope option for filtering operational dashboard data.
class DashboardScopeOption {
  final String id;
  final String label;
  final String? labelEn;

  const DashboardScopeOption(this.id, this.label, [this.labelEn]);

  String localizedLabel(bool isArabic) => (isArabic ? label : labelEn) ?? label;

  /// Default static scopes matching ImportFlow ERP operational domains.
  static const List<DashboardScopeOption> defaultScopes = [
    DashboardScopeOption('all', 'النطاق: كل المشاريع والعمليات', 'Scope: All Projects & Operations'),
    DashboardScopeOption('project_a', 'مشروع توريدات \u200E2026\u200E', '2026 Supply Project'),
    DashboardScopeOption('customs_alex', 'جمارك الإسكندرية', 'Alexandria Customs'),
    DashboardScopeOption('cairo_air', 'جمارك مطار القاهرة', 'Cairo Airport Customs'),
    DashboardScopeOption('ain_sokhna', 'جمارك ميناء السخنة', 'Ain Sokhna Port Customs'),
    DashboardScopeOption('damietta', 'جمارك ميناء دمياط', 'Damietta Port Customs'),
  ];
}

/// Model for an individual Executive KPI item in Zone 2.
class ExecutiveKpiItem {
  final String title;
  final int count;
  final String subtitle;
  final Color accentColor;
  final Color valueColor;
  final VoidCallback? onTap;

  const ExecutiveKpiItem({
    required this.title,
    required this.count,
    required this.subtitle,
    required this.accentColor,
    required this.valueColor,
    this.onTap,
  });
}

/// Aggregated data container for the 7 executive KPI cards.
class ExecutiveKpiData {
  final int activeFilesCount;
  final String activeFilesSubtitle;
  final String? activeFilesSubtitleEn;
  final int sailingShipmentsCount;
  final String sailingShipmentsSubtitle;
  final String? sailingShipmentsSubtitleEn;
  final int criticalDemurrageCount;
  final String criticalDemurrageSubtitle;
  final String? criticalDemurrageSubtitleEn;
  final int acidExpiringCount;
  final String acidExpiringSubtitle;
  final String? acidExpiringSubtitleEn;
  final int waitingStatement46Count;
  final String waitingStatement46Subtitle;
  final String? waitingStatement46SubtitleEn;
  final int openClaimsCount;
  final String openClaimsSubtitle;
  final String? openClaimsSubtitleEn;
  final int readyToCloseCount;
  final String readyToCloseSubtitle;
  final String? readyToCloseSubtitleEn;

  final VoidCallback? onActiveFilesTap;
  final VoidCallback? onSailingShipmentsTap;
  final VoidCallback? onCriticalDemurrageTap;
  final VoidCallback? onAcidExpiringTap;
  final VoidCallback? onWaitingStatement46Tap;
  final VoidCallback? onOpenClaimsTap;
  final VoidCallback? onReadyToCloseTap;

  const ExecutiveKpiData({
    this.activeFilesCount = 0,
    this.activeFilesSubtitle = 'مسودة \u200E0\u200E • نهائي \u200E0\u200E',
    this.activeFilesSubtitleEn = '0 Draft • 0 Final',
    this.sailingShipmentsCount = 0,
    this.sailingShipmentsSubtitle = 'تتبع \u200EAIS\u200E',
    this.sailingShipmentsSubtitleEn = 'Live AIS Tracking',
    this.criticalDemurrageCount = 0,
    this.criticalDemurrageSubtitle = 'طبيعي',
    this.criticalDemurrageSubtitleEn = 'Normal',
    this.acidExpiringCount = 0,
    this.acidExpiringSubtitle = 'خلال \u200E14\u200E يوماً',
    this.acidExpiringSubtitleEn = 'Within 14 Days',
    this.waitingStatement46Count = 0,
    this.waitingStatement46Subtitle = 'المرحلة \u200E8\u200E',
    this.waitingStatement46SubtitleEn = 'Phase 8 Customs',
    this.openClaimsCount = 0,
    this.openClaimsSubtitle = 'عجز / تلف',
    this.openClaimsSubtitleEn = 'Shortage / Damage',
    this.readyToCloseCount = 0,
    this.readyToCloseSubtitle = 'اجتازت بوابة التدقيق',
    this.readyToCloseSubtitleEn = 'Audit Gate Passed',
    this.onActiveFilesTap,
    this.onSailingShipmentsTap,
    this.onCriticalDemurrageTap,
    this.onAcidExpiringTap,
    this.onWaitingStatement46Tap,
    this.onOpenClaimsTap,
    this.onReadyToCloseTap,
  });
}
