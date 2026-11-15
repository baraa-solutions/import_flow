import 'package:flutter/material.dart';

import '../../../../../../core/localization/app_localizations.dart';
import '../../../../../../core/localization/domain_enum_labels.dart';
import '../../../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../../models/purchase_order_model.dart';
import '../../../../utils/po_row_list.dart';
import '../../../po_decimal_field.dart';
import '../../../po_form_dialog.dart';
import '../packing_item_metrics_pill.dart';

/// Inputs section for dimensions, weights, packaging type, and live metrics (< 150 lines).
class PackingItemInputsSection extends StatelessWidget {
  final POFormDialogState dialog;
  final int idx;
  final PackingListItemModel p;
  final List<SearchableDropdownItem<String>> cachedPackageTypeItems;
  final bool isArabic;
  final AppLocalizations l;

  const PackingItemInputsSection({
    super.key,
    required this.dialog,
    required this.idx,
    required this.p,
    required this.cachedPackageTypeItems,
    required this.isArabic,
    required this.l,
  });

  Widget _decField({required String keyId, required double value, required String label, required ValueChanged<double> onChanged, double emptyVal = 0.0, int decimals = 2}) {
    return Expanded(
      flex: 2,
      child: PoDecimalField(
        key: ValueKey('po_pkg_${keyId}_${PoRowList.keyOf(p)}'),
        value: value, labelText: label, maxDecimals: decimals, emptyValue: emptyVal,
        onChanged: onChanged,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              flex: 3,
              child: SearchableDropdownField<String>(
                value: p.packageType, labelText: l.packageTypeFieldLabel, items: cachedPackageTypeItems,
                onChanged: (v) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(packageType: v ?? 'CT')),
              ),
            ),
            const SizedBox(width: 6),
            SizedBox(
              width: 90,
              child: SearchableDropdownField<String>(
                value: p.unit, labelText: l.unitFieldLabel,
                items: const [SearchableDropdownItem(value: 'cm', label: 'cm'), SearchableDropdownItem(value: 'mm', label: 'mm'), SearchableDropdownItem(value: 'm', label: 'm')],
                onChanged: (v) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(unit: v ?? 'cm')),
              ),
            ),
            const SizedBox(width: 6),
            _decField(keyId: 'qty_pcs', value: p.qtyPcs, label: l.qtyPcsFieldLabel, emptyVal: 1.0, onChanged: (q) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(qtyPcs: q))),
            const SizedBox(width: 6),
            _decField(keyId: 'qty_pkg', value: p.qtyPkg, label: l.qtyPkgFieldLabel, emptyVal: 1.0, onChanged: (q) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(qtyPkg: q))),
            const SizedBox(width: 6),
            _decField(keyId: 'len', value: p.lengthCm, label: l.lengthFieldLabel(p.unit), onChanged: (v) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(lengthCm: v))),
            const SizedBox(width: 6),
            _decField(keyId: 'width', value: p.widthCm, label: l.widthFieldLabel(p.unit), onChanged: (v) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(widthCm: v))),
            const SizedBox(width: 6),
            _decField(keyId: 'height', value: p.heightCm, label: l.heightFieldLabel(p.unit), onChanged: (v) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(heightCm: v))),
          ],
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(
              flex: 2,
              child: SearchableDropdownField<String>(
                value: p.weightUnit, labelText: l.weightUnitFieldLabel,
                items: [for (final c in PackingListItemModel.weightUnits) SearchableDropdownItem<String>(value: c, label: DomainEnums.label(l, DomainEnumType.measureUnit, c))],
                onChanged: (v) { if (v != null) dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(weightUnit: v)); },
              ),
            ),
            const SizedBox(width: 6),
            _decField(keyId: 'net_wt', value: p.netWeightUnitKg, label: l.netWeightFieldLabel(p.weightUnit), decimals: 16, onChanged: (v) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(netWeightUnitKg: v))),
            const SizedBox(width: 6),
            _decField(keyId: 'gross_wt', value: p.grossWeightUnitKg, label: l.grossWeightFieldLabel(p.weightUnit), decimals: 16, onChanged: (v) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(grossWeightUnitKg: v))),
            const SizedBox(width: 6),
            Expanded(
              flex: 3,
              child: SearchableDropdownField<bool>(
                value: p.isStackable, labelText: l.stackingInstructionsLabel,
                items: [SearchableDropdownItem(value: true, label: l.stackableOption), SearchableDropdownItem(value: false, label: l.nonStackableOption)],
                onChanged: (v) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(isStackable: v ?? true)),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(flex: 5, child: PackingItemMetricsPill(p: p, l: l, isArabic: isArabic)),
          ],
        ),
      ],
    );
  }
}
