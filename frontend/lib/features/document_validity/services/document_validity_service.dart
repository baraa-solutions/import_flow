import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../../../core/constants/api_constants.dart';
import '../models/document_validity_models.dart';

class DocumentValidityService {
  final Dio _dio;

  DocumentValidityService(this._dio);

  static String get _base => '${ApiConstants.baseUrl}/document-validity';

  Future<List<DocumentValidityRuleModel>> getRules({
    bool includeInactive = false,
    CancelToken? cancelToken,
  }) async {
    final response = await _dio.get(
      '$_base/rules',
      queryParameters: {'include_inactive': includeInactive},
      cancelToken: cancelToken,
    );
    final data = response.data is Map
        ? Map<String, dynamic>.from(response.data as Map)
        : const <String, dynamic>{};
    final items = data['items'] is List ? data['items'] as List : const [];
    return items
        .whereType<Map>()
        .map(
          (e) => DocumentValidityRuleModel.fromJson(
            Map<String, dynamic>.from(e),
          ),
        )
        .toList();
  }

  Future<DocumentValidityRuleModel> createRule(
    Map<String, dynamic> payload,
  ) async {
    final response = await _dio.post('$_base/rules', data: payload);
    return DocumentValidityRuleModel.fromJson(
      Map<String, dynamic>.from(response.data as Map),
    );
  }

  Future<DocumentValidityRuleModel> updateRule(
    int ruleId,
    Map<String, dynamic> payload,
  ) async {
    final response = await _dio.put('$_base/rules/$ruleId', data: payload);
    return DocumentValidityRuleModel.fromJson(
      Map<String, dynamic>.from(response.data as Map),
    );
  }

  Future<void> deleteRule(int ruleId) async {
    await _dio.delete('$_base/rules/$ruleId');
  }

  Future<List<GaftaMemberCountryModel>> getGaftaMembers({
    bool includeInactive = false,
    CancelToken? cancelToken,
  }) async {
    final response = await _dio.get(
      '$_base/gafta-members',
      queryParameters: {'include_inactive': includeInactive},
      cancelToken: cancelToken,
    );
    final data = response.data is Map
        ? Map<String, dynamic>.from(response.data as Map)
        : const <String, dynamic>{};
    final items = data['items'] is List ? data['items'] as List : const [];
    return items
        .whereType<Map>()
        .map(
          (e) => GaftaMemberCountryModel.fromJson(
            Map<String, dynamic>.from(e),
          ),
        )
        .toList();
  }

  Future<GaftaMemberCountryModel> updateGaftaMember(
    String countryCode,
    Map<String, dynamic> payload,
  ) async {
    final response = await _dio.put(
      '$_base/gafta-members/${countryCode.toUpperCase()}',
      data: payload,
    );
    return GaftaMemberCountryModel.fromJson(
      Map<String, dynamic>.from(response.data as Map),
    );
  }

  Future<DocumentValidityReportModel> getReport({
    String? status,
    String? documentType,
    String? search,
    CancelToken? cancelToken,
  }) async {
    final params = <String, dynamic>{
      'status': status ?? '',
      'document_type': documentType ?? '',
      'search': search ?? '',
    };
    final response = await _dio.get(
      '$_base/report',
      queryParameters: params,
      cancelToken: cancelToken,
    );
    return DocumentValidityReportModel.fromJson(
      Map<String, dynamic>.from(response.data as Map),
    );
  }

  Future<List<int>> exportReportBytes({
    String? status,
    String? documentType,
    String? search,
  }) async {
    final params = <String, dynamic>{};
    if (status != null && status.isNotEmpty && status != 'ALL') {
      params['status'] = status;
    }
    if (documentType != null &&
        documentType.isNotEmpty &&
        documentType != 'ALL') {
      params['document_type'] = documentType;
    }
    if (search != null && search.trim().isNotEmpty) {
      params['search'] = search.trim();
    }
    final response = await _dio.get<List<int>>(
      '$_base/report/export',
      queryParameters: params.isEmpty ? null : params,
      options: Options(responseType: ResponseType.bytes),
    );
    final raw = response.data;
    if (raw == null) return const [];
    return Uint8List.fromList(raw);
  }
}
