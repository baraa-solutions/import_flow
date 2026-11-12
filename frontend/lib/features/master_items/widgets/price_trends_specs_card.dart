import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';

import '../../../core/widgets/searchable_dropdown_field.dart';
import '../models/master_item_model.dart';
import 'master_items_filter_bar.dart';

/// Specs card and item selection bar for Price Trends analysis.
/// Replaces raw DropdownButton with SearchableDropdownField and eliminates raw colors.
class PriceTrendsSpecsCard extends StatelessWidget {
  final MasterItemModel selectedItem;
  final List<MasterItemModel> items;
  final ValueChanged<int> onItemSelected;

  const PriceTrendsSpecsCard({
    super.key,
    required this.selectedItem,
    required this.items,
    required this.onItemSelected,
  });

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _buildItemSelectorBar(context, isDark),
        const SizedBox(height: 12),
        _buildItemSpecs(context),
      ],
    );
  }

  Widget _buildItemSelectorBar(BuildContext context, bool isDark) {
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 10),
      decoration: AppTheme.cardDecorationOf(context),
      child: Row(
        children: [
          Icon(
            Icons.category_rounded,
            size: 20,
            color: isDark ? AppTheme.darkTextPrimary : AppTheme.cobalt,
          ),
          const SizedBox(width: 10),
          Text(
            'الصنف المستهدف للتحليل:',
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.bold,
              color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: SizedBox(
              height: 42,
              child: SearchableDropdownField<int>(
                value: selectedItem.itemId,
                labelText: 'اختر الصنف',
                items: items.map((i) {
                  return SearchableDropdownItem<int>(
                    value: i.itemId,
                    label: '${i.itemCode} - ${i.descriptionAr}',
                    searchValue: '${i.itemCode} ${i.descriptionAr} ${i.descriptionEn ?? ''}',
                  );
                }).toList(),
                onChanged: (newId) {
                  if (newId != null) onItemSelected(newId);
                },
              ),
            ),
          ),
          const SizedBox(width: 12),
          const MasterItemsCategoryFilter(width: 160),
        ],
      ),
    );
  }

  Widget _buildItemSpecs(BuildContext context) {
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 12),
      decoration: AppTheme.cardDecorationOf(context),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: Row(
          children: [
            _buildSpecChip(
              context: context,
              label: 'كود الصنف',
              value: selectedItem.itemCode,
              color: AppTheme.cobalt,
              isCode: true,
            ),
            const SizedBox(width: 14),
            _buildSpecChip(
              context: context,
              label: 'البند الجمركي',
              value: selectedItem.hsCode ?? 'غير محدد',
              color: AppTheme.charcoal,
              isCode: true,
            ),
            const SizedBox(width: 14),
            _buildSpecChip(
              context: context,
              label: 'الضريبة الجمركية',
              value: '${selectedItem.lastCustomsDutyPct?.toStringAsFixed(1) ?? '0.0'}%',
              color: AppTheme.emerald,
            ),
            const SizedBox(width: 14),
            _buildSpecChip(
              context: context,
              label: 'ضريبة القيمة المضافة',
              value: '${selectedItem.lastVatPct?.toStringAsFixed(1) ?? '14.0'}%',
              color: AppTheme.emerald,
            ),
            const SizedBox(width: 14),
            _buildSpecChip(
              context: context,
              label: 'وحدة القياس',
              value: selectedItem.defaultUom,
              color: AppTheme.charcoal,
            ),
            const SizedBox(width: 14),
            _buildSpecChip(
              context: context,
              label: 'الحجم للوحدة',
              value: '${selectedItem.cbmPerUnit} CBM',
              color: AppTheme.orange,
            ),
            const SizedBox(width: 14),
            _buildSpecChip(
              context: context,
              label: 'الوزن القائم',
              value: '${selectedItem.grossWeightKg} KG',
              color: AppTheme.cobalt,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSpecChip({
    required BuildContext context,
    required String label,
    required String value,
    required Color color,
    bool isCode = false,
  }) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          '$label: ',
          style: TextStyle(
            fontSize: 11.5,
            color: AppTheme.textSecondaryOf(context),
            fontWeight: FontWeight.w600,
          ),
        ),
        Container(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
          decoration: BoxDecoration(
            color: color.withValues(alpha: 0.1),
            borderRadius: BorderRadius.circular(4),
          ),
          child: Text(
            value,
            style: TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.bold,
              color: color,
              fontFamily: isCode ? 'monospace' : null,
            ),
          ),
        ),
      ],
    );
  }
}
