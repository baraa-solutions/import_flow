import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../models/master_item_model.dart';

/// Compact summary header and item selector for Price Trends analysis.
/// Displays item selector with SearchableDropdownField and quick specs overview.
class PriceTrendsSummaryHeader extends StatelessWidget {
  final MasterItemModel selectedItem;
  final List<MasterItemModel> items;
  final ValueChanged<int> onItemSelected;

  const PriceTrendsSummaryHeader({
    super.key,
    required this.selectedItem,
    required this.items,
    required this.onItemSelected,
  });

  @override
  Widget build(BuildContext context) {
    final isArabic = Directionality.of(context) == TextDirection.rtl;
    final l10n = context.l10n;

    return Container(
      padding: const EdgeInsetsDirectional.all(14),
      decoration: AppTheme.cardDecorationOf(context),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _buildItemSelectorRow(context, isArabic, l10n),
          const SizedBox(height: 10),
          _buildDescriptionsBanner(context),
          const SizedBox(height: 10),
          _buildQuickSpecsOverview(context, isArabic, l10n),
        ],
      ),
    );
  }

  Widget _buildItemSelectorRow(BuildContext context, bool isArabic, AppLocalizations l10n) {
    return Row(
      children: [
        const Icon(Icons.category_rounded, size: 20, color: AppTheme.cobalt),
        const SizedBox(width: 8),
        Text(
          isArabic ? 'الصنف المستهدف:' : 'Target Item:',
          style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: AppTheme.textPrimaryOf(context)),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: SizedBox(
            height: 42,
            child: SearchableDropdownField<int>(
              value: selectedItem.itemId,
              labelText: isArabic ? 'اختر الصنف' : 'Select Item',
              searchHintText: l10n.masterItemSearchHint,
              items: items.map((i) {
                final sub = (i.descriptionEn != null && i.descriptionEn!.trim().isNotEmpty)
                    ? i.descriptionEn
                    : (i.hsCode != null ? 'HS: ${i.hsCode}' : null);
                return SearchableDropdownItem<int>(
                  value: i.itemId,
                  label: '${i.itemCode} - ${i.descriptionAr}',
                  subtitle: sub,
                  searchValue: '${i.itemCode} ${i.descriptionAr} ${i.descriptionEn ?? ''} ${i.hsCode ?? ''}',
                );
              }).toList(),
              onChanged: (newId) {
                if (newId != null) onItemSelected(newId);
              },
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildDescriptionsBanner(BuildContext context) {
    final hasEn = selectedItem.descriptionEn != null && selectedItem.descriptionEn!.trim().isNotEmpty;

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: AppTheme.surfaceOf(context),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
            decoration: BoxDecoration(
              color: AppTheme.cobaltLight,
              borderRadius: BorderRadius.circular(4),
              border: Border.all(color: AppTheme.cobaltBorder),
            ),
            child: Text(
              selectedItem.itemCode,
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.cobalt, fontFamily: 'monospace'),
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Row(
              children: [
                Flexible(
                  child: Text(
                    selectedItem.descriptionAr,
                    style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: AppTheme.textPrimaryOf(context)),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                if (hasEn) ...[
                  const SizedBox(width: 8),
                  Text('•', style: TextStyle(fontSize: 12, color: AppTheme.textSecondaryOf(context))),
                  const SizedBox(width: 8),
                  Flexible(
                    child: Text(
                      selectedItem.descriptionEn!,
                      style: TextStyle(fontSize: 12, fontStyle: FontStyle.italic, color: AppTheme.textSecondaryOf(context)),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildQuickSpecsOverview(BuildContext context, bool isArabic, AppLocalizations l10n) {
    final hsCodeVal = selectedItem.hsCode?.isNotEmpty == true ? selectedItem.hsCode! : (isArabic ? 'غير محدد' : 'N/A');

    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(
        children: [
          _buildSpecChip(context: context, icon: Icons.tag_rounded, label: l10n.masterItemsColCode, value: selectedItem.itemCode, accentColor: AppTheme.cobalt, isMonospace: true),
          const SizedBox(width: 8),
          _buildSpecChip(context: context, icon: Icons.gavel_rounded, label: l10n.hsCode, value: hsCodeVal, accentColor: AppTheme.sorourNavy, isMonospace: true),
          const SizedBox(width: 8),
          _buildSpecChip(context: context, icon: Icons.straighten_rounded, label: isArabic ? 'وحدة القياس' : 'UOM', value: selectedItem.defaultUom, accentColor: AppTheme.charcoal),
          const SizedBox(width: 8),
          _buildSpecChip(context: context, icon: Icons.view_in_ar_rounded, label: isArabic ? 'الحجم' : 'CBM', value: '${selectedItem.cbmPerUnit} CBM', accentColor: AppTheme.orange),
          const SizedBox(width: 8),
          _buildSpecChip(context: context, icon: Icons.scale_rounded, label: l10n.grossWeightMetric, value: '${selectedItem.grossWeightKg} KG', accentColor: AppTheme.cobalt),
          const SizedBox(width: 8),
          _buildSpecChip(context: context, icon: Icons.fitness_center_rounded, label: l10n.netWeightMetric, value: '${selectedItem.netWeightKg} KG', accentColor: AppTheme.emerald),
        ],
      ),
    );
  }

  Widget _buildSpecChip({
    required BuildContext context,
    required IconData icon,
    required String label,
    required String value,
    required Color accentColor,
    bool isMonospace = false,
  }) {
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: accentColor.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: accentColor.withValues(alpha: 0.25)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 13, color: accentColor),
          const SizedBox(width: 4),
          Text('$label: ', style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context), fontWeight: FontWeight.w600)),
          Text(value, style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: accentColor, fontFamily: isMonospace ? 'monospace' : null)),
        ],
      ),
    );
  }
}
