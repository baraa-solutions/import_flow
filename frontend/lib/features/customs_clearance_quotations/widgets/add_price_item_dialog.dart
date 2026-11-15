import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/domain_enum_labels.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../transport_locations/providers/transport_locations_provider.dart';
import '../models/customs_clearance_quotation_model.dart';
import '../providers/customs_clearance_quotations_provider.dart';
import 'quotation_dialog_helpers.dart';

/// Dialog to add a standard price-list item for a Customs Broker
Future<void> showAddPriceItemDialog(BuildContext context, WidgetRef ref) async {
  final l10n = context.l10n;
  final formKey = GlobalKey<FormState>();
  final partners = getBrokerPartners(ref);
  final locations = ref.read(transportLocationsProvider).value ?? [];

  int? selectedProviderId;
  String selectedProviderName = '';
  String portName = locations.isNotEmpty ? locations.first.locationName : 'Alexandria Port';
  String category = 'CLEARANCE_FEE';
  String containerType = '40HQ';
  final priceCtrl = TextEditingController(text: '3500');
  final notesCtrl = TextEditingController();
  bool busy = false;

  await showDialog(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setDState) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusXl)),
        title: Row(
          children: [
            const Icon(Icons.price_change_rounded, color: AppTheme.emerald),
            const SizedBox(width: 10),
            Expanded(child: Text(l10n.clearanceQuotesDialogAddPriceItemTitle)),
          ],
        ),
        content: SelectionArea(
          child: SizedBox(
            width: (MediaQuery.of(ctx).size.width - 48).clamp(320.0, 500.0),
            child: Form(
              key: formKey,
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    SearchableDropdownField<int>(
                      key: const Key('priceItemProviderDropdown'),
                      value: selectedProviderId,
                      isRequired: true,
                      validator: (v) => v == null ? l10n.requiredField : null,
                      labelText: l10n.clearanceQuotesFieldCustomsBroker,
                      searchHintText: l10n.searchPlaceholder,
                      items: partners
                          .map((p) => SearchableDropdownItem<int>(value: p.partnerId!, label: p.partnerName))
                          .toList(),
                      onChanged: (val) {
                        if (val != null) {
                          setDState(() {
                            selectedProviderId = val;
                            final m = partners.where((p) => p.partnerId == val).firstOrNull;
                            if (m != null) selectedProviderName = m.partnerName;
                          });
                        }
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
                    SearchableDropdownField<String>(
                      value: category,
                      labelText: l10n.clearanceQuotesFieldServiceCategory,
                      items: [
                        for (final code in DomainEnums.codesOf(DomainEnumType.clearanceServiceCategory))
                          SearchableDropdownItem(
                            value: code,
                            label: DomainEnums.label(l10n, DomainEnumType.clearanceServiceCategory, code),
                          ),
                      ],
                      onChanged: (val) {
                        if (val != null) setDState(() => category = val);
                      },
                    ),
                    const SizedBox(height: 12),
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(
                          child: SearchableDropdownField<String>(
                            value: containerType,
                            labelText: l10n.clearanceQuotesColPriceContainerType,
                            items: const [
                              SearchableDropdownItem(value: '40HQ', label: '40HQ'),
                              SearchableDropdownItem(value: '40GP', label: '40GP'),
                              SearchableDropdownItem(value: '20GP', label: '20GP'),
                              SearchableDropdownItem(value: 'LCL', label: 'LCL'),
                              SearchableDropdownItem(value: 'Air', label: 'Air'),
                            ],
                            onChanged: (val) {
                              if (val != null) setDState(() => containerType = val);
                            },
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: TextFormField(
                            controller: priceCtrl,
                            decoration: quotationDec(l10n.clearanceQuotesFieldStandardPriceEgp,
                                suffix: copySuffix(ctx, l10n, priceCtrl)),
                            keyboardType: TextInputType.number,
                            textDirection: TextDirection.ltr,
                            validator: (v) => (v == null || v.trim().isEmpty)
                                ? l10n.clearanceQuotesFieldStandardPriceRequired
                                : null,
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
          confirmLabel: l10n.clearanceQuotesSubmitSavePriceItemBtn,
          variant: AppButtonVariant.success,
          busy: busy,
          onConfirm: () async {
            if (!formKey.currentState!.validate() || selectedProviderId == null) return;
            final newItem = ClearancePriceListItemModel(
              priceItemId: 0,
              providerId: selectedProviderId!,
              providerName: selectedProviderName,
              portName: portName,
              serviceCategory: category,
              containerType: containerType,
              unitPrice: double.tryParse(priceCtrl.text) ?? 0.0,
              currency: 'EGP',
              notes: notesCtrl.text.trim().isNotEmpty ? notesCtrl.text.trim() : null,
            );
            setDState(() => busy = true);
            final ok = await guardedQuotationAction(
              ctx,
              l10n,
              () => ref.read(clearancePriceListProvider.notifier).createPriceItem(newItem),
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
