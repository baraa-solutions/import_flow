import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../../core/widgets/ltr_text.dart';
import '../../models/invoices_aggregation_model.dart';
import '../settlement_ui.dart';

class FinalSettlementInvoicesTable extends StatelessWidget {
  final List<AggregatedInvoiceItemModel> invoices;

  const FinalSettlementInvoicesTable({
    super.key,
    required this.invoices,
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
    final l10n = context.l10n;
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final secondaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    if (invoices.isEmpty) {
      return SettlementPanel(
        filled: true,
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: SettlementStateView.empty(
          message: l10n.settlementClo01NoInvoices,
          icon: Icons.receipt_long_outlined,
        ),
      );
    }

    final egp = l10n.financialSettlementCurrencyEgp;

    return Container(
      decoration: BoxDecoration(
        color: Theme.of(context).cardColor,
        borderRadius: BorderRadius.circular(SettlementTokens.radius),
        border: Border.all(color: SettlementTokens.border),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(SettlementTokens.radius),
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: ConstrainedBox(
              constraints: BoxConstraints(minWidth: constraints.maxWidth),
              child: DataTable(
                headingRowColor: WidgetStateProperty.all(SettlementTokens.tableHeadFill),
                columnSpacing: density.byDensity(18.0, 14.0, 10.0),
                horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
                headingRowHeight: density.tableHeadingHeight,
                dataRowMinHeight: density.tableRowHeight,
                dataRowMaxHeight: density.tableRowHeight + 16,
            columns: [
              DataColumn(label: settlementHeadCell(l10n.settlementClo01ColInvoice)),
              DataColumn(label: settlementHeadCell(l10n.settlementClo01ColParty)),
              DataColumn(label: settlementHeadCell(l10n.settlementClo01ColCategory)),
              DataColumn(label: settlementHeadCell(l10n.settlementClo01ColOriginal), numeric: true),
              DataColumn(label: settlementHeadCell(l10n.settlementClo01ColTotal), numeric: true),
              DataColumn(label: settlementHeadCell(l10n.settlementClo01ColPaid), numeric: true),
              DataColumn(label: settlementHeadCell(l10n.settlementClo01ColRemaining), numeric: true),
              DataColumn(label: settlementHeadCell(l10n.settlementClo01ColPayStatus)),
              DataColumn(label: settlementHeadCell(l10n.settlementClo01ColSource)),
            ],
            rows: invoices.map((inv) {
              final isPaid = inv.paymentStatus == 'PAID' ||
                  (inv.remainingAmountEgp != null && inv.remainingAmountEgp == 0);
              final isPartial = inv.paymentStatus == 'PARTIAL';
              final statusColor = isPaid
                  ? AppTheme.emerald
                  : isPartial
                      ? AppTheme.orange
                      : AppTheme.crimson;
              final statusLabel = isPaid
                  ? l10n.settlementClo01PaidFull
                  : isPartial
                      ? l10n.settlementClo01PaidPartial
                      : l10n.settlementClo01Unpaid;

              return DataRow(
                cells: [
                  DataCell(
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        LtrText(
                          inv.invoiceNo,
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize),
                        ),
                        if (inv.paymentReference != null && inv.paymentReference!.isNotEmpty)
                          Padding(
                            padding: const EdgeInsets.only(top: 2),
                            child: InkWell(
                              onTap: () => CopyHelper.copy(context, inv.paymentReference!),
                              borderRadius: BorderRadius.circular(4),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  const Icon(Icons.tag, size: 11, color: AppTheme.cobalt),
                                  const SizedBox(width: 3),
                                  Text(
                                    inv.paymentReference!,
                                    style: TextStyle(
                                      fontSize: secondaryFontSize,
                                      fontFamily: 'monospace',
                                      fontWeight: FontWeight.w600,
                                      color: AppTheme.cobalt,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
                  DataCell(
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisAlignment: MainAxisAlignment.center,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          inv.partyName,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.w600),
                        ),
                        Text(
                          inv.partyTypeAr,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: secondaryFontSize, color: AppTheme.textMuted),
                        ),
                      ],
                    ),
                  ),
                  DataCell(Text(inv.categoryAr, style: const TextStyle(fontSize: 11))),
                  DataCell(
                    SettlementMoneyText(
                      inv.currency == 'EGP'
                          ? (inv.amountEgp != null
                              ? '${formatSettlementMoney(inv.amountEgp!)} $egp'
                              : l10n.settlementNotAvailable)
                          : '${formatSettlementMoney(inv.amountFc)} ${inv.currency ?? l10n.settlementNotAvailable}',
                      style: const TextStyle(fontSize: 12),
                    ),
                  ),
                  DataCell(
                    SettlementMoneyText(
                      inv.amountEgp != null
                          ? '${formatSettlementMoney(inv.amountEgp!)} $egp'
                          : l10n.settlementNotAvailable,
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
                    ),
                  ),
                  DataCell(
                    SettlementMoneyText(
                      '${formatSettlementMoney(inv.paidAmountEgp)} $egp',
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: AppTheme.emerald,
                      ),
                    ),
                  ),
                  DataCell(
                    SettlementMoneyText(
                      inv.remainingAmountEgp != null
                          ? '${formatSettlementMoney(inv.remainingAmountEgp!)} $egp'
                          : l10n.settlementNotAvailable,
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: (inv.remainingAmountEgp == null || inv.remainingAmountEgp! > 0)
                            ? AppTheme.crimson
                            : AppTheme.textMuted,
                      ),
                    ),
                  ),
                  DataCell(
                    SettlementStatusChip(
                      label: statusLabel,
                      color: statusColor,
                      dense: true,
                    ),
                  ),
                  DataCell(
                    Text(
                      inv.sourceModule,
                      style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
                    ),
                  ),
                ],
              );
            }).toList(),
          ),
            ),
          ),
        ),
      ),
    );
  }
}
