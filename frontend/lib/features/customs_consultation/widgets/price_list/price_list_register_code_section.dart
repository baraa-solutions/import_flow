import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/widgets/widgets.dart';
import '../../providers/customs_consultation_provider.dart';
import 'price_list_match_helper.dart';

/// Form section for registering a new catalog code in the price list
class PriceListRegisterCodeSection extends StatelessWidget {
  final String selectedReferenceCode;
  final ValueChanged<String?> onReferenceCodeChanged;
  final TextEditingController customCodeCtrl;
  final String newCategory;
  final ValueChanged<String?> onCategoryChanged;
  final String newUnit;
  final ValueChanged<String?> onUnitChanged;
  final TextEditingController newNameArCtrl;
  final TextEditingController newNameEnCtrl;
  final List<SearchableDropdownItem<String>> referenceCodeItems;
  final List<ExpenseCatalogItemModel> catalogItems;

  const PriceListRegisterCodeSection({
    super.key,
    required this.selectedReferenceCode,
    required this.onReferenceCodeChanged,
    required this.customCodeCtrl,
    required this.newCategory,
    required this.onCategoryChanged,
    required this.newUnit,
    required this.onUnitChanged,
    required this.newNameArCtrl,
    required this.newNameEnCtrl,
    required this.referenceCodeItems,
    required this.catalogItems,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SearchableDropdownField<String>(
          value: selectedReferenceCode,
          labelText: l.referenceItemCodeLabel,
          searchHintText: l.searchReferenceCodeHint,
          items: referenceCodeItems,
          onChanged: onReferenceCodeChanged,
        ),
        if (selectedReferenceCode == 'CUSTOM') ...[
          const SizedBox(height: 10),
          TextFormField(
            controller: customCodeCtrl,
            textCapitalization: TextCapitalization.characters,
            validator: (v) {
              if (selectedReferenceCode != 'CUSTOM') return null;
              if (v == null || v.trim().isEmpty) return l.selectReferenceCodeRequired;
              return null;
            },
            decoration: InputDecoration(
              labelText: l.referenceItemCodeLabel,
              hintText: 'OTHER-SPECIAL-01',
              isDense: true,
              border: const OutlineInputBorder(),
            ),
          ),
        ],
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              flex: 3,
              child: SearchableDropdownField<String>(
                value: newCategory,
                labelText: l.officialCategoryLabel,
                items: [
                  SearchableDropdownItem(value: 'Clearance Fees', label: getCategoryLabel('Clearance Fees', context)),
                  SearchableDropdownItem(value: 'Procedures & Approvals', label: getCategoryLabel('Procedures & Approvals', context)),
                  SearchableDropdownItem(value: 'Inland Transport', label: getCategoryLabel('Inland Transport', context)),
                  SearchableDropdownItem(value: 'Port & Handling', label: getCategoryLabel('Port & Handling', context)),
                  SearchableDropdownItem(value: 'Other Fees', label: getCategoryLabel('Other Fees', context)),
                ],
                onChanged: onCategoryChanged,
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              flex: 2,
              child: SearchableDropdownField<String>(
                value: newUnit,
                labelText: l.unitTypeLabel,
                items: [
                  SearchableDropdownItem(value: 'fixed', label: getUnitLabel('fixed', context)),
                  SearchableDropdownItem(value: 'per_container', label: getUnitLabel('per_container', context)),
                  SearchableDropdownItem(value: 'per_invoice', label: getUnitLabel('per_invoice', context)),
                  SearchableDropdownItem(value: 'per_ton', label: getUnitLabel('per_ton', context)),
                  SearchableDropdownItem(value: 'per_truck', label: getUnitLabel('per_truck', context)),
                  SearchableDropdownItem(value: 'per_day', label: getUnitLabel('per_day', context)),
                  SearchableDropdownItem(value: 'per_shipment', label: getUnitLabel('per_shipment', context)),
                  SearchableDropdownItem(value: 'per_declaration', label: getUnitLabel('per_declaration', context)),
                  SearchableDropdownItem(value: 'per_bl', label: getUnitLabel('per_bl', context)),
                ],
                onChanged: onUnitChanged,
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        TextFormField(
          controller: newNameArCtrl,
          validator: (v) => (v == null || v.trim().isEmpty) ? l.fillApprovedArabicNameRequired : null,
          decoration: InputDecoration(
            labelText: l.canonicalArabicNameLabel,
            isDense: true,
            border: const OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: 10),
        TextFormField(
          controller: newNameEnCtrl,
          decoration: InputDecoration(
            labelText: l.canonicalEnglishNameOptionalLabel,
            isDense: true,
            border: const OutlineInputBorder(),
          ),
        ),
      ],
    );
  }
}
