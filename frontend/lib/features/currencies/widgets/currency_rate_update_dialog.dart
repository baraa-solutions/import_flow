import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/currency_model.dart';
import '../providers/currencies_provider.dart';

/// Modal dialog for updating or recording a new commercial/customs exchange rate.
class CurrencyRateUpdateDialog extends ConsumerStatefulWidget {
  final int? preSelectedCurrencyId;

  const CurrencyRateUpdateDialog({
    super.key,
    this.preSelectedCurrencyId,
  });

  /// Static helper to display the update dialog.
  static Future<void> show(
    BuildContext context, {
    int? preSelectedCurrencyId,
  }) {
    return showDialog(
      context: context,
      builder: (ctx) => CurrencyRateUpdateDialog(
        preSelectedCurrencyId: preSelectedCurrencyId,
      ),
    );
  }

  @override
  ConsumerState<CurrencyRateUpdateDialog> createState() =>
      _CurrencyRateUpdateDialogState();
}

class _CurrencyRateUpdateDialogState
    extends ConsumerState<CurrencyRateUpdateDialog> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _commCtrl;
  late final TextEditingController _custCtrl;
  int? _selectedCurrencyId;
  DateTime _selectedDate = DateTime.now();
  bool _isSubmitting = false;
  bool _lockCustomsToSell = true;

  @override
  void initState() {
    super.initState();
    _commCtrl = TextEditingController();
    _custCtrl = TextEditingController();
    _selectedCurrencyId = widget.preSelectedCurrencyId;
  }

  @override
  void dispose() {
    _commCtrl.dispose();
    _custCtrl.dispose();
    super.dispose();
  }

  void _syncCustomsToSellIfLocked() {
    if (_lockCustomsToSell) {
      _custCtrl.text = _commCtrl.text;
    }
  }

  Future<void> _handleSubmit(List<CurrencyModel> nonBaseCurrencies) async {
    final l10n = context.l10n;
    if (!_formKey.currentState!.validate()) return;
    if (_selectedCurrencyId == null) return;

    setState(() => _isSubmitting = true);
    try {
      final sellRateVal = double.parse(_commCtrl.text.trim());
      final customsRateVal = _lockCustomsToSell
          ? sellRateVal
          : double.parse(_custCtrl.text.trim());
      final rateModel = ExchangeRateModel(
        currencyId: _selectedCurrencyId!,
        commercialRate: sellRateVal,
        customsRate: customsRateVal,
        effectiveDate: _selectedDate.toIso8601String().split('T').first,
      );

      bool ok = false;
      try {
        ok = await ref.read(currenciesProvider.notifier).addExchangeRate(rateModel);
      } on DioException catch (dioErr) {
        if (!mounted) return;
        final errCode = ApiErrorText.code(dioErr);
        if (errCode == ApiErrorCode.currencyRateExists) {
          if (mounted) setState(() => _isSubmitting = false);
          final confirmReplace = await showDialog<bool>(
            context: context,
            builder: (c) => SelectionArea(
              child: AlertDialog(
                title: Text(l10n.warning),
                content: Text(ApiErrorText.of(l10n, dioErr)),
                actions: [
                  AppButton(
                    label: l10n.cancel,
                    variant: AppButtonVariant.secondary,
                    size: AppButtonSize.small,
                    onPressed: () => Navigator.pop(c, false),
                  ),
                  AppButton(
                    label: l10n.confirm,
                    variant: AppButtonVariant.primary,
                    size: AppButtonSize.small,
                    onPressed: () => Navigator.pop(c, true),
                  ),
                ],
              ),
            ),
          );
          if (confirmReplace == true && mounted) {
            setState(() => _isSubmitting = true);
            final effectiveDateStr = _selectedDate.toIso8601String().split('T').first;
            var matchingCurr = nonBaseCurrencies.where((c) => c.currencyId == _selectedCurrencyId).firstOrNull;
            var existingActiveRate = matchingCurr?.exchangeRates
                ?.where((r) => r.isActive && r.effectiveDate == effectiveDateStr)
                .firstOrNull;
            if (_selectedCurrencyId != null && existingActiveRate == null) {
              final detailed = await ref
                  .read(currenciesProvider.notifier)
                  .fetchCurrencyHistory(_selectedCurrencyId!);
              if (!mounted) return;
              if (detailed != null) {
                matchingCurr = detailed;
                existingActiveRate = matchingCurr.exchangeRates
                    ?.where((r) => r.isActive && r.effectiveDate == effectiveDateStr)
                    .firstOrNull;
              }
            }
            final replaceModel = ExchangeRateModel(
              rateId: existingActiveRate?.rateId,
              currencyId: rateModel.currencyId,
              commercialRate: rateModel.commercialRate,
              customsRate: rateModel.customsRate,
              effectiveDate: rateModel.effectiveDate,
              version: existingActiveRate?.version ?? 1,
            );
            try {
              ok = await ref
                  .read(currenciesProvider.notifier)
                  .addExchangeRate(replaceModel, replace: true);
            } on DioException catch (replaceErr) {
              if (!mounted) return;
              if (ConcurrencyConflictDialog.isVersionConflict(replaceErr)) {
                setState(() => _isSubmitting = false);
                final res = await ConcurrencyConflictDialog.showFromError(
                  context,
                  replaceErr,
                  fallbackEntityName: 'exchange_rates',
                  fallbackRecordId: existingActiveRate?.rateId ?? _selectedCurrencyId ?? '',
                  fallbackSubmittedVersion: existingActiveRate?.version ?? 1,
                );
                if (res == ConcurrencyResolution.discardAndReload && mounted) {
                  await ref.read(currenciesProvider.notifier).fetchCurrencies();
                  if (mounted) Navigator.pop(context);
                }
                return;
              }
              ScaffoldMessenger.of(context).showSnackBar(
                AppTheme.snackBar(context, ApiErrorText.of(l10n, replaceErr),
                    severity: AppSeverity.danger),
              );
            }
          }
        } else if (ConcurrencyConflictDialog.isVersionConflict(dioErr)) {
          if (mounted) setState(() => _isSubmitting = false);
          final res = await ConcurrencyConflictDialog.showFromError(
            context,
            dioErr,
            fallbackEntityName: 'exchange_rates',
            fallbackRecordId: _selectedCurrencyId ?? '',
          );
          if (res == ConcurrencyResolution.discardAndReload && mounted) {
            await ref.read(currenciesProvider.notifier).fetchCurrencies();
            if (mounted) Navigator.pop(context);
          }
          return;
        } else {
          ScaffoldMessenger.of(context).showSnackBar(
            AppTheme.snackBar(context, ApiErrorText.of(l10n, dioErr),
                severity: AppSeverity.danger),
          );
        }
      }

      if (ok && mounted) {
        Navigator.pop(context);
      }
    } finally {
      if (mounted) {
        setState(() => _isSubmitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final nonBaseCurrencies = ref
            .watch(currenciesProvider)
            .valueOrNull
            ?.where((c) => !c.isBaseCurrency)
            .toList() ??
        [];

    if (nonBaseCurrencies.isEmpty) {
      return AlertDialog(
        title: Text(l10n.updateExchangeRatesDialogTitle),
        content: Text(l10n.noCurrenciesFound),
        actions: [
          AppButton(
            label: l10n.cancel,
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.small,
            onPressed: () => Navigator.pop(context),
          ),
        ],
      );
    }

    _selectedCurrencyId ??= nonBaseCurrencies.first.currencyId;

    return SelectionArea(
      child: AlertDialog(
        title: Text(l10n.updateExchangeRatesDialogTitle),
      // The whole dialog is already wrapped in a SelectionArea above.
      content: SizedBox(
          width: 450,
          child: Form(
            key: _formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                SearchableDropdownField<int?>(
                  value: _selectedCurrencyId,
                  labelText: l10n.selectForeignCurrencyLabel,
                  searchHintText: l10n.searchCurrenciesHint,
                  items: nonBaseCurrencies
                      .map((c) => SearchableDropdownItem<int?>(
                            value: c.currencyId,
                            label:
                                '${c.currencyCode} — ${c.currencyName} (${c.currencySymbol})',
                            searchValue: '${c.currencyCode} ${c.currencyName}',
                          ))
                      .toList(),
                  onChanged: (v) {
                    if (v != null) {
                      setState(() => _selectedCurrencyId = v);
                    }
                  },
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _commCtrl,
                  keyboardType:
                      const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(
                    labelText: l10n.sellRateInputLabel,
                    hintText: l10n.rateInputHint,
                    suffixIcon: IconButton(
                      icon: const Icon(Icons.copy, size: 16),
                      tooltip: l10n.currencyCopyFieldTooltip,
                      onPressed: () => CopyHelper.copy(context, _commCtrl.text),
                    ),
                  ),
                  onChanged: (_) => _syncCustomsToSellIfLocked(),
                  validator: (v) {
                    final n = double.tryParse(v ?? '');
                    if (n == null || n <= 0) return l10n.enterValidRateError;
                    return null;
                  },
                ),
                const SizedBox(height: 8),
                CheckboxListTile(
                  value: _lockCustomsToSell,
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  controlAffinity: ListTileControlAffinity.leading,
                  title: Text(
                    l10n.lockCustomsToSellRateLabel,
                    style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
                  ),
                  onChanged: (val) {
                    setState(() {
                      _lockCustomsToSell = val ?? true;
                      if (_lockCustomsToSell) {
                        _custCtrl.text = _commCtrl.text;
                      }
                    });
                  },
                ),
                const SizedBox(height: 6),
                TextFormField(
                  controller: _custCtrl,
                  readOnly: _lockCustomsToSell,
                  keyboardType:
                      const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(
                    labelText: l10n.customsRateInputLabel,
                    hintText: l10n.rateInputHint,
                    filled: _lockCustomsToSell,
                    suffixIcon: IconButton(
                      icon: const Icon(Icons.copy, size: 16),
                      tooltip: l10n.currencyCopyFieldTooltip,
                      onPressed: () => CopyHelper.copy(context, _custCtrl.text),
                    ),
                  ),
                  validator: (v) {
                    final valueText = _lockCustomsToSell ? _commCtrl.text : (v ?? '');
                    final n = double.tryParse(valueText);
                    if (n == null || n <= 0) return l10n.enterValidRateError;
                    return null;
                  },
                ),
                const SizedBox(height: 12),
                AppDatePickerField(
                  value: _selectedDate,
                  label: l10n.effectiveDateLabel(
                      _selectedDate.toIso8601String().split('T').first),
                  onChanged: (picked) {
                    if (picked != null) {
                      setState(() => _selectedDate = picked);
                    }
                  },
                ),
              ],
            ),
          ),
        ),
      actions: [
        AppButton(
          label: l10n.cancel,
          variant: AppButtonVariant.secondary,
          size: AppButtonSize.small,
          onPressed: _isSubmitting ? null : () => Navigator.pop(context),
        ),
        AppButton(
          label: l10n.saveRateSubmitBtn,
          variant: AppButtonVariant.success,
          size: AppButtonSize.small,
          isLoading: _isSubmitting,
          onPressed: () => _handleSubmit(nonBaseCurrencies),
        ),
      ],
    ),
    );
  }
}
