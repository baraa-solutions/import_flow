import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/constants/api_constants.dart';
import '../../../core/network/api_client.dart';
import '../models/inspection_request_model.dart';

final inspectionRequestsProvider =
    StateNotifierProvider<InspectionRequestsNotifier, AsyncValue<List<InspectionRequestModel>>>((ref) {
  return InspectionRequestsNotifier(ref.read(dioProvider), ref);
});

final inspectionPrefillProvider =
    FutureProvider.family<InspectionRequestPrefill, int>((ref, importFileId) async {
  final dio = ref.read(dioProvider);
  final response = await dio.get('${ApiConstants.inspectionRequests}/prefill/$importFileId');
  return InspectionRequestPrefill.fromJson(response.data as Map<String, dynamic>);
});

final inspectionReadinessProvider =
    FutureProvider.family<InspectionReadinessResult, int>((ref, importFileId) async {
  final dio = ref.read(dioProvider);
  final response = await dio.get('${ApiConstants.inspectionRequests}/readiness/$importFileId');
  return InspectionReadinessResult.fromJson(response.data as Map<String, dynamic>);
});

class InspectionRequestsNotifier extends StateNotifier<AsyncValue<List<InspectionRequestModel>>> {
  final Dio _dio;
  final Ref? _ref;
  CancelToken? _cancelToken;

  InspectionRequestsNotifier(this._dio, [this._ref]) : super(const AsyncValue.loading()) {
    fetchRequests();
  }

  @override
  void dispose() {
    _cancelToken?.cancel('InspectionRequestsNotifier disposed');
    super.dispose();
  }

  Future<void> fetchRequests({
    int? importFileId,
    String? status,
    bool includeInactive = false,
  }) async {
    _cancelToken?.cancel('Cancelled by new request');
    _cancelToken = CancelToken();

    state = const AsyncValue.loading();
    try {
      final queryParams = <String, dynamic>{
        'include_inactive': includeInactive,
      };
      if (importFileId != null) queryParams['import_file_id'] = importFileId;
      if (status != null && status.isNotEmpty) queryParams['status'] = status;

      final res = await _dio.get(
        ApiConstants.inspectionRequests,
        queryParameters: queryParams,
        cancelToken: _cancelToken,
      );

      final list = (res.data as List<dynamic>)
          .map((item) => InspectionRequestModel.fromJson(item as Map<String, dynamic>))
          .toList();

      state = AsyncValue.data(list);
    } catch (e, st) {
      if (e is DioException && CancelToken.isCancel(e)) return;
      state = AsyncValue.error(e, st);
    }
  }

  Future<InspectionRequestModel> createRequest(Map<String, dynamic> payload) async {
    final res = await _dio.post(
      ApiConstants.inspectionRequests,
      data: payload,
    );
    final created = InspectionRequestModel.fromJson(res.data as Map<String, dynamic>);
    
    // Invalidate prefill and readiness
    if (_ref != null) {
      _ref.invalidate(inspectionPrefillProvider(created.importFileId));
      _ref.invalidate(inspectionReadinessProvider(created.importFileId));
    }

    // Refresh list
    await fetchRequests(importFileId: created.importFileId);
    return created;
  }

  Future<InspectionRequestModel> updateRequest(int requestId, Map<String, dynamic> payload) async {
    final res = await _dio.put(
      '${ApiConstants.inspectionRequests}/$requestId',
      data: payload,
    );
    final updated = InspectionRequestModel.fromJson(res.data as Map<String, dynamic>);
    
    if (_ref != null) {
      _ref.invalidate(inspectionReadinessProvider(updated.importFileId));
    }

    await fetchRequests(importFileId: updated.importFileId);
    return updated;
  }

  Future<InspectionRequestModel> updateStatus(
    int requestId,
    String newStatus, {
    String? scheduledDate,
    String? actualDate,
    String? certNumber,
    String? certIssueDate,
    String? certExpiryDate,
    String? notes,
  }) async {
    final res = await _dio.patch(
      '${ApiConstants.inspectionRequests}/$requestId/status',
      data: {
        'status': newStatus,
        'scheduled_inspection_date': scheduledDate,
        'actual_inspection_date': actualDate,
        'certificate_number': certNumber,
        'certificate_issue_date': certIssueDate,
        'certificate_expiry_date': certExpiryDate,
        'notes': notes,
      },
    );
    final updated = InspectionRequestModel.fromJson(res.data as Map<String, dynamic>);

    if (_ref != null) {
      _ref.invalidate(inspectionReadinessProvider(updated.importFileId));
    }

    await fetchRequests(importFileId: updated.importFileId);
    return updated;
  }

  Future<InspectionRequestModel> markAsSent(
    int requestId, {
    required String sendingMethod,
    required String sentDate,
    String? recipientEmail,
    String? notes,
  }) async {
    final res = await _dio.post(
      '${ApiConstants.inspectionRequests}/$requestId/send',
      data: {
        'sending_method': sendingMethod,
        'sent_date': sentDate,
        'recipient_email': recipientEmail,
        'notes': notes,
      },
    );
    final updated = InspectionRequestModel.fromJson(res.data as Map<String, dynamic>);

    if (_ref != null) {
      _ref.invalidate(inspectionReadinessProvider(updated.importFileId));
    }

    await fetchRequests(importFileId: updated.importFileId);
    return updated;
  }

  Future<Map<String, dynamic>> generateFormalLetter(int requestId) async {
    final res = await _dio.post(
      '${ApiConstants.inspectionRequests}/$requestId/generate-letter',
    );
    // Refresh to get updated formal_letter_id
    await fetchRequests();
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteRequest(int requestId, int importFileId) async {
    await _dio.delete('${ApiConstants.inspectionRequests}/$requestId');
    if (_ref != null) {
      _ref.invalidate(inspectionReadinessProvider(importFileId));
    }
    await fetchRequests(importFileId: importFileId);
  }
}
