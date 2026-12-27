import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../models/document_validity_models.dart';
import '../services/document_validity_service.dart';

final documentValidityServiceProvider = Provider<DocumentValidityService>((ref) {
  return DocumentValidityService(ref.read(dioProvider));
});

final documentValidityRulesProvider = StateNotifierProvider<
    DocumentValidityRulesNotifier,
    AsyncValue<List<DocumentValidityRuleModel>>>((ref) {
  return DocumentValidityRulesNotifier(ref.read(documentValidityServiceProvider));
});

class DocumentValidityRulesNotifier
    extends StateNotifier<AsyncValue<List<DocumentValidityRuleModel>>> {
  final DocumentValidityService _service;
  CancelToken? _cancelToken;
  bool _includeInactive = false;

  DocumentValidityRulesNotifier(this._service)
      : super(const AsyncValue.loading()) {
    fetchRules();
  }

  bool get includeInactive => _includeInactive;

  @override
  void dispose() {
    _cancelToken?.cancel('DocumentValidityRulesNotifier disposed');
    super.dispose();
  }

  Future<void> fetchRules({bool? includeInactive}) async {
    _cancelToken?.cancel('Cancelled by new request');
    _cancelToken = CancelToken();
    if (includeInactive != null) _includeInactive = includeInactive;

    state = const AsyncValue.loading();
    try {
      final items = await _service.getRules(
        includeInactive: _includeInactive,
        cancelToken: _cancelToken,
      );
      state = AsyncValue.data(items);
    } catch (e, st) {
      if (e is DioException && CancelToken.isCancel(e)) return;
      state = AsyncValue.error(e, st);
    }
  }

  Future<void> createRule(Map<String, dynamic> payload) async {
    await _service.createRule(payload);
    await fetchRules();
  }

  Future<void> updateRule(int ruleId, Map<String, dynamic> payload) async {
    await _service.updateRule(ruleId, payload);
    await fetchRules();
  }

  Future<void> deleteRule(int ruleId) async {
    await _service.deleteRule(ruleId);
    await fetchRules();
  }
}

final gaftaMembersProvider = StateNotifierProvider<
    GaftaMembersNotifier, AsyncValue<List<GaftaMemberCountryModel>>>((ref) {
  return GaftaMembersNotifier(ref.read(documentValidityServiceProvider));
});

class GaftaMembersNotifier
    extends StateNotifier<AsyncValue<List<GaftaMemberCountryModel>>> {
  final DocumentValidityService _service;
  CancelToken? _cancelToken;
  bool _includeInactive = false;

  GaftaMembersNotifier(this._service) : super(const AsyncValue.loading()) {
    fetchMembers();
  }

  bool get includeInactive => _includeInactive;

  @override
  void dispose() {
    _cancelToken?.cancel('GaftaMembersNotifier disposed');
    super.dispose();
  }

  Future<void> fetchMembers({bool? includeInactive}) async {
    _cancelToken?.cancel('Cancelled by new request');
    _cancelToken = CancelToken();
    if (includeInactive != null) _includeInactive = includeInactive;

    state = const AsyncValue.loading();
    try {
      final items = await _service.getGaftaMembers(
        includeInactive: _includeInactive,
        cancelToken: _cancelToken,
      );
      state = AsyncValue.data(items);
    } catch (e, st) {
      if (e is DioException && CancelToken.isCancel(e)) return;
      state = AsyncValue.error(e, st);
    }
  }

  Future<void> updateMember(
    String countryCode,
    Map<String, dynamic> payload,
  ) async {
    await _service.updateGaftaMember(countryCode, payload);
    await fetchMembers();
  }
}

final documentValidityReportProvider = StateNotifierProvider<
    DocumentValidityReportNotifier,
    AsyncValue<DocumentValidityReportModel>>((ref) {
  return DocumentValidityReportNotifier(
    ref.read(documentValidityServiceProvider),
  );
});

class DocumentValidityReportNotifier
    extends StateNotifier<AsyncValue<DocumentValidityReportModel>> {
  final DocumentValidityService _service;
  CancelToken? _cancelToken;
  String _status = '';
  String _documentType = '';
  String _search = '';

  DocumentValidityReportNotifier(this._service)
      : super(const AsyncValue.loading()) {
    fetchReport();
  }

  @override
  void dispose() {
    _cancelToken?.cancel('DocumentValidityReportNotifier disposed');
    super.dispose();
  }

  Future<void> fetchReport({
    String? status,
    String? documentType,
    String? search,
  }) async {
    _cancelToken?.cancel('Cancelled by new request');
    _cancelToken = CancelToken();
    if (status != null) _status = status == 'ALL' ? '' : status;
    if (documentType != null) {
      _documentType = documentType == 'ALL' ? '' : documentType;
    }
    if (search != null) _search = search;

    state = const AsyncValue.loading();
    try {
      final report = await _service.getReport(
        status: _status,
        documentType: _documentType,
        search: _search,
        cancelToken: _cancelToken,
      );
      state = AsyncValue.data(report);
    } catch (e, st) {
      if (e is DioException && CancelToken.isCancel(e)) return;
      state = AsyncValue.error(e, st);
    }
  }

  Future<List<int>> exportBytes() {
    return _service.exportReportBytes(
      status: _status,
      documentType: _documentType,
      search: _search,
    );
  }
}
