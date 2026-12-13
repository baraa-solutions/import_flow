import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/constants/api_constants.dart';
import '../../../core/network/api_client.dart';
import '../../notifications/providers/notifications_provider.dart';
import '../models/unified_certificate_model.dart';

final certificatesCenterProvider = StateNotifierProvider<
    CertificatesCenterNotifier,
    AsyncValue<UnifiedCertificatesCenterModel>>((ref) {
  return CertificatesCenterNotifier(ref.read(dioProvider), ref);
});

class CertificatesCenterNotifier
    extends StateNotifier<AsyncValue<UnifiedCertificatesCenterModel>> {
  final Dio _dio;
  final Ref? _ref;
  CancelToken? _cancelToken;

  String? _typeFilter;
  String? _statusFilter;
  String? _searchFilter;

  CertificatesCenterNotifier(this._dio, [this._ref])
      : super(const AsyncValue.loading()) {
    fetchCenter();
  }

  @override
  void dispose() {
    _cancelToken?.cancel('CertificatesCenterNotifier disposed');
    super.dispose();
  }

  Future<void> fetchCenter({
    String? certificateType,
    String? expiryStatus,
    String? search,
  }) async {
    _cancelToken?.cancel('Cancelled by new request');
    _cancelToken = CancelToken();

    _typeFilter = certificateType ?? _typeFilter;
    _statusFilter = expiryStatus ?? _statusFilter;
    _searchFilter = search ?? _searchFilter;

    state = const AsyncValue.loading();
    try {
      final params = <String, dynamic>{};
      if (_typeFilter != null && _typeFilter != 'ALL') {
        params['certificate_type'] = _typeFilter;
      }
      if (_statusFilter != null && _statusFilter != 'ALL') {
        params['expiry_status'] = _statusFilter;
      }
      if (_searchFilter != null && _searchFilter!.trim().isNotEmpty) {
        params['search'] = _searchFilter!.trim();
      }
      final response = await _dio.get(
        '${ApiConstants.certifications}/center',
        queryParameters: params,
        cancelToken: _cancelToken,
      );
      final model = UnifiedCertificatesCenterModel.fromJson(
        Map<String, dynamic>.from(response.data),
      );
      state = AsyncValue.data(model);
    } catch (e, st) {
      if (e is DioException && CancelToken.isCancel(e)) return;
      state = AsyncValue.error(e, st);
    }
  }

  Future<void> setFilters({
    String? certificateType,
    String? expiryStatus,
    String? search,
  }) async {
    _typeFilter = certificateType;
    _statusFilter = expiryStatus;
    _searchFilter = search;
    await fetchCenter(
      certificateType: certificateType,
      expiryStatus: expiryStatus,
      search: search,
    );
  }

  Future<void> createRecord(Map<String, dynamic> payload) async {
    await _dio.post('${ApiConstants.certifications}/records', data: payload);
    await fetchCenter();
  }

  Future<void> updateRecord(int recordId, Map<String, dynamic> payload) async {
    await _dio.put('${ApiConstants.certifications}/records/$recordId', data: payload);
    await fetchCenter();
  }

  Future<void> deleteRecord(int recordId) async {
    await _dio.delete('${ApiConstants.certifications}/records/$recordId');
    await fetchCenter();
  }

  Future<int> runExpiryCheck() async {
    final response = await _dio.post('${ApiConstants.certifications}/check-expiries');
    _ref?.invalidate(notificationsProvider);
    final data = Map<String, dynamic>.from(response.data ?? const {});
    return (data['alerts_created'] as num?)?.toInt() ?? 0;
  }
}
