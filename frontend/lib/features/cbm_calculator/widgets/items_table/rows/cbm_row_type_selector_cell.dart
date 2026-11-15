import 'package:flutter/material.dart';

import '../../../../../core/localization/app_localizations.dart';
import '../../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../models/cbm_calculator_model.dart';

/// Package type selector with automated dimensions fill for standard pallet sizes.
class CbmRowTypeSelectorCell extends StatelessWidget {
  final int index;
  final int? activeSessionId;
  final CBMItemModel item;
  final void Function(CBMItemModel updatedItem) onItemUpdated;

  const CbmRowTypeSelectorCell({
    super.key,
    required this.index,
    required this.activeSessionId,
    required this.item,
    required this.onItemUpdated,
  });

  void _onPackageTypeSelected(String? value) {
    if (value == null) return;
    double newLength = item.length;
    double newWidth = item.width;
    String newUnit = item.unit;

    if (value == 'Euro Pallet (120x80)' || value == 'Euro Pallet') {
      newLength = kEuroPalletLengthCm;
      newWidth = kEuroPalletWidthCm;
      newUnit = 'cm';
    } else if (value == 'Standard Pallet (120x100)' || value == 'Standard Pallet') {
      newLength = kStandardPalletLengthCm;
      newWidth = kStandardPalletWidthCm;
      newUnit = 'cm';
    }

    onItemUpdated(
      CBMItemModel(
        itemId: item.itemId,
        calcId: item.calcId,
        packageType: value,
        quantity: item.quantity,
        length: newLength,
        width: newWidth,
        height: item.height,
        unit: newUnit,
        grossWeightPerUnitKg: item.grossWeightPerUnitKg,
        isStackable: item.isStackable,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';

    final packageTypes = [
      (value: 'Carton', label: isArabic ? 'كرتونة' : 'Carton'),
      (value: 'Euro Pallet (120x80)', label: isArabic ? 'بالتة أوروبية 120×80' : 'Euro Pallet 120x80'),
      (value: 'Standard Pallet (120x100)', label: isArabic ? 'بالتة قياسية 120×100' : 'Standard Pallet 120x100'),
      (value: 'Custom Pallet', label: isArabic ? 'بالتة مخصصة' : 'Custom Pallet'),
      (value: 'Wooden Crate', label: isArabic ? 'صندوق خشبي' : 'Wooden Crate'),
      (value: 'Drum', label: isArabic ? 'برميل' : 'Drum'),
      (value: 'Bag', label: isArabic ? 'شوال' : 'Bag'),
      (value: 'Loose Box', label: isArabic ? 'صندوق سائب' : 'Loose Box'),
    ];

    final hasCurrent = packageTypes.any((t) => t.value == item.packageType);
    final dropdownItems = [
      if (!hasCurrent && item.packageType.isNotEmpty)
        SearchableDropdownItem<String>(value: item.packageType, label: item.packageType),
      ...packageTypes.map(
        (t) => SearchableDropdownItem<String>(value: t.value, label: t.label),
      ),
    ];

    return SizedBox(
      width: 160,
      child: SearchableDropdownField<String>(
        key: ValueKey('cbm_type_${index}_$activeSessionId'),
        value: item.packageType,
        labelText: l.packageTypeCol,
        searchHintText: l.packageTypeCol,
        items: dropdownItems,
        onChanged: _onPackageTypeSelected,
      ),
    );
  }
}
