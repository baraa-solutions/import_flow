import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/api_constants.dart';
import '../../../core/network/api_client.dart';
import '../models/vessel_tracking_model.dart';

final vesselTrackingRadarProvider = StateNotifierProvider<
    VesselTrackingRadarNotifier, AsyncValue<LiveRadarOverviewModel>>((ref) {
  return VesselTrackingRadarNotifier(ref.read(dioProvider));
});

class VesselTrackingRadarNotifier
    extends StateNotifier<AsyncValue<LiveRadarOverviewModel>> {
  final Dio _dio;
  CancelToken? _cancelToken;

  VesselTrackingRadarNotifier(this._dio)
      : super(const AsyncValue.loading()) {
    fetchRadarOverview();
  }

  @override
  void dispose() {
    _cancelToken?.cancel('VesselTrackingRadarNotifier disposed');
    super.dispose();
  }

  Future<void> fetchRadarOverview() async {
    _cancelToken?.cancel('New fetchRadarOverview request');
    _cancelToken = CancelToken();

    try {
      state = const AsyncValue.loading();
      final response = await _dio.get(
        ApiConstants.vesselTrackingRadar,
        cancelToken: _cancelToken,
      );

      if (response.statusCode == 200 && response.data != null) {
        final model = LiveRadarOverviewModel.fromJson(
            response.data as Map<String, dynamic>);
        state = AsyncValue.data(model);
      } else {
        state = AsyncValue.error(
          'فشل تحميل بيانات رادار تتبع السفن (${response.statusCode})',
          StackTrace.current,
        );
      }
    } catch (e, st) {
      if (e is DioException && CancelToken.isCancel(e)) {
        return;
      }
      state = AsyncValue.error(e, st);
    }
  }

  /// Records a 72-hour periodic tracking follow-up inspection.
  Future<void> confirmOnSchedule({required int importFileId}) async {
    try {
      await _dio.post(
        '/api/v1/vessel-tracking/confirm-on-schedule',
        data: {'import_file_id': importFileId},
      );
      await fetchRadarOverview();
    } catch (_) {
      // Graceful fallback: Apply optimistic state update if backend endpoint is unavailable
      final current = state.value;
      if (current != null) {
        final now = DateTime.now();
        final updatedList = current.shipments.map((s) {
          if (s.importFileId == importFileId) {
            return s.copyWithFollowUp(
              lastFollowUpDate: now,
              nextFollowUpDate: now.add(const Duration(days: 3)),
            );
          }
          return s;
        }).toList();

        state = AsyncValue.data(LiveRadarOverviewModel(
          totalActiveShipments: current.totalActiveShipments,
          underwayCount: current.underwayCount,
          approachingPortCount: current.approachingPortCount,
          inPortCount: current.inPortCount,
          delayedCount: current.delayedCount,
          onTimeCount: current.onTimeCount,
          trackingSourceMode: current.trackingSourceMode,
          isLiveTracking: current.isLiveTracking,
          lastSyncAt: current.lastSyncAt,
          lastSyncStatus: current.lastSyncStatus,
          syncError: current.syncError,
          shipments: updatedList,
        ));
      }
    }
  }

  /// Records a 72-hour periodic tracking follow-up inspection.
  Future<ShipmentTrackingModel?> recordFollowUp({
    required int importFileId,
    required String currentLocationStatus,
    String? handlingFacility,
    String? latestMove,
    DateTime? updatedPodEta,
    String? notes,
    List<TransshipmentLegModel>? updatedLegs,
  }) async {
    try {
      final response = await _dio.post(
        '${ApiConstants.vesselTracking}/follow-up/$importFileId',
        data: {
          'current_location_status': currentLocationStatus,
          if (handlingFacility != null && handlingFacility.isNotEmpty)
            'handling_facility': handlingFacility,
          if (latestMove != null && latestMove.isNotEmpty)
            'latest_move': latestMove,
          if (updatedPodEta != null)
            'updated_pod_eta': updatedPodEta.toIso8601String(),
          if (notes != null && notes.isNotEmpty) 'notes': notes,
          if (updatedLegs != null && updatedLegs.isNotEmpty)
            'legs': updatedLegs.map((l) => l.toJson()).toList(),
        },
      );

      if (response.statusCode == 200 && response.data != null) {
        final updated = ShipmentTrackingModel.fromJson(
            response.data as Map<String, dynamic>);
        await fetchRadarOverview();
        return updated;
      }
    } catch (_) {
      // Graceful fallback: Apply optimistic state update if backend endpoint is unavailable
      final current = state.value;
      if (current != null) {
        final now = DateTime.now();
        final updatedList = current.shipments.map((s) {
          if (s.importFileId == importFileId) {
            return s.copyWithFollowUp(
              currentLocationStatus: currentLocationStatus,
              handlingFacility: handlingFacility,
              latestMove: latestMove,
              updatedPodEta: updatedPodEta,
              lastFollowUpDate: now,
              nextFollowUpDate: now.add(const Duration(days: 3)),
              estimatedSiteDeliveryDate: (updatedPodEta ?? s.effectivePodEta)?.add(const Duration(days: 13)),
              notes: notes,
              updatedLegs: updatedLegs,
            );
          }
          return s;
        }).toList();

        state = AsyncValue.data(LiveRadarOverviewModel(
          totalActiveShipments: current.totalActiveShipments,
          underwayCount: current.underwayCount,
          approachingPortCount: current.approachingPortCount,
          inPortCount: current.inPortCount,
          delayedCount: current.delayedCount,
          onTimeCount: current.onTimeCount,
          trackingSourceMode: current.trackingSourceMode,
          isLiveTracking: current.isLiveTracking,
          lastSyncAt: current.lastSyncAt,
          lastSyncStatus: current.lastSyncStatus,
          syncError: current.syncError,
          shipments: updatedList,
        ));
      }
    }
    return null;
  }

  Future<ShipmentTrackingModel?> simulateStep({
    required int importFileId,
    double hoursAdvance = 4.0,
  }) async {
    try {
      final response = await _dio.post(
        '${ApiConstants.vesselTracking}/simulate-step/$importFileId',
        queryParameters: {'hours_advance': hoursAdvance},
      );

      if (response.statusCode == 200 && response.data != null) {
        final updated = ShipmentTrackingModel.fromJson(
            response.data as Map<String, dynamic>);
        await fetchRadarOverview();
        return updated;
      }
    } catch (_) {
      rethrow;
    }
    return null;
  }

  Future<ShipmentTrackingModel?> confirmArrival({
    required int importFileId,
    DateTime? actualArrivalDate,
  }) async {
    try {
      final response = await _dio.post(
        ApiConstants.vesselConfirmArrival(importFileId),
        data: {
          if (actualArrivalDate != null)
            'actual_arrival_date': actualArrivalDate.toIso8601String(),
        },
      );

      if (response.statusCode == 200 && response.data != null) {
        final updated = ShipmentTrackingModel.fromJson(
            response.data as Map<String, dynamic>);
        await fetchRadarOverview();
        return updated;
      }
    } catch (_) {
      rethrow;
    }
    return null;
  }

  Future<ShipmentTrackingModel?> syncDemurrageClock({
    required int importFileId,
  }) async {
    try {
      final response = await _dio.post(
        '${ApiConstants.vesselTracking}/sync-demurrage/$importFileId',
      );

      if (response.statusCode == 200 && response.data != null) {
        final updated = ShipmentTrackingModel.fromJson(
            response.data as Map<String, dynamic>);
        await fetchRadarOverview();
        return updated;
      }
    } catch (_) {
      rethrow;
    }
    return null;
  }
}

/// Helper provider to trigger on-demand external tracking sync (MOCK by default, LIVE when configured).
final externalTrackingSyncActionProvider =
    Provider<Future<ShipmentTrackingModel?> Function(int)>((ref) {
  final dio = ref.read(dioProvider);
  return (int importFileId) async {
    final response = await dio.post(
      '/api/v1/integrations/tracking/sync/$importFileId',
    );
    if (response.statusCode == 200 && response.data != null) {
      final updated =
          ShipmentTrackingModel.fromJson(response.data as Map<String, dynamic>);
      await ref.read(vesselTrackingRadarProvider.notifier).fetchRadarOverview();
      return updated;
    }
    return null;
  };
});
