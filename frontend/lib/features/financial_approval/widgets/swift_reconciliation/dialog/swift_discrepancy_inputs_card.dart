import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../../core/localization/app_localizations.dart';
import '../../../../../core/theme/app_theme.dart';
import 'package:frontend/core/widgets/widgets.dart';
import '../../../../currencies/providers/currencies_provider.dart';

class SwiftDiscrepancyInputsCard extends StatelessWidget {
  final DateTime? receiptDate;
  final ValueChanged<DateTime?> onReceiptDateChanged;
  final TextEditingController swiftRefController;
  final TextEditingController transferredAmountController;
  final String? selectedCurrency;
  final ValueChanged<String?> onCurrencyChanged;
  final String? fxRateNotice;
  final ValueChanged<String>? onTransferredAmountChanged;

  const SwiftDiscrepancyInputsCard({
    super.key,
    required this.receiptDate,
    required this.onReceiptDateChanged,
    required this.swiftRefController,
    required this.transferredAmountController,
    required this.selectedCurrency,
    required this.onCurrencyChanged,
    required this.fxRateNotice,
    this.onTransferredAmountChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: AppDatePickerField(
                key: const Key('swiftReceiptDateField'),
                label: l10n.swiftReceiptDateLabel,
                value: receiptDate,
                firstDate: DateTime(2020),
                lastDate: DateTime(2030),
                isRequired: true,
                validator: (v) =>
                    (receiptDate == null && v == null) ? l10n.requiredField : null,
                onChanged: onReceiptDateChanged,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: TextFormField(
                controller: swiftRefController,
                textDirection: TextDirection.ltr,
                decoration: InputDecoration(
                  labelText: '${l10n.swiftColSwiftRef} *',
                  border: const OutlineInputBorder(),
                  prefixIcon: const Icon(Icons.tag, color: AppTheme.cobalt),
                  suffixIcon: IconButton(
                    icon: const Icon(Icons.copy_rounded, size: 18),
                    tooltip: l10n.swiftCopyFieldTooltip,
                    onPressed: () => CopyHelper.copy(
                      context,
                      swiftRefController.text,
                    ),
                  ),
                ),
                validator: (v) =>
                    (v == null || v.trim().isEmpty) ? l10n.swiftEnterSwiftRefError : null,
              ),
            ),
          ],
        ),
        const SizedBox(height: 14),
        Row(
          children: [
            Expanded(
              flex: 2,
              child: TextFormField(
                controller: transferredAmountController,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: '${l10n.swiftTransferredAmountLabel} *',
                  border: const OutlineInputBorder(),
                  prefixIcon: const Icon(Icons.attach_money, color: AppTheme.emerald),
                  suffixIcon: IconButton(
                    icon: const Icon(Icons.copy_rounded, size: 18),
                    tooltip: l10n.swiftCopyFieldTooltip,
                    onPressed: () => CopyHelper.copy(
                      context,
                      transferredAmountController.text,
                    ),
                  ),
                ),
                onChanged: onTransferredAmountChanged,
                validator: (v) {
                  if (v == null || v.trim().isEmpty) {
                    return l10n.swiftEnterAmountError;
                  }
                  final num = double.tryParse(v.trim());
                  if (num == null || num <= 0) {
                    return l10n.swiftAmountGreaterThanZeroError;
                  }
                  return null;
                },
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              flex: 1,
              child: Consumer(
                builder: (context, ref, _) {
                  final currs = ref.watch(currenciesProvider).valueOrNull ?? [];
                  final items = currs
                      .map((c) => SearchableDropdownItem<String>(
                            value: c.currencyCode,
                            label: '${c.currencyCode} (${c.currencyName})',
                            searchValue: '${c.currencyCode} ${c.currencyName}',
                          ))
                      .toList();
                  if (selectedCurrency != null &&
                      selectedCurrency!.isNotEmpty &&
                      !items.any((i) => i.value == selectedCurrency)) {
                    items.insert(
                      0,
                      SearchableDropdownItem<String>(
                        value: selectedCurrency!,
                        label: selectedCurrency!,
                      ),
                    );
                  }
                  return SearchableDropdownField<String>(
                    value: selectedCurrency,
                    labelText: '${l10n.swiftCurrencyLabel} *',
                    isRequired: true,
                    items: items,
                    validator: (v) =>
                        (v == null || v.trim().isEmpty) ? l10n.swiftCurrencyRequiredError : null,
                    onChanged: onCurrencyChanged,
                  );
                },
              ),
            ),
          ],
        ),
        if (fxRateNotice != null && fxRateNotice!.isNotEmpty) ...[
          const SizedBox(height: 8),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
            decoration: BoxDecoration(
              color: AppTheme.cobaltLight,
              borderRadius: BorderRadius.circular(6),
              border: Border.all(color: AppTheme.cobaltBorder),
            ),
            child: Row(
              children: [
                const Icon(Icons.info_outline, size: 16, color: AppTheme.wcagCobalt),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    fxRateNotice!,
                    style: const TextStyle(
                      fontSize: 11,
                      color: AppTheme.wcagCobalt,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}
