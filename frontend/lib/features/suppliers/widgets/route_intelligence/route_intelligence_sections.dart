import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';

/// Top header for Route Intelligence dialog
class RouteIntelligenceHeader extends StatelessWidget {
  final String supplierName;
  final String country;
  final String code;
  final int avgCycleDays;
  final int avgTransitDays;
  final Map<String, dynamic>? recentFreight;
  final Map<String, dynamic>? clearance;
  final String recommendation;

  const RouteIntelligenceHeader({
    super.key,
    required this.supplierName,
    required this.country,
    required this.code,
    required this.avgCycleDays,
    required this.avgTransitDays,
    this.recentFreight,
    this.clearance,
    required this.recommendation,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Row(
      children: [
        Container(
          padding: const EdgeInsetsDirectional.all(10),
          decoration: BoxDecoration(
            color: AppTheme.cobalt.withValues(alpha: 0.12),
            borderRadius: BorderRadius.circular(10),
          ),
          child: const Icon(Icons.auto_awesome, color: AppTheme.cobalt, size: 28),
        ),
        const SizedBox(width: 14),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                l10n.routeIntelligenceDialogTitle,
                style: const TextStyle(fontSize: 16.5, fontWeight: FontWeight.bold, color: AppTheme.charcoal),
              ),
              Text(
                '${l10n.supplierCompanyNameLabel}: $supplierName  •  ${l10n.supplierCountryLabel}: $country ($code)',
                style: const TextStyle(fontSize: 13, color: AppTheme.textSecondary),
              ),
            ],
          ),
        ),
        AppButton(
          variant: AppButtonVariant.outline,
          icon: Icons.copy_rounded,
          label: l10n.routeIntelligenceCopyDossierBtn,
          onPressed: () {
            final dossier = '''
${l10n.routeIntelligenceDialogTitle}
- ${l10n.supplierCompanyNameLabel}: $supplierName
- ${l10n.supplierCountryLabel}: $country ($code)
- ${l10n.routeIntelligenceAvgCycleDays}: $avgCycleDays ${l10n.routeIntelligenceDaysSuffix}
- ${l10n.routeIntelligenceAverageTransitDays}: $avgTransitDays ${l10n.routeIntelligenceDaysSuffix}
- ${l10n.routeIntelligenceRecentFreight}: \$${recentFreight?['freight_cost_usd'] ?? recentFreight?['last_ocean_freight_cost'] ?? 0}
- ${l10n.routeIntelligenceRecentClearance}: ${clearance?['clearance_fee_egp'] ?? clearance?['last_clearance_fees_egp'] ?? 0} ${l10n.routeIntelligenceCurrencyEgp}
- ${l10n.routeIntelligenceAiRecommendationTitle}: $recommendation
''';
            CopyHelper.copy(context, dossier.trim(), customMessage: l10n.routeIntelligenceDossierCopied);
          },
        ),
        const SizedBox(width: 8),
        IconButton(
          icon: const Icon(Icons.close),
          onPressed: () => Navigator.of(context).pop(),
        ),
      ],
    );
  }
}

/// Executive AI Recommendation banner
class RouteIntelligenceAiRecommendation extends StatelessWidget {
  final String recommendation;
  final List<String> recommendationPoints;

  const RouteIntelligenceAiRecommendation({
    super.key,
    required this.recommendation,
    required this.recommendationPoints,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    if (recommendation.isEmpty) return const SizedBox.shrink();

    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 16),
      padding: const EdgeInsetsDirectional.all(14),
      decoration: BoxDecoration(
        color: AppTheme.cobalt.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.3)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.lightbulb_outline, color: AppTheme.cobalt, size: 24),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  l10n.routeIntelligenceAiRecommendationTitle,
                  style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt, fontSize: 13.5),
                ),
                const SizedBox(height: 10),
                if (recommendationPoints.isNotEmpty) ...[
                  for (int i = 0; i < recommendationPoints.length; i++)
                    Padding(
                      padding: EdgeInsetsDirectional.only(bottom: i < recommendationPoints.length - 1 ? 8.0 : 0.0),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Container(
                            width: 22,
                            height: 22,
                            margin: const EdgeInsetsDirectional.only(end: 8, top: 1),
                            decoration: BoxDecoration(
                              color: AppTheme.cobalt.withValues(alpha: 0.15),
                              shape: BoxShape.circle,
                            ),
                            alignment: Alignment.center,
                            child: Text(
                              '${i + 1}',
                              style: const TextStyle(
                                color: AppTheme.cobalt,
                                fontSize: 11,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                          ),
                          Expanded(
                            child: Text(
                              recommendationPoints[i].replaceFirst(RegExp(r'^\d+\.\s*'), ''),
                              style: const TextStyle(
                                color: AppTheme.charcoal,
                                fontSize: 12.5,
                                height: 1.45,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                ] else
                  Text(
                    recommendation,
                    style: const TextStyle(color: AppTheme.charcoal, fontSize: 13, height: 1.4),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// KPI Metric row for Route Intelligence
class RouteIntelligenceKpiGrid extends StatelessWidget {
  final int avgCycleDays;
  final int avgTransitDays;
  final Map<String, dynamic>? recentFreight;
  final Map<String, dynamic>? clearance;

  const RouteIntelligenceKpiGrid({
    super.key,
    required this.avgCycleDays,
    required this.avgTransitDays,
    this.recentFreight,
    this.clearance,
  });

  Widget _buildMetricTile(String label, String value, IconData icon, Color color) {
    return Container(
      padding: const EdgeInsetsDirectional.all(14),
      decoration: BoxDecoration(
        color: AppTheme.cloudWhite,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.border),
      ),
      child: Row(
        children: [
          CircleAvatar(
            radius: 18,
            backgroundColor: color.withValues(alpha: 0.12),
            child: Icon(icon, color: color, size: 20),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(label, style: const TextStyle(fontSize: 11.5, color: AppTheme.textSecondary)),
                const SizedBox(height: 2),
                Text(value, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: AppTheme.charcoal)),
              ],
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Row(
      children: [
        Expanded(
          child: _buildMetricTile(
            l10n.routeIntelligenceAvgCycleDays,
            '$avgCycleDays ${l10n.routeIntelligenceDaysSuffix}',
            Icons.timelapse_outlined,
            AppTheme.cobalt,
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: _buildMetricTile(
            l10n.routeIntelligenceAverageTransitDays,
            '$avgTransitDays ${l10n.routeIntelligenceDaysSuffix}',
            Icons.sailing_outlined,
            AppTheme.cobalt,
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: _buildMetricTile(
            l10n.routeIntelligenceRecentFreight,
            recentFreight != null
                ? '\$${(recentFreight!['freight_cost_usd'] ?? recentFreight!['last_ocean_freight_cost'] ?? 0)}'
                : l10n.routeIntelligenceNotRecorded,
            Icons.directions_boat_outlined,
            AppTheme.emerald,
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: _buildMetricTile(
            l10n.routeIntelligenceRecentClearance,
            clearance != null
                ? '${(clearance!['clearance_fee_egp'] ?? clearance!['last_clearance_fees_egp'] ?? 0)} ${l10n.routeIntelligenceCurrencyEgp}'
                : l10n.routeIntelligenceNotRecorded,
            Icons.receipt_outlined,
            AppTheme.orange,
          ),
        ),
      ],
    );
  }
}

/// Historical Item Prices table
class RouteIntelligencePricesTable extends StatelessWidget {
  final List<dynamic> historicalPrices;

  const RouteIntelligencePricesTable({super.key, required this.historicalPrices});

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          '📊 ${l10n.routeIntelligenceItemPricesTitle}',
          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: AppTheme.charcoal),
        ),
        const SizedBox(height: 8),
        if (historicalPrices.isEmpty)
          Text(l10n.routeIntelligenceNoPurchasesYet, style: const TextStyle(color: AppTheme.textSecondary, fontSize: 13))
        else
          Table(
            border: TableBorder.all(color: AppTheme.border),
            columnWidths: const {
              0: FlexColumnWidth(1.2),
              1: FlexColumnWidth(2.5),
              2: FlexColumnWidth(1.3),
              3: FlexColumnWidth(1.2),
              4: FlexColumnWidth(1.2),
            },
            children: [
              TableRow(
                decoration: const BoxDecoration(color: AppTheme.surfaceAlt),
                children: [
                  Padding(padding: const EdgeInsetsDirectional.all(8), child: Text(l10n.routeIntelligenceItemCodeCol, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12))),
                  Padding(padding: const EdgeInsetsDirectional.all(8), child: Text(l10n.routeIntelligenceItemDescCol, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12))),
                  Padding(padding: const EdgeInsetsDirectional.all(8), child: Text(l10n.routeIntelligenceLastUnitPriceCol, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12))),
                  Padding(padding: const EdgeInsetsDirectional.all(8), child: Text(l10n.routeIntelligencePriceChangeCol, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12))),
                  Padding(padding: const EdgeInsetsDirectional.all(8), child: Text(l10n.routeIntelligenceOrderCodeCol, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12))),
                ],
              ),
              ...historicalPrices.map((p) {
                final pct = p['price_change_percentage'];
                Color pctColor = AppTheme.charcoal;
                String pctText = '-';
                if (pct != null) {
                  final num val = pct as num;
                  if (val > 0) {
                    pctColor = AppTheme.crimson;
                    pctText = '+$val%';
                  } else if (val < 0) {
                    pctColor = AppTheme.emerald;
                    pctText = '$val%';
                  } else {
                    pctText = '0%';
                  }
                }
                final desc = p['item_description'] ?? p['description_ar'] ?? '';
                final poCode = p['order_code'] ?? p['last_po_code'] ?? '';
                final price = p['last_unit_price'] ?? 0;
                final curr = p['currency'] ?? 'USD';

                return TableRow(
                  children: [
                    Padding(padding: const EdgeInsetsDirectional.all(8), child: Text(p['item_code'] ?? '', style: const TextStyle(fontSize: 12))),
                    Padding(padding: const EdgeInsetsDirectional.all(8), child: Text(desc, style: const TextStyle(fontSize: 12))),
                    Padding(padding: const EdgeInsetsDirectional.all(8), child: Text('$curr $price', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12))),
                    Padding(
                      padding: const EdgeInsetsDirectional.all(8),
                      child: Text(
                        pctText,
                        style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: pctColor),
                      ),
                    ),
                    Padding(padding: const EdgeInsetsDirectional.all(8), child: Text(poCode, style: const TextStyle(fontSize: 12))),
                  ],
                );
              }),
            ],
          ),
      ],
    );
  }
}

/// Operational Notes & Warnings
class RouteIntelligenceNotes extends StatelessWidget {
  final List<dynamic> notes;

  const RouteIntelligenceNotes({super.key, required this.notes});

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    if (notes.isEmpty) return const SizedBox.shrink();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SizedBox(height: 18),
        Text('⚠️ ${l10n.routeIntelligenceNotesTitle}',
            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: AppTheme.crimson)),
        const SizedBox(height: 8),
        ...notes.map((n) => Padding(
          padding: const EdgeInsetsDirectional.symmetric(vertical: 3),
          child: Row(
            children: [
              const Icon(Icons.info_outline, size: 16, color: AppTheme.crimson),
              const SizedBox(width: 8),
              Expanded(child: Text(n.toString(), style: const TextStyle(fontSize: 12.5))),
            ],
          ),
        )),
      ],
    );
  }
}
