import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:frontend/core/widgets/widgets.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/domain_enum_labels.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../models/financial_settlement_model.dart';
import 'settlement_ui.dart';

/// Localised label of a settlement expense category (code or legacy label).
String settlementCategoryLabel(BuildContext context, String cat) {
  switch (cat) {
    case 'Freight':
      return context.l10n.financialSettlementCategoryFreight;
    case 'Customs Duty':
      return context.l10n.financialSettlementCategoryCustomsDuty;
    case 'Brokerage':
      return context.l10n.financialSettlementCategoryBrokerage;
    case 'Local Transport':
      return context.l10n.financialSettlementCategoryLocalTransport;
    case 'Storage':
      return context.l10n.financialSettlementCategoryStorage;
    default:
      return DomainEnums.labelIfKnown(context.l10n, DomainEnumType.clearanceExpenseCategory, cat) ??
          cat;
  }
}

/// Localised label of a settlement allocation rule.
String settlementRuleLabel(BuildContext context, String rule) {
  switch (rule) {
    case 'Volume-Based':
      return context.l10n.financialSettlementRuleVolumeBased;
    case 'Value-Based':
      return context.l10n.financialSettlementRuleValueBased;
    case 'Weight-Based':
      return context.l10n.financialSettlementRuleWeightBased;
    case 'Equal':
      return context.l10n.financialSettlementRuleEqual;
    default:
      return rule;
  }
}

class SettlementRegistryExpensesTable extends ConsumerWidget {
  final LandedCostSettlementModel record;
  final String egp;

  const SettlementRegistryExpensesTable({
    super.key,
    required this.record,
    required this.egp,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final density = ref.watch(displayDensityProvider);

    return _SettlementTableFrame(
      child: DataTable(
        headingRowHeight: density.byDensity(36.0, 34.0, density.tableHeadingHeight),
        dataRowMinHeight: density.byDensity(36.0, 35.0, density.tableRowHeight),
        dataRowMaxHeight: density.byDensity(40.0, 38.0, density.tableRowHeight + 6),
        columnSpacing: density.byDensity(20.0, 14.0, 10.0),
        horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
        headingRowColor: WidgetStateProperty.all(SettlementTokens.tableHeadFill),
        columns: [
          DataColumn(label: settlementHeadCell(l10n.financialSettlementColInvoiceNo)),
          DataColumn(label: settlementHeadCell(l10n.financialSettlementColCategory)),
          DataColumn(label: settlementHeadCell(l10n.financialSettlementColProvider)),
          DataColumn(label: settlementHeadCell(l10n.financialSettlementColAmountFx), numeric: true),
          DataColumn(
              label: settlementHeadCell(l10n.financialSettlementColExchangeRate), numeric: true),
          DataColumn(label: settlementHeadCell(l10n.financialSettlementColAmountEgp), numeric: true),
          DataColumn(label: settlementHeadCell(l10n.financialSettlementColAllocationRule)),
        ],
        rows: record.expenseInvoices.map((exp) {
          final category = settlementCategoryLabel(context, exp.category);
          final rule = settlementRuleLabel(context, exp.allocationRule);
          final amountFx = '${formatSettlementMoney(exp.amountFx)} ${exp.currency}';
          final amountEgp = '${formatSettlementMoney(exp.amountEgp)} $egp';
          final rowSummary =
              '${exp.invoiceNo}\t$category\t${exp.providerName}\t${exp.amountFx.toStringAsFixed(2)} ${exp.currency}\t${exp.exchangeRate}\t${exp.amountEgp.toStringAsFixed(2)} $egp\t$rule';
          return DataRow(cells: [
            DataCell(CopyableTableCell(
              value: exp.invoiceNo,
              rowSummary: rowSummary,
              child: LtrText(exp.invoiceNo, style: const TextStyle(fontWeight: FontWeight.bold)),
            )),
            DataCell(CopyableTableCell(value: category, rowSummary: rowSummary, child: Text(category))),
            DataCell(CopyableTableCell(
                value: exp.providerName, rowSummary: rowSummary, child: Text(exp.providerName))),
            DataCell(CopyableTableCell(
              value: amountFx,
              rowSummary: rowSummary,
              child: SettlementMoneyText(amountFx),
            )),
            DataCell(CopyableTableCell(
              value: '${exp.exchangeRate}',
              rowSummary: rowSummary,
              child: SettlementMoneyText('${exp.exchangeRate}'),
            )),
            DataCell(CopyableTableCell(
              value: amountEgp,
              rowSummary: rowSummary,
              child: SettlementMoneyText(
                amountEgp,
                style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt),
              ),
            )),
            DataCell(CopyableTableCell(
              value: rule,
              rowSummary: rowSummary,
              child: SettlementStatusChip(label: rule, color: AppTheme.textStrong, dense: true),
            )),
          ]);
        }).toList(),
      ),
    );
  }
}

class SettlementRegistryItemsTable extends ConsumerWidget {
  final LandedCostSettlementModel record;
  final String egp;

  const SettlementRegistryItemsTable({
    super.key,
    required this.record,
    required this.egp,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final density = ref.watch(displayDensityProvider);
    String money(double v) => '${formatSettlementMoney(v)} $egp';

    return _SettlementTableFrame(
      child: DataTable(
        headingRowHeight: density.byDensity(36.0, 34.0, density.tableHeadingHeight),
        dataRowMinHeight: density.byDensity(36.0, 35.0, density.tableRowHeight),
        dataRowMaxHeight: density.byDensity(40.0, 38.0, density.tableRowHeight + 6),
        columnSpacing: density.byDensity(20.0, 14.0, 10.0),
        horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
        headingRowColor: WidgetStateProperty.all(AppTheme.emerald.withValues(alpha: 0.08)),
        columns: [
          DataColumn(label: settlementHeadCell(l10n.financialSettlementColItemCode)),
          DataColumn(label: settlementHeadCell(l10n.financialSettlementColItemName)),
          DataColumn(label: settlementHeadCell(l10n.financialSettlementColQty), numeric: true),
          DataColumn(label: settlementHeadCell(l10n.financialSettlementColFobUnit), numeric: true),
          DataColumn(
              label: settlementHeadCell(l10n.financialSettlementColAllocatedFreight),
              numeric: true),
          DataColumn(
              label: settlementHeadCell(l10n.financialSettlementColAllocatedCustoms),
              numeric: true),
          DataColumn(
              label: settlementHeadCell(l10n.financialSettlementColAllocatedClearance),
              numeric: true),
          DataColumn(
              label: settlementHeadCell(l10n.financialSettlementColAllocatedTransport),
              numeric: true),
          DataColumn(
              label: settlementHeadCell(l10n.financialSettlementColUnitLandedCost), numeric: true),
          DataColumn(
              label: settlementHeadCell(l10n.financialSettlementColMarkupFactor), numeric: true),
        ],
        rows: record.itemLandedCosts.map((itm) {
          String raw(double v) => '${v.toStringAsFixed(2)} $egp';
          final rowSummary =
              '${itm.itemCode}\t${itm.itemName}\t${itm.qtyLabel}\t${raw(itm.fobUnitEgp)}\t${raw(itm.allocatedFreightEgp)}\t${raw(itm.allocatedCustomsEgp)}\t${raw(itm.allocatedClearanceEgp)}\t${raw(itm.allocatedTransportEgp)}\t${raw(itm.unitLandedCostEgp)}\t${itm.markupFactor.toStringAsFixed(3)}x';

          Widget cell(String value, Widget child) =>
              CopyableTableCell(value: value, rowSummary: rowSummary, child: child);

          final unitLanded = money(itm.unitLandedCostEgp);
          final markup = '${itm.markupFactor.toStringAsFixed(3)}x';
          return DataRow(cells: [
            DataCell(cell(
                itm.itemCode, LtrText(itm.itemCode, style: const TextStyle(fontWeight: FontWeight.bold)))),
            DataCell(cell(itm.itemName, Text(itm.itemName))),
            DataCell(cell(itm.qtyLabel, SettlementMoneyText(itm.qtyLabel))),
            DataCell(cell(money(itm.fobUnitEgp), SettlementMoneyText(money(itm.fobUnitEgp)))),
            DataCell(cell(
                money(itm.allocatedFreightEgp), SettlementMoneyText(money(itm.allocatedFreightEgp)))),
            DataCell(cell(
                money(itm.allocatedCustomsEgp), SettlementMoneyText(money(itm.allocatedCustomsEgp)))),
            DataCell(cell(money(itm.allocatedClearanceEgp),
                SettlementMoneyText(money(itm.allocatedClearanceEgp)))),
            DataCell(cell(money(itm.allocatedTransportEgp),
                SettlementMoneyText(money(itm.allocatedTransportEgp)))),
            DataCell(cell(
              unitLanded,
              SettlementMoneyText(
                unitLanded,
                style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.emerald),
              ),
            )),
            DataCell(cell(
              markup,
              SettlementMoneyText(
                markup,
                style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt),
              ),
            )),
          ]);
        }).toList(),
      ),
    );
  }
}

class _SettlementTableFrame extends StatelessWidget {
  final Widget child;
  const _SettlementTableFrame({required this.child});

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        border: Border.all(color: SettlementTokens.border),
        borderRadius: BorderRadius.circular(8),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(8),
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: ConstrainedBox(
              constraints: BoxConstraints(minWidth: constraints.maxWidth),
              child: child,
            ),
          ),
        ),
      ),
    );
  }
}
