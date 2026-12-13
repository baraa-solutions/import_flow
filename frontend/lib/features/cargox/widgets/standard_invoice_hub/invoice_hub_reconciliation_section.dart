import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/app_status_badge.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../models/cargox_model.dart';
import 'invoice_hub_formatters.dart';

/// Matching status against BL/PO, discrepancies highlights, variance indicators,
/// and discrepancy rectification notices for standard invoices.
class InvoiceHubReconciliationSection extends ConsumerWidget {
  final StandardInvoiceComparisonResponseModel? comparisonResult;

  const InvoiceHubReconciliationSection({
    super.key,
    required this.comparisonResult,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    if (comparisonResult == null) {
      return Container(
        padding: EdgeInsets.all(density.byDensity(40.0, 28.0, 20.0)),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(12),
        ),
        child: Column(
          children: [
            Icon(Icons.compare_arrows, size: 48, color: Colors.grey.shade400),
            const SizedBox(height: 12),
            Text(
              l10n.standardInvoiceNoComparisonData,
              style: TextStyle(fontSize: density.metricTitleFontSize, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 6),
            Text(
              l10n.standardInvoiceNoComparisonDataSub,
              style: TextStyle(color: Colors.grey.shade600, fontSize: cellFontSize),
            ),
          ],
        ),
      );
    }

    final c = comparisonResult!;
    final sectionSpacing = density.byDensity(20.0, 14.0, 10.0);
    final headerSpacing = density.byDensity(10.0, 8.0, 6.0);
    final sectionStyle = TextStyle(fontSize: density.metricTitleFontSize, fontWeight: FontWeight.bold);

    return Container(
      padding: density.contentPadding,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildComparisonStatsBanner(context, density, c),
          SizedBox(height: sectionSpacing),
          Text(l10n.standardInvoiceCompHeadersSection, style: sectionStyle),
          SizedBox(height: headerSpacing),
          _buildComparisonTable(context, density, c.headerComparisons),
          SizedBox(height: sectionSpacing),
          Text(l10n.standardInvoiceCompFinancialsSection, style: sectionStyle),
          SizedBox(height: headerSpacing),
          _buildComparisonTable(context, density, c.financialComparisons),
          SizedBox(height: sectionSpacing),
          Text(l10n.standardInvoiceCompItemsSection, style: sectionStyle),
          SizedBox(height: headerSpacing),
          _buildLineItemsComparisonTable(context, density, c.lineItemComparisons),
          if (c.hasDiscrepancies) ...[
            SizedBox(height: density.byDensity(24.0, 16.0, 12.0)),
            _buildRectificationNoticeSection(context, density, c),
          ],
        ],
      ),
    );
  }

  Widget _buildComparisonStatsBanner(
    BuildContext context,
    DisplayDensityMode density,
    StandardInvoiceComparisonResponseModel c,
  ) {
    final l10n = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    Color bg = AppTheme.emerald.withValues(alpha: 0.1);
    Color border = AppTheme.emerald;
    IconData icon = Icons.check_circle;
    String title = l10n.standardInvoiceMatch100Banner;

    if (c.approvalBlocked || c.hasCriticalMismatch) {
      bg = AppTheme.crimson.withValues(alpha: 0.1);
      border = AppTheme.crimson;
      icon = Icons.block;
      title = c.criticalMismatchesCount > 0
          ? (isAr
              ? 'تم إيقاف الاعتماد لوجود ${c.criticalMismatchesCount} فروق جوهرية (${l10n.standardInvoiceCriticalMismatchBanner(c.criticalMismatchesCount)})'
              : 'Approval Blocked: ${l10n.standardInvoiceCriticalMismatchBanner(c.criticalMismatchesCount)}')
          : (isAr
              ? 'تم إيقاف الاعتماد لوجود مخالفة جوهرية (فروق مقارنة / قاعدة W1.1)'
              : 'Approval Blocked: Material / W1.1 Discrepancy Detected');
    } else if (c.hasDiscrepancies) {
      bg = AppTheme.orange.withValues(alpha: 0.1);
      border = AppTheme.orange;
      icon = Icons.warning;
      title = l10n.standardInvoiceDiscrepanciesBanner(c.totalDiscrepanciesCount);
    }

    return Container(
      padding: density.cardPadding,
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, color: border, size: 30),
              const SizedBox(width: 14),
              Expanded(
                child: Text(
                  title,
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: density.metricTitleFontSize, color: border),
                ),
              ),
            ],
          ),
          if ((c.approvalBlocked || c.hasCriticalMismatch) && c.blockingReasons.isNotEmpty) ...[
            const SizedBox(height: 8),
            ...c.blockingReasons.map(
              (reason) => Padding(
                padding: const EdgeInsetsDirectional.only(start: 44, bottom: 2),
                child: Text(
                  '• $reason',
                  style: TextStyle(fontSize: 12, color: border, fontWeight: FontWeight.w600),
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildComparisonTable(
    BuildContext context,
    DisplayDensityMode density,
    List<StandardInvoiceComparisonRowModel> rows,
  ) {
    final l10n = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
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
              DataColumn(label: Text(l10n.standardInvoiceColComparedField)),
              DataColumn(label: Text(l10n.standardInvoiceColSystemValue)),
              DataColumn(label: Text(l10n.standardInvoiceColSupplierValue)),
              DataColumn(label: Text(l10n.standardInvoiceColMatchStatus)),
              DataColumn(label: Text(l10n.standardInvoiceColDiffAndNotes)),
            ],
            rows: rows.map((r) {
              final label = isAr ? r.fieldLabelAr : r.fieldLabelEn;
              final rowSummary =
                  '$label | System: ${r.systemValue ?? "—"} | Supplier: ${r.supplierValue ?? "—"} | Status: ${r.status} | Diff: ${r.difference ?? r.notes ?? "—"}';
              return DataRow(
                cells: [
                  DataCell(CopyableTableCell(value: label, rowSummary: rowSummary, child: Text(label))),
                  DataCell(CopyableTableCell(
                    value: r.systemValue ?? '—',
                    rowSummary: rowSummary,
                    child: Text(r.systemValue ?? '—', style: const TextStyle(fontWeight: FontWeight.bold)),
                  )),
                  DataCell(CopyableTableCell(value: r.supplierValue ?? '—', rowSummary: rowSummary, child: Text(r.supplierValue ?? '—'))),
                  DataCell(Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        r.status == 'MATCH'
                            ? Icons.check_circle_outline
                            : (r.status == 'CRITICAL_MISMATCH' ? Icons.block : Icons.warning_amber_rounded),
                        size: 15,
                        color: r.status == 'MATCH'
                            ? AppTheme.emerald
                            : (r.status == 'CRITICAL_MISMATCH' ? AppTheme.crimson : AppTheme.orange),
                      ),
                      const SizedBox(width: 6),
                      AppStatusBadge.fromStatus(
                        status: r.status,
                        label: resolveInvoiceHubStatusLabel(context, r.status),
                        size: AppStatusBadgeSize.small,
                      ),
                    ],
                  )),
                  DataCell(CopyableTableCell(
                    value: r.difference ?? r.notes ?? '—',
                    rowSummary: rowSummary,
                    child: Text(
                      r.difference ?? r.notes ?? '—',
                      style: TextStyle(color: r.status == 'MATCH' ? Colors.grey : AppTheme.crimson),
                    ),
                  )),
                ],
              );
            }).toList(),
          ),
        ),
      ),
    );
  }

  Widget _buildLineItemsComparisonTable(
    BuildContext context,
    DisplayDensityMode density,
    List<StandardInvoiceLineComparisonRowModel> rows,
  ) {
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
              DataColumn(label: Text(l10n.standardInvoiceColHsSystem)),
              DataColumn(label: Text(l10n.standardInvoiceColHsSupplier)),
              DataColumn(label: Text(l10n.standardInvoiceColQtySystem)),
              DataColumn(label: Text(l10n.standardInvoiceColQtySupplier)),
              DataColumn(label: Text(l10n.standardInvoiceColPriceSystem)),
              DataColumn(label: Text(l10n.standardInvoiceColPriceSupplier)),
              DataColumn(label: Text(l10n.standardInvoiceColMatchStatus)),
              DataColumn(label: Text(l10n.standardInvoiceColDiffAndNotes)),
            ],
            rows: rows.map((r) {
              final rowSummary =
                  '${r.index}. ${r.productCode} | HS Sys: ${r.hsCodeSystem ?? "—"} / Supp: ${r.hsCodeSupplier ?? "—"} | Qty Sys: ${r.qtySystem} / Supp: ${r.qtySupplier} | Price Sys: ${r.unitPriceSystem.toStringAsFixed(2)} / Supp: ${r.unitPriceSupplier.toStringAsFixed(2)} | Status: ${r.status} | Notes: ${r.notes ?? "—"}';
              return DataRow(
                cells: [
                  DataCell(CopyableTableCell(value: '${r.index}', rowSummary: rowSummary, child: Text('${r.index}'))),
                  DataCell(CopyableTableCell(value: r.productCode, rowSummary: rowSummary, child: Text(r.productCode))),
                  DataCell(CopyableTableCell(value: r.hsCodeSystem ?? '—', rowSummary: rowSummary, child: Text(r.hsCodeSystem ?? '—'))),
                  DataCell(CopyableTableCell(value: r.hsCodeSupplier ?? '—', rowSummary: rowSummary, child: Text(r.hsCodeSupplier ?? '—'))),
                  DataCell(CopyableTableCell(value: '${r.qtySystem}', rowSummary: rowSummary, child: Text('${r.qtySystem}'))),
                  DataCell(CopyableTableCell(value: '${r.qtySupplier}', rowSummary: rowSummary, child: Text('${r.qtySupplier}'))),
                  DataCell(CopyableTableCell(
                    value: r.unitPriceSystem.toStringAsFixed(2),
                    rowSummary: rowSummary,
                    child: Text(r.unitPriceSystem.toStringAsFixed(2)),
                  )),
                  DataCell(CopyableTableCell(
                    value: r.unitPriceSupplier.toStringAsFixed(2),
                    rowSummary: rowSummary,
                    child: Text(r.unitPriceSupplier.toStringAsFixed(2)),
                  )),
                  DataCell(Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        r.status == 'MATCH'
                            ? Icons.check_circle_outline
                            : (r.status == 'CRITICAL_MISMATCH' ? Icons.block : Icons.warning_amber_rounded),
                        size: 15,
                        color: r.status == 'MATCH'
                            ? AppTheme.emerald
                            : (r.status == 'CRITICAL_MISMATCH' ? AppTheme.crimson : AppTheme.orange),
                      ),
                      const SizedBox(width: 6),
                      AppStatusBadge.fromStatus(
                        status: r.status,
                        label: resolveInvoiceHubStatusLabel(context, r.status),
                        size: AppStatusBadgeSize.small,
                      ),
                    ],
                  )),
                  DataCell(CopyableTableCell(value: r.notes ?? '—', rowSummary: rowSummary, child: Text(r.notes ?? '—'))),
                ],
              );
            }).toList(),
          ),
        ),
      ),
    );
  }

  Widget _buildRectificationNoticeSection(
    BuildContext context,
    DisplayDensityMode density,
    StandardInvoiceComparisonResponseModel c,
  ) {
    final l10n = context.l10n;

    return Container(
      padding: density.cardPadding,
      decoration: BoxDecoration(
        color: const Color(0xFFF8F9FA),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: Colors.blueGrey.shade200),
      ),
      child: Material(
        type: MaterialType.transparency,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              l10n.standardInvoiceRectificationSectionTitle,
              style: TextStyle(fontWeight: FontWeight.bold, fontSize: density.metricTitleFontSize),
            ),
            const SizedBox(height: 12),
            if (c.rectificationNoticeEn != null)
              ListTile(
                title: Text(
                  l10n.standardInvoiceRectificationEnTitle,
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: DisplayDensityMode.clampFontSize(density.tableHeaderFontSize)),
                ),
                subtitle: Text(c.rectificationNoticeEn!, maxLines: 3, overflow: TextOverflow.ellipsis),
                trailing: AppButton(
                  label: l10n.copy,
                  icon: Icons.copy,
                  variant: AppButtonVariant.primary,
                  size: AppButtonSize.small,
                  onPressed: () {
                    CopyHelper.copy(
                      context,
                      c.rectificationNoticeEn!,
                      customMessage: l10n.standardInvoiceCopiedToClipboard(l10n.standardInvoiceRectificationEnTitle),
                    );
                  },
                ),
              ),
            const Divider(),
            if (c.rectificationNoticeAr != null)
              ListTile(
                title: Text(
                  l10n.standardInvoiceRectificationArTitle,
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: DisplayDensityMode.clampFontSize(density.tableHeaderFontSize)),
                ),
                subtitle: Text(c.rectificationNoticeAr!, maxLines: 3, overflow: TextOverflow.ellipsis),
                trailing: AppButton(
                  label: l10n.copy,
                  icon: Icons.copy,
                  variant: AppButtonVariant.success,
                  size: AppButtonSize.small,
                  onPressed: () {
                    CopyHelper.copy(
                      context,
                      c.rectificationNoticeAr!,
                      customMessage: l10n.standardInvoiceCopiedToClipboard(l10n.standardInvoiceRectificationArTitle),
                    );
                  },
                ),
              ),
          ],
        ),
      ),
    );
  }
}
