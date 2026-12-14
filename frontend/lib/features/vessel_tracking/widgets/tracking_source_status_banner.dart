import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../models/vessel_tracking_model.dart';

/// Displays external tracking source mode badge (LIVE vs MOCK),
/// latest synchronization timestamp/status, and non-blocking error diagnostics.
class TrackingSourceStatusBanner extends StatelessWidget {
  final LiveRadarOverviewModel overview;
  final VoidCallback? onRetrySync;

  const TrackingSourceStatusBanner({
    super.key,
    required this.overview,
    this.onRetrySync,
  });

  bool get _hasSyncError {
    final status = overview.lastSyncStatus.toUpperCase();
    return (overview.syncError != null && overview.syncError!.trim().isNotEmpty) ||
        status == 'TIMEOUT' ||
        status == 'INVALID_RESPONSE' ||
        status == 'SOURCE_UNAVAILABLE' ||
        status == 'UNCONFIGURED';
  }

  static String _formatSyncTimestamp(DateTime dt) {
    final y = dt.year.toString().padLeft(4, '0');
    final m = dt.month.toString().padLeft(2, '0');
    final d = dt.day.toString().padLeft(2, '0');
    final hh = dt.hour.toString().padLeft(2, '0');
    final mm = dt.minute.toString().padLeft(2, '0');
    return '$y-$m-$d $hh:$mm';
  }

  String _localizedStatus(String status, bool isArabic) {
    switch (status.toUpperCase()) {
      case 'OK':
        return isArabic ? 'مزامنة ناجحة' : 'Synced OK';
      case 'MOCK':
        return isArabic ? 'وضع المحاكاة الافتراضي' : 'Simulation Mode';
      case 'TIMEOUT':
        return isArabic ? 'انتهت مهلة المصدر الخارجي' : 'Source Timeout';
      case 'INVALID_RESPONSE':
        return isArabic ? 'رد غير متوقع من المصدر' : 'Malformed Source Response';
      case 'SOURCE_UNAVAILABLE':
        return isArabic ? 'المصدر الخارجي غير متاح' : 'Source Unavailable';
      case 'UNCONFIGURED':
        return isArabic ? 'إعدادات الربط الحي غير مكتملة' : 'Live Credentials Unconfigured';
      default:
        return status;
    }
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final isLive = overview.isLiveTracking;
    final hasError = _hasSyncError;

    final Color modeColor = isLive ? AppTheme.emerald : AppTheme.orange;
    final String modeLabel = isLive
        ? (isArabic ? 'مصدر حقيقي (LIVE)' : 'Live Carrier API')
        : (isArabic ? 'مصدر تجريبي (MOCK)' : 'Simulated Mode (MOCK)');

    final String lastSyncText = overview.lastSyncAt != null
        ? _formatSyncTimestamp(overview.lastSyncAt!.toLocal())
        : (isArabic ? 'غير متاح' : 'Not available');

    final Color borderColor = hasError
        ? AppTheme.crimson.withValues(alpha: 0.45)
        : modeColor.withValues(alpha: 0.35);

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        color: AppTheme.surfaceOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: borderColor),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: 12,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            alignment: WrapAlignment.spaceBetween,
            children: [
              Wrap(
                spacing: 10,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Container(
                    padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 4),
                    decoration: BoxDecoration(
                      color: modeColor.withValues(alpha: 0.14),
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: modeColor.withValues(alpha: 0.4)),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          isLive ? Icons.cloud_done_outlined : Icons.science_outlined,
                          size: 14,
                          color: modeColor,
                        ),
                        const SizedBox(width: 6),
                        Text(
                          modeLabel,
                          style: TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.bold,
                            color: modeColor,
                          ),
                        ),
                      ],
                    ),
                  ),
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        hasError ? Icons.warning_amber_rounded : Icons.sync,
                        size: 15,
                        color: hasError ? AppTheme.crimson : AppTheme.textSecondaryOf(context),
                      ),
                      const SizedBox(width: 4),
                      Text(
                        isArabic
                            ? 'حالة المزامنة: ${_localizedStatus(overview.lastSyncStatus, true)}'
                            : 'Sync Status: ${_localizedStatus(overview.lastSyncStatus, false)}',
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                          color: hasError ? AppTheme.crimson : AppTheme.textPrimaryOf(context),
                        ),
                      ),
                    ],
                  ),
                  Text(
                    isArabic ? 'آخر مزامنة: $lastSyncText' : 'Last Sync: $lastSyncText',
                    style: TextStyle(
                      fontSize: 12,
                      color: AppTheme.textSecondaryOf(context),
                    ),
                  ),
                ],
              ),
              if (onRetrySync != null)
                AppButton(
                  label: isArabic ? 'تحديث المزامنة' : 'Refresh Sync',
                  icon: Icons.refresh,
                  variant: AppButtonVariant.outline,
                  size: AppButtonSize.small,
                  onPressed: onRetrySync!,
                ),
            ],
          ),
          if (hasError) ...[
            const SizedBox(height: 8),
            Container(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 8),
              decoration: BoxDecoration(
                color: AppTheme.crimson.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              ),
              child: Row(
                children: [
                  const Icon(Icons.error_outline, size: 16, color: AppTheme.crimson),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      overview.syncError?.trim().isNotEmpty == true
                          ? overview.syncError!
                          : _localizedStatus(overview.lastSyncStatus, isArabic),
                      style: const TextStyle(fontSize: 12, color: AppTheme.crimson),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}
