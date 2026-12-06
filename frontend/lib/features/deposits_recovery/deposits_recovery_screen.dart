import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/localization/app_localizations.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/density_provider.dart';
import '../../core/widgets/app_date_picker_field.dart';
import '../../core/widgets/app_status_badge.dart';
import '../../core/widgets/back_to_dashboard_button.dart';
import '../../core/widgets/buttons/app_button.dart';
import '../../core/widgets/copyable_data_helper.dart';
import '../../core/widgets/enterprise_data_table/enterprise_data_table.dart';
import '../../core/widgets/master_data_toolbar.dart';
import '../../core/widgets/page_header.dart';
import '../../core/widgets/searchable_dropdown_field.dart';
import '../../core/widgets/standard_form_action_bar.dart';
import 'deposits_recovery_provider.dart';
import 'widgets/bank_lg_release_tracker.dart';
import 'widgets/carrier_deposit_claims_table.dart';
import 'widgets/pending_recovery_strip.dart';

/// Coordinator Screen: Deposits Recovery & Guarantee Releases (Type B).
/// < 380 lines, Parallel UI Decomposition, Pure Arabic.
class DepositsRecoveryScreen extends ConsumerStatefulWidget {
  const DepositsRecoveryScreen({super.key});

  @override
  ConsumerState<DepositsRecoveryScreen> createState() => _DepositsRecoveryScreenState();
}

class _DepositsRecoveryScreenState extends ConsumerState<DepositsRecoveryScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 3, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  void _showCreateDepositDialog() {
    final l10n = context.l10n;
    final nameController = TextEditingController();
    final amountController = TextEditingController();
    final containerController = TextEditingController();
    final lgNumberController = TextEditingController();
    final issuingBankController = TextEditingController();
    DateTime? paidDate = DateTime.now();
    DateTime? lgExpiryDate;
    String depositType = 'SHIPPING_LINE_CONTAINER';
    String beneficiaryType = 'CARRIER';
    bool isSaving = false;

    final typeOptions = [
      SearchableDropdownItem(value: 'SHIPPING_LINE_CONTAINER', label: l10n.depositsRecoveryTypeShippingLineContainer),
      SearchableDropdownItem(value: 'CUSTOMS_DUTY_SECURITY', label: l10n.depositsRecoveryTypeCustomsDutySecurity),
      SearchableDropdownItem(value: 'BANK_LETTER_OF_GUARANTEE', label: l10n.depositsRecoveryTypeBankLg),
      SearchableDropdownItem(value: 'PORT_AUTHORITY_SECURITY', label: l10n.depositsRecoveryTypePortAuthoritySecurity),
    ];

    final screenSize = MediaQuery.sizeOf(context);
    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => Dialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusLg)),
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxWidth: math.min(620.0, screenSize.width * 0.9),
              maxHeight: screenSize.height * 0.85,
            ),
            child: SelectionArea(
              child: SingleChildScrollView(
                child: Padding(
                  padding: const EdgeInsets.all(24.0),
                  child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(l10n.depositsRecoveryCreateDialogTitle, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                    const SizedBox(height: 4),
                    Text(l10n.depositsRecoveryCreateDialogSubtitle, style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary)),
                    const Divider(height: 24),
                    SearchableDropdownField<String>(
                      labelText: l10n.depositsRecoveryTypeLabel,
                      value: depositType,
                      items: typeOptions,
                      onChanged: (v) {
                        setDialogState(() {
                          depositType = v ?? 'SHIPPING_LINE_CONTAINER';
                          beneficiaryType = depositType == 'SHIPPING_LINE_CONTAINER' ? 'CARRIER' : 'CUSTOMS';
                        });
                      },
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: TextField(
                            controller: nameController,
                            decoration: InputDecoration(labelText: l10n.depositsRecoveryBeneficiaryNameLabel),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: TextField(
                            controller: amountController,
                            keyboardType: TextInputType.number,
                            decoration: InputDecoration(labelText: l10n.depositsRecoveryDepositAmountLabel),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    if (depositType == 'SHIPPING_LINE_CONTAINER')
                      TextField(
                        controller: containerController,
                        decoration: InputDecoration(labelText: l10n.depositsRecoveryContainerNumberOptional),
                      ),
                    if (depositType == 'BANK_LETTER_OF_GUARANTEE') ...[
                      Row(
                        children: [
                          Expanded(
                            child: TextField(
                              controller: lgNumberController,
                              decoration: InputDecoration(labelText: l10n.depositsRecoveryBankLgNumberLabel),
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: TextField(
                              controller: issuingBankController,
                              decoration: InputDecoration(labelText: l10n.depositsRecoveryIssuingBankLabel),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      AppDatePickerField(
                        label: l10n.depositsRecoveryBankLgExpiryLabel,
                        value: lgExpiryDate,
                        onChanged: (d) => setDialogState(() => lgExpiryDate = d),
                      ),
                    ],
                    const SizedBox(height: 12),
                    AppDatePickerField(
                      label: l10n.depositsRecoveryPaidDateLabel,
                      value: paidDate,
                      onChanged: (d) => setDialogState(() => paidDate = d),
                    ),
                    const SizedBox(height: 24),
                    StandardFormActionBar(
                      isSaving: isSaving,
                      submitLabel: l10n.depositsRecoverySaveDepositBtn,
                      closeLabel: l10n.cancel,
                      onSubmit: () async {
                        final amt = double.tryParse(amountController.text.trim()) ?? 0.0;
                        if (nameController.text.trim().isEmpty || amt <= 0) return;
                        setDialogState(() => isSaving = true);
                        try {
                          await ref.read(depositsRecoveryActionsProvider).createDeposit({
                            'deposit_type': depositType,
                            'beneficiary_type': beneficiaryType,
                            'beneficiary_name': nameController.text.trim(),
                            'container_number': containerController.text.trim().isEmpty ? null : containerController.text.trim(),
                            'deposit_amount': amt,
                            'currency': 'EGP',
                            'paid_date': paidDate?.toIso8601String().substring(0, 10),
                            'bank_lg_number': lgNumberController.text.trim().isEmpty ? null : lgNumberController.text.trim(),
                            'bank_lg_issuing_bank': issuingBankController.text.trim().isEmpty ? null : issuingBankController.text.trim(),
                            'bank_lg_expiry_date': lgExpiryDate?.toIso8601String().substring(0, 10),
                          });
                          if (ctx.mounted) Navigator.of(ctx).pop();
                        } finally {
                          if (ctx.mounted) setDialogState(() => isSaving = false);
                        }
                      },
                      onClose: () => Navigator.of(ctx).pop(),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
        ),
      ),
    );
  }

  List<EnterpriseColumn<RefundableDepositModel>> _buildColumns(
    BuildContext context,
    DisplayDensityMode density,
  ) {
    final l10n = context.l10n;
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);

    return [
      EnterpriseColumn<RefundableDepositModel>(
        id: 'code',
        title: l10n.depositsRecoveryColCode,
        width: 140,
        cellBuilder: (ctx, item, _) => InkWell(
          onTap: () => CopyHelper.copy(ctx, item.depositCode),
          child: Text(item.depositCode, style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.bold, color: AppTheme.cobalt)),
        ),
      ),
      EnterpriseColumn<RefundableDepositModel>(
        id: 'beneficiary',
        title: l10n.depositsRecoveryColBeneficiary,
        width: 200,
        cellBuilder: (ctx, item, _) => Text(item.beneficiaryName, style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.w500)),
      ),
      EnterpriseColumn<RefundableDepositModel>(
        id: 'amount',
        title: l10n.depositsRecoveryColAmount,
        width: 130,
        isNumeric: true,
        cellBuilder: (ctx, item, _) => Text(item.depositAmount.toStringAsFixed(2), style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.bold)),
      ),
      EnterpriseColumn<RefundableDepositModel>(
        id: 'container',
        title: l10n.depositsRecoveryColContainerOrLg,
        width: 160,
        cellBuilder: (ctx, item, _) => Text(item.containerNumber ?? item.bankLgNumber ?? '-', style: TextStyle(fontSize: cellFontSize)),
      ),
      EnterpriseColumn<RefundableDepositModel>(
        id: 'eir',
        title: l10n.depositsRecoveryColEir,
        width: 140,
        cellBuilder: (ctx, item, _) => Text(item.eirNumber ?? l10n.depositsRecoveryEirPending, style: TextStyle(fontSize: cellFontSize, color: item.eirNumber != null ? AppTheme.emerald : AppTheme.crimson)),
      ),
      EnterpriseColumn<RefundableDepositModel>(
        id: 'refunded',
        title: l10n.depositsRecoveryColRefunded,
        width: 130,
        isNumeric: true,
        cellBuilder: (ctx, item, _) => Text(item.refundedAmount.toStringAsFixed(2), style: TextStyle(fontSize: cellFontSize, color: AppTheme.emerald, fontWeight: FontWeight.bold)),
      ),
      EnterpriseColumn<RefundableDepositModel>(
        id: 'deduction',
        title: l10n.depositsRecoveryColDeductions,
        width: 120,
        isNumeric: true,
        cellBuilder: (ctx, item, _) => Text(item.deductionAmount.toStringAsFixed(2), style: TextStyle(fontSize: cellFontSize, color: item.deductionAmount > 0 ? AppTheme.crimson : AppTheme.textSecondary)),
      ),
      EnterpriseColumn<RefundableDepositModel>(
        id: 'status',
        title: l10n.depositsRecoveryColStatus,
        width: 140,
        cellBuilder: (ctx, item, _) => AppStatusBadge.fromStatus(status: item.recoveryStatus),
      ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final depositsAsync = ref.watch(depositsRecoveryProvider);

    return SelectionArea(
      child: Scaffold(
        backgroundColor: AppTheme.surfaceAlt,
        appBar: PageHeader(
          title: l10n.depositsRecoveryTitle,
          subtitle: l10n.depositsRecoverySubtitle,
          icon: Icons.account_balance_wallet_rounded,
          actions: [
            AppButton(
              label: l10n.refresh,
              icon: Icons.refresh,
              variant: AppButtonVariant.ghost,
              onPressed: () {
                ref.invalidate(depositsRecoveryProvider);
                ref.invalidate(depositRecoveryMetricsProvider);
              },
            ),
            const SizedBox(width: 8),
            AppButton(
              label: l10n.depositsRecoveryNewDepositBtn,
              icon: Icons.add_card_rounded,
              variant: AppButtonVariant.primary,
              onPressed: _showCreateDepositDialog,
            ),
            const SizedBox(width: 8),
            const BackToDashboardButton(),
            const SizedBox(width: 8),
          ],
        ),
        body: Column(
          children: [
            Padding(
              padding: EdgeInsets.symmetric(
                horizontal: density.contentPadding.left,
                vertical: density.byDensity(8.0, 6.0, 4.0),
              ),
              child: const PendingRecoveryStrip(),
            ),
            Padding(
              padding: EdgeInsets.symmetric(horizontal: density.contentPadding.left),
              child: MasterDataToolbarWidget(
                moduleEndpoint: 'deposits-recovery',
                title: l10n.depositsRecoveryToolbarTitle,
                onRefreshNeeded: () {
                  ref.invalidate(depositsRecoveryProvider);
                  ref.invalidate(depositRecoveryMetricsProvider);
                },
              ),
            ),
            Container(
              color: AppTheme.surface,
              child: TabBar(
                controller: _tabController,
                labelColor: AppTheme.cobalt,
                indicatorColor: AppTheme.cobalt,
                tabs: [
                  Tab(icon: const Icon(Icons.table_chart), text: l10n.depositsRecoveryTabAll),
                  Tab(icon: const Icon(Icons.directions_boat), text: l10n.depositsRecoveryTabCarriers),
                  Tab(icon: const Icon(Icons.account_balance), text: l10n.depositsRecoveryTabBankLg),
                ],
              ),
            ),
            Expanded(
              child: depositsAsync.when(
                loading: () => const Center(child: CircularProgressIndicator()),
                error: (e, _) => Center(child: Text(l10n.logisticsExceptionsSaveError(e))),
                data: (items) => TabBarView(
                  controller: _tabController,
                  children: [
                    Padding(
                      padding: density.contentPadding,
                      child: EnterpriseDataTable<RefundableDepositModel>(
                        storageKey: 'deposits_recovery_master_table',
                        data: items,
                        columns: _buildColumns(context, density),
                        minWidth: 1160,
                        isScrollable: true,
                        stickyHeader: true,
                        rowHeight: density.tableRowHeight,
                        headerHeight: density.tableHeadingHeight,
                        emptyMessage: l10n.depositsRecoveryEmptyMasterTable,
                        emptyIcon: Icons.account_balance_wallet_outlined,
                      ),
                    ),
                    CarrierDepositClaimsTable(
                      deposits: items.where((x) => x.depositType == 'SHIPPING_LINE_CONTAINER').toList(),
                    ),
                    BankLgReleaseTracker(
                      lgDeposits: items.where((x) => x.depositType == 'BANK_LETTER_OF_GUARANTEE' || x.depositType == 'CUSTOMS_DUTY_SECURITY').toList(),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
