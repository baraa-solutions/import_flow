import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/network/api_client.dart';
import '../models/air_freight_models.dart';
import '../../../core/constants/api_constants.dart';
import '../../../core/network/dio_client.dart' as operations;
import '../models/air_shipment_model.dart';

const _base = '/api/v1/air-freight';

class AirFreightRepository {
  final Dio dio;

  AirFreightRepository(this.dio);

  Future<List<AirShipmentRecord>> listRecords(int importFileId) async {
    final res = await dio.get('$_base/records', queryParameters: {'import_file_id': importFileId});
    return (res.data as List).map((e) => AirShipmentRecord.fromJson((e as Map).cast<String, dynamic>())).toList();
  }

  Future<AirShipmentRecord> createRecord(Map<String, dynamic> payload) async {
    final res = await dio.post('$_base/records', data: payload);
    return AirShipmentRecord.fromJson((res.data as Map).cast<String, dynamic>());
  }

  Future<AirShipmentRecord> updateRecord(int id, Map<String, dynamic> payload) async {
    final res = await dio.put('$_base/records/$id', data: payload);
    return AirShipmentRecord.fromJson((res.data as Map).cast<String, dynamic>());
  }

  Future<void> deleteRecord(int id) => dio.delete('$_base/records/$id');

  Future<List<DraftAwbReview>> listReviews(int airRecordId) async {
    final res = await dio.get('$_base/records/$airRecordId/reviews');
    return (res.data as List).map((e) => DraftAwbReview.fromJson((e as Map).cast<String, dynamic>())).toList();
  }

  Future<DraftAwbReview> createReview(int airRecordId, Map<String, dynamic> draft) async {
    final res = await dio.post('$_base/reviews', data: {'air_record_id': airRecordId, 'draft': draft});
    return DraftAwbReview.fromJson((res.data as Map).cast<String, dynamic>());
  }

  Future<DraftAwbReview> decideReview(int reviewId, String decision, {String? notes}) async {
    final res = await dio.post('$_base/reviews/$reviewId/decision', data: {'decision': decision, 'notes': notes});
    return DraftAwbReview.fromJson((res.data as Map).cast<String, dynamic>());
  }
}

final airFreightRepositoryProvider = Provider<AirFreightRepository>((ref) {
  return AirFreightRepository(ref.watch(dioProvider));
});

/// AWB records of one import file (never fetched without a chosen file).
final airShipmentRecordsProvider = FutureProvider.autoDispose.family<List<AirShipmentRecord>, int>((
  ref,
  importFileId,
) async {
  return ref.watch(airFreightRepositoryProvider).listRecords(importFileId);
});

/// A master-data option for the searchable dropdowns (airports, airlines).
class AirMasterOption {
  final int id;
  final String label;
  final String? subtitle;

  const AirMasterOption(this.id, this.label, [this.subtitle]);
}

/// Active airports (transport_locations, location_type = Airport); reloaded whenever the panel is mounted.
final airportOptionsProvider = FutureProvider.autoDispose<List<AirMasterOption>>((ref) async {
  final res = await ref
      .watch(dioProvider)
      .get('/api/v1/transport-locations', queryParameters: {'location_type': 'Airport', 'limit': 5000});
  return (res.data as List).map((e) {
    final m = (e as Map).cast<String, dynamic>();
    return AirMasterOption(
      (m['location_id'] as num).toInt(),
      '${m['un_locode']} - ${m['location_name']}',
      '${m['city'] ?? ''}, ${m['country'] ?? ''}',
    );
  }).toList();
});

/// Active carriers usable on an AWB (any partner type; the type is shown as the subtitle).
final airlineOptionsProvider = FutureProvider.autoDispose<List<AirMasterOption>>((ref) async {
  final res = await ref.watch(dioProvider).get('/api/v1/external-service-providers');
  return (res.data as List).map((e) {
    final m = (e as Map).cast<String, dynamic>();
    return AirMasterOption(
      (m['provider_id'] as num).toInt(),
      m['partner_name'] as String? ?? '',
      m['partner_type'] as String?,
    );
  }).toList();
});

/// Configured air-freight constants (`GET /air-freight/settings`); reloaded whenever the AWB form opens.
final airFreightSettingsProvider = FutureProvider.autoDispose<AirFreightSettings>((ref) async {
  final res = await ref.watch(dioProvider).get('$_base/settings');
  return AirFreightSettings.fromJson((res.data as Map).cast<String, dynamic>());
});

/// Review history of one AWB record, newest version first.
final draftAwbReviewsProvider = FutureProvider.autoDispose.family<List<DraftAwbReview>, int>((ref, airRecordId) async {
  return ref.watch(airFreightRepositoryProvider).listReviews(airRecordId);
});

final airRecordsProvider =
    FutureProvider.autoDispose<List<AirShipmentRecordModel>>((ref) async {
  final dio = ref.watch(operations.dioProvider);
  final res = await dio.get('${ApiConstants.airFreight}/operations/records?limit=200');
  final data = res.data as Map<String, dynamic>;
  final items = (data['items'] as List<dynamic>?) ?? [];
  return items
      .map((e) => AirShipmentRecordModel.fromJson(e as Map<String, dynamic>))
      .toList();
});

final draftAwbSessionsProvider =
    FutureProvider.autoDispose<List<DraftAwbReviewSessionModel>>((ref) async {
  final dio = ref.watch(operations.dioProvider);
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
    final dio = _ref.read(operations.dioProvider);
    await dio.post('${ApiConstants.airFreight}/operations/records', data: payload);
    _ref.invalidate(airRecordsProvider);
  }

  Future<void> updateRecord(int recordId, Map<String, dynamic> payload) async {
    final dio = _ref.read(operations.dioProvider);
    await dio.put('${ApiConstants.airFreight}/operations/records/$recordId', data: payload);
    _ref.invalidate(airRecordsProvider);
  }

  Future<void> deleteRecord(int recordId) async {
    final dio = _ref.read(operations.dioProvider);
    await dio.delete('${ApiConstants.airFreight}/operations/records/$recordId');
    _ref.invalidate(airRecordsProvider);
  }

  Future<void> createDraftAwbSession(Map<String, dynamic> payload) async {
    final dio = _ref.read(operations.dioProvider);
    await dio.post('${ApiConstants.airFreight}/draft-awb-sessions', data: payload);
    _ref.invalidate(draftAwbSessionsProvider);
  }
}

final airFreightActionsProvider = Provider((ref) => AirFreightActions(ref));
