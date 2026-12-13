import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/import_documentation_model.dart';

/// KPI metric cards strip for ACID Expiry Tracking
class AcidExpiryMetricCards extends StatelessWidget {
  final AcidTrackerSummaryModel? trackerSummary;
  final List<AcidTrackerItemModel> trackerItems;
  final bool isMobile;
  final bool isDark;

  const AcidExpiryMetricCards({
    super.key,
    required this.trackerSummary,
    required this.trackerItems,
    required this.isMobile,
    required this.isDark,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    bool isReleased(AcidTrackerItemModel t) =>
        t.isCustomsReleased || t.status == 'Customs Released';
    final totalCount = trackerSummary?.totalAcidsCount ?? trackerItems.length;
    final validCount = trackerSummary?.validCount ??
        trackerItems
            .where((t) => !isReleased(t) && t.status != 'Expired' && t.daysRemaining > 14)
            .length;
    final expiringCount = trackerSummary?.expiringSoonCount ??
        trackerItems
            .where((t) => !isReleased(t) && t.status != 'Expired' && t.daysRemaining <= 14 && t.daysRemaining > 0)
            .length;
    final expiredCount = trackerSummary?.expiredCount ??
        trackerItems.where((t) => !isReleased(t) && (t.status == 'Expired' || t.daysRemaining <= 0)).length;

    if (isMobile) {
      return Column(
        children: [
          Row(
            children: [
              _buildTrackerCard(
                title: l.totalAcidsCard,
                count: totalCount,
                color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                icon: Icons.qr_code,
              ),
              const SizedBox(width: 10),
              _buildTrackerCard(
                title: l.validAcidsCard,
                count: validCount,
                color: isDark ? AppTheme.wcagEmerald : AppTheme.emerald,
                icon: Icons.check_circle_outline,
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              _buildTrackerCard(
                title: l.expiringSoonAcidsCard,
                count: expiringCount,
                color: isDark ? AppTheme.wcagOrange : AppTheme.orange,
                icon: Icons.warning_amber,
              ),
              const SizedBox(width: 10),
              _buildTrackerCard(
                title: l.expiredAcidsCard,
                count: expiredCount,
                color: isDark ? AppTheme.wcagCrimson : AppTheme.crimson,
                icon: Icons.cancel_outlined,
              ),
            ],
          ),
        ],
      );
    }

    return Row(
      children: [
        _buildTrackerCard(
          title: l.totalAcidsCard,
          count: totalCount,
          color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
          icon: Icons.qr_code,
        ),
        const SizedBox(width: 14),
        _buildTrackerCard(
          title: l.validAcidsCard,
          count: validCount,
          color: isDark ? AppTheme.wcagEmerald : AppTheme.emerald,
          icon: Icons.check_circle_outline,
        ),
        const SizedBox(width: 14),
        _buildTrackerCard(
          title: l.expiringSoonAcidsCard,
          count: expiringCount,
          color: isDark ? AppTheme.wcagOrange : AppTheme.orange,
          icon: Icons.warning_amber,
        ),
        const SizedBox(width: 14),
        _buildTrackerCard(
          title: l.expiredAcidsCard,
          count: expiredCount,
          color: isDark ? AppTheme.wcagCrimson : AppTheme.crimson,
          icon: Icons.cancel_outlined,
        ),
      ],
    );
  }

  Widget _buildTrackerCard({
    required String title,
    required int count,
    required Color color,
    required IconData icon,
  }) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkCardBackground : AppTheme.surface,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: isDark ? AppTheme.darkBorder : color.withValues(alpha: 0.3)),
        ),
        child: Row(
          children: [
            Container(
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(
                color: color.withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Icon(icon, color: color, size: 20),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    title,
                    style: TextStyle(
                      fontSize: 11,
                      color: isDark ? AppTheme.darkTextSecondary : AppTheme.textStrong,
                      fontWeight: FontWeight.bold,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 2),
                  CopyableText(
                    '$count',
                    style: TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.bold,
                      color: isDark ? (color == AppTheme.charcoal ? AppTheme.darkTextPrimary : color) : color,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
