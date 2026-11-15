import 'dart:io';
import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/app_dialog_layout.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';

/// 🚢 Carrier Deep Link Resolver for Container & Ocean Bill of Lading (B/L)
///
/// Resolves direct carrier track & trace URLs for top ocean carriers:
/// Maersk, MSC, CMA CGM, Hapag-Lloyd, ONE, COSCO, and Evergreen.
/// Launches the link in the operating system browser or provides a clean copy modal.
class CarrierDeepLinkResolver {
  CarrierDeepLinkResolver._();

  /// Resolves direct web tracking portal URL for the specified carrier and B/L or container reference.
  static String? resolveTrackingUrl(String carrierName, String trackingRef) {
    final ref = trackingRef.trim();
    if (ref.isEmpty) return null;

    final encodedRef = Uri.encodeComponent(ref);
    final normalized = carrierName.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]'), '');

    if (normalized.contains('maersk') ||
        normalized.contains('apm') ||
        normalized.contains('damco') ||
        normalized.contains('safmarine')) {
      return 'https://www.maersk.com/tracking/$encodedRef';
    }

    if (normalized.contains('msc') || normalized.contains('mediterranean')) {
      return 'https://www.msc.com/en/track-a-shipment?trackingNumber=$encodedRef';
    }

    if (normalized.contains('cma') ||
        normalized.contains('cmacgm') ||
        normalized.contains('apl') ||
        normalized.contains('anl')) {
      return 'https://www.cma-cgm.com/ebusiness/tracking/search?SearchBy=BL&Reference=$encodedRef';
    }

    if (normalized.contains('hapag') ||
        normalized.contains('hlag') ||
        normalized.contains('uasc')) {
      return 'https://www.hapag-lloyd.com/en/online-business/track/track-by-booking-solution.html?blno=$encodedRef';
    }

    if (normalized.contains('one') ||
        normalized.contains('oceannetwork') ||
        normalized.contains('oneline')) {
      return 'https://ecomm.one-line.com/one-ecom/manage-shipment/cargo-tracking?query=$encodedRef';
    }

    if (normalized.contains('cosco') ||
        normalized.contains('chinaocean') ||
        normalized.contains('oocl')) {
      return 'https://elines.coscoshipping.com/ebusiness/cargoTracking?trackingType=BL&number=$encodedRef';
    }

    if (normalized.contains('evergreen') ||
        normalized.contains('emc') ||
        normalized.contains('shipmentlink')) {
      return 'https://ct.shipmentlink.com/servlet/TTrnS_Seach?ct_no=$encodedRef';
    }

    // Default fallback: carrier search query
    return 'https://www.google.com/search?q=${Uri.encodeComponent('$carrierName tracking $ref')}';
  }

  /// Launches the carrier tracking portal in the system default browser.
  /// If external launching is unavailable or fails, surfaces a clean copy modal dialog.
  static Future<void> openCarrierPortal(
    BuildContext context,
    String carrierName,
    String trackingRef,
  ) async {
    final cleanRef = trackingRef.trim();
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';

    if (cleanRef.isEmpty) {
      AppTheme.snackBar(
        context,
        isArabic
            ? 'يرجى توفير رقم البوليسة أو الحاوية للتمكن من التتبع'
            : 'Please provide a valid B/L or container tracking reference',
        severity: AppSeverity.warning,
      );
      return;
    }

    final url = resolveTrackingUrl(carrierName, cleanRef);
    if (url == null) {
      if (context.mounted) {
        _showCopyModal(context, carrierName, cleanRef, null, isArabic);
      }
      return;
    }

    bool launched = false;
    try {
      if (Platform.isWindows) {
        final result = await Process.run(
          'cmd',
          ['/c', 'start', '', url.replaceAll('&', '^&')],
          runInShell: true,
        );
        launched = result.exitCode == 0;
      } else if (Platform.isMacOS) {
        final result = await Process.run('open', [url]);
        launched = result.exitCode == 0;
      } else if (Platform.isLinux) {
        final result = await Process.run('xdg-open', [url]);
        launched = result.exitCode == 0;
      }
    } catch (_) {
      launched = false;
    }

    if (context.mounted) {
      if (launched) {
        AppTheme.snackBar(
          context,
          isArabic
              ? 'تم فتح بوابة تتبع الخط الملاحي في المتصفح'
              : 'Opened carrier tracking portal in external browser',
          severity: AppSeverity.success,
        );
      } else {
        _showCopyModal(context, carrierName, cleanRef, url, isArabic);
      }
    }
  }

  /// Clean copy dialog conforming to enterprise UI guidelines when URL launcher cannot be spawned.
  static void _showCopyModal(
    BuildContext context,
    String carrierName,
    String trackingRef,
    String? url,
    bool isArabic,
  ) {
    AppDialogLayout.show(
      context: context,
      title: isArabic ? 'تتبع الخط الملاحي' : 'Carrier Track & Trace',
      subtitle: isArabic
          ? 'بوابة التتبع الرسمية للخط: $carrierName'
          : 'Official carrier portal: $carrierName',
      icon: Icons.open_in_new,
      iconColor: AppTheme.cobalt,
      maxWidth: 520,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            padding: const EdgeInsetsDirectional.all(12),
            decoration: BoxDecoration(
              color: AppTheme.surfaceAltOf(context),
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: AppTheme.borderOf(context)),
            ),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        isArabic ? 'رقم البوليسة / الحاوية' : 'Tracking Reference',
                        style: TextStyle(
                          fontSize: 11,
                          color: AppTheme.textSecondaryOf(context),
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        trackingRef,
                        style: const TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.bold,
                          color: AppTheme.cobalt,
                        ),
                      ),
                    ],
                  ),
                ),
                AppButton(
                  label: isArabic ? 'نسخ الرقم' : 'Copy Ref',
                  icon: Icons.copy,
                  variant: AppButtonVariant.secondary,
                  size: AppButtonSize.small,
                  onPressed: () => CopyHelper.copy(context, trackingRef),
                ),
              ],
            ),
          ),
          if (url != null) ...[
            const SizedBox(height: 16),
            Text(
              isArabic ? 'رابط بوابة التتبع المباشر:' : 'Direct Carrier Portal Link:',
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                color: AppTheme.textPrimaryOf(context),
              ),
            ),
            const SizedBox(height: 6),
            Container(
              padding: const EdgeInsetsDirectional.all(10),
              decoration: BoxDecoration(
                color: AppTheme.surfaceAltOf(context),
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: AppTheme.borderOf(context)),
              ),
              child: SelectableText(
                url,
                style: TextStyle(
                  fontSize: 12,
                  color: AppTheme.textSecondaryOf(context),
                  fontFamily: 'monospace',
                ),
              ),
            ),
          ],
          const SizedBox(height: 20),
          Row(
            mainAxisAlignment: MainAxisAlignment.end,
            children: [
              if (url != null)
                AppButton(
                  label: isArabic ? 'نسخ رابط التتبع' : 'Copy Portal URL',
                  icon: Icons.link,
                  variant: AppButtonVariant.primary,
                  size: AppButtonSize.medium,
                  onPressed: () {
                    CopyHelper.copy(context, url);
                    Navigator.of(context).pop();
                  },
                ),
              const SizedBox(width: 8),
              AppButton(
                label: isArabic ? 'إغلاق' : 'Close',
                variant: AppButtonVariant.secondary,
                size: AppButtonSize.medium,
                onPressed: () => Navigator.of(context).pop(),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
