import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';

/// 📦 مربع احتساب موعد الوصول لموقع المشروع والتأثير المتتالي (Cascading Ripple)
class SiteDeliveryFormulaBox extends StatelessWidget {
  final DateTime effectiveEta;
  final DateTime? baselineEta;
  final int totalDelayDays;
  final String? rippleReason;

  const SiteDeliveryFormulaBox({
    super.key,
    required this.effectiveEta,
    this.baselineEta,
    this.totalDelayDays = 0,
    this.rippleReason,
  });

  static DateTime _addDays(DateTime dt, int days) =>
      DateTime(dt.year, dt.month, dt.day + days);

  static String _formatDate(DateTime dt) =>
      '${dt.day.toString().padLeft(2, '0')}/${dt.month.toString().padLeft(2, '0')}/${dt.year}';

  static String _formatDayMonth(DateTime dt) =>
      '${dt.day.toString().padLeft(2, '0')}/${dt.month.toString().padLeft(2, '0')}';

  @override
  Widget build(BuildContext context) {
    final isDark = AppTheme.isDark(context);
    final form4Date = _addDays(effectiveEta, 5);
    final clearanceDate = _addDays(form4Date, 7);
    final siteDeliveryDate = _addDays(clearanceDate, 1);
    final hasRippleDelay = totalDelayDays > 0;

    const connector = Padding(
      padding: EdgeInsetsDirectional.symmetric(horizontal: 6),
      child: Icon(Icons.arrow_forward, size: 15, color: AppTheme.cobalt),
    );

    return Container(
      padding: const EdgeInsetsDirectional.all(14),
      decoration: BoxDecoration(
        color: hasRippleDelay
            ? (isDark
                ? AppTheme.crimsonLight.withValues(alpha: 0.15)
                : const Color(0xFFFEF2F2))
            : (isDark
                ? AppTheme.darkSurface
                : AppTheme.infoBackground.withValues(alpha: 0.35)),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(
          color: hasRippleDelay
              ? AppTheme.crimson.withValues(alpha: 0.5)
              : (isDark
                  ? AppTheme.darkBorder
                  : AppTheme.cobaltBorder.withValues(alpha: 0.5)),
          width: hasRippleDelay ? 1.5 : 1.0,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Header with Site Delivery Date & Ripple Tag
          Row(
            children: [
              Icon(
                Icons.local_shipping,
                size: 18,
                color: hasRippleDelay ? AppTheme.crimson : AppTheme.cobalt,
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  'موعد الوصول التقديري لموقع المشروع: ${_formatDate(siteDeliveryDate)}',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.bold,
                    color: hasRippleDelay ? AppTheme.crimson : AppTheme.wcagCobalt,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [
              if (hasRippleDelay)
                    Container(
                      padding: const EdgeInsetsDirectional.symmetric(
                          horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(
                        color: AppTheme.crimsonLight,
                        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                        border: Border.all(
                            color: AppTheme.crimson.withValues(alpha: 0.5)),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.sync_problem,
                              size: 13, color: AppTheme.crimson),
                          const SizedBox(width: 4),
                          Text(
                            'ترحيل متتالي (Ripple +$totalDelayDays يوم)',
                            style: const TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.bold,
                              color: AppTheme.crimson,
                            ),
                          ),
                        ],
                      ),
                    ),
                  Container(
                    padding: const EdgeInsetsDirectional.symmetric(
                        horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(
                      color: isDark ? AppTheme.cobaltLight : AppTheme.infoBackground,
                      borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                      border: Border.all(color: AppTheme.cobaltBorder),
                    ),
                    child: const Text(
                      'حسبة وصول الموقع: ETA + 13 يوم',
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w600,
                        color: AppTheme.cobalt,
                      ),
                    ),
                  ),
                ],
              ),
          const SizedBox(height: 12),

          // Stepper Breakdown Pills (POD ETA -> Form 4 -> Clearance -> Site)
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                _buildStepPill(
                  Icons.directions_boat,
                  'رسو: ${_formatDayMonth(effectiveEta)}',
                  hasRippleDelay ? AppTheme.crimson : AppTheme.cobalt,
                  isDark
                      ? (hasRippleDelay ? AppTheme.crimsonLight : AppTheme.cobaltLight)
                      : (hasRippleDelay ? AppTheme.crimsonLight : AppTheme.infoBackground),
                  hasRippleDelay ? AppTheme.crimsonBorder : AppTheme.cobaltBorder,
                ),
                connector,
                _buildStepPill(
                  Icons.account_balance,
                  'نموذج 4: +5 أيام (${_formatDayMonth(form4Date)})',
                  AppTheme.orange,
                  isDark ? AppTheme.orangeLight : AppTheme.warningBackground,
                  AppTheme.orange.withValues(alpha: 0.4),
                ),
                connector,
                _buildStepPill(
                  Icons.gavel,
                  'تخليص: +7 أيام (${_formatDayMonth(clearanceDate)})',
                  AppTheme.cobalt,
                  isDark ? AppTheme.cobaltLight : AppTheme.infoBackground,
                  AppTheme.cobaltBorder,
                ),
                connector,
                _buildStepPill(
                  Icons.local_shipping,
                  'موقع: +1 يوم (${_formatDayMonth(siteDeliveryDate)})',
                  AppTheme.wcagEmerald,
                  isDark ? AppTheme.emeraldLight : AppTheme.successBackground,
                  AppTheme.emeraldBorder,
                ),
              ],
            ),
          ),
          const SizedBox(height: 10),

          // Early Warning Indicator / Site Readiness Alert
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 7),
            decoration: BoxDecoration(
              color: isDark ? AppTheme.orangeLight : AppTheme.warningBackground,
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              border: Border.all(color: AppTheme.orange.withValues(alpha: 0.4)),
            ),
            child: Row(
              children: [
                const Icon(Icons.warning_amber_rounded, size: 16, color: AppTheme.orange),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'تنبيه توريدات الموقع: جاهزية الرافعات وأطقم التعتيق مطلوبة يوم ${_formatDate(siteDeliveryDate)}',
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      color: AppTheme.warningForeground,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildStepPill(
    IconData icon,
    String label,
    Color color,
    Color bg,
    Color border,
  ) =>
      Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(color: border),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 15, color: color),
            const SizedBox(width: 6),
            Text(
              label,
              style: TextStyle(
                fontSize: 11.5,
                fontWeight: FontWeight.bold,
                color: color,
              ),
            ),
          ],
        ),
      );
}
