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
  final String? noticeEn;

  const PoExchangeRateResolution({
    required this.rateText,
    required this.hasRate,
    this.currencyCode,
    this.dateStr,
    this.noticeAr,
    this.noticeEn,
  });

  /// Returns the localized rate notice without leaking Arabic into English mode.
  String? localizedNotice(bool isAr) {
    if (isAr) {
      final ar = noticeAr?.trim();
      return (ar != null && ar.isNotEmpty) ? ar : null;
    }
    final en = noticeEn?.trim();
    return (en != null && en.isNotEmpty) ? en : null;
  }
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
      final noticeEn = effectiveDate.isNotEmpty
          ? 'Commercial bank rate effective $effectiveDate: 1 $code = ${rateVal.toStringAsFixed(4)} EGP'
          : 'Commercial bank rate recorded: 1 $code = ${rateVal.toStringAsFixed(4)} EGP';
      return PoExchangeRateResolution(
        rateText: rateVal.toString(),
        hasRate: true,
        currencyCode: code,
        dateStr: effectiveDate.isNotEmpty ? effectiveDate : null,
        noticeAr: noticeAr,
        noticeEn: noticeEn,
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
    bool isAr = false,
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
      final localized = fetched.localizedNote(isAr).trim();
      return PoExchangeRateResolution(
        rateText: fetched.rate.toString(),
        hasRate: true,
        currencyCode: fetched.currencyCode,
        dateStr: fetched.effectiveDate.isNotEmpty ? fetched.effectiveDate : null,
        noticeAr: isAr && localized.isNotEmpty ? localized : null,
        noticeEn: !isAr && localized.isNotEmpty ? localized : fetched.noteEn,
      );
    }
    return syncRes;
  }
}
