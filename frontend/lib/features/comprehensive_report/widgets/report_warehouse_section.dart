import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../../core/widgets/widgets.dart';
import '../../warehouse_receiving/models/warehouse_receiving_model.dart';
import 'report_card_container.dart';
import 'report_copy_badge.dart';

/// Warehouse receiving & GRN data section for Comprehensive Report.
class ReportWarehouseSection extends ConsumerWidget {
  final AsyncValue<List<WarehouseReceivingModel>> state;

  const ReportWarehouseSection({
    super.key,
    required this.state,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    return ReportCardContainer(
      title: l.compReportSecWarehouse,
      icon: Icons.warehouse_outlined,
      iconColor: AppTheme.emerald,
      child: state.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (err, _) => Text('${l.errorPrefix} $err', style: const TextStyle(color: AppTheme.crimson)),
        data: (list) {
          if (list.isEmpty) return Text(l.compReportNoWarehouseData, style: const TextStyle(color: Colors.grey));
          final wh = list.first;
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Wrap(
                spacing: 12,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  ReportCopyBadge(
                    textToCopy: wh.grnCode,
                    label: l.compReportGrnChip(wh.grnCode),
                    color: AppTheme.charcoal.withValues(alpha: 0.1),
                    borderColor: AppTheme.charcoal.withValues(alpha: 0.3),
                    textColor: AppTheme.charcoal,
                  ),
                  Text(
                    wh.warehouseName,
                    style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.bold),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 16,
                runSpacing: 4,
                children: [
                  Text(l.compReportArrivalDatetime(wh.arrivalDatetime), style: TextStyle(fontSize: cellFontSize, color: Colors.grey)),
                  Text(l.compReportInspectorPrefix(wh.inspectorName), style: TextStyle(fontSize: cellFontSize, color: Colors.grey)),
                ],
              ),
              const Divider(height: 20),
              Wrap(
                spacing: 24,
                runSpacing: 8,
                alignment: WrapAlignment.spaceAround,
                children: [
                  _miniStat(l.compReportQtyInvoiced, wh.totalInvoicedQty.toString(), cellFontSize),
                  _miniStat(l.compReportQtyAccepted, wh.totalAcceptedQty.toString(), cellFontSize),
                  _miniStat(l.compReportQtyShortage, wh.totalShortageQty.toString(), cellFontSize),
                  _miniStat(l.compReportQtyDamaged, wh.totalDamagedQty.toString(), cellFontSize),
                ],
              ),
              const SizedBox(height: 12),
              if (wh.grnItems.isNotEmpty)
                Container(
                  width: double.infinity,
                  decoration: BoxDecoration(border: Border.all(color: Colors.grey.shade300), borderRadius: BorderRadius.circular(6)),
                  clipBehavior: Clip.antiAlias,
                  child: LayoutBuilder(
                    builder: (context, constraints) => SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: ConstrainedBox(
                        constraints: BoxConstraints(minWidth: constraints.maxWidth),
                        child: DataTable(
                          headingRowHeight: density.tableHeadingHeight,
                          dataRowMinHeight: density.tableRowHeight,
                          dataRowMaxHeight: density.tableRowHeight + 8,
                          columnSpacing: density.byDensity(18.0, 14.0, 10.0),
                          horizontalMargin: density.byDensity(14.0, 10.0, 8.0),
                          columns: [
                            DataColumn(label: Text(l.compReportTableColCode, style: TextStyle(fontSize: headerFontSize, fontWeight: FontWeight.bold))),
                            DataColumn(label: Text(l.compReportTableColItem, style: TextStyle(fontSize: headerFontSize, fontWeight: FontWeight.bold))),
                            DataColumn(label: Text(l.compReportTableColInvoiced, style: TextStyle(fontSize: headerFontSize, fontWeight: FontWeight.bold))),
                            DataColumn(label: Text(l.compReportTableColAccepted, style: TextStyle(fontSize: headerFontSize, fontWeight: FontWeight.bold))),
                            DataColumn(label: Text(l.compReportTableColShortage, style: TextStyle(fontSize: headerFontSize, fontWeight: FontWeight.bold))),
                            DataColumn(label: Text(l.compReportTableColDamaged, style: TextStyle(fontSize: headerFontSize, fontWeight: FontWeight.bold))),
                          ],
                          rows: wh.grnItems.map((item) {
                            final rowSummary = '${item.itemCode} | ${item.itemName} | Invoiced: ${item.invoicedQty} | Accepted: ${item.acceptedQty} | Shortage: ${item.shortageQty} | Damaged: ${item.damagedQty}';
                            return DataRow(cells: [
                              DataCell(CopyableTableCell(
                                value: item.itemCode,
                                rowSummary: rowSummary,
                                child: Text(item.itemCode, style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.bold)),
                              )),
                              DataCell(CopyableTableCell(
                                value: item.itemName,
                                rowSummary: rowSummary,
                                child: Text(item.itemName, style: TextStyle(fontSize: cellFontSize)),
                              )),
                              DataCell(CopyableTableCell(
                                value: item.invoicedQty.toString(),
                                rowSummary: rowSummary,
                                child: Text(item.invoicedQty.toString(), style: TextStyle(fontSize: cellFontSize)),
                              )),
                              DataCell(CopyableTableCell(
                                value: item.acceptedQty.toString(),
                                rowSummary: rowSummary,
                                child: Text(item.acceptedQty.toString(), style: TextStyle(fontSize: cellFontSize)),
                              )),
                              DataCell(CopyableTableCell(
                                value: item.shortageQty.toString(),
                                rowSummary: rowSummary,
                                child: Text(item.shortageQty.toString(), style: TextStyle(fontSize: cellFontSize)),
                              )),
                              DataCell(CopyableTableCell(
                                value: item.damagedQty.toString(),
                                rowSummary: rowSummary,
                                child: Text(item.damagedQty.toString(), style: TextStyle(fontSize: cellFontSize)),
                              )),
                            ]);
                          }).toList(),
                        ),
                      ),
                    ),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }

  static Widget _miniStat(String label, String value, double labelFontSize) {
    return Column(
      children: [
        Text(value, style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(labelFontSize + 1), fontWeight: FontWeight.bold, color: AppTheme.charcoal)),
        const SizedBox(height: 2),
        Text(label, style: TextStyle(fontSize: labelFontSize, color: Colors.grey.shade600)),
      ],
    );
  }
}
