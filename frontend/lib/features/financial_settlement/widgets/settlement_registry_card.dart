import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:frontend/core/widgets/widgets.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../models/financial_settlement_model.dart';
import '../providers/financial_settlement_provider.dart';
import 'settlement_registry_tables.dart';
import 'settlement_ui.dart';

export 'settlement_registry_tables.dart'
    show settlementCategoryLabel, settlementRuleLabel;

/// One settlement in the registry: header, cost summary strip, the expense and
/// item tables, and the row actions. All data changes go through the
/// [financialSettlementProvider] notifier exactly as before.
class SettlementRegistryCard extends ConsumerWidget {
  const SettlementRegistryCard({
    super.key,
    required this.record,
    required this.importFileTitle,
    required this.onOpenJournal,
    required this.onCopyBreakdown,
    required this.onCopyRow,
    required this.onClone,
    required this.onOpenInvoices,
    required this.onOpenActualCost,
  });

  final LandedCostSettlementModel record;
  final String importFileTitle;
  final VoidCallback onOpenJournal;
  final VoidCallback onCopyBreakdown;
  final VoidCallback onCopyRow;
  final VoidCallback onClone;
  final VoidCallback onOpenInvoices;
  final VoidCallback onOpenActualCost;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final r = record;
    final egp = l10n.financialSettlementCurrencyEgp;

    return Card(
      margin: EdgeInsetsDirectional.only(bottom: density.byDensity(16.0, 12.0, 8.0)),
      elevation: 1,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(SettlementTokens.radius),
        side: BorderSide(color: SettlementTokens.border),
      ),
      child: Padding(
        padding: density.byDensity(
          const EdgeInsets.all(16.0),
          const EdgeInsets.all(12.0),
          const EdgeInsets.all(8.0),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _buildHeader(context, l10n, density),
            const SizedBox(height: 12),
            SettlementMetricStrips(
              perRow: 4,
              metrics: [
                MetricCardData(
                  title: l10n.financialSettlementMetricFobTotal,
                  value: '${formatSettlementMoney(r.totalFobEgp)} $egp',
                  icon: Icons.inventory_2_outlined,
                  color: AppTheme.charcoal,
                ),
                MetricCardData(
                  title: l10n.financialSettlementMetricExpensesTotal,
                  value: '${formatSettlementMoney(r.totalExpensesEgp)} $egp',
                  icon: Icons.receipt_long_outlined,
                  color: AppTheme.orange,
                ),
                MetricCardData(
                  title: l10n.financialSettlementMetricLandedCostTotal,
                  value: '${formatSettlementMoney(r.totalLandedCostEgp)} $egp',
                  icon: Icons.account_balance_wallet_outlined,
                  color: AppTheme.cobalt,
                ),
                MetricCardData(
                  title: l10n.financialSettlementMetricMarkupFactor,
                  value: '${r.averageMarkupFactor.toStringAsFixed(3)}x',
                  icon: Icons.trending_up,
                  color: AppTheme.emerald,
                ),
              ],
            ),
            const SizedBox(height: SettlementTokens.sectionGap),
            SettlementSectionHeader(
              title: l10n.settlementSectionExpenses,
              icon: Icons.receipt_long_outlined,
              color: AppTheme.cobalt,
            ),
            const SizedBox(height: 8),
            SettlementRegistryExpensesTable(record: r, egp: egp),
            const SizedBox(height: SettlementTokens.sectionGap),
            SettlementSectionHeader(
              title: l10n.settlementSectionItems,
              icon: Icons.inventory_2_outlined,
              color: AppTheme.emerald,
            ),
            const SizedBox(height: 8),
            SettlementRegistryItemsTable(record: r, egp: egp),
            const SizedBox(height: 12),
            _buildActions(context, ref, l10n),
          ],
        ),
      ),
    );
  }

  Widget _buildHeader(
    BuildContext context,
    AppLocalizations l10n,
    DisplayDensityMode density,
  ) {
    final r = record;
    return Wrap(
      spacing: 10,
      runSpacing: 8,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
          decoration: BoxDecoration(
            color: AppTheme.cobalt.withValues(alpha: 0.1),
            borderRadius: BorderRadius.circular(6),
          ),
          child: CopyableText(
            r.settlementCode,
            style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt),
          ),
        ),
        CopyableText(
          importFileTitle,
          style: TextStyle(
            fontWeight: FontWeight.bold,
            fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
            color: AppTheme.charcoal,
          ),
        ),
        Text(
          l10n.financialSettlementAccountantLabel(r.accountantName),
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize),
            color: AppTheme.textStrong,
          ),
        ),
        settlementStatusChip(context, r.status),
      ],
    );
  }

  Widget _buildActions(BuildContext context, WidgetRef ref, AppLocalizations l10n) {
    final r = record;
    final notifier = ref.read(financialSettlementProvider.notifier);
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      alignment: WrapAlignment.start,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        RowActionsPill(
          onView: onOpenJournal,
          onEdit: () {
            notifier.recalculateSettlement(r.settlementId);
            ScaffoldMessenger.of(context).showSnackBar(
              AppTheme.snackBar(
                context,
                l10n.financialSettlementRecalculateSuccessSnack(r.settlementCode),
                severity: AppSeverity.info,
              ),
            );
          },
          onPrint: onCopyBreakdown,
          onDelete: () async {
            final confirm = await AppConfirmDialog.showDelete(
              context,
              title: l10n.financialSettlementDeleteTitle,
              message: l10n.financialSettlementDeleteMessage,
              entityName: r.settlementCode,
            );
            if (confirm == true) {
              notifier.softDeleteSettlement(r.settlementId);
            }
          },
          viewTooltip: l10n.financialSettlementViewTooltip,
          editTooltip: l10n.financialSettlementEditTooltip,
          printTooltip: l10n.financialSettlementPrintTooltip,
          deleteTooltip: l10n.financialSettlementDeleteTooltip,
        ),
        RecalculateButton(
          entityType: 'financial_settlement',
          entityId: r.settlementId,
          sourcePage: 'FinancialSettlementRegistry',
          label: l10n.financialSettlementRecalculateBtn,
          onSuccess: (result) {
            ref.invalidate(financialSettlementProvider);
          },
        ),
        IconActionButton(
          key: Key('copySettlementRowBtn_${r.settlementCode}'),
          icon: Icons.copy_all,
          color: AppTheme.cobalt,
          tooltip: l10n.copyFinancialSettlementRowSuccess,
          onTap: onCopyRow,
        ),
        SettlementFit(
          child: AppButton(
            key: Key('cloneSettlementBtn_${r.settlementCode}'),
            label: l10n.cloneFinancialSettlementTooltip,
            icon: Icons.difference_outlined,
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.small,
            onPressed: onClone,
          ),
        ),
        SettlementFit(
          child: AppButton(
            key: Key('settlementInvoicesBtn_${r.settlementCode}'),
            label: l10n.settlementClo01Btn,
            icon: Icons.receipt_long_rounded,
            variant: AppButtonVariant.success,
            size: AppButtonSize.small,
            onPressed: onOpenInvoices,
          ),
        ),
        SettlementFit(
          child: AppButton(
            key: Key('actualLandedCostBtn_${r.settlementCode}'),
            label: l10n.settlementClo02Btn,
            icon: Icons.calculate_rounded,
            variant: AppButtonVariant.primary,
            size: AppButtonSize.small,
            onPressed: onOpenActualCost,
          ),
        ),
        SettlementFit(
          child: AppButton(
            label: l10n.financialSettlementCopyBreakdownTsvBtn,
            icon: Icons.copy_all,
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.small,
            onPressed: onCopyBreakdown,
          ),
        ),
        SettlementFit(
          child: AppButton(
            label: l10n.settlementExportOdooBtn,
            icon: Icons.menu_book_outlined,
            variant: AppButtonVariant.ghost,
            size: AppButtonSize.small,
            onPressed: onOpenJournal,
          ),
        ),
      ],
    );
  }
}
