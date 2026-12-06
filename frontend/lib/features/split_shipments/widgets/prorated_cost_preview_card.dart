import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../split_shipments_provider.dart';

/// Card previewing the fair prorated landed cost breakdown across split B/Ls.
class ProratedCostPreviewCard extends ConsumerWidget {
  final List<SplitAllocationData> allocations;
  final VoidCallback onRecalculatePool;

  const ProratedCostPreviewCard({
    super.key,
    required this.allocations,
    required this.onRecalculatePool,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final headerStyle = TextStyle(fontWeight: FontWeight.bold, fontSize: headerFontSize);

    if (allocations.isEmpty) {
      return Container(
        padding: density.contentPadding,
        alignment: Alignment.center,
        child: Text(
          l10n.splitShipmentsEmptyAllocations,
          style: TextStyle(color: AppTheme.textSecondary, fontSize: cellFontSize),
        ),
      );
    }

    final totalCustoms = allocations.fold(0.0, (acc, item) => acc + item.proratedCustomsCost);
    final totalFreight = allocations.fold(0.0, (acc, item) => acc + item.proratedFreightCost);
    final totalLanded = totalCustoms + totalFreight;

    return Card(
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: BorderSide(color: AppTheme.border.withValues(alpha: 0.3)),
      ),
      child: SingleChildScrollView(
        padding: density.cardPadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.pie_chart, color: AppTheme.cobalt, size: density.headerIconSize),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    l10n.splitShipmentsProratedTitle,
                    style: TextStyle(
                      fontWeight: FontWeight.bold,
                      fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
                      color: AppTheme.charcoal,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                AppButton(
                  label: l10n.splitShipmentsRecalculatePoolBtn,
                  icon: Icons.refresh,
                  size: density.isUltraCompact ? AppButtonSize.small : AppButtonSize.medium,
                  variant: AppButtonVariant.secondary,
                  onPressed: onRecalculatePool,
                ),
              ],
            ),
            SizedBox(height: density.byDensity(16.0, 10.0, 8.0)),

            // Allocations table
            LayoutBuilder(
              builder: (context, constraints) {
                return SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: ConstrainedBox(
                    constraints: BoxConstraints(minWidth: constraints.maxWidth),
                    child: DataTable(
                      headingRowColor: WidgetStateProperty.all(AppTheme.surfaceAlt),
                      headingRowHeight: density.tableHeadingHeight,
                      dataRowMinHeight: density.tableRowHeight,
                      dataRowMaxHeight: density.tableRowHeight + 8,
                      columnSpacing: density.byDensity(20.0, 14.0, 10.0),
                      horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
                      columns: [
                        DataColumn(label: Text(l10n.splitShipmentsColSplitBl, style: headerStyle)),
                        DataColumn(label: Text(l10n.splitShipmentsColItemSku, style: headerStyle)),
                        DataColumn(label: Text(l10n.splitShipmentsColAllocatedQty, style: headerStyle)),
                        DataColumn(label: Text(l10n.splitShipmentsColAllocationRatio, style: headerStyle)),
                        DataColumn(label: Text(l10n.splitShipmentsColProratedCustoms, style: headerStyle)),
                        DataColumn(label: Text(l10n.splitShipmentsColProratedFreight, style: headerStyle)),
                        DataColumn(label: Text(l10n.totalCostMetric, style: headerStyle)),
                      ],
                      rows: allocations.map((alloc) {
                        final itemTotal = alloc.proratedCustomsCost + alloc.proratedFreightCost;
                        return DataRow(
                          cells: [
                            DataCell(
                              Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Text(
                                    alloc.splitBlNumber,
                                    style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt, fontSize: cellFontSize),
                                  ),
                                  IconButton(
                                    icon: const Icon(Icons.copy, size: 14, color: AppTheme.textSecondary),
                                    tooltip: l10n.splitShipmentsCopySplitBlTooltip,
                                    onPressed: () => CopyHelper.copy(context, alloc.splitBlNumber),
                                  ),
                                ],
                              ),
                            ),
                            DataCell(Text(alloc.itemSku, style: TextStyle(fontSize: cellFontSize))),
                            DataCell(Text('${alloc.allocatedQuantity.toStringAsFixed(0)} ${l10n.poBalanceUnit}', style: TextStyle(fontSize: cellFontSize))),
                            DataCell(Text('${(alloc.allocationRatio * 100).toStringAsFixed(1)}%', style: TextStyle(fontSize: cellFontSize))),
                            DataCell(Text('${alloc.proratedCustomsCost.toStringAsFixed(2)} ${alloc.currency}', style: TextStyle(fontSize: cellFontSize))),
                            DataCell(Text('${alloc.proratedFreightCost.toStringAsFixed(2)} ${alloc.currency}', style: TextStyle(fontSize: cellFontSize))),
                            DataCell(
                              Text(
                                '${itemTotal.toStringAsFixed(2)} ${alloc.currency}',
                                style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.charcoal, fontSize: cellFontSize),
                              ),
                            ),
                          ],
                        );
                      }).toList(),
                    ),
                  ),
                );
              },
            ),
            Divider(height: density.byDensity(32.0, 20.0, 14.0)),

            // Summary Footer
            Container(
              width: double.infinity,
              padding: density.cardPadding,
              decoration: BoxDecoration(
                color: AppTheme.surfaceAlt,
                borderRadius: BorderRadius.circular(8),
              ),
              child: Wrap(
                alignment: WrapAlignment.spaceAround,
                spacing: 16,
                runSpacing: 8,
                children: [
                  _buildSummaryItem(density, l10n.splitShipmentsTotalProratedCustoms, '${totalCustoms.toStringAsFixed(2)} ${l10n.egpCurrency}'),
                  _buildSummaryItem(density, l10n.splitShipmentsTotalProratedFreight, '${totalFreight.toStringAsFixed(2)} ${l10n.egpCurrency}'),
                  _buildSummaryItem(density, l10n.splitShipmentsTotalProratedLanded, '${totalLanded.toStringAsFixed(2)} ${l10n.egpCurrency}', isBold: true),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSummaryItem(DisplayDensityMode density, String label, String value, {bool isBold = false}) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          label,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize),
            color: AppTheme.textSecondary,
          ),
        ),
        const SizedBox(height: 4),
        Text(
          value,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(density.metricValueFontSize + 1),
            fontWeight: isBold ? FontWeight.bold : FontWeight.w600,
            color: isBold ? AppTheme.cobalt : AppTheme.charcoal,
          ),
        ),
      ],
    );
  }
}
