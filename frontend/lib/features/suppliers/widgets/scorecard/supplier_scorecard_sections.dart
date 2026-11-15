import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';

/// Top header for Supplier Scorecard
class ScorecardHeader extends StatelessWidget {
  final String supplierName;
  final String country;
  final Color tierColor;

  const ScorecardHeader({
    super.key,
    required this.supplierName,
    required this.country,
    required this.tierColor,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Row(
      children: [
        Container(
          padding: const EdgeInsetsDirectional.all(10),
          decoration: BoxDecoration(
            color: tierColor.withValues(alpha: 0.12),
            borderRadius: BorderRadius.circular(10),
          ),
          child: Icon(Icons.verified_outlined, color: tierColor, size: 28),
        ),
        const SizedBox(width: 14),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                l10n.supplierScorecardTitle,
                style: const TextStyle(fontSize: 16.5, fontWeight: FontWeight.bold, color: AppTheme.charcoal),
                overflow: TextOverflow.ellipsis,
              ),
              Text(
                l10n.supplierScorecardSubtitle(supplierName, country),
                style: const TextStyle(fontSize: 13, color: AppTheme.textSecondary),
                overflow: TextOverflow.ellipsis,
              ),
            ],
          ),
        ),
        IconButton(
          icon: const Icon(Icons.close),
          onPressed: () => Navigator.of(context).pop(),
        ),
      ],
    );
  }
}

/// Tier badge and quality score banner
class ScorecardTierCard extends StatelessWidget {
  final String tier;
  final double qualityScore;
  final double starRating;
  final Color tierColor;
  final String summaryAr;

  const ScorecardTierCard({
    super.key,
    required this.tier,
    required this.qualityScore,
    required this.starRating,
    required this.tierColor,
    required this.summaryAr,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsetsDirectional.all(16),
      decoration: BoxDecoration(
        color: tierColor.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: tierColor.withValues(alpha: 0.3)),
      ),
      child: Row(
        children: [
          CircleAvatar(
            radius: 32,
            backgroundColor: tierColor,
            child: Text(
              '${qualityScore.toStringAsFixed(0)}%',
              style: const TextStyle(color: AppTheme.white, fontWeight: FontWeight.bold, fontSize: 16),
            ),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Container(
                      padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 4),
                      decoration: BoxDecoration(
                        color: tierColor,
                        borderRadius: BorderRadius.circular(6),
                      ),
                      child: Text(
                        tier,
                        style: const TextStyle(color: AppTheme.white, fontWeight: FontWeight.bold, fontSize: 12),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Row(
                      children: List.generate(
                        5,
                        (index) => Icon(
                          index < starRating.floor()
                              ? Icons.star_rounded
                              : (index < starRating ? Icons.star_half_rounded : Icons.star_border_rounded),
                          color: AppTheme.orange,
                          size: 18,
                        ),
                      ),
                    ),
                  ],
                ),
                if (summaryAr.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Text(
                    summaryAr,
                    style: const TextStyle(fontSize: 12.5, color: AppTheme.charcoal, height: 1.4),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// KPI Metric tiles for Scorecard
class ScorecardKpiGrid extends StatelessWidget {
  final int totalOrders;
  final double crdRate;
  final double docAccuracy;
  final double fulfillmentRate;

  const ScorecardKpiGrid({
    super.key,
    required this.totalOrders,
    required this.crdRate,
    required this.docAccuracy,
    required this.fulfillmentRate,
  });

  Widget _buildMetric(String label, String value, IconData icon, Color color) {
    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surface,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, size: 16, color: color),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  label,
                  style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            value,
            style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: AppTheme.charcoal),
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
          child: _buildMetric(
            l10n.supplierScorecardTotalOrders(totalOrders),
            '$totalOrders',
            Icons.shopping_bag_outlined,
            AppTheme.cobalt,
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: _buildMetric(
            l10n.supplierScorecardCrdRate,
            '${crdRate.toStringAsFixed(1)}%',
            Icons.event_available_outlined,
            crdRate >= 85 ? AppTheme.emerald : AppTheme.orange,
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: _buildMetric(
            l10n.supplierScorecardDocAccuracy,
            '${docAccuracy.toStringAsFixed(1)}%',
            Icons.assignment_turned_in_outlined,
            docAccuracy >= 90 ? AppTheme.emerald : AppTheme.orange,
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: _buildMetric(
            l10n.supplierScorecardFulfillmentRate,
            '${fulfillmentRate.toStringAsFixed(1)}%',
            Icons.local_shipping_outlined,
            fulfillmentRate >= 95 ? AppTheme.emerald : AppTheme.orange,
          ),
        ),
      ],
    );
  }
}

/// Performance Progress Bars
class ScorecardPerformanceBars extends StatelessWidget {
  final double crdRate;
  final double docAccuracy;
  final double fulfillmentRate;

  const ScorecardPerformanceBars({
    super.key,
    required this.crdRate,
    required this.docAccuracy,
    required this.fulfillmentRate,
  });

  Widget _buildProgressBar(String label, double value, Color color) {
    final clamped = (value / 100).clamp(0.0, 1.0);
    return Padding(
      padding: const EdgeInsetsDirectional.symmetric(vertical: 6),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(label, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppTheme.charcoal)),
              Text('${value.toStringAsFixed(1)}%', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: color)),
            ],
          ),
          const SizedBox(height: 6),
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(
              value: clamped,
              minHeight: 8,
              backgroundColor: AppTheme.border,
              valueColor: AlwaysStoppedAnimation<Color>(color),
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Container(
      padding: const EdgeInsetsDirectional.all(16),
      decoration: BoxDecoration(
        color: AppTheme.surface,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            l10n.scorecardKpiHeader,
            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13.5, color: AppTheme.charcoal),
          ),
          const SizedBox(height: 12),
          _buildProgressBar(l10n.supplierScorecardCrdRate, crdRate, crdRate >= 85 ? AppTheme.emerald : AppTheme.orange),
          _buildProgressBar(l10n.supplierScorecardDocAccuracy, docAccuracy, docAccuracy >= 90 ? AppTheme.emerald : AppTheme.orange),
          _buildProgressBar(l10n.supplierScorecardFulfillmentRate, fulfillmentRate, fulfillmentRate >= 95 ? AppTheme.emerald : AppTheme.orange),
        ],
      ),
    );
  }
}
