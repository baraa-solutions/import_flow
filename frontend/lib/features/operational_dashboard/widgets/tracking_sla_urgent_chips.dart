import 'package:flutter/material.dart';

import '../../../core/providers/navigation_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../vessel_tracking/models/vessel_tracking_model.dart';

/// Urgent follow-up chips list for Tracking SLA Radar
class TrackingSlaUrgentChips extends StatelessWidget {
  final dynamic ref;
  final List<ShipmentTrackingModel> urgentShipments;
  final bool isDark;
  final bool isArabic;

  const TrackingSlaUrgentChips({
    super.key,
    required this.ref,
    required this.urgentShipments,
    required this.isDark,
    required this.isArabic,
  });

  @override
  Widget build(BuildContext context) {
    if (urgentShipments.isEmpty) {
      return Container(
        padding: const EdgeInsetsDirectional.fromSTEB(10, 6, 10, 6),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.emeraldLight : AppTheme.successBackground,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.check_circle_outline, size: 14, color: AppTheme.emerald),
            const SizedBox(width: 6),
            Text(
              isArabic
                  ? 'جميع الشحنات البحرية مستوفية لمتابعة الـ 72 ساعة'
                  : 'All ocean shipments compliant with 72h SLA',
              style: const TextStyle(
                fontSize: 11.5,
                fontWeight: FontWeight.w600,
                color: AppTheme.wcagEmerald,
              ),
            ),
          ],
        ),
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Text(
              isArabic ? 'شحنات تتطلب متابعة عاجلة:' : 'Shipments Needing SLA Follow-Up:',
              style: TextStyle(
                fontSize: 11.5,
                fontWeight: FontWeight.bold,
                color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
              ),
            ),
          ],
        ),
        const SizedBox(height: 6),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: urgentShipments.map((s) {
            final isOverdue = s.slaStatus == TrackingSlaStatus.overdue;
            final chipColor = isOverdue ? AppTheme.crimson : AppTheme.orange;
            final bg = isOverdue
                ? (isDark ? AppTheme.crimsonLight : AppTheme.dangerBackground)
                : (isDark ? AppTheme.orangeLight : AppTheme.warningBackground);

            return InkWell(
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              onTap: () => selectNavigationIndex(ref, 71),
              child: Container(
                padding: const EdgeInsetsDirectional.fromSTEB(8, 4, 8, 4),
                decoration: BoxDecoration(
                  color: bg,
                  borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                  border: Border.all(
                    color: chipColor.withValues(alpha: 0.4),
                  ),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      isOverdue ? Icons.error_outline : Icons.hourglass_top_outlined,
                      size: 13,
                      color: chipColor,
                    ),
                    const SizedBox(width: 4),
                    Directionality(
                      textDirection: TextDirection.ltr,
                      child: Text(
                        s.effectiveShipmentCode,
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.bold,
                          color: chipColor,
                        ),
                      ),
                    ),
                    const SizedBox(width: 6),
                    Text(
                      isOverdue
                          ? (isArabic ? 'متأخرة' : 'Overdue')
                          : (isArabic ? 'اليوم' : 'Today'),
                      style: TextStyle(
                        fontSize: 11,
                        color: chipColor,
                      ),
                    ),
                    const SizedBox(width: 4),
                    Icon(
                      Icons.arrow_forward_ios_rounded,
                      size: 10,
                      color: chipColor,
                    ),
                  ],
                ),
              ),
            );
          }).toList(),
        ),
      ],
    );
  }
}
