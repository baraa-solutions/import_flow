import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../localization/locale_provider.dart';
import '../theme/app_theme.dart';
import '../theme/density_provider.dart';

/// Explicit warning banner shown at the top of screens whose external
/// integration is still in simulated/manual mode or archived for preview.
class IntegrationPendingBanner extends ConsumerWidget {
  final String messageAr;
  final String messageEn;
  final IconData icon;

  const IntegrationPendingBanner({
    super.key,
    this.messageAr =
        'هذه الميزة قيد الربط الرسمي — البيانات المحفوظة هنا محلية ولا تُرسل لبوابات خارجية تلقائياً.',
    this.messageEn =
        'Official external integration is pending — records remain local and are not transmitted automatically.',
    this.icon = Icons.warning_amber_rounded,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';
    final density = ref.watch(displayDensityProvider);
    final bgColor = AppTheme.severityBackgroundOf(context, AppSeverity.warning);
    final fgColor = AppTheme.severityForegroundOf(context, AppSeverity.warning);
    final fontSize = DisplayDensityMode.clampFontSize(
      density == DisplayDensityMode.ultraCompact ? 11.5 : 12.5,
    );

    return SelectionArea(
      child: Container(
        width: double.infinity,
        padding: const EdgeInsetsDirectional.fromSTEB(14, 9, 14, 9),
        decoration: BoxDecoration(
          color: bgColor,
          border: BorderDirectional(
            start: const BorderSide(color: AppTheme.orange, width: 4),
            bottom: BorderSide(color: AppTheme.orange.withValues(alpha: 0.35)),
          ),
        ),
        child: Row(
          children: [
            Icon(icon, color: fgColor, size: density.buttonIconSize),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                isArabic ? messageAr : messageEn,
                style: TextStyle(
                  color: fgColor,
                  fontSize: fontSize,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
