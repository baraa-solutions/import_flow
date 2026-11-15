import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';

/// Claims and Insurance Section for Warehouse Inspection Dialog
class WarehouseInspectionClaimsPanel extends StatelessWidget {
  final bool isDark;
  final bool insuranceClaimFiled;
  final bool supplierClaimFiled;
  final bool quarantineAssigned;
  final TextEditingController insuranceRefCtrl;
  final TextEditingController supplierRefCtrl;
  final TextEditingController claimAmountCtrl;
  final String claimCurrency;
  final List<String> currencyCodes;
  final ValueChanged<bool> onInsuranceClaimChanged;
  final ValueChanged<bool> onSupplierClaimChanged;
  final ValueChanged<bool> onQuarantineChanged;
  final ValueChanged<String> onCurrencyChanged;

  const WarehouseInspectionClaimsPanel({
    super.key,
    required this.isDark,
    required this.insuranceClaimFiled,
    required this.supplierClaimFiled,
    required this.quarantineAssigned,
    required this.insuranceRefCtrl,
    required this.supplierRefCtrl,
    required this.claimAmountCtrl,
    required this.claimCurrency,
    required this.currencyCodes,
    required this.onInsuranceClaimChanged,
    required this.onSupplierClaimChanged,
    required this.onQuarantineChanged,
    required this.onCurrencyChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final codes = {...currencyCodes, if (claimCurrency.isNotEmpty) claimCurrency}.toList();

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkElevatedSurface : AppTheme.orange.withValues(alpha: 0.06),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.orange.withValues(alpha: 0.5)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.shield_outlined, size: 18, color: AppTheme.orange),
              const SizedBox(width: 6),
              Text(
                l10n.wrInspClaimsHeader,
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: AppTheme.orange),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: Material(
                  type: MaterialType.transparency,
                  child: CheckboxListTile(
                    title: Text(l10n.wrInspInsuranceClaim, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                    value: insuranceClaimFiled,
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    onChanged: (v) => onInsuranceClaimChanged(v ?? false),
                  ),
                ),
              ),
              Expanded(
                child: Material(
                  type: MaterialType.transparency,
                  child: CheckboxListTile(
                    title: Text(l10n.wrInspSupplierCredit, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                    value: supplierClaimFiled,
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    onChanged: (v) => onSupplierClaimChanged(v ?? false),
                  ),
                ),
              ),
              Expanded(
                child: Material(
                  type: MaterialType.transparency,
                  child: SwitchListTile(
                    title: Text(l10n.wrInspQuarantine, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                    value: quarantineAssigned,
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    onChanged: onQuarantineChanged,
                  ),
                ),
              ),
            ],
          ),
          if (insuranceClaimFiled || supplierClaimFiled) ...[
            const SizedBox(height: 8),
            Row(
              children: [
                if (insuranceClaimFiled) ...[
                  Expanded(
                    child: TextFormField(
                      controller: insuranceRefCtrl,
                      decoration: InputDecoration(
                        labelText: l10n.wrInspInsuranceRef,
                        prefixIcon: const Icon(Icons.tag, size: 16),
                        border: const OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                ],
                if (supplierClaimFiled) ...[
                  Expanded(
                    child: TextFormField(
                      controller: supplierRefCtrl,
                      decoration: InputDecoration(
                        labelText: l10n.wrInspSupplierRef,
                        prefixIcon: const Icon(Icons.receipt_long, size: 16),
                        border: const OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                ],
                Expanded(
                  child: Row(
                    children: [
                      Expanded(
                        flex: 3,
                        child: TextFormField(
                          controller: claimAmountCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: InputDecoration(
                            labelText: l10n.wrInspClaimAmount,
                            prefixIcon: const Icon(Icons.attach_money, size: 16),
                            border: const OutlineInputBorder(),
                            isDense: true,
                          ),
                          validator: (v) {
                            final t = (v ?? '').trim();
                            if (t.isEmpty) return null;
                            final n = double.tryParse(t);
                            return (n == null || n < 0) ? l10n.wrQtyInvalid : null;
                          },
                        ),
                      ),
                      const SizedBox(width: 6),
                      Expanded(
                        flex: 2,
                        child: SearchableDropdownField<String>(
                          key: const Key('inspectionClaimCurrencyField'),
                          value: claimCurrency,
                          labelText: l10n.wrInspClaimCurrency,
                          searchHintText: l10n.wrInspCurrencySearch,
                          items: codes.map((c) => SearchableDropdownItem(value: c, label: c)).toList(),
                          onChanged: (v) {
                            if (v != null) onCurrencyChanged(v);
                          },
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}
