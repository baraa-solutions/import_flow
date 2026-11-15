import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/widgets/widgets.dart';
import '../../providers/customs_consultation_provider.dart';
import 'price_list_match_helper.dart';

/// Form section for linking an expense as an alias to an existing catalog item
class PriceListAliasSection extends StatelessWidget {
  final String? selectedCanonicalCode;
  final ValueChanged<String?> onCanonicalCodeChanged;
  final TextEditingController aliasPatternCtrl;
  final List<ExpenseCatalogItemModel> catalogItems;
  final bool isAr;

  const PriceListAliasSection({
    super.key,
    required this.selectedCanonicalCode,
    required this.onCanonicalCodeChanged,
    required this.aliasPatternCtrl,
    required this.catalogItems,
    required this.isAr,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SearchableDropdownField<String?>(
          value: selectedCanonicalCode,
          labelText: l.approvedCatalogItemLabel,
          searchHintText: l.searchApprovedCatalogHint,
          items: catalogItems
              .map((ci) => SearchableDropdownItem<String?>(
                    value: ci.code,
                    label: '${ci.code} — ${isAr ? ci.canonicalNameAr : (ci.canonicalNameEn?.isNotEmpty == true ? ci.canonicalNameEn! : ci.canonicalNameAr)}',
                    subtitle: '${getCategoryLabel(ci.category, context)} | ${getUnitLabel(ci.unitType, context)}',
                  ))
              .toList(),
          onChanged: onCanonicalCodeChanged,
        ),
        const SizedBox(height: 10),
        TextFormField(
          controller: aliasPatternCtrl,
          validator: (v) => (v == null || v.trim().isEmpty) ? l.documentAliasLabel : null,
          decoration: InputDecoration(
            labelText: l.documentAliasLabel,
            hintText: l.documentAliasHint,
            isDense: true,
            border: const OutlineInputBorder(),
          ),
        ),
      ],
    );
  }
}
