import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../models/carrier_booking_dossier_model.dart';
import '../report_copy_badge.dart';

/// 72-Hour Periodic Tracking SLA Pulse Card.
class PeriodicTrackingPulseCard extends StatelessWidget {
  final PeriodicTrackingSummaryModel tracking;
  final String? fallbackContainer;
  final String? fallbackCarrier;

  const PeriodicTrackingPulseCard({
    super.key,
    required this.tracking,
    this.fallbackContainer,
    this.fallbackCarrier,
  });

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final cardBg = AppTheme.surfaceOf(context);
    final borderColor = AppTheme.borderOf(context);
    final textPrimary = AppTheme.textPrimaryOf(context);
    final textSecondary = AppTheme.textSecondaryOf(context);

    final containerNo = tracking.containerNumber ?? fallbackContainer ?? '—';
    final carrierName = tracking.carrierName ?? fallbackCarrier ?? '—';
    final locationStatus = tracking.currentLocationStatus ??
        tracking.facilityName ??
        (isAr ? 'في عرض البحر نحو ميناء الوصول' : 'In transit at sea towards POD');
    final driftDays = tracking.totalScheduleDriftDays;
    final lastAudit = tracking.lastAuditTimestamp ?? '—';
    final auditor = tracking.lastAuditedBy ?? (isAr ? 'مسؤول المتابعة الملاحية' : 'Shipping Officer');
    final deepLink = tracking.carrierDeepLinkUrl ??
        'https://www.msc.com/track-a-shipment?trackingNumber=$containerNo';

    return SelectionArea(
      child: Container(
        decoration: BoxDecoration(
          color: cardBg,
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(color: borderColor, width: 1.0),
        ),
        padding: const EdgeInsetsDirectional.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Top Bar: Pulse Icon + Title + SLA Review Status Badge
            Row(
              children: [
                const Icon(
                  Icons.radar_outlined,
                  size: 18,
                  color: AppTheme.cobalt,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    isAr
                        ? 'نبض التتبع الدوري للشحنة (مراجعة كل 72 ساعة)'
                        : '72-Hour Periodic Tracking SLA Pulse',
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(13),
                      fontWeight: FontWeight.bold,
                      color: textPrimary,
                    ),
                  ),
                ),
                _buildSlaStatusBadge(context, isAr),
              ],
            ),
            const SizedBox(height: 12),

            // Metrics row: Last Audit Timestamp + Total Schedule Drift
            LayoutBuilder(
              builder: (context, constraints) {
                final isCompact = constraints.maxWidth < 650;
                final auditWidget = _buildMetricBox(
                  context,
                  title: isAr ? 'آخر تدقيق وتحديث بواسطة مسؤول الشحن' : 'Last Audit by Shipping Officer',
                  value: '$lastAudit • $auditor',
                  icon: Icons.verified_user_outlined,
                  accentColor: AppTheme.cobalt,
                  isCode: false,
                );
                final driftWidget = _buildMetricBox(
                  context,
                  title: isAr ? 'إجمالي انحراف الجدول الزمني' : 'Total Schedule Drift',
                  value: driftDays > 0
                      ? (isAr ? '+$driftDays يوم (تأخير)' : '+$driftDays Days (Delay)')
                      : (isAr ? 'منضبط تماماً دون انحراف' : 'On Schedule (0 Days)'),
                  icon: Icons.timer_outlined,
                  accentColor: driftDays > 0 ? AppTheme.crimson : AppTheme.emerald,
                  isCode: false,
                );

                if (isCompact) {
                  return Column(
                    children: [
                      auditWidget,
                      const SizedBox(height: 8),
                      driftWidget,
                    ],
                  );
                }
                return Row(
                  children: [
                    Expanded(child: auditWidget),
                    const SizedBox(width: 12),
                    Expanded(child: driftWidget),
                  ],
                );
              },
            ),
            const SizedBox(height: 12),

            // Container & Location Facility Banner + Carrier Deep Link Button
            Container(
              padding: const EdgeInsetsDirectional.all(12),
              decoration: BoxDecoration(
                color: AppTheme.surfaceAltOf(context),
                borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                border: Border.all(color: borderColor, width: 0.8),
              ),
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final isNarrow = constraints.maxWidth < 600;
                  final detailsContent = Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          const Icon(Icons.inventory_2_outlined, size: 14, color: AppTheme.cobalt),
                          const SizedBox(width: 6),
                          Text(
                            isAr ? 'رقم الحاوية:' : 'Container No:',
                            style: TextStyle(
                              fontSize: DisplayDensityMode.clampFontSize(11.5),
                              color: textSecondary,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                          const SizedBox(width: 6),
                          if (containerNo != '—')
                            ReportCopyBadge(textToCopy: containerNo)
                          else
                            Text('—', style: TextStyle(color: textPrimary)),
                          const SizedBox(width: 10),
                          Text(
                            '($carrierName)',
                            style: TextStyle(
                              fontSize: DisplayDensityMode.clampFontSize(11),
                              color: textSecondary,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Row(
                        children: [
                          const Icon(Icons.place_outlined, size: 14, color: AppTheme.orange),
                          const SizedBox(width: 6),
                          Expanded(
                            child: Text(
                              locationStatus,
                              style: TextStyle(
                                fontSize: DisplayDensityMode.clampFontSize(12),
                                fontWeight: FontWeight.w600,
                                color: textPrimary,
                              ),
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        ],
                      ),
                    ],
                  );

                  final buttonWidget = AppButton(
                    label: isAr ? 'رابط تتبع الناقل' : 'Carrier Deep Link',
                    icon: Icons.open_in_new,
                    variant: AppButtonVariant.outline,
                    size: AppButtonSize.small,
                    onPressed: () {
                      CopyHelper.copy(context, deepLink);
                      ScaffoldMessenger.of(context).showSnackBar(
                        AppTheme.snackBar(
                          context,
                          isAr ? 'تم نسخ رابط التتبع المباشر للناقل' : 'Carrier tracking link copied',
                          severity: AppSeverity.success,
                        ),
                      );
                    },
                  );

                  if (isNarrow) {
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        detailsContent,
                        const SizedBox(height: 10),
                        Align(
                          alignment: AlignmentDirectional.centerEnd,
                          child: buttonWidget,
                        ),
                      ],
                    );
                  }

                  return Row(
                    children: [
                      Expanded(child: detailsContent),
                      const SizedBox(width: 12),
                      buttonWidget,
                    ],
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSlaStatusBadge(BuildContext context, bool isAr) {
    Color badgeColor;
    String badgeText;
    IconData badgeIcon;

    if (tracking.isOverdue) {
      badgeColor = AppTheme.crimson;
      badgeText = isAr ? 'متأخر المراجعة' : 'Overdue Review';
      badgeIcon = Icons.error_outline;
    } else if (tracking.isDueToday) {
      badgeColor = AppTheme.orange;
      badgeText = isAr ? 'يستحق اليوم' : 'Due Today';
      badgeIcon = Icons.access_time_rounded;
    } else {
      badgeColor = AppTheme.emerald;
      badgeText = isAr ? 'محدث' : 'Up to Date';
      badgeIcon = Icons.check_circle_outline;
    }

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: badgeColor.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: badgeColor.withValues(alpha: 0.35), width: 1),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(badgeIcon, size: 13, color: badgeColor),
          const SizedBox(width: 5),
          Text(
            badgeText,
            style: TextStyle(
              fontSize: DisplayDensityMode.clampFontSize(11.5),
              fontWeight: FontWeight.bold,
              color: badgeColor,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildMetricBox(
    BuildContext context, {
    required String title,
    required String value,
    required IconData icon,
    required Color accentColor,
    required bool isCode,
  }) {
    final cardBg = AppTheme.surfaceAltOf(context);
    final borderColor = AppTheme.borderOf(context);
    final textPrimary = AppTheme.textPrimaryOf(context);
    final textSecondary = AppTheme.textSecondaryOf(context);

    return Container(
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: cardBg,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: borderColor, width: 0.8),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsetsDirectional.all(6),
            decoration: BoxDecoration(
              color: accentColor.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            ),
            child: Icon(icon, size: 14, color: accentColor),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  title,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(11),
                    color: textSecondary,
                    fontWeight: FontWeight.w500,
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 2),
                Directionality(
                  textDirection: isCode ? TextDirection.ltr : Directionality.of(context),
                  child: Text(
                    value,
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(12),
                      color: textPrimary,
                      fontWeight: FontWeight.bold,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
