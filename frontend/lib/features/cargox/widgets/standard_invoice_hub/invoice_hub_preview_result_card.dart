import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../../core/widgets/ltr_text.dart';
import '../../models/cargox_model.dart';

/// Preview result area displaying invoices summary and parsed line items.
class InvoiceHubPreviewResultCard extends ConsumerWidget {
  final ExtractionResponseModel response;

  const InvoiceHubPreviewResultCard({super.key, required this.response});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);
    final headerStyle = TextStyle(fontWeight: FontWeight.bold, fontSize: headerFontSize);

    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: Colors.grey.shade300),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(
            padding: density.cardPadding,
            decoration: BoxDecoration(
              color: const Color(0xFFF4F6F7),
              borderRadius: const BorderRadiusDirectional.only(topStart: Radius.circular(10), topEnd: Radius.circular(10)),
              border: Border(bottom: BorderSide(color: Colors.grey.shade300)),
            ),
            child: Row(
              children: [
                const Icon(Icons.table_chart, size: 16, color: AppTheme.charcoal),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    l10n.cargoxLiveItemsPreviewHeader,
                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize, color: AppTheme.charcoal),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
          for (final result in response.results) ...[
            Padding(
              padding: density.cardPadding,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Wrap(
                    spacing: 12,
                    runSpacing: 6,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                        decoration: BoxDecoration(
                          color: AppTheme.cobalt.withValues(alpha: 0.12),
                          borderRadius: BorderRadius.circular(6),
                        ),
                        child: Text(
                          l10n.cargoxLivePreviewInvoiceBadge(result.invoiceNumber ?? 'Default'),
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize, color: AppTheme.cobalt),
                        ),
                      ),
                      Text(
                        l10n.cargoxLivePreviewTotalValue(result.payload.subtotal.toStringAsFixed(2), result.payload.currencyCode),
                        style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize, color: AppTheme.emerald),
                      ),
                      Text(
                        l10n.cargoxLivePreviewGrossNet(
                          result.payload.grossWeight.toStringAsFixed(1),
                          result.payload.netWeight.toStringAsFixed(1),
                          result.payload.weightUnit,
                        ),
                        style: TextStyle(fontSize: cellFontSize, color: Colors.grey.shade700),
                      ),
                    ],
                  ),
                  SizedBox(height: density.byDensity(8.0, 6.0, 4.0)),
                  LayoutBuilder(
                    builder: (context, constraints) => SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: ConstrainedBox(
                        constraints: BoxConstraints(minWidth: constraints.maxWidth),
                        child: DataTable(
                          headingRowHeight: density.tableHeadingHeight,
                          dataRowMinHeight: density.tableRowHeight,
                          dataRowMaxHeight: density.tableRowHeight + 8,
                          columnSpacing: density.byDensity(16.0, 12.0, 10.0),
                          horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
                          headingRowColor: WidgetStateProperty.all(const Color(0xFFF8F9F9)),
                          columns: [
                            DataColumn(label: Text('#', style: headerStyle)),
                            DataColumn(label: Text(l10n.hsCode, style: headerStyle)),
                            DataColumn(label: Text(l10n.standardInvoiceManufacturer, style: headerStyle)),
                            DataColumn(label: Text(l10n.colDescription, style: headerStyle)),
                            DataColumn(label: Text(l10n.colQuantity, style: headerStyle)),
                            DataColumn(label: Text(l10n.colUnitPrice, style: headerStyle)),
                            DataColumn(label: Text(l10n.colTotalAmount, style: headerStyle)),
                            DataColumn(label: Text(l10n.colGrossWeight, style: headerStyle)),
                            DataColumn(label: Text(l10n.standardInvoiceWeightNet, style: headerStyle)),
                          ],
                          rows: result.payload.items.map((item) {
                            final rowSummary =
                                '${item.index}. ${item.hsCode} | ${item.description} | ${item.quantity} ${item.qtyUnit} @ ${item.unitPrice.toStringAsFixed(4)} = ${item.totalAmount.toStringAsFixed(2)} | Gross: ${item.grossWeightKg} | Net: ${item.netWeightKg}';
                            return DataRow(
                              cells: [
                                DataCell(CopyableTableCell(value: '${item.index}', rowSummary: rowSummary, child: Text('${item.index}', style: TextStyle(fontSize: cellFontSize)))),
                                DataCell(CopyableTableCell(
                                  value: item.hsCode,
                                  rowSummary: rowSummary,
                                  child: LtrText(item.hsCode, style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize)),
                                )),
                                DataCell(CopyableTableCell(value: item.manufacturer ?? '—', rowSummary: rowSummary, child: Text(item.manufacturer ?? '—', style: TextStyle(fontSize: cellFontSize)))),
                                DataCell(CopyableTableCell(value: item.description, rowSummary: rowSummary, child: Text(item.description, style: TextStyle(fontSize: cellFontSize)))),
                                DataCell(CopyableTableCell(value: '${item.quantity} ${item.qtyUnit}', rowSummary: rowSummary, child: Text('${item.quantity} ${item.qtyUnit}', style: TextStyle(fontSize: cellFontSize)))),
                                DataCell(CopyableTableCell(value: item.unitPrice.toStringAsFixed(4), rowSummary: rowSummary, child: Text(item.unitPrice.toStringAsFixed(4), style: TextStyle(fontSize: cellFontSize)))),
                                DataCell(CopyableTableCell(
                                  value: item.totalAmount.toStringAsFixed(2),
                                  rowSummary: rowSummary,
                                  child: Text(
                                    item.totalAmount.toStringAsFixed(2),
                                    style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.emerald, fontSize: cellFontSize),
                                  ),
                                )),
                                DataCell(CopyableTableCell(value: '${item.grossWeightKg} ${result.payload.weightUnit}', rowSummary: rowSummary, child: Text('${item.grossWeightKg} ${result.payload.weightUnit}', style: TextStyle(fontSize: cellFontSize)))),
                                DataCell(CopyableTableCell(value: '${item.netWeightKg} ${result.payload.weightUnit}', rowSummary: rowSummary, child: Text('${item.netWeightKg} ${result.payload.weightUnit}', style: TextStyle(fontSize: cellFontSize)))),
                              ],
                            );
                          }).toList(),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}
