import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../../transport_locations/providers/transport_locations_provider.dart';
import '../models/customs_clearance_quotation_model.dart';
import '../providers/customs_clearance_quotations_provider.dart';
import 'quotation_dialog_helpers.dart';

/// Dialog to create a Request for Quotation (RFQ)
Future<void> showCreateRfqDialog(
  BuildContext context,
  WidgetRef ref, {
  String? initialBrokerName,
  String? initialPortName,
}) async {
  final l10n = context.l10n;
  final formKey = GlobalKey<FormState>();
  final titleCtrl = TextEditingController(
    text: initialBrokerName != null
        ? l10n.ccqRfqTitleForBroker(initialBrokerName)
        : l10n.clearanceQuotesDialogCreateRfqTitle,
  );
  final commodityCtrl = TextEditingController();
  final hsCodeCtrl = TextEditingController();
  final grossWeightCtrl = TextEditingController();
  final cbmCtrl = TextEditingController();
  int containersCount = 1;
  String shipmentType = 'Ocean FCL (40HQ)';
  String portName = initialPortName ?? 'Alexandria Port';
  int? selectedImportFileId;
  bool busy = false;

  final importFiles = ref.read(importFilesProvider).value ?? [];
  final locations = ref.read(transportLocationsProvider).value ?? [];

  await showDialog(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setDState) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusXl)),
        title: Row(
          children: [
            const Icon(Icons.add_task_rounded, color: AppTheme.emerald),
            const SizedBox(width: 10),
            Expanded(child: Text(l10n.clearanceQuotesDialogCreateRfqTitle)),
          ],
        ),
        content: SelectionArea(
          child: SizedBox(
            width: (MediaQuery.of(ctx).size.width - 48).clamp(320.0, 600.0),
            child: Form(
              key: formKey,
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    TextFormField(
                      controller: titleCtrl,
                      decoration: quotationDec(
                        l10n.clearanceQuotesFieldRfqTitle,
                        prefix: const Icon(Icons.title_rounded),
                        suffix: copySuffix(ctx, l10n, titleCtrl, size: 18),
                      ),
                      validator: (v) =>
                          (v == null || v.trim().isEmpty) ? l10n.clearanceQuotesFieldRfqTitleRequired : null,
                    ),
                    const SizedBox(height: 12),
                    SearchableDropdownField<int>(
                      value: selectedImportFileId,
                      labelText: l10n.clearanceQuotesFieldLinkImportFile,
                      searchHintText: l10n.searchPlaceholder,
                      items: importFiles
                          .map((f) => SearchableDropdownItem<int>(
                                value: f.importFileId,
                                label: '${f.primaryNameWithCode} - ${f.companyName}',
                              ))
                          .toList(),
                      onChanged: (val) {
                        setDState(() {
                          selectedImportFileId = val;
                          final match = importFiles.where((f) => f.importFileId == val).firstOrNull;
                          if (match != null &&
                              match.portOfDischarge != null &&
                              match.portOfDischarge!.isNotEmpty) {
                            portName = match.portOfDischarge!;
                          }
                        });
                      },
                    ),
                    const SizedBox(height: 12),
                    SearchableDropdownField<String>(
                      value: portName,
                      labelText: l10n.clearanceQuotesFieldClearancePort,
                      searchHintText: l10n.searchPlaceholder,
                      items: locations
                          .map((l) => SearchableDropdownItem<String>(value: l.locationName, label: l.locationName))
                          .toList(),
                      onChanged: (val) {
                        if (val != null) setDState(() => portName = val);
                      },
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: SearchableDropdownField<String>(
                            value: shipmentType,
                            labelText: l10n.clearanceQuotesFieldShipmentType,
                            items: const [
                              SearchableDropdownItem(value: 'Ocean FCL (40HQ)', label: 'Ocean FCL (40HQ)'),
                              SearchableDropdownItem(value: 'Ocean FCL (20GP)', label: 'Ocean FCL (20GP)'),
                              SearchableDropdownItem(value: 'Ocean LCL', label: 'Ocean LCL'),
                              SearchableDropdownItem(value: 'Air Freight', label: 'Air Freight'),
                            ],
                            onChanged: (v) {
                              if (v != null) setDState(() => shipmentType = v);
                            },
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: TextFormField(
                            initialValue: containersCount.toString(),
                            decoration: quotationDec(l10n.clearanceQuotesFieldContainersCount),
                            keyboardType: TextInputType.number,
                            textDirection: TextDirection.ltr,
                            onChanged: (v) => containersCount = int.tryParse(v) ?? 1,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: TextFormField(
                            controller: grossWeightCtrl,
                            decoration: quotationDec(l10n.clearanceQuotesFieldGrossWeightKg,
                                suffix: copySuffix(ctx, l10n, grossWeightCtrl, size: 18)),
                            keyboardType: TextInputType.number,
                            textDirection: TextDirection.ltr,
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: TextFormField(
                            controller: cbmCtrl,
                            decoration: quotationDec(l10n.clearanceQuotesFieldCbm,
                                suffix: copySuffix(ctx, l10n, cbmCtrl, size: 18)),
                            keyboardType: TextInputType.number,
                            textDirection: TextDirection.ltr,
                          ),
                        ),
                      ],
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
          confirmLabel: l10n.clearanceQuotesSubmitCreateRfqBtn,
          variant: AppButtonVariant.success,
          busy: busy,
          onConfirm: () async {
            if (!formKey.currentState!.validate()) return;
            final newRfq = CustomsClearanceRFQModel(
              rfqId: 0,
              rfqCode: '',
              title: titleCtrl.text.trim(),
              portName: portName,
              importFileId: selectedImportFileId,
              commodityDescription: commodityCtrl.text.trim().isNotEmpty ? commodityCtrl.text.trim() : null,
              hsCode: hsCodeCtrl.text.trim().isNotEmpty ? hsCodeCtrl.text.trim() : null,
              shipmentType: shipmentType,
              containersCount: containersCount,
              packagesCount: 0,
              grossWeightKg: double.tryParse(grossWeightCtrl.text) ?? 0.0,
              cbm: double.tryParse(cbmCtrl.text) ?? 0.0,
              status: 'Draft',
              lowestClearanceCost: 0.0,
              fastestTurnaroundDays: 0,
              createdAt: '',
            );
            setDState(() => busy = true);
            final ok = await guardedQuotationAction(
              ctx,
              l10n,
              () => ref.read(customsClearanceQuotationsProvider.notifier).createRFQ(newRfq),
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
      ),
    ),
  );
}
