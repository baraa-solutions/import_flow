import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/localization/locale_provider.dart';
import '../../../currencies/providers/currencies_provider.dart';

/// Converts a dynamic value to a double with an optional fallback.
double numToDouble(dynamic val, [double fallback = 0.0]) {
  if (val == null) return fallback;
  if (val is num) return val.toDouble();
  if (val is String) return double.tryParse(val) ?? fallback;
  return fallback;
}

/// Immutable result of resolving the customs exchange rate for the calculator.
class DutyCalcFxResult {
  final double? rate;
  final String? notice;
  final bool isWarning;
  final bool failed;

  const DutyCalcFxResult({
    this.rate,
    this.notice,
    this.isWarning = false,
    this.failed = false,
  });
}

/// Resolves customs exchange rates and builds pure single-locale status notices.
class DutyCalcFxHelper {
  static String formatIsoDate(DateTime date) {
    final month = date.month.toString().padLeft(2, '0');
    final day = date.day.toString().padLeft(2, '0');
    return '${date.year}-$month-$day';
  }

  static Future<DutyCalcFxResult> fetchCustomsRate({
    required WidgetRef ref,
    required String currencyCode,
    required DateTime declarationDate,
  }) async {
    final isAr = ref.read(localeProvider).languageCode == 'ar';
    if (currencyCode == 'EGP') {
      return DutyCalcFxResult(
        rate: 1.0,
        notice: isAr
            ? 'العملة الأساسية: 1.0000 ج.م'
            : 'Base currency: 1.0000 EGP',
      );
    }

    try {
      final res =
          await ref.read(currenciesProvider.notifier).fetchHistoricalRate(
                currencyCode: currencyCode,
                asOfDate: declarationDate,
                rateType: 'customs',
              );
      if (res != null && res.rate > 0) {
        final note = res.localizedNote(isAr);
        return DutyCalcFxResult(
          rate: res.rate,
          notice: note.isNotEmpty ? note : null,
        );
      }
      final dateStr = formatIsoDate(declarationDate);
      return DutyCalcFxResult(
        notice: isAr
            ? 'لا يوجد سعر جمركي معلن للعملة $currencyCode في تاريخ $dateStr'
            : 'No official customs rate for $currencyCode on $dateStr',
        isWarning: true,
      );
    } catch (_) {
      return const DutyCalcFxResult(failed: true);
    }
  }
}
