import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/constants/api_constants.dart';
import '../../../core/network/dio_client.dart';
import '../models/air_shipment_model.dart';

final airRecordsProvider =
    FutureProvider.autoDispose<List<AirShipmentRecordModel>>((ref) async {
  final dio = ref.watch(dioProvider);
  final res = await dio.get('${ApiConstants.airFreight}/records?limit=200');
  final data = res.data as Map<String, dynamic>;
  final items = (data['items'] as List<dynamic>?) ?? [];
  return items
      .map((e) => AirShipmentRecordModel.fromJson(e as Map<String, dynamic>))
      .toList();
});

final draftAwbSessionsProvider =
    FutureProvider.autoDispose<List<DraftAwbReviewSessionModel>>((ref) async {
  final dio = ref.watch(dioProvider);
  final res = await dio.get('${ApiConstants.airFreight}/draft-awb-sessions?limit=200');
  final data = res.data as Map<String, dynamic>;
  final items = (data['items'] as List<dynamic>?) ?? [];
  return items
      .map((e) => DraftAwbReviewSessionModel.fromJson(e as Map<String, dynamic>))
      .toList();
});

class AirFreightActions {
  final Ref _ref;
  AirFreightActions(this._ref);

  Future<void> createRecord(Map<String, dynamic> payload) async {
    final dio = _ref.read(dioProvider);
    await dio.post('${ApiConstants.airFreight}/records', data: payload);
    _ref.invalidate(airRecordsProvider);
  }

  Future<void> updateRecord(int recordId, Map<String, dynamic> payload) async {
    final dio = _ref.read(dioProvider);
    await dio.put('${ApiConstants.airFreight}/records/$recordId', data: payload);
    _ref.invalidate(airRecordsProvider);
  }

  Future<void> deleteRecord(int recordId) async {
    final dio = _ref.read(dioProvider);
    await dio.delete('${ApiConstants.airFreight}/records/$recordId');
    _ref.invalidate(airRecordsProvider);
  }

  Future<void> createDraftAwbSession(Map<String, dynamic> payload) async {
    final dio = _ref.read(dioProvider);
    await dio.post('${ApiConstants.airFreight}/draft-awb-sessions', data: payload);
    _ref.invalidate(draftAwbSessionsProvider);
  }
}

final airFreightActionsProvider = Provider((ref) => AirFreightActions(ref));
