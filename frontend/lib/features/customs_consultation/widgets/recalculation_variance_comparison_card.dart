import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/system_messages/system_message_renderer.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../models/customs_consultation_model.dart';
import 'recalculation_variance_kpi_strip.dart';
import 'recalculation_variance_table.dart';
import 'tariff_missing_widgets.dart';

class RecalculationVarianceComparisonCard extends StatelessWidget {
  final CustomsRecalculationResponseModel recalculationResult;
  final VoidCallback onApplyNewFees;
  final VoidCallback onClose;

  const RecalculationVarianceComparisonCard({
    super.key,
    required this.recalculationResult,
    required this.onApplyNewFees,
    required this.onClose,
  });

  @override
  Widget build(BuildContext context) {
    final hasScope =
        context.getElementForInheritedWidgetOfExactType<UncontrolledProviderScope>() != null;
    if (!hasScope) return _buildCard(context, DisplayDensityMode.comfortable);
    return Consumer(
      builder: (context, ref, _) => _buildCard(context, ref.watch(displayDensityProvider)),
    );
  }

  Widget _buildCard(BuildContext context, DisplayDensityMode density) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final res = recalculationResult;
    final isIncrease = res.totalTaxesVarianceEgp > 0;
    final isDecrease = res.totalTaxesVarianceEgp < 0;

    final statusColor = isIncrease
        ? AppTheme.crimson
        : (isDecrease ? AppTheme.emerald : AppTheme.cobalt);

    final statusText = isIncrease
        ? '+${res.totalTaxesVarianceEgp.toStringAsFixed(2)} EGP'
        : (isDecrease ? '${res.totalTaxesVarianceEgp.toStringAsFixed(2)} EGP' : '0.00 EGP');

    final statusIcon = isIncrease
        ? Icons.trending_up
        : (isDecrease ? Icons.trending_down : Icons.check_circle);

    return Card(
      elevation: 4,
      color: isDark ? AppTheme.darkCardBackground : AppTheme.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: statusColor.withValues(alpha: 0.4), width: 1.5),
      ),
      child: Padding(
        padding: density.cardPadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // ── HEADER WITH BADGE ──────────────────────────────────────────
            Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(
                    color: statusColor.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Icon(statusIcon, color: statusColor, size: density.headerIconSize),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        l.customsCalculationEngine,
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
                          fontWeight: FontWeight.bold,
                          color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '${res.sourceDescription} | ${res.finalInvoiceNumber ?? "N/A"} | ${res.estimateDate} | ${res.preliminaryRateText != null ? '${l.ccPreliminaryRateLabel} ${res.preliminaryRateText} EGP (${res.isPreliminaryManualRate ? l.ccRateSourceManual : l.ccRateSourceTable}) | ${l.ccFinalRateLabel} ' : ''}${res.finalRateText} EGP (${res.isManualRate ? l.ccRateSourceManual : l.ccRateSourceTable})',
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(density.headerSubtitleFontSize),
                          color: isDark ? AppTheme.darkTextSecondary : AppTheme.textStrong,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                  decoration: BoxDecoration(
                    color: statusColor.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: statusColor.withValues(alpha: 0.5)),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(statusIcon, color: statusColor, size: 16),
                      const SizedBox(width: 6),
                      Text(
                        statusText,
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(density.buttonFontSize),
                          fontWeight: FontWeight.bold,
                          color: statusColor,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 4),
                IconButton(
                  icon: Icon(
                    Icons.close,
                    color: isDark ? AppTheme.darkTextSecondary : AppTheme.textMuted,
                    size: 20,
                  ),
                  tooltip: l.close,
                  onPressed: onClose,
                ),
              ],
            ),
            const Divider(height: 24),

            // ── 4 KPI COMPARISON SUMMARY CARDS ─────────────────────────────
            RecalculationVarianceKpiStrip(
              result: res,
              statusColor: statusColor,
              density: density,
            ),
            const SizedBox(height: 18),
            if (res.messages.isNotEmpty)
              Container(
                width: double.infinity,
                margin: const EdgeInsetsDirectional.only(bottom: 14),
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: AppTheme.orangeLight,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: AppTheme.orange),
                ),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Icon(Icons.info_outline, color: AppTheme.orange, size: 20),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          for (final m in res.messages)
                            Padding(
                              padding: const EdgeInsets.symmetric(vertical: 2),
                              child: Text(
                                SystemMessageRenderer.tryRender(
                                      code: m.code,
                                      params: m.params,
                                      part: SystemMessagePart.note,
                                      l10n: l,
                                    ) ??
                                    m.code,
                                style: TextStyle(
                                  fontWeight: FontWeight.w600,
                                  fontSize: DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize),
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            TariffMissingBanner(count: res.tariffMissingLinesCount),

            // ── LINE BY LINE COMPARISON TABLE ──────────────────────────────
            RecalculationVarianceTable(comparisonLines: res.comparisonLines),
            const SizedBox(height: 18),

            // ── BOTTOM ACTION BAR (SAVE NEW FEES) ──────────────────────────
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              decoration: BoxDecoration(
                color: AppTheme.emerald.withValues(alpha: isDark ? 0.15 : 0.08),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppTheme.emerald.withValues(alpha: 0.3)),
              ),
              child: Wrap(
                spacing: 12,
                runSpacing: 8,
                alignment: WrapAlignment.spaceBetween,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.check_circle_outline, color: AppTheme.emerald, size: 22),
                      const SizedBox(width: 10),
                      Flexible(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              l.applyRecalculatedDutiesTitle,
                              style: TextStyle(
                                fontWeight: FontWeight.bold,
                                fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
                                color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                              ),
                            ),
                            Text(
                              '${res.finalTotalTaxesEgp.toStringAsFixed(2)} EGP',
                              style: TextStyle(
                                fontSize: DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize),
                                color: isDark ? AppTheme.darkTextSecondary : AppTheme.textStrong,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                  AppButton(
                    label: l.applyAndLinkFinancialEstimate,
                    icon: Icons.save_alt,
                    variant: AppButtonVariant.success,
                    size: AppButtonSize.small,
                    onPressed: onApplyNewFees,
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
