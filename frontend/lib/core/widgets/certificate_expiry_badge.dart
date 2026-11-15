import 'package:flutter/material.dart';
import '../theme/app_theme.dart';

/// 🏅 Dynamic Certificate Expiry & Renewal Badge — ImportFlow ERP
///
/// Displays real-time certificate status according to dynamic delta days:
/// Δd = Expiry Date - Today
///
/// • 🟢 Valid / Active: Δd > 30 days (AppTheme.emerald)
/// • 🟠 Expiring Soon / Warning: 0 <= Δd <= 30 days (AppTheme.orange)
/// • 🔴 Expired: Δd < 0 days (AppTheme.crimson)
class CertificateExpiryBadge extends StatelessWidget {
  final DateTime? expiryDate;
  final int? daysToRenew;
  final bool showDate;
  final bool compact;

  const CertificateExpiryBadge({
    super.key,
    required this.expiryDate,
    this.daysToRenew,
    this.showDate = true,
    this.compact = false,
  });

  @override
  Widget build(BuildContext context) {
    if (expiryDate == null) {
      return const SizedBox.shrink();
    }

    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final targetDate = DateTime(expiryDate!.year, expiryDate!.month, expiryDate!.day);
    final int delta = daysToRenew ?? targetDate.difference(today).inDays;

    final Color badgeColor;
    final Color badgeBg;
    final String statusLabel;
    final IconData statusIcon;

    if (delta < 0) {
      badgeColor = AppTheme.crimson;
      badgeBg = AppTheme.crimson.withValues(alpha: 0.12);
      statusLabel = isAr ? 'منتهي' : 'Expired';
      statusIcon = Icons.error_outline_rounded;
    } else if (delta <= 30) {
      badgeColor = AppTheme.orange;
      badgeBg = AppTheme.orange.withValues(alpha: 0.15);
      statusLabel = isAr ? 'متبقي للتجديد $delta يوم' : 'Renewal in $delta d';
      statusIcon = Icons.warning_amber_rounded;
    } else {
      badgeColor = AppTheme.emerald;
      badgeBg = AppTheme.emerald.withValues(alpha: 0.12);
      statusLabel = isAr ? 'صالح ($delta يوم)' : 'Valid ($delta d)';
      statusIcon = Icons.check_circle_outline_rounded;
    }

    final dateStr = expiryDate!.toIso8601String().split('T')[0];

    return Wrap(
      spacing: 6,
      runSpacing: 4,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        if (showDate)
          Text(
            isAr ? 'تاريخ الانتهاء: $dateStr' : 'Expiry: $dateStr',
            style: TextStyle(
              fontSize: compact ? 10 : 11,
              color: AppTheme.textSecondary,
            ),
          ),
        Container(
          padding: EdgeInsetsDirectional.symmetric(
            horizontal: compact ? 6 : 8,
            vertical: compact ? 2 : 3,
          ),
          decoration: BoxDecoration(
            color: badgeBg,
            borderRadius: BorderRadius.circular(4),
            border: Border.all(color: badgeColor.withValues(alpha: 0.3)),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(statusIcon, size: compact ? 12 : 14, color: badgeColor),
              const SizedBox(width: 4),
              Text(
                statusLabel,
                style: TextStyle(
                  color: badgeColor,
                  fontSize: compact ? 10 : 11,
                  fontWeight: FontWeight.bold,
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
