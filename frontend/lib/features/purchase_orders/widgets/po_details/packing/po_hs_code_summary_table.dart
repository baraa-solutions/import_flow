import 'package:flutter/material.dart';

import '../../../../../core/localization/app_localizations.dart';
import '../../../../../core/theme/app_theme.dart';
import '../../po_table_cells.dart';
import '../po_resolved_metrics.dart';

/// Summary table grouped by HS Code for PO Packing List.
class PoHsCodeSummaryTable extends StatelessWidget {
  final POResolvedMetrics metrics;

  const PoHsCodeSummaryTable({
    super.key,
    required this.metrics,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return SelectionArea(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '📊 ${l.summaryByHsCodeReport}',
            style: TextStyle(
              fontWeight: FontWeight.bold,
              fontSize: 13,
              color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
            ),
          ),
          const SizedBox(height: 6),
          Table(
            border: TableBorder.all(
              color: isDark ? AppTheme.darkBorder : AppTheme.cloudWhite,
            ),
            children: [
              TableRow(
                decoration: BoxDecoration(
                  color: isDark ? AppTheme.darkSurface : AppTheme.cloudWhite,
                ),
                children: [
                  _headerCell(l.hsCode, isDark),
                  _headerCell(l.qtyPcsCol, isDark),
                  _headerCell(l.qtyPkgCol, isDark),
                  _headerCell(l.totalNetWeightCol, isDark),
                  _headerCell(l.totalGrossWeightCol, isDark),
                  _headerCell(l.totalCargoCbmMetric, isDark),
                ],
              ),
              ...metrics.hsSummaryMap.values.map(
                (summary) {
                  final summaryHs = '${summary['hs_code']}';
                  final isMismatched = metrics.reconciliation.items
                      .any((r) => r.hsCode == summaryHs && !r.isMatched);
                  return TableRow(
                    decoration: isMismatched ? poMismatchRowDecoration(isDark) : null,
                    children: [
                      Padding(
                        padding: const EdgeInsetsDirectional.all(6),
                        child: isMismatched
                            ? Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  const Icon(Icons.warning_amber_rounded, size: 12, color: AppTheme.crimson),
                                  const SizedBox(width: 3),
                                  Text(
                                    summaryHs,
                                    style: const TextStyle(
                                      fontSize: 11,
                                      fontWeight: FontWeight.bold,
                                      color: AppTheme.crimson,
                                    ),
                                  ),
                                ],
                              )
                            : Text(
                                summaryHs,
                                style: const TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.bold,
                                  color: AppTheme.cobalt,
                                ),
                              ),
                      ),
                      _cellText('${summary['qty_pcs']}', isDark),
                      _cellText('${summary['qty_pkg']}', isDark),
                      _cellText('${(summary['total_net'] as double).toStringAsFixed(1)} kg', isDark),
                      Padding(
                        padding: const EdgeInsetsDirectional.all(6),
                        child: Text(
                          '${(summary['total_gross'] as double).toStringAsFixed(1)} kg',
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.bold,
                            color: isDark ? AppTheme.darkTextPrimary : null,
                          ),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsetsDirectional.all(6),
                        child: Text(
                          '${(summary['total_cbm'] as double).toStringAsFixed(3)} m³',
                          style: const TextStyle(
                            fontSize: 11,
                            color: AppTheme.orange,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                      ),
                    ],
                  );
                },
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _headerCell(String label, bool isDark) {
    return Padding(
      padding: const EdgeInsetsDirectional.all(6),
      child: Text(
        label,
        style: TextStyle(
          fontWeight: FontWeight.bold,
          fontSize: 11,
          color: isDark ? AppTheme.darkTextPrimary : null,
        ),
      ),
    );
  }

  Widget _cellText(String text, bool isDark) {
    return Padding(
      padding: const EdgeInsetsDirectional.all(6),
      child: Text(
        text,
        style: TextStyle(fontSize: 11, color: isDark ? AppTheme.darkTextPrimary : null),
      ),
    );
  }
}
