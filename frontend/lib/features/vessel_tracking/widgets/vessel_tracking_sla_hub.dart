import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../models/vessel_tracking_model.dart';

class _MetricData {
  final String label;
  final String value;
  final IconData icon;
  final Color color;

  const _MetricData({
    required this.label,
    required this.value,
    required this.icon,
    required this.color,
  });
}

/// 📊 بطاقات مؤشرات التتبع ومتابعة الالتزام كل 72 ساعة
class VesselTrackingSlaHub extends StatelessWidget {
  final List<ShipmentTrackingModel> shipments;

  const VesselTrackingSlaHub({
    super.key,
    required this.shipments,
  });

  @override
  Widget build(BuildContext context) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final total = shipments.length;
    final upToDate =
        shipments.where((s) => s.slaStatus == TrackingSlaStatus.upToDate).length;
    final dueToday =
        shipments.where((s) => s.slaStatus == TrackingSlaStatus.dueToday).length;
    final overdue =
        shipments.where((s) => s.slaStatus == TrackingSlaStatus.overdue).length;
    final berthed = shipments
        .where((s) =>
            s.actualArrival != null ||
            s.trackingMilestone.contains('In Port') ||
            s.trackingMilestone.contains('Berthed'))
        .length;

    final items = [
      _MetricData(
        label: isArabic ? 'إجمالي الشحنات النشطة' : 'Active Ocean Shipments',
        value: '$total',
        icon: Icons.directions_boat_outlined,
        color: AppTheme.cobalt,
      ),
      _MetricData(
        label: isArabic ? 'متابعة دورية محدثة' : 'Up to Date SLA',
        value: '$upToDate',
        icon: Icons.check_circle_outline,
        color: AppTheme.emerald,
      ),
      _MetricData(
        label: isArabic ? 'تستحق المتابعة اليوم' : 'Due Today',
        value: '$dueToday',
        icon: Icons.hourglass_top_outlined,
        color: AppTheme.orange,
      ),
      _MetricData(
        label: isArabic ? 'متأخرة عن 72 ساعة' : 'Overdue 72h SLA',
        value: '$overdue',
        icon: Icons.warning_amber_rounded,
        color: overdue > 0 ? AppTheme.crimson : AppTheme.charcoal,
      ),
      _MetricData(
        label: isArabic ? 'رست على الرصيف' : 'Berthed in Port',
        value: '$berthed',
        icon: Icons.anchor,
        color: AppTheme.charcoal,
      ),
    ];

    return LayoutBuilder(
      builder: (context, constraints) {
        final isDesktop = constraints.maxWidth >= 900;
        final cardWidth = isDesktop
            ? (constraints.maxWidth - (4 * 12)) / 5
            : (constraints.maxWidth - 12) / 2;

        return Wrap(
          spacing: 12,
          runSpacing: 12,
          children: items
              .map((item) => SizedBox(
                    width: cardWidth,
                    child: _buildMetricCard(context, item),
                  ))
              .toList(),
        );
      },
    );
  }

  Widget _buildMetricCard(BuildContext context, _MetricData item) {
    return Container(
      decoration: AppTheme.cardDecorationOf(context),
      padding:
          const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 12),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsetsDirectional.all(8),
            decoration: BoxDecoration(
              color: item.color.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Icon(item.icon, color: item.color, size: 22),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  item.value,
                  style: TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.bold,
                    color: item.color,
                  ),
                ),
                Text(
                  item.label,
                  style: TextStyle(
                    fontSize: 11,
                    color: AppTheme.textSecondaryOf(context),
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
