import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../models/customs_consultation_model.dart';
import 'tariff_missing_widgets.dart';

class RecalculationVarianceTable extends StatelessWidget {
  final List<LineVarianceComparisonModel> comparisonLines;

  const RecalculationVarianceTable({
    super.key,
    required this.comparisonLines,
  });

  @override
  Widget build(BuildContext context) {
    final hasScope =
        context.getElementForInheritedWidgetOfExactType<UncontrolledProviderScope>() != null;
    if (!hasScope) return _buildTable(context, DisplayDensityMode.comfortable);
    return Consumer(
      builder: (context, ref, _) => _buildTable(context, ref.watch(displayDensityProvider)),
    );
  }

  Widget _buildTable(BuildContext context, DisplayDensityMode density) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final secondaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    return LayoutBuilder(
      builder: (context, constraints) => SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: ConstrainedBox(
          constraints: BoxConstraints(minWidth: constraints.maxWidth),
          child: DataTable(
            headingRowHeight: density.tableHeadingHeight,
            dataRowMinHeight: density.tableRowHeight,
            dataRowMaxHeight: density.tableRowHeight + 16,
            columnSpacing: density.byDensity(18.0, 14.0, 10.0),
            horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
            headingRowColor: WidgetStateProperty.all(
              isDark ? AppTheme.darkElevatedSurface : AppTheme.charcoal.withValues(alpha: 0.06),
            ),
            headingTextStyle: TextStyle(
              fontWeight: FontWeight.bold,
              color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
              fontSize: headerFontSize,
            ),
            columns: [
              DataColumn(label: Text(l.customsTariffItemCol)),
              DataColumn(label: Text(l.itemDescriptionAndOriginCol)),
              DataColumn(label: Text(l.quantityAndUnitCol)),
              DataColumn(label: Text(l.itemPriceCol)),
              DataColumn(label: Text(l.fobEgpCol)),
              DataColumn(label: Text(l.cifEgpCol)),
              DataColumn(label: Text(l.customsDutyCol)),
              DataColumn(label: Text(l.vatCol)),
              DataColumn(label: Text(l.totalTaxesAndDutiesCol)),
              DataColumn(label: Text(l.varianceCol)),
            ],
            rows: comparisonLines.map((line) {
              final lineDiff = line.totalTaxesVarianceEgp;
              final diffColor = lineDiff > 0
                  ? AppTheme.crimson
                  : (lineDiff < 0 ? AppTheme.emerald : AppTheme.textMuted);

              return DataRow(
                color: line.isTariffMissing ? WidgetStateProperty.all(AppTheme.orangeLight) : null,
                cells: [
                  DataCell(
                    line.isTariffMissing
                        ? const TariffMissingBadge()
                        : Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                            decoration: BoxDecoration(
                              color: AppTheme.cobalt.withValues(alpha: 0.12),
                              borderRadius: BorderRadius.circular(6),
                            ),
                            child: Text(
                              line.hsCode,
                              style: TextStyle(
                                fontSize: secondaryFontSize,
                                fontWeight: FontWeight.bold,
                                color: AppTheme.cobalt,
                              ),
                            ),
                          ),
                  ),
                  DataCell(
                    SizedBox(
                      width: 170,
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        mainAxisAlignment: MainAxisAlignment.center,
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(
                            line.itemName,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              fontSize: cellFontSize,
                              fontWeight: FontWeight.w600,
                              color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                            ),
                          ),
                          if (line.countryOfOrigin != null && line.countryOfOrigin!.isNotEmpty)
                            Text(
                              '${l.originPrefix} ${line.countryOfOrigin}',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                fontSize: secondaryFontSize,
                                color: isDark ? AppTheme.cobalt : AppTheme.wcagCobalt,
                              ),
                            ),
                        ],
                      ),
                    ),
                  ),
                  DataCell(
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisAlignment: MainAxisAlignment.center,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          '${line.preliminaryQty.toStringAsFixed(0)} ➔ ${line.finalQty.toStringAsFixed(0)}',
                          style: TextStyle(
                            fontSize: cellFontSize,
                            fontWeight: FontWeight.w600,
                            color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                          ),
                        ),
                        if (line.qtyVariance != 0)
                          Text(
                            '${line.qtyVariance > 0 ? "+" : ""}${line.qtyVariance.toStringAsFixed(0)}',
                            style: TextStyle(
                              fontSize: secondaryFontSize,
                              fontWeight: FontWeight.bold,
                              color: line.qtyVariance > 0 ? AppTheme.crimson : AppTheme.emerald,
                            ),
                          ),
                      ],
                    ),
                  ),
                  DataCell(
                    Text(
                      '${line.preliminaryUnitPrice.toStringAsFixed(2)} ➔ ${line.finalUnitPrice.toStringAsFixed(2)}',
                      style: TextStyle(
                        fontSize: cellFontSize,
                        color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal,
                      ),
                    ),
                  ),
                  DataCell(
                    Text(
                      '${line.finalFobEgp.toStringAsFixed(2)} EGP',
                      style: TextStyle(
                        fontSize: cellFontSize,
                        fontWeight: FontWeight.w600,
                        color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                      ),
                    ),
                  ),
                  DataCell(
                    Text(
                      '${line.finalCifEgp.toStringAsFixed(2)} EGP',
                      style: TextStyle(
                        fontSize: cellFontSize,
                        fontWeight: FontWeight.bold,
                        color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                      ),
                    ),
                  ),
                  DataCell(
                    Text(
                      '${line.dutyRatePct}% (${line.finalDutyEgp.toStringAsFixed(2)})',
                      style: TextStyle(
                        fontSize: cellFontSize,
                        color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal,
                      ),
                    ),
                  ),
                  DataCell(
                    Text(
                      '${line.vatRatePct}% (${line.finalVatEgp.toStringAsFixed(2)})',
                      style: TextStyle(
                        fontSize: cellFontSize,
                        color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal,
                      ),
                    ),
                  ),
                  DataCell(
                    Text(
                      '${line.finalTotalTaxesEgp.toStringAsFixed(2)} EGP',
                      style: TextStyle(
                        fontSize: cellFontSize,
                        fontWeight: FontWeight.bold,
                        color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                      ),
                    ),
                  ),
                  DataCell(
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(
                        color: diffColor.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(4),
                      ),
                      child: Text(
                        '${lineDiff > 0 ? "+" : ""}${lineDiff.toStringAsFixed(2)} EGP',
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          fontSize: secondaryFontSize,
                          color: diffColor,
                        ),
                      ),
                    ),
                  ),
                ],
              );
            }).toList(),
          ),
        ),
      ),
    );
  }
}
