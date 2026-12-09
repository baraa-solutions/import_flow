import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../models/financial_settlement_model.dart';
import 'settlement_ui.dart';

String odooJournalCategoryLabel(BuildContext context, String category) {
  switch (category) {
    case 'Goods':
      return context.l10n.odooJournalCatGoods;
    case 'Freight':
      return context.l10n.odooJournalCatFreight;
    case 'Customs':
      return context.l10n.odooJournalCatCustoms;
    case 'Clearance':
      return context.l10n.odooJournalCatClearance;
    case 'Transport':
      return context.l10n.odooJournalCatTransport;
    case 'Demurrage':
      return context.l10n.odooJournalCatDemurrage;
    case 'Price_Adjustment':
      return context.l10n.odooJournalCatPriceAdjustment;
    default:
      return category;
  }
}

void copyOdooJournalEntryTsv(BuildContext context, OdooJournalEntryModel entry) {
  final l10n = context.l10n;
  final egp = l10n.financialSettlementCurrencyEgp;
  final buffer = StringBuffer();
  buffer.writeln(l10n.settlementOdooTsvTitle(entry.settlementCode));
  buffer.writeln(
      '${l10n.settlementOdooLblImporter}:\t${entry.companyName}\t${l10n.settlementOdooLblSupplier}:\t${entry.supplierName}');
  buffer.writeln(
      '${l10n.settlementOdooLblImportFile}:\t${entry.importFileCode}\t${l10n.settlementOdooLblDate}:\t${entry.entryDate}');
  buffer.writeln(
      '${l10n.settlementOdooLblTotalDebitCredit}:\t${entry.totalDebit.toStringAsFixed(2)} $egp');
  buffer.writeln('');
  buffer.writeln([
    l10n.odooJournalColAccountCode,
    l10n.odooJournalColAccountName,
    l10n.odooJournalColPartner,
    l10n.odooJournalColLabel,
    l10n.odooJournalColDebit,
    l10n.odooJournalColCredit,
    l10n.odooJournalColForeignCurrency,
    l10n.odooJournalColCostCategory,
  ].join('\t'));

  for (final l in entry.lines) {
    final debit = l.debit > 0 ? l.debit.toStringAsFixed(2) : '0.00';
    final credit = l.credit > 0 ? l.credit.toStringAsFixed(2) : '0.00';
    final fc =
        l.amountCurrency != null ? '${l.amountCurrency!.toStringAsFixed(2)} ${l.currency}' : '';
    final cat = odooJournalCategoryLabel(context, l.costCategory);
    buffer.writeln(
        '${l.accountCode}\t${l.accountName}\t${l.partnerName}\t${l.label}\t$debit\t$credit\t$fc\t$cat');
  }

  CopyHelper.copy(
    context,
    buffer.toString(),
    customMessage: l10n.odooJournalCopyTsvSuccess,
  );
}

class OdooJournalLinesTable extends ConsumerWidget {
  final OdooJournalEntryModel entry;
  final String egp;

  const OdooJournalLinesTable({
    super.key,
    required this.entry,
    required this.egp,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final secondaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    return Container(
      decoration: BoxDecoration(
        border: Border.all(color: SettlementTokens.border),
        borderRadius: BorderRadius.circular(SettlementTokens.radius),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(SettlementTokens.radius),
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            scrollDirection: Axis.vertical,
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: ConstrainedBox(
                constraints: BoxConstraints(minWidth: constraints.maxWidth),
                child: DataTable(
                  headingRowHeight: density.tableHeadingHeight,
                  dataRowMinHeight: density.tableRowHeight,
                  dataRowMaxHeight: density.tableRowHeight + 12,
                  columnSpacing: density.byDensity(20.0, 14.0, 10.0),
                  horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
                  headingRowColor: WidgetStateProperty.all(SettlementTokens.tableHeadFill),
                  columns: [
                    DataColumn(label: settlementHeadCell(l10n.odooJournalColAccountCode)),
                    DataColumn(label: settlementHeadCell(l10n.odooJournalColAccountName)),
                    DataColumn(label: settlementHeadCell(l10n.odooJournalColPartner)),
                    DataColumn(label: settlementHeadCell(l10n.odooJournalColLabel)),
                    DataColumn(label: settlementHeadCell(l10n.odooJournalColDebit), numeric: true),
                    DataColumn(label: settlementHeadCell(l10n.odooJournalColCredit), numeric: true),
                    DataColumn(
                        label: settlementHeadCell(l10n.odooJournalColForeignCurrency), numeric: true),
                    DataColumn(label: settlementHeadCell(l10n.odooJournalColCostCategory)),
                  ],
                  rows: entry.lines.map((l) {
                    final isDebit = l.debit > 0;
                    final debitStr = l.debit > 0 ? '${l.debit.toStringAsFixed(2)} $egp' : '-';
                    final creditStr = l.credit > 0 ? '${l.credit.toStringAsFixed(2)} $egp' : '-';
                    final fcStr = l.amountCurrency != null
                        ? '${l.amountCurrency!.toStringAsFixed(2)} ${l.currency}'
                        : '-';
                    final catStr = odooJournalCategoryLabel(context, l.costCategory);
                    final rowSummary =
                        '${l.accountCode}\t${l.accountName}\t${l.partnerName}\t${l.label}\t$debitStr\t$creditStr\t$fcStr\t$catStr';

                    return DataRow(
                      color: WidgetStateProperty.all(
                        isDebit ? AppTheme.emerald.withValues(alpha: 0.04) : Colors.transparent,
                      ),
                      cells: [
                        DataCell(
                          CopyableTableCell(
                            value: l.accountCode,
                            rowSummary: rowSummary,
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                              decoration: BoxDecoration(
                                color: isDebit
                                    ? AppTheme.emerald.withValues(alpha: 0.1)
                                    : SettlementTokens.tableHeadFill,
                                borderRadius: BorderRadius.circular(4),
                              ),
                              child: LtrText(
                                l.accountCode,
                                style: TextStyle(
                                  fontWeight: FontWeight.bold,
                                  fontSize: secondaryFontSize,
                                ),
                              ),
                            ),
                          ),
                        ),
                        DataCell(
                          CopyableTableCell(
                            value: l.accountName,
                            rowSummary: rowSummary,
                            child: Text(l.accountName, style: TextStyle(fontSize: cellFontSize)),
                          ),
                        ),
                        DataCell(
                          CopyableTableCell(
                            value: l.partnerName,
                            rowSummary: rowSummary,
                            child: Text(
                              l.partnerName,
                              style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.w600),
                            ),
                          ),
                        ),
                        DataCell(
                          CopyableTableCell(
                            value: l.label,
                            rowSummary: rowSummary,
                            child: ConstrainedBox(
                              constraints: const BoxConstraints(maxWidth: 280),
                              child: Text(
                                l.label,
                                style: TextStyle(fontSize: cellFontSize),
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                          ),
                        ),
                        DataCell(
                          CopyableTableCell(
                            value: debitStr,
                            rowSummary: rowSummary,
                            child: SettlementMoneyText(
                              debitStr,
                              style: TextStyle(
                                fontWeight: isDebit ? FontWeight.bold : FontWeight.normal,
                                color: isDebit ? AppTheme.emerald : AppTheme.textMuted,
                                fontSize: cellFontSize,
                              ),
                            ),
                          ),
                        ),
                        DataCell(
                          CopyableTableCell(
                            value: creditStr,
                            rowSummary: rowSummary,
                            child: SettlementMoneyText(
                              creditStr,
                              style: TextStyle(
                                fontWeight: !isDebit ? FontWeight.bold : FontWeight.normal,
                                color: !isDebit ? AppTheme.charcoal : AppTheme.textMuted,
                                fontSize: cellFontSize,
                              ),
                            ),
                          ),
                        ),
                        DataCell(
                          CopyableTableCell(
                            value: fcStr,
                            rowSummary: rowSummary,
                            child: SettlementMoneyText(
                              fcStr,
                              style: TextStyle(fontSize: cellFontSize, color: AppTheme.textStrong),
                            ),
                          ),
                        ),
                        DataCell(
                          CopyableTableCell(
                            value: catStr,
                            rowSummary: rowSummary,
                            child: _buildCategoryBadge(context, l.costCategory, secondaryFontSize),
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
      ),
    );
  }

  Widget _buildCategoryBadge(BuildContext context, String category, double fontSize) {
    final Color color;
    switch (category) {
      case 'Goods':
        color = AppTheme.emerald;
        break;
      case 'Freight':
        color = AppTheme.cobalt;
        break;
      case 'Customs':
        color = AppTheme.wcagCobalt;
        break;
      case 'Clearance':
        color = AppTheme.wcagEmerald;
        break;
      case 'Transport':
        color = AppTheme.orange;
        break;
      case 'Demurrage':
        color = AppTheme.crimson;
        break;
      case 'Price_Adjustment':
        color = AppTheme.wcagOrange;
        break;
      default:
        color = AppTheme.textStrong;
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(4),
      ),
      child: Text(
        odooJournalCategoryLabel(context, category),
        style: TextStyle(color: color, fontWeight: FontWeight.bold, fontSize: fontSize),
      ),
    );
  }
}
