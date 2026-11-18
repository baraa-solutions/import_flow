import 'package:flutter/material.dart';

import '../../../../../core/localization/app_localizations.dart';
import '../../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../models/cbm_calculator_model.dart';

/// Dimension inputs cell containing unit, quantity, dimensions, stacking, and weight fields.
class CbmRowDimensionInputsCell extends StatelessWidget {
  final int index;
  final int? activeSessionId;
  final CBMItemModel item;
  final String shipmentMode;
  final void Function(CBMItemModel updatedItem) onItemUpdated;

  const CbmRowDimensionInputsCell({
    super.key,
    required this.index,
    required this.activeSessionId,
    required this.item,
    required this.shipmentMode,
    required this.onItemUpdated,
  });

  void _update({
    String? unit,
    int? quantity,
    double? length,
    double? width,
    double? height,
    bool? isStackable,
    double? grossWeightPerUnitKg,
    double? netWeightPerUnitKg,
  }) {
    onItemUpdated(
      CBMItemModel(
        itemId: item.itemId,
        calcId: item.calcId,
        packageType: item.packageType,
        quantity: quantity ?? item.quantity,
        length: length ?? item.length,
        width: width ?? item.width,
        height: height ?? item.height,
        unit: unit ?? item.unit,
        grossWeightPerUnitKg: grossWeightPerUnitKg ?? item.grossWeightPerUnitKg,
        netWeightPerUnitKg: netWeightPerUnitKg ?? item.netWeightPerUnitKg,
        isStackable: isStackable ?? item.isStackable,
      ),
    );
  }

  Widget _buildField(String suffix, String val, String lbl, double w, ValueChanged<String> onChange) {
    return SizedBox(
      width: w,
      child: TextFormField(
        key: ValueKey('cbm_${suffix}_${index}_$activeSessionId'),
        initialValue: val,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        decoration: InputDecoration(labelText: lbl, isDense: true, border: const OutlineInputBorder()),
        onChanged: onChange,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        SizedBox(
          width: 95,
          child: SearchableDropdownField<String>(
            key: ValueKey('cbm_unit_${index}_$activeSessionId'),
            value: item.unit,
            labelText: l.unitCol,
            searchHintText: l.unitCol,
            items: const [
              SearchableDropdownItem<String>(value: 'mm', label: 'mm'),
              SearchableDropdownItem<String>(value: 'cm', label: 'cm'),
              SearchableDropdownItem<String>(value: 'm', label: 'm'),
            ],
            onChanged: (u) => u != null ? _update(unit: u) : null,
          ),
        ),
        const SizedBox(width: 8),
        _buildField('qty', '${item.quantity}', l.qtyCol, 80, (v) => _update(quantity: int.tryParse(v) ?? 1)),
        const SizedBox(width: 8),
        _buildField('len', '${item.length}', '${l.lengthCol} (${item.unit})', 100, (v) => _update(length: double.tryParse(v) ?? 0.0)),
        const SizedBox(width: 8),
        _buildField('wid', '${item.width}', '${l.widthCol} (${item.unit})', 100, (v) => _update(width: double.tryParse(v) ?? 0.0)),
        const SizedBox(width: 8),
        _buildField('hei', '${item.height}', '${l.heightCol} (${item.unit})', 100, (v) => _update(height: double.tryParse(v) ?? 0.0)),
        const SizedBox(width: 8),
        SizedBox(
          width: 145,
          child: SearchableDropdownField<bool>(
            key: ValueKey('cbm_stack_${index}_$activeSessionId'),
            value: item.isStackable,
            labelText: l.stackingCol,
            searchHintText: l.stackingCol,
            items: [
              SearchableDropdownItem<bool>(value: true, label: l.stackableOption),
              SearchableDropdownItem<bool>(value: false, label: l.nonStackableOption),
            ],
            onChanged: (st) => st != null ? _update(isStackable: st) : null,
          ),
        ),
        const SizedBox(width: 8),
        _buildField('net_wt', '${item.netWeightPerUnitKg}', l.netWeightCol, 110, (v) => _update(netWeightPerUnitKg: double.tryParse(v) ?? 0.0)),
        const SizedBox(width: 8),
        _buildField('gross_wt', '${item.grossWeightPerUnitKg}', l.grossWeightCol, 110, (v) => _update(grossWeightPerUnitKg: double.tryParse(v) ?? 0.0)),
      ],
    );
  }
}
