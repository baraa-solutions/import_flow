import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import 'package:frontend/core/widgets/widgets.dart';
import 'settlement_form_payload_helper.dart';
import 'settlement_ui.dart';

class SettlementFormItemSection extends StatelessWidget {
  final bool compact;
  final TextEditingController itemCodeCtrl;
  final TextEditingController itemNameCtrl;
  final TextEditingController qtyCtrl;
  final TextEditingController fobUnitCtrl;
  final TextEditingController weightCtrl;
  final TextEditingController cbmCtrl;

  const SettlementFormItemSection({
    super.key,
    required this.compact,
    required this.itemCodeCtrl,
    required this.itemNameCtrl,
    required this.qtyCtrl,
    required this.fobUnitCtrl,
    required this.weightCtrl,
    required this.cbmCtrl,
  });

  InputDecoration _decoration(BuildContext context, String label, TextEditingController controller) {
    return InputDecoration(
      labelText: label,
      border: const OutlineInputBorder(),
      suffixIcon: IconButton(
        icon: const Icon(Icons.copy_rounded, size: 16, color: AppTheme.cobalt),
        tooltip: context.l10n.financialSettlementCopyFieldTooltip,
        onPressed: () => CopyHelper.copy(
          context,
          controller.text,
          customMessage: context.l10n.financialSettlementCopyFieldTooltip,
        ),
      ),
    );
  }

  String? _required(BuildContext context, String? v) =>
      (v == null || v.trim().isEmpty) ? context.l10n.settlementFieldRequired : null;

  String? _positive(BuildContext context, String? v) {
    final n = parseSettlementNumber(v);
    return (n == null || n <= 0) ? context.l10n.settlementPositiveNumberRequired : null;
  }

  String? _optionalNonNegative(BuildContext context, String? v) {
    if (v == null || v.trim().isEmpty) return null;
    final n = parseSettlementNumber(v);
    return (n == null || n < 0) ? context.l10n.settlementNonNegativeNumberRequired : null;
  }

  Widget _row(List<Widget> children, {List<int>? flex}) {
    if (compact) {
      return Column(
        children: [
          for (var i = 0; i < children.length; i++) ...[
            if (i > 0) const SizedBox(height: 8),
            children[i],
          ],
        ],
      );
    }
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (var i = 0; i < children.length; i++) ...[
          if (i > 0) const SizedBox(width: 8),
          Expanded(flex: flex != null ? flex[i] : 1, child: children[i]),
        ],
      ],
    );
  }

  Widget _text(BuildContext context, String label, TextEditingController c,
      {String? Function(String?)? validator, bool numeric = false, Key? key}) {
    return TextFormField(
      key: key,
      controller: c,
      validator: validator,
      keyboardType: numeric ? const TextInputType.numberWithOptions(decimal: true) : null,
      decoration: _decoration(context, label, c),
      autovalidateMode: AutovalidateMode.onUserInteraction,
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SizedBox(height: 16),
        SettlementSectionHeader(
          title: l10n.financialSettlementItemSectionHeader,
          color: AppTheme.emerald,
        ),
        const SizedBox(height: 8),
        _row([
          _text(context, l10n.financialSettlementItemCodeLabel, itemCodeCtrl,
              validator: (v) => _required(context, v)),
          _text(context, l10n.financialSettlementItemNameLabel, itemNameCtrl,
              validator: (v) => _required(context, v)),
        ], flex: const [1, 2]),
        const SizedBox(height: 8),
        _row([
          _text(context, l10n.financialSettlementQtyReceivedLabel, qtyCtrl,
              validator: (v) => _positive(context, v), numeric: true, key: const Key('settlementQtyField')),
          _text(context, l10n.financialSettlementFobUnitPriceLabel, fobUnitCtrl,
              validator: (v) => _positive(context, v), numeric: true, key: const Key('settlementFobUnitField')),
        ]),
        const SizedBox(height: 8),
        _row([
          _text(context, l10n.settlementGrossWeightLabel, weightCtrl,
              validator: (v) => _optionalNonNegative(context, v), numeric: true, key: const Key('settlementWeightField')),
          _text(context, l10n.settlementCbmLabel, cbmCtrl,
              validator: (v) => _optionalNonNegative(context, v), numeric: true, key: const Key('settlementCbmField')),
        ]),
      ],
    );
  }
}
