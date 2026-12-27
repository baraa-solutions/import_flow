import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/api_constants.dart';
import '../models/currency_model.dart';
import '../../../core/network/api_client.dart';

/// Data class holding historical exchange rate lookup result with localized audit note.
class HistoricalExchangeRateResult {
  final String currencyCode;
  final String currencyName;
  final String rateType;
  final double rate;
  final String effectiveDate;
  final String asOfDate;
  final int? rateId;
  final String noteAr;
  final String? noteEn;

  const HistoricalExchangeRateResult({
    required this.currencyCode,
    required this.currencyName,
    required this.rateType,
    required this.rate,
    required this.effectiveDate,
    required this.asOfDate,
    this.rateId,
    required this.noteAr,
    this.noteEn,
  });

  /// Returns the localized audit note without leaking Arabic into English mode.
  String localizedNote(bool isAr) {
    if (isAr) return noteAr;
    final en = noteEn?.trim();
    if (en != null && en.isNotEmpty) return en;
    return '';
  }

  factory HistoricalExchangeRateResult.fromJson(Map<String, dynamic> json) {
    final parsedRate = (json['rate'] as num?)?.toDouble();
    if (parsedRate == null || parsedRate <= 0) {
      throw const FormatException(
        'Missing or invalid exchange rate in server response',
      );
    }
    return HistoricalExchangeRateResult(
      currencyCode: json['currency_code']?.toString() ?? '',
      currencyName: json['currency_name']?.toString() ?? '',
      rateType: json['rate_type']?.toString() ?? 'customs',
      rate: parsedRate,
      effectiveDate: json['effective_date']?.toString() ?? '',
      asOfDate: json['as_of_date']?.toString() ?? '',
      rateId: json['rate_id'] as int?,
      noteAr: json['note_ar']?.toString() ?? '',
      noteEn: json['note_en']?.toString(),
    );
  }
}

final currenciesProvider =
    StateNotifierProvider<CurrenciesNotifier, AsyncValue<List<CurrencyModel>>>((ref) {
  return CurrenciesNotifier(ref.read(dioProvider));
});

class CurrenciesNotifier extends StateNotifier<AsyncValue<List<CurrencyModel>>> {
  final Dio _dio;
  CancelToken? _cancelToken;

  CurrenciesNotifier(this._dio) : super(const AsyncValue.loading()) {
    fetchCurrencies();
  }

  @override
  void dispose() {
    _cancelToken?.cancel('CurrenciesNotifier disposed');
    super.dispose();
  }

  Future<void> fetchCurrencies({bool includeInactive = true, String? search}) async {
    _cancelToken?.cancel('Cancelled by new fetchCurrencies request');
    _cancelToken = CancelToken();
    state = const AsyncValue.loading();
    try {
      final queryParams = <String, dynamic>{
        'include_inactive': includeInactive,
      };
      if (search != null && search.isNotEmpty) {
        queryParams['search'] = search;
      }

      final response = await _dio.get('${ApiConstants.baseUrl}/currencies',
          queryParameters: queryParams, cancelToken: _cancelToken);
      final List data = response.data as List;
      state = AsyncValue.data(data.map((json) => CurrencyModel.fromJson(json)).toList());
    } catch (err, stack) {
      if (err is DioException && CancelToken.isCancel(err)) return;
      state = AsyncValue.error(err, stack);
    }
  }

  Future<bool> createCurrency(CurrencyModel model) async {
    try {
      await _dio.post('${ApiConstants.baseUrl}/currencies', data: model.toJson());
      await fetchCurrencies();
      return true;
    } catch (err) {
      return false;
    }
  }

  Future<bool> updateCurrency(int id, Map<String, dynamic> data) async {
    try {
      await _dio.put('${ApiConstants.baseUrl}/currencies/$id', data: data);
      await fetchCurrencies();
      return true;
    } catch (err) {
      if (err is DioException && err.response?.statusCode == 409) {
        rethrow;
      }
      return false;
    }
  }

  Future<bool> toggleActive(int id, bool currentStatus) async {
    try {
      if (currentStatus) {
        await _dio.delete('${ApiConstants.baseUrl}/currencies/$id');
      } else {
        await _dio.post('${ApiConstants.baseUrl}/currencies/$id/restore');
      }
      await fetchCurrencies();
      return true;
    } catch (err) {
      return false;
    }
  }

  Future<bool> addExchangeRate(ExchangeRateModel rate, {bool replace = false}) async {
    try {
      await _dio.post('${ApiConstants.baseUrl}/currencies/rates',
          data: {...rate.toJson(), 'replace': replace});
      await fetchCurrencies();
      return true;
    } catch (err) {
      rethrow;
    }
  }

  /// Syncs official customs exchange rates from Nafeza integration endpoint and refreshes currencies.
  Future<Map<String, dynamic>> syncOfficialCustomsExchangeRates() async {
    final res = await _dio.post('/integrations/nafeza/exchange-rates/sync');
    await fetchCurrencies();
    return res.data is Map<String, dynamic> ? res.data as Map<String, dynamic> : <String, dynamic>{};
  }

  Future<Map<String, dynamic>?> convertCurrency({
    required double amount,
    required String fromCurrency,
    required String toCurrency,
    String rateType = 'commercial',
    String? asOfDate,
  }) async {
    try {
      final response = await _dio.post(
        '${ApiConstants.baseUrl}/currencies/convert',
        data: {
          'amount': amount,
          'from_currency_code': fromCurrency,
          'to_currency_code': toCurrency,
          'rate_type': rateType,
          if (asOfDate != null && asOfDate.isNotEmpty) 'as_of_date': asOfDate,
        },
      );
      return response.data as Map<String, dynamic>;
    } catch (err) {
      return null;
    }
  }

  /// Get official Egyptian Customs Exchange Rate (سعر الصرف الجمركي) dynamically as of a date
  Future<double?> fetchCustomsExchangeRate({
    required String currencyCode,
    DateTime? onDate,
  }) async {
    final code = currencyCode.trim().toUpperCase();
    if (code == 'EGP' || code.isEmpty) return 1.0;

    final hist = await fetchHistoricalRate(
      currencyCode: code,
      asOfDate: onDate,
      rateType: 'customs',
    );
    if (hist != null && hist.rate > 0) {
      return hist.rate;
    }

    final dateStr = onDate?.toIso8601String().substring(0, 10);
    final res = await convertCurrency(
      amount: 1.0,
      fromCurrency: code,
      toCurrency: 'EGP',
      rateType: 'customs',
      asOfDate: dateStr,
    );
    if (res != null && res['applied_rate'] != null) {
      final rate = (res['applied_rate'] as num).toDouble();
      if (rate > 0) return rate;
    }

    // Fallback to loaded currencies list if date is current
    if (onDate == null || dateStr == DateTime.now().toIso8601String().substring(0, 10)) {
      final list = state.valueOrNull ?? [];
      final match = list.where((c) => c.currencyCode.toUpperCase() == code).firstOrNull;
      if (match?.latestCustomsRate != null && match!.latestCustomsRate! > 0) {
        return match.latestCustomsRate!;
      }
    }
    return null;
  }

  /// Get official historical customs or commercial FX rate as of a specific date from GET /api/v1/currencies/rate
  Future<HistoricalExchangeRateResult?> fetchHistoricalRate({
    required String currencyCode,
    DateTime? asOfDate,
    String rateType = 'customs',
  }) async {
    final code = currencyCode.trim().toUpperCase();
    if (code.isEmpty) return null;

    final targetDate = asOfDate ?? DateTime.now();
    final dateStr =
        '${targetDate.year.toString().padLeft(4, '0')}-${targetDate.month.toString().padLeft(2, '0')}-${targetDate.day.toString().padLeft(2, '0')}';

    if (code == 'EGP') {
      return HistoricalExchangeRateResult(
        currencyCode: 'EGP',
        currencyName: 'EGP',
        rateType: rateType,
        rate: 1.0,
        effectiveDate: dateStr,
        asOfDate: dateStr,
        rateId: null,
        noteAr: '',
        noteEn: 'Base currency (1.0000 EGP)',
      );
    }

    try {
      final response = await _dio.get(
        '${ApiConstants.baseUrl}/currencies/rate',
        queryParameters: {
          'code': code,
          'rate_type': rateType,
          'as_of_date': dateStr,
        },
      );
      if (response.data is Map<String, dynamic>) {
        return HistoricalExchangeRateResult.fromJson(
            response.data as Map<String, dynamic>);
      }
    } on FormatException {
      rethrow;
    } catch (_) {
      // Fallback using local list state if available
      final list = state.valueOrNull ?? [];
      final match =
          list.where((c) => c.currencyCode.toUpperCase() == code).firstOrNull;
      final fallbackRate = rateType == 'commercial'
          ? (match?.latestCommercialRate ?? match?.latestCustomsRate)
          : (match?.latestCustomsRate ?? match?.latestCommercialRate);
      if (fallbackRate != null && fallbackRate > 0) {
        final labelEn = rateType == 'customs' ? 'Official customs' : 'Commercial bank';
        return HistoricalExchangeRateResult(
          currencyCode: code,
          currencyName: match?.currencyName ?? code,
          rateType: rateType,
          rate: fallbackRate,
          effectiveDate: dateStr,
          asOfDate: dateStr,
          rateId: null,
          noteAr: '',
          noteEn:
              '$labelEn rate recorded: 1 $code = ${fallbackRate.toStringAsFixed(4)} EGP',
        );
      }
    }
    return null;
  }

  Future<Map<String, dynamic>?> calculateGainLoss({
    required double foreignAmount,
    required String currencyCode,
    required double initialRate,
    required double settlementRate,
  }) async {
    try {
      final response = await _dio.post('${ApiConstants.baseUrl}/currencies/gain-loss', data: {
        'foreign_amount': foreignAmount, 'currency_code': currencyCode,
        'initial_rate': initialRate, 'settlement_rate': settlementRate,
      });
      return response.data as Map<String, dynamic>;
    } catch (err) {
      return null;
    }
  }

  Future<CurrencyModel?> fetchCurrencyHistory(int currencyId) async {
    try {
      final response = await _dio.get('${ApiConstants.baseUrl}/currencies/$currencyId');
      return CurrencyModel.fromJson(response.data as Map<String, dynamic>);
    } catch (err) {
      return null;
    }
  }
}

class CbeSyncResult {
  final String status;
  final String source;
  final String rateBasis;
  final String effectiveDate;
  final int syncedCount;
  final List<String> skippedCodes;
  final String message;

  const CbeSyncResult({
    required this.status,
    required this.source,
    required this.rateBasis,
    required this.effectiveDate,
    required this.syncedCount,
    required this.skippedCodes,
    required this.message,
  });

  factory CbeSyncResult.fromJson(Map<String, dynamic> json) {
    return CbeSyncResult(
      status: json['status']?.toString() ?? 'SUCCESS',
      source: json['source']?.toString() ?? 'CBE_LIVE',
      rateBasis: json['rate_basis']?.toString() ?? 'SELL',
      effectiveDate: json['effective_date']?.toString() ?? '',
      syncedCount: (json['synced_count'] as num?)?.toInt() ?? 0,
      skippedCodes: (json['skipped_codes'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      message: json['message']?.toString() ?? '',
    );
  }
}

final cbeRateSyncServiceProvider = Provider<CbeRateSyncService>((ref) {
  return CbeRateSyncService(ref);
});

class CbeRateSyncService {
  final Ref _ref;

  CbeRateSyncService(this._ref);

  Future<CbeSyncResult> syncFromCbe({bool createMissing = false}) async {
    final dio = _ref.read(dioProvider);
    final response = await dio.post(
      '${ApiConstants.baseUrl}/currencies/sync-cbe',
      queryParameters: {'create_missing': createMissing},
    );
    await _ref.read(currenciesProvider.notifier).fetchCurrencies();
    return CbeSyncResult.fromJson(Map<String, dynamic>.from(response.data as Map));
  }

  Future<CbeSyncResult> importCbeExcel({
    required List<int> bytes,
    required String filename,
    bool createMissing = false,
  }) async {
    final dio = _ref.read(dioProvider);
    final formData = FormData.fromMap({
      'file': MultipartFile.fromBytes(bytes, filename: filename),
    });
    final response = await dio.post(
      '${ApiConstants.baseUrl}/currencies/import-cbe-excel',
      queryParameters: {'create_missing': createMissing},
      data: formData,
    );
    await _ref.read(currenciesProvider.notifier).fetchCurrencies();
    return CbeSyncResult.fromJson(Map<String, dynamic>.from(response.data as Map));
  }
}
