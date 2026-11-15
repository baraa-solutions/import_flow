import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../customs_clearance/widgets/customs_ui.dart';
import '../models/customs_clearance_quotation_model.dart';
import '../providers/customs_clearance_quotations_provider.dart';
import 'quotation_dialog_helpers.dart';

/// Dialog to add a quotation from a Customs Broker or Forwarder to an existing RFQ
Future<void> showAddQuotationDialog(
  BuildContext context,
  WidgetRef ref,
  int rfqId, {
  Map<String, dynamic>? prefill,
}) async {
  final l10n = context.l10n;
  final formKey = GlobalKey<FormState>();
  final partners = getBrokerPartners(ref);

  int? selectedProviderId = prefill?['provider_id'];
  String selectedProviderName = prefill?['provider_name'] ?? '';

  final clearanceFeeCtrl = TextEditingController(text: prefill?['clearance_fee']?.toString() ?? '');
  final inlandFeeCtrl = TextEditingController(text: prefill?['inland_transport_fee']?.toString() ?? '');
  final inspectionFeeCtrl = TextEditingController(text: prefill?['inspection_fee']?.toString() ?? '');
  final portExpCtrl = TextEditingController(text: prefill?['port_expenses']?.toString() ?? '');
  final miscCtrl = TextEditingController(text: prefill?['miscellaneous_fee']?.toString() ?? '');
  final daysCtrl = TextEditingController(text: prefill?['transit_clearance_days']?.toString() ?? '');
  final remarksCtrl = TextEditingController(text: prefill?['notes']?.toString() ?? '');
  bool busy = false;

  await showDialog(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setDState) {
        final total = (double.tryParse(clearanceFeeCtrl.text) ?? 0.0) +
            (double.tryParse(inlandFeeCtrl.text) ?? 0.0) +
            (double.tryParse(inspectionFeeCtrl.text) ?? 0.0) +
            (double.tryParse(portExpCtrl.text) ?? 0.0) +
            (double.tryParse(miscCtrl.text) ?? 0.0);

        Widget feeField(TextEditingController c, String label, {bool live = true}) => TextFormField(
              controller: c,
              decoration: quotationDec(label, suffix: copySuffix(ctx, l10n, c)),
              keyboardType: TextInputType.number,
              textDirection: TextDirection.ltr,
              onChanged: live ? (_) => setDState(() {}) : null,
            );

        return AlertDialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusXl)),
          title: Row(
            children: [
              const Icon(Icons.receipt_long_rounded, color: AppTheme.cobalt),
              const SizedBox(width: 10),
              Expanded(child: Text(l10n.clearanceQuotesDialogAddQuoteTitle)),
            ],
          ),
          content: SelectionArea(
            child: SizedBox(
              width: (MediaQuery.of(ctx).size.width - 48).clamp(320.0, 580.0),
              child: Form(
                key: formKey,
                child: SingleChildScrollView(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      SearchableDropdownField<int>(
                        key: const Key('quotationProviderDropdown'),
                        value: selectedProviderId,
                        isRequired: true,
                        validator: (v) => v == null ? l10n.requiredField : null,
                        labelText: l10n.clearanceQuotesFieldCustomsBroker,
                        searchHintText: l10n.searchPlaceholder,
                        items: partners
                            .map((p) => SearchableDropdownItem<int>(
                                  value: p.partnerId!,
                                  label: '${p.partnerName} (${p.partnerType})',
                                ))
                            .toList(),
                        onChanged: (val) {
                          if (val != null) {
                            setDState(() {
                              selectedProviderId = val;
                              final match = partners.where((p) => p.partnerId == val).firstOrNull;
                              if (match != null) selectedProviderName = match.partnerName;
                            });
                          }
                        },
                      ),
                      const SizedBox(height: 12),
                      Row(children: [
                        Expanded(child: feeField(clearanceFeeCtrl, l10n.clearanceQuotesFieldClearanceFeeEgp)),
                        const SizedBox(width: 10),
                        Expanded(child: feeField(inlandFeeCtrl, l10n.clearanceQuotesFieldInlandFeeEgp)),
                      ]),
                      const SizedBox(height: 12),
                      Row(children: [
                        Expanded(child: feeField(inspectionFeeCtrl, l10n.clearanceQuotesFieldInspectionFeeEgp)),
                        const SizedBox(width: 10),
                        Expanded(child: feeField(portExpCtrl, l10n.clearanceQuotesFieldPortExpEgp)),
                      ]),
                      const SizedBox(height: 12),
                      Row(children: [
                        Expanded(child: feeField(miscCtrl, l10n.clearanceQuotesFieldMiscFeeEgp)),
                        const SizedBox(width: 10),
                        Expanded(
                            child: feeField(daysCtrl, l10n.clearanceQuotesFieldEstimatedDays, live: false)),
                      ]),
                      const SizedBox(height: 16),
                      InkWell(
                        onTap: () => CopyHelper.copy(ctx, '${CcFormat.money(total)} ${l10n.egpCurrency}'),
                        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                        child: Container(
                          padding: const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 10),
                          decoration: BoxDecoration(
                            color: AppTheme.severityBackgroundOf(ctx, AppSeverity.success),
                            borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                            border: Border.all(color: AppTheme.emerald),
                          ),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Flexible(
                                child: Row(
                                  children: [
                                    const Icon(Icons.copy_rounded, size: 16, color: AppTheme.successForeground),
                                    const SizedBox(width: 6),
                                    Flexible(
                                      child: Text(
                                        l10n.clearanceQuotesTotalEstimatedQuoteLabel,
                                        style: const TextStyle(fontWeight: FontWeight.bold),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(width: 8),
                              CcMoneyText(total, fontSize: 16, color: AppTheme.successForeground),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
          actions: quotationActions(
            ctx,
            l10n,
            confirmLabel: l10n.clearanceQuotesSubmitSaveQuoteBtn,
            busy: busy,
            onConfirm: () async {
              if (!formKey.currentState!.validate() || selectedProviderId == null) return;
              final quote = CustomsClearanceQuotationItemModel(
                providerId: selectedProviderId!,
                providerName: selectedProviderName,
                clearanceFee: double.tryParse(clearanceFeeCtrl.text) ?? 0.0,
                inlandTransportFee: double.tryParse(inlandFeeCtrl.text) ?? 0.0,
                inspectionFee: double.tryParse(inspectionFeeCtrl.text) ?? 0.0,
                portExpenses: double.tryParse(portExpCtrl.text) ?? 0.0,
                miscellaneousFee: double.tryParse(miscCtrl.text) ?? 0.0,
                totalCost: total,
                estimatedTurnaroundDays: int.tryParse(daysCtrl.text) ?? 0,
                remarks: remarksCtrl.text.trim().isNotEmpty ? remarksCtrl.text.trim() : null,
              );
              setDState(() => busy = true);
              final ok = await guardedQuotationAction(
                ctx,
                l10n,
                () => ref.read(customsClearanceQuotationsProvider.notifier).addQuotation(rfqId, quote),
              );
              if (ctx.mounted) {
                if (ok) {
                  Navigator.pop(ctx);
                } else {
                  setDState(() => busy = false);
                }
              }
            },
          ),
        );
      },
    ),
  );
}
