import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/constants/api_constants.dart';
import '../../../core/network/api_client.dart';
import '../models/supplier_refund_model.dart';

final supplierRefundsProvider =
    StateNotifierProvider<SupplierRefundsNotifier, AsyncValue<List<SupplierRefundModel>>>((ref) {
  return SupplierRefundsNotifier(ref.read(dioProvider));
});

class SupplierRefundsNotifier extends StateNotifier<AsyncValue<List<SupplierRefundModel>>> {
  final Dio _dio;
  CancelToken? _cancelToken;

  SupplierRefundsNotifier(this._dio) : super(const AsyncValue.loading()) {
    fetchRefunds();
  }

  @override
  void dispose() {
    _cancelToken?.cancel('SupplierRefundsNotifier disposed');
    super.dispose();
  }

  Future<void> fetchRefunds({int? importFileId, String? status}) async {
    _cancelToken?.cancel();
    _cancelToken = CancelToken();
    if (state.valueOrNull == null) {
      state = const AsyncValue.loading();
    }
    try {
      final queryParams = <String, dynamic>{};
      if (importFileId != null) queryParams['import_file_id'] = importFileId;
      if (status != null && status.isNotEmpty) queryParams['status'] = status;
      final res = await _dio.get(
        '${ApiConstants.baseUrl}/supplier-refunds',
        queryParameters: queryParams,
        cancelToken: _cancelToken,
      );
      final list = (res.data as List<dynamic>)
          .map((e) => SupplierRefundModel.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList();
      state = AsyncValue.data(list);
    } catch (e, st) {
      if (e is DioException && CancelToken.isCancel(e)) return;
      state = AsyncValue.error(e, st);
    }
  }

  Future<SupplierRefundModel> requestRefund(int refundId, {String? notes}) async {
    final res = await _dio.post(
      '${ApiConstants.baseUrl}/supplier-refunds/$refundId/request',
      data: {'notes': notes},
    );
    final updated = SupplierRefundModel.fromJson(Map<String, dynamic>.from(res.data as Map));
    await fetchRefunds();
    return updated;
  }

  /// Records a bank receipt for a supplier refund.
  ///
  /// The optional [closeRefund] parameter is retained only for caller
  /// compatibility and is intentionally omitted from the request payload:
  /// backend D02 never auto-closes on `/receive`; closure requires a
  /// settlement proposal, evidence, and finance approval with SoD.
  Future<SupplierRefundModel> receiveRefund(
    int refundId, {
    required double receivedAmount,
    String? receivedDate,
    bool closeRefund = false,
    String? notes,
  }) async {
    final res = await _dio.post(
      '${ApiConstants.baseUrl}/supplier-refunds/$refundId/receive',
      data: {
        'received_amount': receivedAmount,
        if (receivedDate != null) 'received_date': receivedDate,
        if (notes != null && notes.isNotEmpty) 'notes': notes,
      },
    );
    final updated = SupplierRefundModel.fromJson(Map<String, dynamic>.from(res.data as Map));
    await fetchRefunds();
    return updated;
  }

  /// Requests explicit closure for an already D02-approved `RECEIVED` refund.
  ///
  /// Errors from the backend (e.g. 422 `SUPPLIER_REFUND_SETTLEMENT_REQUIRED`
  /// when `settlement_type` is null, or `SUPPLIER_REFUND_APPROVAL_REQUIRED`
  /// when not finance-approved) propagate to the caller without mutating state.
  Future<SupplierRefundModel> closeRefund(int refundId, {String? notes}) async {
    final res = await _dio.post(
      '${ApiConstants.baseUrl}/supplier-refunds/$refundId/close',
      data: notes != null && notes.isNotEmpty ? {'notes': notes} : null,
    );
    final updated = SupplierRefundModel.fromJson(Map<String, dynamic>.from(res.data as Map));
    await fetchRefunds();
    return updated;
  }
}
