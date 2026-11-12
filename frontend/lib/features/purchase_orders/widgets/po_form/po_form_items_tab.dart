import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../currencies/models/currency_model.dart';
import '../../../customs_tariff/models/customs_tariff_model.dart';
import '../../models/purchase_order_model.dart';
import '../../utils/po_row_list.dart';
import '../po_line_item_dialog.dart';
import 'po_form_extractor.dart';
import 'po_form_line_item_card.dart';

/// Dynamic table / cards for PO line items, unit prices, HS codes, and quantities.
class POFormItemsTab extends ConsumerWidget {
  final PoRowList<POLineItemModel> items;
  final List<CustomsTariffModel> tariffs;
  final List<CurrencyModel> currencies;
  final int? selectedCurrencyId;
  final String? selectedCountryOfOrigin;
  final Set<String> mismatchedHsCodes;

  final void Function(int index, POLineItemModel item) onItemUpdated;
  final VoidCallback onItemAdded;
  final ValueChanged<int> onItemCloned;
  final ValueChanged<int> onItemRemoved;
  final VoidCallback onOpenDutyCalculator;

  const POFormItemsTab({
    super.key,
    required this.items,
    required this.tariffs,
    required this.currencies,
    required this.selectedCurrencyId,
    required this.selectedCountryOfOrigin,
    required this.mismatchedHsCodes,
    required this.onItemUpdated,
    required this.onItemAdded,
    required this.onItemCloned,
    required this.onItemRemoved,
    required this.onOpenDutyCalculator,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final isArabic = l.isArabic;

    final cachedCountryItems = [
      SearchableDropdownItem<String?>(
        value: null,
        label: isArabic ? 'افتراضي' : 'Default',
      ),
      ...PoFormExtractor.countryOptions.map((c) => SearchableDropdownItem<String?>(
            value: c['name'],
            label: isArabic ? c['nameAr']! : c['nameEn']!,
          )),
    ];

    final cachedUomItems = kMasterUnitsOfMeasure.map((u) {
      final cleanAr = u['name']!.split('(').first.replaceAll(RegExp(r'^[A-Z0-9]+\s*-\s*'), '').trim();
      final cleanEn = u['name']!.split(' - ').last.split('(').first.trim();
      final label = isArabic ? '${u['code']} - $cleanAr' : '${u['code']} - $cleanEn';
      return SearchableDropdownItem<String>(value: u['code']!, label: label);
    }).toList();

    final activeCurrency = currencies.where((c) => c.currencyId == selectedCurrencyId).firstOrNull ??
        CurrencyModel(currencyId: 0, currencyCode: 'USD', currencyName: 'USD', currencySymbol: r'$');

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Section Header & Buttons
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Expanded(
              child: Text(
                isArabic ? 'بنود الفاتورة المبدئية' : 'Proforma Invoice Line Items',
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal),
              ),
            ),
            const SizedBox(width: 8),
            Wrap(
              spacing: 8,
              runSpacing: 4,
              children: [
                if (items.isNotEmpty)
                  AppButton(
                    label: isArabic ? 'حاسبة الجمارك' : 'Duty Calculator',
                    icon: Icons.calculate_outlined,
                    variant: AppButtonVariant.secondary,
                    size: AppButtonSize.small,
                    onPressed: onOpenDutyCalculator,
                  ),
                AppButton(
                  label: l.poAddFromCatalog,
                  icon: Icons.auto_awesome_rounded,
                  variant: AppButtonVariant.primary,
                  size: AppButtonSize.small,
                  onPressed: () async {
                    final newItem = await POLineItemDialog.show(
                      context,
                      tariffs: tariffs,
                      currencies: currencies,
                      defaultCurrencyId: selectedCurrencyId,
                      defaultCountryOfOrigin: selectedCountryOfOrigin,
                    );
                    if (newItem != null) {
                      onItemUpdated(items.length, newItem);
                    }
                  },
                ),
                AppButton(
                  label: isArabic ? 'إضافة بند' : 'Add Item',
                  icon: Icons.add,
                  variant: AppButtonVariant.secondary,
                  size: AppButtonSize.small,
                  onPressed: onItemAdded,
                ),
              ],
            ),
          ],
        ),
        const SizedBox(height: 8),

        // Dynamic Line Items Cards
        ...items.asMap().entries.map((entry) {
          final idx = entry.key;
          final item = entry.value;
          final itemHs = item.hsCode ??
              (item.tariffId != null && tariffs.any((t) => t.tariffId == item.tariffId)
                  ? tariffs.firstWhere((t) => t.tariffId == item.tariffId).hsCode
                  : '');
          final isMismatched = itemHs.isNotEmpty && mismatchedHsCodes.contains(itemHs);

          return POFormLineItemCard(
            idx: idx,
            item: item,
            isMismatched: isMismatched,
            isArabic: isArabic,
            l: l,
            tariffs: tariffs,
            currencies: currencies,
            selectedCurrencyId: selectedCurrencyId,
            selectedCountryOfOrigin: selectedCountryOfOrigin,
            activeCurrency: activeCurrency,
            cachedCountryItems: cachedCountryItems,
            cachedUomItems: cachedUomItems,
            totalItemsCount: items.length,
            ref: ref,
            onItemUpdated: onItemUpdated,
            onItemCloned: onItemCloned,
            onItemRemoved: onItemRemoved,
          );
        }),
      ],
    );
  }
}
