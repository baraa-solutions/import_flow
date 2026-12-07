import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/app_status_badge.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../vendor_quality_provider.dart';

class VendorHistoricalRankingTable extends ConsumerWidget {
  const VendorHistoricalRankingTable({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final rankingsAsync = ref.watch(vendorRankingsProvider);

    return SelectionArea(
      child: rankingsAsync.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(
          child: Text(
            l10n.vendorRankingLoadError(e),
            style: TextStyle(
              fontSize: DisplayDensityMode.clampFontSize(13),
              color: AppTheme.crimson,
            ),
          ),
        ),
        data: (rankings) {
          if (rankings.isEmpty) {
            return Center(
              child: Text(
                l10n.vendorRankingEmpty,
                style: TextStyle(
                  fontSize: DisplayDensityMode.clampFontSize(13),
                  color: AppTheme.textSecondaryOf(context),
                ),
              ),
            );
          }

          return ListView.builder(
            padding: density.contentPadding,
            itemCount: rankings.length,
            itemBuilder: (ctx, idx) {
              final r = rankings[idx];
              final passRate = r.inspectionsCount > 0 ? (r.passedCount / r.inspectionsCount) * 100 : 100.0;

              return Card(
                margin: EdgeInsetsDirectional.only(bottom: density.byDensity(12.0, 8.0, 6.0)),
                child: Padding(
                  padding: density.cardPadding,
                  child: Row(
                    children: [
                      Container(
                        width: 36,
                        height: 36,
                        alignment: Alignment.center,
                        decoration: BoxDecoration(
                          color: idx == 0
                              ? AppTheme.emerald.withValues(alpha: 0.15)
                              : idx == 1
                                  ? AppTheme.cobalt.withValues(alpha: 0.15)
                                  : AppTheme.charcoal.withValues(alpha: 0.1),
                          shape: BoxShape.circle,
                        ),
                        child: Text(
                          '#${idx + 1}',
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            fontSize: DisplayDensityMode.clampFontSize(13),
                            color: idx == 0
                                ? AppTheme.emerald
                                : idx == 1
                                    ? AppTheme.cobalt
                                    : AppTheme.charcoal,
                          ),
                        ),
                      ),
                      const SizedBox(width: 16),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                Flexible(
                                  child: Text(
                                    r.vendorName,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(
                                      fontWeight: FontWeight.bold,
                                      fontSize: DisplayDensityMode.clampFontSize(14),
                                      color: AppTheme.textPrimaryOf(ctx),
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 8),
                                AppStatusBadge(
                                  label: l10n.vendorRankingGradeBadge(r.currentGrade, r.avgOverallRating.toStringAsFixed(1)),
                                  severity: r.currentGrade == 'A'
                                      ? AppSeverity.success
                                      : r.currentGrade == 'B'
                                          ? AppSeverity.info
                                          : r.currentGrade == 'C'
                                              ? AppSeverity.warning
                                              : AppSeverity.danger,
                                ),
                              ],
                            ),
                            const SizedBox(height: 8),
                            Wrap(
                              spacing: 16,
                              runSpacing: 4,
                              children: [
                                Text(
                                  l10n.vendorRankingInspectionsCount(r.inspectionsCount),
                                  style: TextStyle(
                                    fontSize: DisplayDensityMode.clampFontSize(12),
                                    color: AppTheme.textSecondaryOf(ctx),
                                  ),
                                ),
                                Text(
                                  l10n.vendorRankingPassRate(passRate.toStringAsFixed(0)),
                                  style: TextStyle(
                                    fontSize: DisplayDensityMode.clampFontSize(12),
                                    color: AppTheme.emerald,
                                    fontWeight: FontWeight.bold,
                                  ),
                                ),
                                Text(
                                  l10n.vendorRankingAvgQuality(r.avgQualityScore.toStringAsFixed(1)),
                                  style: TextStyle(
                                    fontSize: DisplayDensityMode.clampFontSize(12),
                                    color: AppTheme.cobalt,
                                  ),
                                ),
                                Text(
                                  l10n.vendorRankingAvgTimeliness(r.avgDeliveryTimeliness.toStringAsFixed(1)),
                                  style: TextStyle(
                                    fontSize: DisplayDensityMode.clampFontSize(12),
                                    color: AppTheme.orange,
                                  ),
                                ),
                                Text(
                                  l10n.vendorRankingAvgDocs(r.avgDocumentationAccuracy.toStringAsFixed(1)),
                                  style: TextStyle(
                                    fontSize: DisplayDensityMode.clampFontSize(12),
                                    color: AppTheme.charcoal,
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(width: 12),
                      InkWell(
                        onTap: () => CopyHelper.copy(ctx, '${r.vendorName} - ${r.avgOverallRating.toStringAsFixed(1)}%'),
                        child: const Icon(Icons.copy_rounded, size: 20, color: AppTheme.cobalt),
                      ),
                    ],
                  ),
                ),
              );
            },
          );
        },
      ),
    );
  }
}
