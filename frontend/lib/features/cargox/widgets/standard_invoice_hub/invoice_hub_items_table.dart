import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../../core/widgets/ltr_text.dart';
import '../../models/cargox_model.dart';

/// Parsed invoice line items table, HS codes, unit prices, amounts, weights,
/// and supplier/buyer commercial metadata.
class InvoiceHubItemsTable extends ConsumerWidget {
  final StandardInvoicePayloadModel? supplierData;

  const InvoiceHubItemsTable({
    super.key,
    required this.supplierData,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    if (supplierData == null) {
      return Container(
        padding: EdgeInsets.all(density.byDensity(40.0, 28.0, 20.0)),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(12),
        ),
        child: Column(
          children: [
            Icon(Icons.file_copy_outlined, size: 48, color: Colors.grey.shade400),
            const SizedBox(height: 12),
            Text(
              l10n.standardInvoiceNoExtractedData,
              style: TextStyle(fontSize: density.metricTitleFontSize, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 6),
            Text(
              l10n.standardInvoiceNoExtractedDataSub,
              style: TextStyle(color: Colors.grey.shade600, fontSize: cellFontSize),
            ),
          ],
        ),
      );
    }

    final p = supplierData!;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';

    return Container(
      padding: density.contentPadding,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Expanded(
                child: Text(
                  l10n.standardInvoiceDetailsHeader(p.invoiceNumber ?? p.invoiceType, p.invoiceDate ?? 'N/A'),
                  style: TextStyle(
                    fontSize: density.headerTitleFontSize,
                    fontWeight: FontWeight.bold,
                    color: AppTheme.charcoal,
                  ),
                ),
              ),
              Chip(
                label: Text('${p.totalAmount.toStringAsFixed(2)} ${p.currencyCode}'),
                backgroundColor: AppTheme.emerald.withValues(alpha: 0.15),
                labelStyle: TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: cellFontSize,
                  color: AppTheme.emerald,
                ),
              ),
            ],
          ),
          Divider(height: density.byDensity(24.0, 18.0, 14.0)),
          LayoutBuilder(
            builder: (context, constraints) {
              final sellerCard = _buildInfoCard(l10n.standardInvoiceSellerCardTitle, [
                l10n.sellerCompanyLabel(p.sellerName ?? 'N/A'),
                l10n.sellerTaxIdLabel(p.sellerTaxId ?? 'N/A'),
                '${isAr ? "كود المدينة الدولي:" : "City Code (UN/LOCODE):"} ${p.sellerCityCode ?? "N/A"}',
                l10n.sellerCountryLabel(p.sellerCountryCode ?? 'N/A'),
                l10n.sellerAddressLabel(p.sellerAddress ?? 'N/A'),
              ], density);
              final buyerCard = _buildInfoCard(l10n.standardInvoiceBuyerCardTitle, [
                l10n.buyerCompanyLabel(p.buyerName ?? 'N/A'),
                l10n.buyerTaxIdLabel(p.buyerTaxId ?? 'N/A'),
                l10n.buyerAcidNumberLabel(p.acidNumber ?? 'N/A'),
                l10n.buyerIncotermAndCurrencyLabel(p.incoterm ?? 'N/A', p.currencyCode),
                '${isAr ? "ميناء الشحن:" : "Origin Port (POL):"} ${p.originPort ?? "N/A"}',
                '${isAr ? "ميناء الوصول:" : "Destination Port (POD):"} ${p.destinationPort ?? "N/A"}',
              ], density);

              if (constraints.maxWidth < 700) {
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [sellerCard, const SizedBox(height: 12), buyerCard],
                );
              }
              return Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(child: sellerCard),
                  const SizedBox(width: 16),
                  Expanded(child: buyerCard),
                ],
              );
            },
          ),
          SizedBox(height: density.byDensity(20.0, 14.0, 10.0)),
          Text(
            l10n.standardInvoiceExtractedItemsHeader,
            style: TextStyle(fontSize: density.metricTitleFontSize, fontWeight: FontWeight.bold),
          ),
          SizedBox(height: density.byDensity(10.0, 8.0, 6.0)),
          _buildItemsTable(context, density, p.items),
        ],
      ),
    );
  }

  Widget _buildInfoCard(String title, List<String> lines, DisplayDensityMode density) {
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);
    return Container(
      padding: density.cardPadding,
      decoration: BoxDecoration(
        color: const Color(0xFFF8F9FA),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: Colors.grey.shade300),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            style: TextStyle(
              fontWeight: FontWeight.bold,
              fontSize: DisplayDensityMode.clampFontSize(density.tableHeaderFontSize),
              color: AppTheme.charcoal,
            ),
          ),
          const SizedBox(height: 8),
          ...lines.map(
            (l) => Padding(
              padding: const EdgeInsets.only(bottom: 4.0),
              child: Text(l, style: TextStyle(fontSize: cellFontSize)),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildItemsTable(BuildContext context, DisplayDensityMode density, List<StandardInvoiceLineItemModel> items) {
    final l10n = context.l10n;
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    return LayoutBuilder(
      builder: (context, constraints) => SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: ConstrainedBox(
          constraints: BoxConstraints(minWidth: constraints.maxWidth),
          child: DataTable(
            headingRowHeight: density.tableHeadingHeight,
            dataRowMinHeight: density.tableRowHeight,
            dataRowMaxHeight: density.tableRowHeight + 8,
            columnSpacing: density.byDensity(18.0, 14.0, 10.0),
            horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
            headingRowColor: WidgetStateProperty.all(AppTheme.charcoal),
            headingTextStyle: TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: headerFontSize),
            dataTextStyle: TextStyle(fontSize: cellFontSize, color: AppTheme.textPrimaryOf(context)),
            columns: [
              const DataColumn(label: Text('#')),
              DataColumn(label: Text(l10n.colProductCode)),
              DataColumn(label: Text(l10n.colHsCode)),
              DataColumn(label: Text(l10n.colDescription)),
              DataColumn(label: Text(l10n.colQuantity)),
              DataColumn(label: Text(l10n.colUnit)),
              DataColumn(label: Text(l10n.colUnitPrice)),
              DataColumn(label: Text(l10n.colTotalAmount)),
              DataColumn(label: Text(l10n.colGrossWeight)),
              DataColumn(label: Text(l10n.fieldNetWeight)),
              DataColumn(label: Text(l10n.weightUnitFieldLabel)),
            ],
            rows: items.map((item) {
              final rowSummary =
                  '${item.index}. ${item.productCode ?? ""} | ${item.hsCode} | ${item.description} | ${item.quantity} ${item.qtyUnit} @ ${item.unitPrice.toStringAsFixed(2)} = ${item.totalAmount.toStringAsFixed(2)} | Gross: ${item.grossWeightKg} | Net: ${item.netWeightKg} ${item.weightUnit}';
              return DataRow(
                cells: [
                  DataCell(CopyableTableCell(value: '${item.index}', rowSummary: rowSummary, child: Text('${item.index}'))),
                  DataCell(CopyableTableCell(value: item.productCode ?? '—', rowSummary: rowSummary, child: Text(item.productCode ?? '—'))),
                  DataCell(CopyableTableCell(
                    value: item.hsCode,
                    rowSummary: rowSummary,
                    child: LtrText(item.hsCode, style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize)),
                  )),
                  DataCell(CopyableTableCell(value: item.description, rowSummary: rowSummary, child: Text(item.description))),
                  DataCell(CopyableTableCell(value: '${item.quantity}', rowSummary: rowSummary, child: Text('${item.quantity}'))),
                  DataCell(CopyableTableCell(value: item.qtyUnit, rowSummary: rowSummary, child: Text(item.qtyUnit))),
                  DataCell(CopyableTableCell(value: item.unitPrice.toStringAsFixed(2), rowSummary: rowSummary, child: Text(item.unitPrice.toStringAsFixed(2)))),
                  DataCell(CopyableTableCell(
                    value: item.totalAmount.toStringAsFixed(2),
                    rowSummary: rowSummary,
                    child: Text(
                      item.totalAmount.toStringAsFixed(2),
                      style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.emerald, fontSize: cellFontSize),
                    ),
                  )),
                  DataCell(CopyableTableCell(value: '${item.grossWeightKg}', rowSummary: rowSummary, child: Text('${item.grossWeightKg}'))),
                  DataCell(CopyableTableCell(value: '${item.netWeightKg}', rowSummary: rowSummary, child: Text('${item.netWeightKg}'))),
                  DataCell(CopyableTableCell(value: item.weightUnit, rowSummary: rowSummary, child: Text(item.weightUnit))),
                ],
              );
            }).toList(),
          ),
        ),
      ),
    );
  }
}
