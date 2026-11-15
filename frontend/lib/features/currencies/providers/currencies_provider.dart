import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/api_constants.dart';
import '../models/currency_model.dart';
import '../../../core/network/api_client.dart';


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

      final response = await _dio.get(
        '${ApiConstants.baseUrl}/currencies',
        queryParameters: queryParams,
        cancelToken: _cancelToken,
      );
      final List data = response.data as List;
      final currencies = data.map((json) => CurrencyModel.fromJson(json)).toList();
      state = AsyncValue.data(currencies);
    } catch (err, stack) {
      if (err is DioException && CancelToken.isCancel(err)) return;
      state = AsyncValue.error(err, stack);
    }
  }

  Future<bool> createCurrency(CurrencyModel model) async {
    try {
      await _dio.post(
        '${ApiConstants.baseUrl}/currencies',
        data: model.toJson(),
      );
      await fetchCurrencies();
      return true;
    } catch (err) {
      return false;
    }
  }

  Future<bool> updateCurrency(int id, Map<String, dynamic> data) async {
    try {
      await _dio.put(
        '${ApiConstants.baseUrl}/currencies/$id',
        data: data,
      );
      await fetchCurrencies();
      return true;
    } catch (err) {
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
      final payload = {
        ...rate.toJson(),
        'replace': replace,
      };
      await _dio.post(
        '${ApiConstants.baseUrl}/currencies/rates',
        data: payload,
      );
      await fetchCurrencies();
      return true;
    } catch (err) {
      rethrow;
    }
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

  Future<Map<String, dynamic>?> calculateGainLoss({
    required double foreignAmount,
    required String currencyCode,
    required double initialRate,
    required double settlementRate,
  }) async {
    try {
      final response = await _dio.post(
        '${ApiConstants.baseUrl}/currencies/gain-loss',
        data: {
          'foreign_amount': foreignAmount,
          'currency_code': currencyCode,
          'initial_rate': initialRate,
          'settlement_rate': settlementRate,
        },
      );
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
