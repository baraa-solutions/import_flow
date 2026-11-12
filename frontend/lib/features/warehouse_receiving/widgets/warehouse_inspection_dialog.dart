import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/services/table_export_service.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../currencies/providers/currencies_provider.dart';
import '../models/warehouse_receiving_model.dart';
import '../providers/warehouse_receiving_provider.dart';
import 'warehouse_inspection_claims_panel.dart';
import 'warehouse_inspection_items_table.dart';
import 'warehouse_inspection_verdict_section.dart';

/// Inspection verdict codes accepted by the backend (`WAREHOUSE_INSPECTION_VERDICT`).
class InspectionVerdict {
  InspectionVerdict._();
  static const acceptedFull = 'ACCEPTED_FULL';
  static const acceptedWithDiscrepancy = 'ACCEPTED_WITH_DISCREPANCY';
  static const rejectedQuarantined = 'REJECTED_QUARANTINED';

  static bool isFullAcceptanceAllowed({required int shortageQty, required int damagedQty}) =>
      shortageQty + damagedQty == 0;

  static String initial({
    required String? saved,
    required int shortageQty,
    required int damagedQty,
  }) {
    final fullAllowed = isFullAcceptanceAllowed(shortageQty: shortageQty, damagedQty: damagedQty);
    if (saved != null && saved != 'PENDING' && (saved != acceptedFull || fullAllowed)) return saved;
    return fullAllowed ? acceptedFull : acceptedWithDiscrepancy;
  }
}

class WarehouseInspectionDialog extends ConsumerStatefulWidget {
  final WarehouseReceivingModel record;
  final String? importFileCode;

  const WarehouseInspectionDialog({
    super.key,
    required this.record,
    this.importFileCode,
  });

  static Future<void> show(
    BuildContext context, {
    required WarehouseReceivingModel record,
    String? importFileCode,
  }) async {
    await showDialog(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => WarehouseInspectionDialog(
        record: record,
        importFileCode: importFileCode,
      ),
    );
  }

  @override
  ConsumerState<WarehouseInspectionDialog> createState() => _WarehouseInspectionDialogState();
}

class _WarehouseInspectionDialogState extends ConsumerState<WarehouseInspectionDialog> {
  final _formKey = GlobalKey<FormState>();

  late TextEditingController _committeeCtrl;
  late TextEditingController _notesCtrl;
  late TextEditingController _insuranceRefCtrl;
  late TextEditingController _supplierRefCtrl;
  late TextEditingController _claimAmountCtrl;

  late String _selectedVerdict;
  String? _selectedRootCause;
  late String _claimCurrency;
  late bool _quarantineAssigned;
  late bool _insuranceClaimFiled;
  late bool _supplierClaimFiled;
  bool _isLoading = false;

  bool get _fullAllowed => InspectionVerdict.isFullAcceptanceAllowed(
        shortageQty: widget.record.totalShortageQty,
        damagedQty: widget.record.totalDamagedQty,
      );

  @override
  void initState() {
    super.initState();
    final rec = widget.record;
    final hasDiscrepancy = (rec.totalShortageQty + rec.totalDamagedQty) > 0;

    _committeeCtrl = TextEditingController(text: rec.inspectionCommittee ?? '');
    _notesCtrl = TextEditingController(text: rec.discrepancyNotes ?? '');
    _insuranceRefCtrl = TextEditingController(text: rec.insuranceClaimRef ?? '');
    _supplierRefCtrl = TextEditingController(text: rec.supplierClaimRef ?? '');
    _claimAmountCtrl = TextEditingController(
      text: (rec.claimAmountEstimated ?? 0) > 0 ? rec.claimAmountEstimated!.toStringAsFixed(0) : '',
    );

    _selectedVerdict = InspectionVerdict.initial(
      saved: rec.inspectionVerdict,
      shortageQty: rec.totalShortageQty,
      damagedQty: rec.totalDamagedQty,
    );

    _selectedRootCause = rec.rootCause ?? (hasDiscrepancy ? null : 'None - Clean Delivery');
    _claimCurrency = rec.claimCurrency;
    _quarantineAssigned = rec.quarantineZoneAssigned;
    _insuranceClaimFiled = rec.insuranceClaimFiled;
    _supplierClaimFiled = rec.supplierClaimFiled;

    Future.microtask(() {
      if (mounted) ref.read(currenciesProvider.notifier).fetchCurrencies(includeInactive: false);
    });
  }

  @override
  void dispose() {
    _committeeCtrl.dispose();
    _notesCtrl.dispose();
    _insuranceRefCtrl.dispose();
    _supplierRefCtrl.dispose();
    _claimAmountCtrl.dispose();
    super.dispose();
  }

  Future<void> _exportInspectionReport() async {
    final l10n = context.l10n;
    final rec = widget.record;
    final headers = [
      l10n.wrItemCodeLabel,
      l10n.wrColItemName,
      l10n.warehouseReceivingColInvoicedQty,
      l10n.warehouseReceivingColAcceptedQty,
      l10n.warehouseReceivingColShortageQty,
      l10n.warehouseReceivingColDamagedQty,
      l10n.warehouseReceivingColStatus,
    ];

    final rows = rec.grnItems.map((item) {
      final status = (item.shortageQty > 0 || item.damagedQty > 0) ? l10n.wrLineStatusDiscrepancy : l10n.wrLineStatusClean;
      return [
        item.itemCode,
        item.itemName,
        item.invoicedQty.toString(),
        item.acceptedQty.toString(),
        item.shortageQty.toString(),
        item.damagedQty.toString(),
        status,
      ];
    }).toList();

    await TableExportService.exportTableToExcel(
      context: context,
      stageName: 'Warehouse Inspection Protocol',
      importFileNameOrCode: widget.importFileCode ?? rec.grnCode,
      headers: headers,
      rows: rows,
    );
  }

  Future<void> _submitProtocol() async {
    if (!_formKey.currentState!.validate()) return;

    setState(() => _isLoading = true);
    final l10n = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    final nav = Navigator.of(context);

    try {
      final claimAmountRaw = double.tryParse(_claimAmountCtrl.text.trim());
      final claimAmount = (claimAmountRaw != null && claimAmountRaw > 0) ? claimAmountRaw : null;
      final committee = _committeeCtrl.text.trim();

      final payload = {
        'inspection_date': DateTime.now().toIso8601String(),
        if (committee.isNotEmpty) 'inspection_committee': committee,
        'inspection_verdict': _selectedVerdict,
        'root_cause': _selectedRootCause,
        'discrepancy_notes': _notesCtrl.text.trim(),
        'quarantine_zone_assigned': _quarantineAssigned,
        'insurance_claim_filed': _insuranceClaimFiled,
        'insurance_claim_ref': _insuranceClaimFiled ? _insuranceRefCtrl.text.trim() : null,
        'supplier_claim_filed': _supplierClaimFiled,
        'supplier_claim_ref': _supplierClaimFiled ? _supplierRefCtrl.text.trim() : null,
        'claim_amount_estimated': claimAmount,
        'claim_currency': (claimAmount != null && _claimCurrency.isNotEmpty) ? _claimCurrency : null,
      };

      await ref.read(warehouseReceivingProvider.notifier).submitInspectionProtocol(
            widget.record.receivingId,
            payload,
          );

      nav.pop();
      if (!mounted) return;
      messenger.showSnackBar(
        AppTheme.snackBar(
          context,
          l10n.wrInspSuccess(widget.record.grnCode),
          severity: AppSeverity.success,
        ),
      );
    } catch (e) {
      if (!mounted) return;
      messenger.showSnackBar(
        AppTheme.snackBar(
          context,
          ApiErrorText.of(l10n, e),
          severity: AppSeverity.danger,
        ),
      );
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isDark = AppTheme.isDark(context);
    final rec = widget.record;
    final totalDiscrepancy = rec.totalShortageQty + rec.totalDamagedQty;
    final discrepancyRate = rec.totalInvoicedQty > 0
        ? (totalDiscrepancy / rec.totalInvoicedQty * 100).toStringAsFixed(1)
        : '0.0';
    final currencies = ref.watch(currenciesProvider).valueOrNull ?? [];
    final fileLabel = widget.importFileCode ?? 'IMP-FILE-${rec.importFileId}';

    return AlertDialog(
      titlePadding: const EdgeInsetsDirectional.fromSTEB(20, 16, 20, 12),
      contentPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
      actionsPadding: const EdgeInsetsDirectional.fromSTEB(20, 12, 20, 16),
      title: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(
              color: AppTheme.cobalt.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(8),
            ),
            child: const Icon(Icons.verified_user_rounded, color: AppTheme.cobalt, size: 24),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  l10n.wrInspTitle,
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                ),
                Text(
                  l10n.wrInspSubtitle(rec.grnCode, fileLabel),
                  style: TextStyle(fontSize: 12, color: AppTheme.textSecondaryOf(context)),
                ),
              ],
            ),
          ),
          AppButton(
            key: const Key('exportInspectionProtocolBtn'),
            label: l10n.wrInspExportBtn,
            icon: Icons.file_download_outlined,
            variant: AppButtonVariant.ghost,
            size: AppButtonSize.small,
            onPressed: _exportInspectionReport,
          ),
        ],
      ),
      content: SizedBox(
        width: (MediaQuery.of(context).size.width - 48).clamp(360.0, 860.0),
        height: (MediaQuery.of(context).size.height * 0.7).clamp(360.0, 560.0),
        child: SelectionArea(
          child: SingleChildScrollView(
            child: Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  WarehouseInspectionItemsTable(
                    record: rec,
                    totalDiscrepancy: totalDiscrepancy,
                    discrepancyRate: discrepancyRate,
                  ),
                  WarehouseInspectionVerdictSection(
                    committeeCtrl: _committeeCtrl,
                    notesCtrl: _notesCtrl,
                    selectedVerdict: _selectedVerdict,
                    selectedRootCause: _selectedRootCause,
                    fullAllowed: _fullAllowed,
                    onVerdictChanged: (v) {
                      setState(() {
                        _selectedVerdict = v;
                        if (v == InspectionVerdict.rejectedQuarantined) {
                          _quarantineAssigned = true;
                        }
                      });
                    },
                    onRootCauseChanged: (v) => setState(() => _selectedRootCause = v),
                  ),
                  const SizedBox(height: 14),
                  WarehouseInspectionClaimsPanel(
                    isDark: isDark,
                    insuranceClaimFiled: _insuranceClaimFiled,
                    supplierClaimFiled: _supplierClaimFiled,
                    quarantineAssigned: _quarantineAssigned,
                    insuranceRefCtrl: _insuranceRefCtrl,
                    supplierRefCtrl: _supplierRefCtrl,
                    claimAmountCtrl: _claimAmountCtrl,
                    claimCurrency: _claimCurrency,
                    currencyCodes: currencies.map((c) => c.currencyCode).toList(),
                    onInsuranceClaimChanged: (v) => setState(() => _insuranceClaimFiled = v),
                    onSupplierClaimChanged: (v) => setState(() => _supplierClaimFiled = v),
                    onQuarantineChanged: (v) => setState(() => _quarantineAssigned = v),
                    onCurrencyChanged: (v) => setState(() => _claimCurrency = v),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
      actions: [
        AppButton(
          label: l10n.cancel,
          variant: AppButtonVariant.secondary,
          onPressed: _isLoading ? null : () => Navigator.pop(context),
        ),
        AppButton(
          key: const Key('certifyInspectionProtocolBtn'),
          label: l10n.wrInspCertifyBtn,
          icon: Icons.verified,
          isLoading: _isLoading,
          onPressed: _isLoading ? null : _submitProtocol,
        ),
      ],
    );
  }
}
