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
          // TODO(E-L10N): splitShipmentsEmptyAllocations
          'لا توجد بوالص شحن مجزأة مسجلة حالياً',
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
                    // TODO(E-L10N): splitShipmentsProratedTitle
                    'توزيع التكاليف التناسبية على البوالص المجزأة',
                    style: TextStyle(
                      fontWeight: FontWeight.bold,
                      fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
                      color: AppTheme.charcoal,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                AppButton(
                  // TODO(E-L10N): splitShipmentsRecalculatePoolBtn
                  label: 'تحديث مجمع التكاليف',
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
                        // TODO(E-L10N): splitShipmentsColSplitBl
                        DataColumn(label: Text('البوليصة المجزأة', style: headerStyle)),
                        // TODO(E-L10N): splitShipmentsColItemSku
                        DataColumn(label: Text('رمز الصنف', style: headerStyle)),
                        // TODO(E-L10N): splitShipmentsColAllocatedQty
                        DataColumn(label: Text('الكمية المخصصة', style: headerStyle)),
                        // TODO(E-L10N): splitShipmentsColAllocationRatio
                        DataColumn(label: Text('نسبة التخصيص', style: headerStyle)),
                        // TODO(E-L10N): splitShipmentsColProratedCustoms
                        DataColumn(label: Text('جمارك تناسبية', style: headerStyle)),
                        // TODO(E-L10N): splitShipmentsColProratedFreight
                        DataColumn(label: Text('نولون تناسبي', style: headerStyle)),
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
                                    // TODO(E-L10N): splitShipmentsCopySplitBlTooltip
                                    tooltip: 'نسخ رقم البوليصة الجزئية',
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
                  // TODO(E-L10N): splitShipmentsTotalProratedCustoms
                  _buildSummaryItem(density, 'إجمالي الجمارك الموزعة', '${totalCustoms.toStringAsFixed(2)} ${l10n.egpCurrency}'),
                  // TODO(E-L10N): splitShipmentsTotalProratedFreight
                  _buildSummaryItem(density, 'إجمالي النولون الموزع', '${totalFreight.toStringAsFixed(2)} ${l10n.egpCurrency}'),
                  // TODO(E-L10N): splitShipmentsTotalProratedLanded
                  _buildSummaryItem(density, 'إجمالي التكلفة التناسبية', '${totalLanded.toStringAsFixed(2)} ${l10n.egpCurrency}', isBold: true),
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
