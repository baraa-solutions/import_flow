import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/localization/app_localizations.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/density_provider.dart';
import '../../core/widgets/searchable_dropdown_field.dart';
import '../../core/widgets/buttons/app_button.dart';
import '../../core/widgets/vertical_stage_scaffold.dart';
import 'customs_regimes_provider.dart';
import 'widgets/guarantee_bond_tracking_table.dart';
import 'widgets/re_export_reconciliation_card.dart';
import 'widgets/regime_selection_stepper.dart';

class CustomsRegimesScreen extends ConsumerStatefulWidget {
  final int? importFileId;

  const CustomsRegimesScreen({super.key, this.importFileId});

  @override
  ConsumerState<CustomsRegimesScreen> createState() => _CustomsRegimesScreenState();
}

class _CustomsRegimesScreenState extends ConsumerState<CustomsRegimesScreen> {
  int _selectedTabIndex = 0;
  String _selectedRegimeType = 'TEMPORARY_ADMISSION';
  CustomsRegimeItem? _selectedItem;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      ref.read(customsRegimesProvider.notifier).fetchRegimes(
            fileId: widget.importFileId,
            regimeType: _selectedRegimeType,
          );
    });
  }

  void _onTypeChanged(String type) {
    setState(() {
      _selectedRegimeType = type;
      _selectedItem = null;
    });
    ref.read(customsRegimesProvider.notifier).fetchRegimes(
          fileId: widget.importFileId,
          regimeType: type,
        );
  }

  void _showAddRegimeDialog() {
    final l10n = context.l10n;
    final amountController = TextEditingController();
    final bankController = TextEditingController();
    final refController = TextEditingController();
    final formNoController = TextEditingController();
    final officeController = TextEditingController();
    String guaranteeType = 'LETTER_OF_GUARANTEE';

    final guaranteeTypeOptions = [
      SearchableDropdownItem(value: 'LETTER_OF_GUARANTEE', label: l10n.customsRegimesTypeBankLg),
      SearchableDropdownItem(value: 'CASH_DEPOSIT', label: l10n.customsRegimesTypeCashDeposit),
      SearchableDropdownItem(value: 'INSURANCE_POLICY', label: l10n.customsRegimesTypeInsurancePolicy),
      SearchableDropdownItem(value: 'PROMISSORY_NOTE', label: l10n.customsRegimesTypePromissoryNote),
    ];

    showDialog(
      context: context,
      builder: (ctx) {
        final density = ref.read(displayDensityProvider);
        final fieldGap = density.byDensity(12.0, 8.0, 6.0);
        return StatefulBuilder(
          builder: (context, setDialogState) => SelectionArea(
            child: AlertDialog(
              title: Text(
                l10n.customsRegimesAddDialogTitle,
                style: TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
                ),
              ),
              content: ConstrainedBox(
                constraints: BoxConstraints(
                  maxWidth: 480,
                  maxHeight: MediaQuery.sizeOf(ctx).height * 0.75,
                ),
                child: SingleChildScrollView(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      SearchableDropdownField<String>(
                        labelText: l10n.customsRegimesGuaranteeTypeLabel,
                        value: guaranteeType,
                        decoration: InputDecoration(labelText: l10n.customsRegimesGuaranteeTypeLabel),
                        items: guaranteeTypeOptions,
                        onChanged: (v) => setDialogState(() => guaranteeType = v!),
                      ),
                      SizedBox(height: fieldGap),
                      TextField(
                        controller: bankController,
                        decoration: InputDecoration(labelText: l10n.customsRegimesBankNameLabel),
                      ),
                      SizedBox(height: fieldGap),
                      TextField(
                        controller: refController,
                        decoration: InputDecoration(labelText: l10n.customsRegimesGuaranteeRefLabel),
                      ),
                      SizedBox(height: fieldGap),
                      TextField(
                        controller: amountController,
                        keyboardType: TextInputType.number,
                        decoration: InputDecoration(labelText: l10n.customsRegimesGuaranteeAmtLabel),
                      ),
                      SizedBox(height: fieldGap),
                      TextField(
                        controller: formNoController,
                        decoration: InputDecoration(labelText: l10n.customsRegimesReleaseFormNoLabel),
                      ),
                      SizedBox(height: fieldGap),
                      TextField(
                        controller: officeController,
                        decoration: InputDecoration(labelText: l10n.customsRegimesCustomsOfficeLabel),
                      ),
                    ],
                  ),
                ),
              ),
              actions: [
                AppButton(
                  label: l10n.cancel,
                  variant: AppButtonVariant.secondary,
                  onPressed: () => Navigator.of(ctx).pop(),
                ),
                AppButton(
                  label: l10n.customsRegimesSaveAndConfirmBtn,
                  variant: AppButtonVariant.primary,
                  onPressed: () async {
                    final amt = double.tryParse(amountController.text) ?? 0.0;
                    final success = await ref.read(customsRegimesProvider.notifier).createRegime({
                      'import_file_id': widget.importFileId ?? 1,
                      'regime_type': _selectedRegimeType,
                      'status': 'ACTIVE',
                      'guarantee_type': guaranteeType,
                      'guarantee_bank': bankController.text,
                      'guarantee_reference': refController.text,
                      'guarantee_amount': amt,
                      'release_form_number': formNoController.text,
                      'customs_office': officeController.text,
                      're_export_deadline': DateTime.now().add(const Duration(days: 365)).toIso8601String().substring(0, 10),
                    });
                    if (success && ctx.mounted) {
                      Navigator.of(ctx).pop();
                    }
                  },
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  void _showSettleDialog(CustomsRegimeItem item) {
    final l10n = context.l10n;
    final decNoController = TextEditingController();
    final refundController = TextEditingController();
    final drawbackRefController = TextEditingController();

    showDialog(
      context: context,
      builder: (ctx) {
        final density = ref.read(displayDensityProvider);
        final fieldGap = density.byDensity(12.0, 8.0, 6.0);
        return SelectionArea(
          child: AlertDialog(
            title: Text(
              l10n.customsRegimesSettleDialogTitle(item.regimeCode),
              style: TextStyle(
                fontWeight: FontWeight.bold,
                fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
              ),
            ),
            content: ConstrainedBox(
              constraints: BoxConstraints(
                maxWidth: 440,
                maxHeight: MediaQuery.sizeOf(ctx).height * 0.75,
              ),
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    TextField(
                      controller: decNoController,
                      decoration: InputDecoration(labelText: l10n.customsRegimesExportDeclarationNoLabel),
                    ),
                    SizedBox(height: fieldGap),
                    TextField(
                      controller: drawbackRefController,
                      decoration: InputDecoration(labelText: l10n.customsRegimesDrawbackRefLabel),
                    ),
                    SizedBox(height: fieldGap),
                    TextField(
                      controller: refundController,
                      keyboardType: TextInputType.number,
                      decoration: InputDecoration(labelText: l10n.customsRegimesRefundAmtLabel),
                    ),
                  ],
                ),
              ),
            ),
            actions: [
              AppButton(
                label: l10n.cancel,
                variant: AppButtonVariant.secondary,
                onPressed: () => Navigator.of(ctx).pop(),
              ),
              AppButton(
                label: l10n.customsRegimesConfirmSettlementBtn,
                variant: AppButtonVariant.success,
                onPressed: () async {
                  final refund = double.tryParse(refundController.text) ?? 0.0;
                  final success = await ref.read(customsRegimesProvider.notifier).settleRegime(item.id, {
                    'actual_re_export_date': DateTime.now().toIso8601String().substring(0, 10),
                    're_export_export_declaration_no': decNoController.text,
                    'drawback_reconciliation_ref': drawbackRefController.text,
                    'drawback_refund_amount': refund,
                    'reconciled_date': DateTime.now().toIso8601String().substring(0, 10),
                  });
                  if (success && ctx.mounted) {
                    Navigator.of(ctx).pop();
                    setState(() => _selectedItem = null);
                  }
                },
              ),
            ],
          ),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final state = ref.watch(customsRegimesProvider);

    final tabs = [
      VerticalNavTabItem(
        icon: Icons.account_balance_outlined,
        titleAr: l10n.customsRegimesTabSuspended,
        titleEn: 'Suspended Regimes',
      ),
      VerticalNavTabItem(
        icon: Icons.sync_alt_outlined,
        titleAr: l10n.customsRegimesTabReExport,
        titleEn: 'Re-export & Drawback',
      ),
    ];

    Widget body;
    if (state.isLoading) {
      body = const Center(child: CircularProgressIndicator());
    } else if (_selectedTabIndex == 0) {
      body = SingleChildScrollView(
        padding: EdgeInsets.symmetric(vertical: density.byDensity(4.0, 2.0, 0.0)),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            RegimeSelectionStepper(
              selectedType: _selectedRegimeType,
              onTypeChanged: _onTypeChanged,
              onAddNew: _showAddRegimeDialog,
            ),
            if (_selectedItem != null)
              ReExportReconciliationCard(
                item: _selectedItem!,
                onSettlePressed: () => _showSettleDialog(_selectedItem!),
              ),
            SizedBox(height: density.byDensity(8.0, 4.0, 2.0)),
            GuaranteeBondTrackingTable(
              items: state.items,
              onSelect: (item) => setState(() => _selectedItem = item),
              onSettle: _showSettleDialog,
            ),
          ],
        ),
      );
    } else {
      body = SingleChildScrollView(
        padding: EdgeInsets.symmetric(vertical: density.byDensity(4.0, 2.0, 0.0)),
        child: Column(
          children: state.items
              .map((it) => ReExportReconciliationCard(
                    item: it,
                    onSettlePressed: () => _showSettleDialog(it),
                  ))
              .toList(),
        ),
      );
    }

    return SelectionArea(
      child: VerticalStageScaffold(
        stageCode: 'CUSTOMS_REGIMES',
        titleAr: l10n.customsRegimesTitle,
        titleEn: 'Suspended Customs Regimes',
        headerIcon: Icons.account_balance_outlined,
        headerColor: AppTheme.cobalt,
        tabs: tabs,
        selectedIndex: _selectedTabIndex,
        onTabSelected: (idx) => setState(() => _selectedTabIndex = idx),
        headerActions: [
          AppButton(
            label: l10n.customsRegimesRefreshBtn,
            icon: Icons.refresh,
            variant: AppButtonVariant.ghost,
            onPressed: () => ref.read(customsRegimesProvider.notifier).fetchRegimes(
                  fileId: widget.importFileId,
                  regimeType: _selectedRegimeType,
                ),
          ),
          const SizedBox(width: 8),
          AppButton(
            label: l10n.customsRegimesAddNewBtn,
            icon: Icons.add,
            variant: AppButtonVariant.primary,
            onPressed: _showAddRegimeDialog,
          ),
        ],
        body: body,
      ),
    );
  }
}
