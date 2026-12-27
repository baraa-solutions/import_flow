import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/api_constants.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/network/api_client.dart';
import '../../audit_logs/providers/audit_logs_provider.dart';
import '../models/customs_tariff_model.dart';
import '../services/customs_exemption_engine.dart';
import 'customs_tariff_error_formatter.dart';


/// Validity filter options for the Customs Tariff schedule screen.
enum CustomsTariffValidityFilter {
  all,
  active,
  expired,
}

/// Returns a date-only [DateTime] (midnight) for deterministic validity comparisons.
DateTime _dateOnly(DateTime value) => DateTime(value.year, value.month, value.day);

/// Checks whether [tariff] matches [filter] as of [asOfDate] (defaults to today).
///
/// Active matches `effective_from <= today && (effective_to == null || effective_to >= today)`
/// and excludes deactivated (`isActive == false`) rows to stay consistent with the status badge.
/// Expired matches `effective_to != null && effective_to < today`.
bool matchesTariffValidityFilter(
  CustomsTariffModel tariff,
  CustomsTariffValidityFilter filter, {
  DateTime? asOfDate,
}) {
  if (filter == CustomsTariffValidityFilter.all) return true;
  final today = _dateOnly(asOfDate ?? DateTime.now());
  final from = _dateOnly(tariff.effectiveFrom);
  final to = tariff.effectiveTo != null ? _dateOnly(tariff.effectiveTo!) : null;
  if (filter == CustomsTariffValidityFilter.active) {
    return tariff.isActive && !from.isAfter(today) && (to == null || !to.isBefore(today));
  }
  return to != null && to.isBefore(today);
}

/// Filters [tariffs] using [matchesTariffValidityFilter].
List<CustomsTariffModel> filterTariffsByValidity(
  List<CustomsTariffModel> tariffs,
  CustomsTariffValidityFilter filter, {
  DateTime? asOfDate,
}) {
  if (filter == CustomsTariffValidityFilter.all) return tariffs;
  return tariffs
      .where((t) => matchesTariffValidityFilter(t, filter, asOfDate: asOfDate))
      .toList();
}

final showInactiveCustomsTariffsProvider = StateProvider<bool>((ref) => false);
final customsTariffValidityFilterProvider =
    StateProvider<CustomsTariffValidityFilter>((ref) => CustomsTariffValidityFilter.all);
final customsTariffSearchQueryProvider = StateProvider<String>((ref) => '');

final customsExemptionEngineProvider = Provider<CustomsExemptionEngine>((ref) {
  return CustomsExemptionEngine(ref.read(dioProvider));
});

final customsTariffProvider = StateNotifierProvider<CustomsTariffNotifier,
    AsyncValue<List<CustomsTariffModel>>>((ref) {
  final showInactive = ref.watch(showInactiveCustomsTariffsProvider);
  final search = ref.watch(customsTariffSearchQueryProvider);
  return CustomsTariffNotifier(ref: ref, showInactive: showInactive, search: search, dio: ref.read(dioProvider));
});

class CustomsTariffNotifier
    extends StateNotifier<AsyncValue<List<CustomsTariffModel>>> {
  final Ref ref;
  final Dio _dio;
  final bool showInactive;
  final String search;
  CancelToken? _cancelToken;

  CustomsTariffNotifier({
    required this.ref,
    required this.showInactive,
    required this.search,
    required Dio dio,
  }) : _dio = dio, super(const AsyncValue.loading()) {
    fetchTariffs();
  }

  @override
  void dispose() {
    _cancelToken?.cancel('CustomsTariffNotifier disposed');
    super.dispose();
  }

  Future<void> fetchTariffs() async {
    _cancelToken?.cancel('Cancelled by new fetchTariffs request');
    _cancelToken = CancelToken();
    state = const AsyncValue.loading();
    try {
      // BE67-T15: the list endpoint is paginated; HS code pickers need every row, so read all pages.
      const pageSize = 5000;
      final list = <CustomsTariffModel>[];
      while (true) {
        final response = await _dio.get(
          '${ApiConstants.baseUrl}/customs-tariff',
          queryParameters: {
            'include_inactive': showInactive,
            if (search.isNotEmpty) 'search': search,
            'skip': list.length,
            'limit': pageSize,
          },
          cancelToken: _cancelToken,
        );
        final page = (response.data as List)
            .map((json) => CustomsTariffModel.fromJson(json))
            .toList();
        list.addAll(page);
        final total = int.tryParse(response.headers.value('x-total-count') ?? '');
        if (page.length < pageSize || (total != null && list.length >= total)) break;
      }
      state = AsyncValue.data(list);
    } catch (e, stack) {
      if (e is DioException && CancelToken.isCancel(e)) return;
      state = AsyncValue.error(e, stack);
    }
  }

  bool get _isArabic {
    try {
      return ref.read(localeProvider).languageCode == 'ar';
    } catch (_) {
      return false;
    }
  }

  String _formatDioError(dynamic e, CustomsTariffErrorOp op) =>
      formatCustomsTariffDioError(e, op, isArabic: _isArabic);

  String _formatUnexpected(CustomsTariffErrorOp op, Object e) =>
      formatCustomsTariffUnexpectedError(op, e, isArabic: _isArabic);

  Future<String?> createTariff(Map<String, dynamic> data) async {
    try {
      await _dio.post(
        '${ApiConstants.baseUrl}/customs-tariff',
        data: data,
      );
      ref.invalidate(systemAuditLogsProvider);
      await fetchTariffs();
      return null;
    } on DioException catch (e) {
      return _formatDioError(e, CustomsTariffErrorOp.createTariff);
    } catch (e) {
      return _formatUnexpected(CustomsTariffErrorOp.createTariff, e);
    }
  }

  Future<String?> updateTariff(int tariffId, Map<String, dynamic> data) async {
    try {
      await _dio.put(
        '${ApiConstants.baseUrl}/customs-tariff/$tariffId',
        data: data,
      );
      ref.invalidate(systemAuditLogsProvider);
      await fetchTariffs();
      return null;
    } on DioException catch (e) {
      return _formatDioError(e, CustomsTariffErrorOp.updateTariff);
    } catch (e) {
      return _formatUnexpected(CustomsTariffErrorOp.updateTariff, e);
    }
  }

  Future<bool> toggleActive(int tariffId, bool currentlyActive) async {
    try {
      if (currentlyActive) {
        await _dio.delete('${ApiConstants.baseUrl}/customs-tariff/$tariffId');
      } else {
        await _dio.patch('${ApiConstants.baseUrl}/customs-tariff/$tariffId/restore');
      }
      ref.invalidate(systemAuditLogsProvider);
      await fetchTariffs();
      return true;
    } catch (_) {
      return false;
    }
  }

  Future<CustomsDutyBreakdownModel?> estimateDuty({
    required String hsCode,
    required double cifValue,
    required double freight,
    String? originCountry,
    double packagingEgp = 0.0,
  }) async {
    try {
      final Map<String, dynamic> requestData = {
        'hs_code': hsCode,
        'cif_value': cifValue,
        'freight': freight,
        'packaging_egp': packagingEgp,
      };
      if (originCountry != null && originCountry.isNotEmpty) {
        requestData['origin_country'] = originCountry.toUpperCase();
      }
      final response = await _dio.post(
        '${ApiConstants.baseUrl}/customs-tariff/estimate',
        data: requestData,
      );
      return CustomsDutyBreakdownModel.fromJson(response.data);
    } on DioException catch (e) {
      throw Exception(_formatDioError(e, CustomsTariffErrorOp.estimateDuty));
    } catch (e) {
      throw Exception(_formatUnexpected(CustomsTariffErrorOp.estimateDuty, e));
    }
  }

  Future<Map<String, dynamic>?> estimateMultiItemDuty(Map<String, dynamic> requestData) async {
    try {
      final response = await _dio.post(
        '${ApiConstants.baseUrl}/customs-tariff/estimate-multi',
        data: requestData,
      );
      return response.data as Map<String, dynamic>;
    } on DioException catch (e) {
      throw Exception(_formatDioError(e, CustomsTariffErrorOp.estimateMultiItem));
    } catch (e) {
      throw Exception(_formatUnexpected(CustomsTariffErrorOp.estimateMultiItem, e));
    }
  }

  Future<Map<String, dynamic>?> simulateImportFileDuties(
    int importFileId, [
    Map<String, dynamic>? requestData,
  ]) async {
    try {
      final response = await _dio.post(
        '${ApiConstants.baseUrl}/customs-tariff/simulate-file/$importFileId',
        data: requestData ?? {},
      );
      return response.data as Map<String, dynamic>;
    } on DioException catch (e) {
      throw Exception(_formatDioError(e, CustomsTariffErrorOp.simulateImportFile));
    } catch (e) {
      throw Exception(_formatUnexpected(CustomsTariffErrorOp.simulateImportFile, e));
    }
  }

  Future<Map<String, dynamic>?> uploadExcelTariffs(List<int> bytes, String filename) async {
    try {
      final formData = FormData.fromMap({
        'file': MultipartFile.fromBytes(bytes, filename: filename),
      });
      final response = await _dio.post(
        '${ApiConstants.baseUrl}/customs-tariff/upload-excel',
        data: formData,
      );
      ref.invalidate(systemAuditLogsProvider);
      await fetchTariffs();
      return response.data as Map<String, dynamic>;
    } on DioException catch (e) {
      throw _formatDioError(e, CustomsTariffErrorOp.uploadExcel);
    } catch (e) {
      throw _formatUnexpected(CustomsTariffErrorOp.uploadExcel, e);
    }
  }

  /// Parses Nafeza tariff block text and syncs duty schedule and preferential agreements.
  Future<Map<String, dynamic>?> parseAndSyncNafezaTariff(String rawText) async {
    try {
      final response = await _dio.post(
        ApiConstants.nafezaTariffsParseAndSync,
        data: {'raw_text': rawText},
      );
      ref.invalidate(systemAuditLogsProvider);
      await fetchTariffs();
      return response.data is Map<String, dynamic> ? response.data as Map<String, dynamic> : null;
    } on DioException catch (e) {
      throw Exception(_formatDioError(e, CustomsTariffErrorOp.parseAndSyncNafeza));
    } catch (e) {
      throw Exception(_formatUnexpected(CustomsTariffErrorOp.parseAndSyncNafeza, e));
    }
  }

  Future<String?> verifyTariff(String hsCode, Map<String, dynamic> data) async {
    try {
      await _dio.post(
        '${ApiConstants.baseUrl}/customs-tariff/hs/$hsCode/verify',
        data: data,
      );
      ref.invalidate(systemAuditLogsProvider);
      await fetchTariffs();
      return null;
    } on DioException catch (e) {
      return _formatDioError(e, CustomsTariffErrorOp.verifyTariff);
    } catch (e) {
      return _formatUnexpected(CustomsTariffErrorOp.verifyTariff, e);
    }
  }

  Future<List<Map<String, dynamic>>> fetchAgreements(String hsCode) async {
    try {
      final response = await _dio.get(
        '${ApiConstants.baseUrl}/customs-tariff/hs/$hsCode/agreements',
      );
      return (response.data as List).cast<Map<String, dynamic>>();
    } catch (_) {
      return [];
    }
  }

  Future<String?> createPreferentialAgreement(Map<String, dynamic> data) async {
    try {
      await _dio.post(
        '${ApiConstants.baseUrl}/customs-tariff/agreements',
        data: data,
      );
      ref.invalidate(systemAuditLogsProvider);
      await fetchTariffs();
      return null;
    } on DioException catch (e) {
      return _formatDioError(e, CustomsTariffErrorOp.createAgreement);
    } catch (e) {
      return _formatUnexpected(CustomsTariffErrorOp.createAgreement, e);
    }
  }

  Future<Map<String, dynamic>?> parseSmartNafezaText(String rawText) async {
    try {
      final response = await _dio.post(
        '${ApiConstants.baseUrl}/customs-tariff/parse-text',
        data: {'raw_text': rawText},
      );
      return response.data as Map<String, dynamic>;
    } on DioException catch (e) {
      throw _formatDioError(e, CustomsTariffErrorOp.parseSmartText);
    } catch (e) {
      throw _formatUnexpected(CustomsTariffErrorOp.parseSmartText, e);
    }
  }

  Future<String?> saveTariffWithAgreements(Map<String, dynamic> payload) async {
    try {
      await _dio.post(
        '${ApiConstants.baseUrl}/customs-tariff/with-agreements',
        data: payload,
      );
      ref.invalidate(systemAuditLogsProvider);
      await fetchTariffs();
      return null;
    } on DioException catch (e) {
      return _formatDioError(e, CustomsTariffErrorOp.saveWithAgreements);
    } catch (e) {
      return _formatUnexpected(CustomsTariffErrorOp.saveWithAgreements, e);
    }
  }

  Future<Map<String, dynamic>?> checkDutyForOrigin({
    required String hsCode,
    required String originCountry,
    bool hasPreferentialDocument = false,
    DateTime? checkDate,
  }) async {
    try {
      final response = await _dio.post(
        '${ApiConstants.baseUrl}/customs-tariff/check-duty-for-origin',
        data: {
          'hs_code': hsCode,
          'origin_country': originCountry,
          'has_preferential_document': hasPreferentialDocument,
          if (checkDate != null)
            'check_date': checkDate.toIso8601String().substring(0, 10),
        },
      );
      return response.data as Map<String, dynamic>;
    } catch (_) {
      return null;
    }
  }

  Future<Map<String, dynamic>?> fetchTariffHistory(String hsCode) async {
    try {
      final response = await _dio.get(
        '${ApiConstants.baseUrl}/customs-tariff/history/$hsCode',
      );
      return response.data as Map<String, dynamic>;
    } catch (_) {
      return null;
    }
  }
}
