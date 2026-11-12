import 'package:flutter/material.dart';

import '../../../../../core/localization/app_localizations.dart';
import '../../../../../core/theme/app_theme.dart';
import '../../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../../customs_tariff/models/customs_tariff_model.dart';
import '../../../models/purchase_order_model.dart';
import '../../../utils/po_row_list.dart';
import '../../po_form_dialog.dart';
import 'components/packing_item_header_bar.dart';
import 'components/packing_item_inputs_section.dart';

/// Single editable packing list item card.
class PackingItemCard extends StatelessWidget {
  final POFormDialogState dialog;
  final int idx;
  final PackingListItemModel p;
  final bool isMismatched;
  final List<CustomsTariffModel> tariffs;
  final List<SearchableDropdownItem<String>> cachedPackageTypeItems;
  final bool isArabic;
  final AppLocalizations l;

  const PackingItemCard({
    super.key,
    required this.dialog,
    required this.idx,
    required this.p,
    required this.isMismatched,
    required this.tariffs,
    required this.cachedPackageTypeItems,
    required this.isArabic,
    required this.l,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      key: ValueKey('po_pkg_card_${PoRowList.keyOf(p)}'),
      color: isMismatched ? AppTheme.crimsonLight.withValues(alpha: 0.4) : AppTheme.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(8),
        side: BorderSide(
          color: isMismatched ? AppTheme.crimson : AppTheme.cobaltBorder,
          width: isMismatched ? 1.5 : 1.0,
        ),
      ),
      margin: const EdgeInsetsDirectional.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsetsDirectional.all(10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            PackingItemHeaderBar(
              dialog: dialog,
              idx: idx,
              p: p,
              isMismatched: isMismatched,
              tariffs: tariffs,
              isArabic: isArabic,
              l: l,
            ),
            const SizedBox(height: 8),
            PackingItemInputsSection(
              dialog: dialog,
              idx: idx,
              p: p,
              cachedPackageTypeItems: cachedPackageTypeItems,
              isArabic: isArabic,
              l: l,
            ),
          ],
        ),
      ),
    );
  }
}
