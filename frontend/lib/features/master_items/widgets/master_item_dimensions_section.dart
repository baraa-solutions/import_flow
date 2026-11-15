import 'package:flutter/material.dart';

import '../../../core/widgets/custom_text_field.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import 'master_item_constants.dart';

/// Dimensions, UOM, and Weights form section for Master Item Dialog
class MasterItemDimensionsSection extends StatelessWidget {
  final String selectedUom;
  final String selectedPkgType;
  final TextEditingController cbmCtrl;
  final TextEditingController grossWeightCtrl;
  final TextEditingController netWeightCtrl;
  final bool isArabic;
  final ValueChanged<String> onUomChanged;
  final ValueChanged<String> onPkgTypeChanged;

  const MasterItemDimensionsSection({
    super.key,
    required this.selectedUom,
    required this.selectedPkgType,
    required this.cbmCtrl,
    required this.grossWeightCtrl,
    required this.netWeightCtrl,
    required this.isArabic,
    required this.onUomChanged,
    required this.onPkgTypeChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // UOM & Packaging Type
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: SearchableDropdownField<String>(
                value: selectedUom,
                labelText: isArabic ? 'وحدة القياس القياسية' : 'Standard UOM',
                items: kStandardUoms.map((u) {
                  return SearchableDropdownItem(
                    value: u['code']!,
                    label: isArabic ? u['nameAr']! : u['nameEn']!,
                  );
                }).toList(),
                onChanged: (val) {
                  if (val != null) onUomChanged(val);
                },
              ),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: SearchableDropdownField<String>(
                value: selectedPkgType,
                labelText: isArabic ? 'نوع التعبئة القياسي' : 'Standard Packaging Type',
                items: kStandardPkgTypes.map((p) {
                  return SearchableDropdownItem(
                    value: p['code']!,
                    label: isArabic ? p['nameAr']! : p['nameEn']!,
                  );
                }).toList(),
                onChanged: (val) {
                  if (val != null) onPkgTypeChanged(val);
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: 14),

        // Dimensions & Weights (CBM, Gross Weight, Net Weight)
        Row(
          children: [
            Expanded(
              child: CustomTextField(
                controller: cbmCtrl,
                label: isArabic ? 'الحجم للوحدة (م³)' : 'Unit Volume (CBM)',
                hint: '0.000',
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                textDirection: TextDirection.ltr,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: CustomTextField(
                controller: grossWeightCtrl,
                label: isArabic ? 'الوزن القائم للوحدة (كجم)' : 'Unit Gross Weight (kg)',
                hint: '0.00',
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                textDirection: TextDirection.ltr,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: CustomTextField(
                controller: netWeightCtrl,
                label: isArabic ? 'الوزن الصافي للوحدة (كجم)' : 'Unit Net Weight (kg)',
                hint: '0.00',
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                textDirection: TextDirection.ltr,
              ),
            ),
          ],
        ),
      ],
    );
  }
}
