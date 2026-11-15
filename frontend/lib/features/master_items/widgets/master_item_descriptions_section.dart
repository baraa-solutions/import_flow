import 'package:flutter/material.dart';

import '../../../core/widgets/custom_text_field.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import 'master_item_constants.dart';

/// Top description fields (SKU, Category, Arabic & English descriptions)
class MasterItemDescriptionsSection extends StatelessWidget {
  final TextEditingController itemCodeCtrl;
  final TextEditingController descArCtrl;
  final TextEditingController descEnCtrl;
  final String? selectedCategory;
  final bool isArabic;
  final ValueChanged<String?> onCategoryChanged;

  const MasterItemDescriptionsSection({
    super.key,
    required this.itemCodeCtrl,
    required this.descArCtrl,
    required this.descEnCtrl,
    required this.selectedCategory,
    required this.isArabic,
    required this.onCategoryChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // Row 1: Item Code & Category
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              flex: 4,
              child: CustomTextField(
                controller: itemCodeCtrl,
                label: isArabic ? 'كود الصنف الداخلي' : 'Internal Item SKU',
                hint: 'مثال: PET-RAW-001',
                isRequired: true,
                textDirection: TextDirection.ltr,
                validator: (v) {
                  if (v == null || v.trim().isEmpty) {
                    return 'كود الصنف إلزامي';
                  }
                  if (v.trim().length < 2) {
                    return 'كود الصنف يجب أن يتكون من حرفين على الأقل';
                  }
                  return null;
                },
              ),
            ),
            const SizedBox(width: 14),
            Expanded(
              flex: 5,
              child: SearchableDropdownField<String>(
                value: selectedCategory,
                labelText: isArabic ? 'فئة الصنف' : 'Product Category',
                hintText: isArabic ? 'اختر الفئة الرئيسية...' : 'Select main category...',
                items: kStandardCategories.map((cat) {
                  return SearchableDropdownItem(
                    value: cat,
                    label: isArabic ? getCategoryAr(cat) : cat,
                  );
                }).toList(),
                onChanged: onCategoryChanged,
              ),
            ),
          ],
        ),
        const SizedBox(height: 14),

        // Row 2: Arabic Description
        CustomTextField(
          controller: descArCtrl,
          label: isArabic ? 'الوصف العربي المعتمد' : 'Approved Arabic Description',
          hint: isArabic ? 'اسم وتوصيف البضاعة بالعربية للمستندات الجمركية ونموذج 46' : 'Arabic goods description for customs and Form 46',
          isRequired: true,
          validator: (v) {
            if (v == null || v.trim().isEmpty) {
              return isArabic ? 'الوصف العربي إلزامي للجمارك والتخليص' : 'Arabic description is required';
            }
            return null;
          },
        ),
        const SizedBox(height: 14),

        // Row 3: English Description
        CustomTextField(
          controller: descEnCtrl,
          label: isArabic ? 'الوصف الإنجليزي' : 'English Description',
          hint: 'Commercial invoice English description for overseas suppliers',
          textDirection: TextDirection.ltr,
        ),
      ],
    );
  }
}
