import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../currencies/models/currency_model.dart';
import '../../../currencies/providers/currencies_provider.dart';
import '../../utils/po_fx_rate.dart';

/// Resolved exchange rate info for the PO form.
class PoExchangeRateResolution {
  final String rateText;
  final bool hasRate;
  final String? currencyCode;
  final String? dateStr;
  final String? noticeAr;

  const PoExchangeRateResolution({
    required this.rateText,
    required this.hasRate,
    this.currencyCode,
    this.dateStr,
    this.noticeAr,
  });
}

/// Helper to synchronously and asynchronously resolve exchange rates for Purchase Orders.
class PoFormRateResolver {
  static PoExchangeRateResolution resolveExchangeRate({
    required int? currencyId,
    required List<CurrencyModel> currencies,
    required DateTime orderDate,
  }) {
    if (currencyId == null) return const PoExchangeRateResolution(rateText: '', hasRate: false);
    final curr = currencies.where((c) => c.currencyId == currencyId).firstOrNull;
    if (curr == null) return const PoExchangeRateResolution(rateText: '', hasRate: false);
    if (curr.isBaseCurrency || curr.currencyCode == 'EGP') {
      return const PoExchangeRateResolution(rateText: '1.0', hasRate: true);
    }
    final foundEntry = PoFxRateHelper.pickCommercialRateEntry(curr.exchangeRates, orderDate);
    if (foundEntry != null && foundEntry.commercialRate > 0) {
      final code = curr.currencyCode.trim().toUpperCase();
      final rateVal = foundEntry.commercialRate;
      final effectiveDate = foundEntry.effectiveDate.trim();
      final noticeAr = effectiveDate.isNotEmpty
          ? 'السعر التجاري بالبنك المعلن بتاريخ $effectiveDate: 1 $code = ${rateVal.toStringAsFixed(4)} ج.م'
          : 'السعر التجاري المسجل: 1 $code = ${rateVal.toStringAsFixed(4)} ج.م';
      return PoExchangeRateResolution(
        rateText: rateVal.toString(),
        hasRate: true,
        currencyCode: code,
        dateStr: effectiveDate.isNotEmpty ? effectiveDate : null,
        noticeAr: noticeAr,
      );
    }
    final dateStr = '${orderDate.year.toString().padLeft(4, '0')}-${orderDate.month.toString().padLeft(2, '0')}-${orderDate.day.toString().padLeft(2, '0')}';
    return PoExchangeRateResolution(rateText: '', hasRate: false, currencyCode: curr.currencyCode, dateStr: dateStr);
  }

  static Future<PoExchangeRateResolution> resolveExchangeRateAsync({
    required WidgetRef ref,
    required int? currencyId,
    required List<CurrencyModel> currencies,
    required DateTime orderDate,
  }) async {
    final syncRes = resolveExchangeRate(
      currencyId: currencyId,
      currencies: currencies,
      orderDate: orderDate,
    );
    if (syncRes.hasRate || currencyId == null) return syncRes;
    final curr = currencies.where((c) => c.currencyId == currencyId).firstOrNull;
    if (curr == null || curr.isBaseCurrency || curr.currencyCode == 'EGP') return syncRes;

    final fetched = await ref.read(currenciesProvider.notifier).fetchHistoricalRate(
      currencyCode: curr.currencyCode,
      asOfDate: orderDate,
      rateType: 'commercial',
    );
    if (fetched != null && fetched.rate > 0) {
      return PoExchangeRateResolution(
        rateText: fetched.rate.toString(),
        hasRate: true,
        noticeAr: fetched.noteAr,
      );
    }
    return syncRes;
  }
}
