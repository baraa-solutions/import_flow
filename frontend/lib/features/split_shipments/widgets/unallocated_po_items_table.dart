import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../split_shipments_provider.dart';

/// Table displaying purchase order items and their remaining unallocated quantities.
class UnallocatedPoItemsTable extends ConsumerWidget {
  final List<UnallocatedPoItem> items;
  final ValueChanged<UnallocatedPoItem> onAllocate;

  const UnallocatedPoItemsTable({
    super.key,
    required this.items,
    required this.onAllocate,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final headerStyle = TextStyle(fontWeight: FontWeight.bold, fontSize: headerFontSize);

    if (items.isEmpty) {
      return Container(
        padding: density.contentPadding,
        alignment: Alignment.center,
        child: Text(
          // TODO(E-L10N): splitShipmentsAllPoItemsAllocated
          'جميع بنود أوامر الشراء موزعة ومخصصة بالكامل للبوالص',
          style: TextStyle(
            color: AppTheme.emerald,
            fontWeight: FontWeight.bold,
            fontSize: cellFontSize,
          ),
        ),
      );
    }

    return LayoutBuilder(
      builder: (context, constraints) {
        return SingleChildScrollView(
          scrollDirection: Axis.vertical,
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: ConstrainedBox(
              constraints: BoxConstraints(minWidth: constraints.maxWidth),
              child: DataTable(
                headingRowColor: WidgetStateProperty.all(AppTheme.surfaceAlt),
                headingRowHeight: density.tableHeadingHeight,
                dataRowMinHeight: density.tableRowHeight,
                dataRowMaxHeight: density.tableRowHeight + 8,
                columnSpacing: density.byDensity(20.0, 14.0, 10.0),
                horizontalMargin: density.byDensity(20.0, 14.0, 10.0),
                columns: [
                  DataColumn(label: Text(l10n.operationalTsvHeaderPoNumber, style: headerStyle)),
                  // TODO(E-L10N): splitShipmentsColItemSku
                  DataColumn(label: Text('رمز الصنف', style: headerStyle)),
                  DataColumn(label: Text(l10n.colItemName, style: headerStyle)),
                  DataColumn(label: Text(l10n.poBalanceColOrderedQty, style: headerStyle)),
                  // TODO(E-L10N): splitShipmentsColPreviouslyAllocated
                  DataColumn(label: Text('المخصص سابقاً', style: headerStyle)),
                  // TODO(E-L10N): splitShipmentsColRemainingForSplit
                  DataColumn(label: Text('المتبقي للتجزئة', style: headerStyle)),
                  DataColumn(label: Text(l10n.tableActions, style: headerStyle)),
                ],
                rows: items.map((item) {
                  final rem = item.remainingQuantity;
                  return DataRow(
                    cells: [
                      DataCell(
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(item.poNumber, style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize)),
                            IconButton(
                              icon: const Icon(Icons.copy, size: 14, color: AppTheme.textSecondary),
                              // TODO(E-L10N): splitShipmentsCopyPoTooltip
                              tooltip: 'نسخ رقم أمر الشراء',
                              onPressed: () => CopyHelper.copy(context, item.poNumber),
                            ),
                          ],
                        ),
                      ),
                      DataCell(Text(item.itemSku, style: TextStyle(color: AppTheme.cobalt, fontSize: cellFontSize))),
                      DataCell(Text(item.itemName, style: TextStyle(fontSize: cellFontSize))),
                      DataCell(Text(item.totalQuantity.toStringAsFixed(0), style: TextStyle(fontSize: cellFontSize))),
                      DataCell(Text(item.allocatedQuantity.toStringAsFixed(0), style: TextStyle(fontSize: cellFontSize))),
                      DataCell(
                        Text(
                          rem.toStringAsFixed(0),
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            fontSize: cellFontSize,
                            color: rem > 0 ? AppTheme.orange : AppTheme.emerald,
                          ),
                        ),
                      ),
                      DataCell(
                        AppButton(
                          // TODO(E-L10N): splitShipmentsAllocateToBlBtn
                          label: 'تخصيص لبوليصة',
                          icon: Icons.call_split,
                          size: AppButtonSize.small,
                          variant: AppButtonVariant.primary,
                          onPressed: rem > 0 ? () => onAllocate(item) : null,
                        ),
                      ),
                    ],
                  );
                }).toList(),
              ),
            ),
          ),
        );
      },
    );
  }
}
