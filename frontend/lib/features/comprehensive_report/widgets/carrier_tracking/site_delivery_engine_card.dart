import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../models/carrier_booking_dossier_model.dart';

/// Egyptian Site Delivery Calculation Engine Card.
/// Formula: POD ETA + 5 (Form 4) + 7 (Customs) + 1 (Inland) = POD ETA + 13 days.
class SiteDeliveryEngineCard extends StatelessWidget {
  final SiteDeliveryEngineModel delivery;
  final String? fallbackEta;
  final String? fallbackRequiredEta;

  const SiteDeliveryEngineCard({
    super.key,
    required this.delivery,
    this.fallbackEta,
    this.fallbackRequiredEta,
  });

  SiteDeliveryEngineModel get effectiveDelivery {
    if (delivery.calculatedSiteArrivalDate != null &&
        delivery.calculatedSiteArrivalDate!.isNotEmpty) {
      return delivery;
    }
    return SiteDeliveryEngineModel.calculate(
      podEtaStr: delivery.podEta ?? fallbackEta,
      plannedDateStr: delivery.plannedSiteArrivalDate ?? fallbackRequiredEta,
    );
  }

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final cardBg = AppTheme.surfaceOf(context);
    final borderColor = AppTheme.borderOf(context);
    final textPrimary = AppTheme.textPrimaryOf(context);
    final textSecondary = AppTheme.textSecondaryOf(context);

    final eng = effectiveDelivery;
    final calcArrival = eng.calculatedSiteArrivalDate ?? '—';
    final plannedArrival = eng.plannedSiteArrivalDate ?? fallbackRequiredEta ?? '—';
    final driftDays = eng.varianceDriftDays;
    final isWarning = eng.isDriftWarning;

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
            // Top Bar: Engine Icon + Title + Early Warning Drift Badge
            Row(
              children: [
                const Icon(
                  Icons.local_shipping_outlined,
                  size: 18,
                  color: AppTheme.cobalt,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    isAr
                        ? 'محرك حساب وصول الموقع بالمصنع (معادلة الوصول المصرية)'
                        : 'Egyptian Site Delivery Calculation Engine',
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(13),
                      fontWeight: FontWeight.bold,
                      color: textPrimary,
                    ),
                  ),
                ),
                _buildDriftWarningBadge(context, isWarning: isWarning, driftDays: driftDays, isAr: isAr),
              ],
            ),
            const SizedBox(height: 12),

            // Prominent Calculated Site Arrival Banner
            Container(
              padding: const EdgeInsetsDirectional.all(12),
              decoration: BoxDecoration(
                color: isWarning
                    ? AppTheme.crimson.withValues(alpha: 0.06)
                    : AppTheme.emerald.withValues(alpha: 0.06),
                borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                border: Border.all(
                  color: isWarning
                      ? AppTheme.crimson.withValues(alpha: 0.3)
                      : AppTheme.emerald.withValues(alpha: 0.3),
                  width: 1.2,
                ),
              ),
              child: Row(
                children: [
                  Container(
                    padding: const EdgeInsetsDirectional.all(10),
                    decoration: BoxDecoration(
                      color: isWarning
                          ? AppTheme.crimson.withValues(alpha: 0.12)
                          : AppTheme.emerald.withValues(alpha: 0.12),
                      shape: BoxShape.circle,
                    ),
                    child: Icon(
                      Icons.warehouse_outlined,
                      size: 20,
                      color: isWarning ? AppTheme.crimson : AppTheme.emerald,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          isAr ? 'تاريخ الوصول التقديري المحسوب لموقع الاستلام' : 'Calculated Site Arrival Date',
                          style: TextStyle(
                            fontSize: DisplayDensityMode.clampFontSize(11.5),
                            fontWeight: FontWeight.w500,
                            color: textSecondary,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Directionality(
                          textDirection: TextDirection.ltr,
                          child: Text(
                            calcArrival,
                            style: TextStyle(
                              fontSize: DisplayDensityMode.clampFontSize(16),
                              fontWeight: FontWeight.bold,
                              color: isWarning ? AppTheme.crimson : AppTheme.emerald,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  if (plannedArrival != '—')
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        Text(
                          isAr ? 'الموعد المستهدف الأصلي' : 'Initial Target ETA',
                          style: TextStyle(
                            fontSize: DisplayDensityMode.clampFontSize(11),
                            color: textSecondary,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Directionality(
                          textDirection: TextDirection.ltr,
                          child: Text(
                            plannedArrival,
                            style: TextStyle(
                              fontSize: DisplayDensityMode.clampFontSize(13),
                              fontWeight: FontWeight.w600,
                              color: textPrimary,
                            ),
                          ),
                        ),
                      ],
                    ),
                ],
              ),
            ),
            const SizedBox(height: 12),

            // Lead Time Breakdown Badges: 5d (Form 4) + 7d (Customs) + 1d (Inland) = 13d
            LayoutBuilder(
              builder: (context, constraints) {
                final isCompact = constraints.maxWidth < 650;
                final badges = [
                  _buildLeadTimeStepBadge(
                    context,
                    title: isAr ? 'التمويل المصرفي ونموذج 4' : 'Bank Form 4 & Financing',
                    daysText: isAr ? '5 أيام' : '5 Days',
                    icon: Icons.account_balance_outlined,
                    accentColor: AppTheme.cobalt,
                  ),
                  _buildLeadTimeStepBadge(
                    context,
                    title: isAr ? 'التخليص الجمركي والفحص' : 'Customs Clearance',
                    daysText: isAr ? '7 أيام' : '7 Days',
                    icon: Icons.gavel_outlined,
                    accentColor: AppTheme.orange,
                  ),
                  _buildLeadTimeStepBadge(
                    context,
                    title: isAr ? 'النقل الداخلي والتعتيق' : 'Inland Trucking',
                    daysText: isAr ? 'يوم واحد' : '1 Day',
                    icon: Icons.local_shipping_outlined,
                    accentColor: AppTheme.emerald,
                  ),
                  _buildLeadTimeStepBadge(
                    context,
                    title: isAr ? 'إجمالي المهلة اللوجستية' : 'Total Lead Time',
                    daysText: isAr ? '13 يوماً' : '13 Days',
                    icon: Icons.all_inclusive_rounded,
                    accentColor: AppTheme.charcoal,
                    isTotal: true,
                  ),
                ];

                if (isCompact) {
                  return Column(
                    children: badges
                        .map((b) => Padding(
                              padding: const EdgeInsetsDirectional.only(bottom: 6),
                              child: b,
                            ))
                        .toList(),
                  );
                }

                return Row(
                  children: badges
                      .map((b) => Expanded(
                            child: Padding(
                              padding: const EdgeInsetsDirectional.symmetric(horizontal: 4),
                              child: b,
                            ),
                          ))
                      .toList(),
                );
              },
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildLeadTimeStepBadge(
    BuildContext context, {
    required String title,
    required String daysText,
    required IconData icon,
    required Color accentColor,
    bool isTotal = false,
  }) {
    final cardBg = AppTheme.surfaceAltOf(context);
    final borderColor = AppTheme.borderOf(context);
    final textPrimary = AppTheme.textPrimaryOf(context);
    final textSecondary = AppTheme.textSecondaryOf(context);

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: cardBg,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(
          color: isTotal ? accentColor.withValues(alpha: 0.4) : borderColor,
          width: isTotal ? 1.2 : 0.8,
        ),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsetsDirectional.all(5),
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
                const SizedBox(height: 1),
                Text(
                  daysText,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(12),
                    fontWeight: FontWeight.bold,
                    color: isTotal ? accentColor : textPrimary,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildDriftWarningBadge(
    BuildContext context, {
    required bool isWarning,
    required int driftDays,
    required bool isAr,
  }) {
    final color = isWarning ? AppTheme.crimson : AppTheme.emerald;
    final text = isWarning
        ? (isAr ? 'تحذير: انحراف عن الموعد (+ $driftDays أيام)' : 'Schedule Drift (+ $driftDays Days)')
        : (isAr ? 'متوافق مع الموعد المستهدف' : 'On Schedule');

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: color.withValues(alpha: 0.35), width: 1),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            isWarning ? Icons.warning_amber_rounded : Icons.check_circle_outline,
            size: 13,
            color: color,
          ),
          const SizedBox(width: 5),
          Text(
            text,
            style: TextStyle(
              fontSize: DisplayDensityMode.clampFontSize(11.5),
              fontWeight: FontWeight.bold,
              color: color,
            ),
          ),
        ],
      ),
    );
  }
}
