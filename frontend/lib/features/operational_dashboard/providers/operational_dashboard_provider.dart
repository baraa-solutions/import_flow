import 'dart:async';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/api_constants.dart';
import '../../../core/network/api_client.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/operational_dashboard_model.dart';

extension ImportFileProjectExt on ImportFileModel {
  int? get projectId => projectIds.isNotEmpty ? projectIds.first : null;
}

enum DashboardScope { global, project, singleShipment }

class OperationalDashboardState {
  final DashboardScope scope;
  final int? selectedProjectId;
  final int? selectedShipmentId;
  final ImportFileModel? focusedShipment;
  final String? selectedPhase;
  final String selectedPriority;
  final String? selectedBrokerName;
  final String searchQuery;
  final AsyncValue<OperationalDashboardData> data;

  OperationalDashboardState({
    this.scope = DashboardScope.global,
    this.selectedProjectId,
    this.selectedShipmentId,
    this.focusedShipment,
    this.selectedPhase,
    this.selectedPriority = 'All',
    this.selectedBrokerName,
    this.searchQuery = '',
    this.data = const AsyncValue.loading(),
  });

  OperationalDashboardState copyWith({
    DashboardScope? scope,
    int? selectedProjectId,
    bool clearProject = false,
    int? selectedShipmentId,
    ImportFileModel? focusedShipment,
    bool clearFocusShipment = false,
    String? selectedPhase,
    bool clearPhase = false,
    String? selectedPriority,
    String? selectedBrokerName,
    bool clearBroker = false,
    String? searchQuery,
    AsyncValue<OperationalDashboardData>? data,
  }) {
    return OperationalDashboardState(
      scope: scope ?? this.scope,
      selectedProjectId: clearProject ? null : (selectedProjectId ?? this.selectedProjectId),
      selectedShipmentId: clearFocusShipment ? null : (selectedShipmentId ?? this.selectedShipmentId),
      focusedShipment: clearFocusShipment ? null : (focusedShipment ?? this.focusedShipment),
      selectedPhase: clearPhase ? null : (selectedPhase ?? this.selectedPhase),
      selectedPriority: selectedPriority ?? this.selectedPriority,
      selectedBrokerName: clearBroker ? null : (selectedBrokerName ?? this.selectedBrokerName),
      searchQuery: searchQuery ?? this.searchQuery,
      data: data ?? this.data,
    );
  }

  List<ImportFileModel> get visibleShipments {
    final list = data.value?.shipments ?? const <ImportFileModel>[];
    if (scope == DashboardScope.singleShipment && focusedShipment != null) {
      final match = list.where((s) => s.importFileId == focusedShipment!.importFileId).toList();
      return match.isNotEmpty ? match : [focusedShipment!];
    }

    return list.where((s) {
      if (scope == DashboardScope.project && selectedProjectId != null) {
        final matchesProject = s.projectId == selectedProjectId || s.projectIds.contains(selectedProjectId);
        if (!matchesProject) return false;
      }
      if (selectedPhase != null && selectedPhase != 'All') {
        final phase = selectedPhase!.trim();
        final phaseNum = int.tryParse(phase.replaceAll(RegExp(r'[^0-9]'), ''));
        final matchesPhase = (phaseNum != null && s.currentPhaseId == phaseNum) ||
            s.displayStepKey.toLowerCase().contains(phase.toLowerCase()) ||
            s.currentModule.toLowerCase().contains(phase.toLowerCase()) ||
            s.currentStage.toLowerCase().contains(phase.toLowerCase());
        if (!matchesPhase) return false;
      }
      if (selectedPriority != 'All' && s.priority.toLowerCase() != selectedPriority.toLowerCase()) {
        return false;
      }
      if (selectedBrokerName != null && selectedBrokerName != 'All' &&
          s.brokerName?.toLowerCase() != selectedBrokerName!.toLowerCase()) {
        return false;
      }
      if (searchQuery.trim().isNotEmpty) {
        final q = searchQuery.trim().toLowerCase();
        final matchesSearch = s.importFileCode.toLowerCase().contains(q) ||
            (s.customFileNumber?.toLowerCase().contains(q) ?? false) ||
            s.companyName.toLowerCase().contains(q) ||
            s.supplierName.toLowerCase().contains(q) ||
            (s.poNumber?.toLowerCase().contains(q) ?? false) ||
            (s.blNumber?.toLowerCase().contains(q) ?? false);
        if (!matchesSearch) return false;
      }
      return true;
    }).toList();
  }
}

extension OperationalDashboardDataFilterExt on OperationalDashboardData {
  List<ImportFileModel> get visibleShipments => shipments;
}

final operationalDashboardProvider = StateNotifierProvider<
    OperationalDashboardNotifier, OperationalDashboardState>((ref) {
  return OperationalDashboardNotifier(ref.read(dioProvider));
});

class OperationalDashboardNotifier extends StateNotifier<OperationalDashboardState> {
  final Dio _dio;
  Timer? _debounceTimer;
  CancelToken? _cancelToken;

  OperationalDashboardNotifier(this._dio) : super(OperationalDashboardState()) {
    fetchDashboard();
  }

  Future<void> fetchDashboard() async {
    _cancelToken?.cancel('new_request_started');
    _cancelToken = CancelToken();

    state = state.copyWith(data: const AsyncValue.loading());
    try {
      final queryParams = <String, dynamic>{};
      if (state.scope == DashboardScope.project && state.selectedProjectId != null) {
        queryParams['project_id'] = state.selectedProjectId;
      }
      if (state.selectedPhase != null && state.selectedPhase != 'All') {
        queryParams['phase'] = state.selectedPhase;
      }
      if (state.selectedPriority != 'All') {
        queryParams['priority'] = state.selectedPriority;
      }
      if (state.selectedBrokerName != null && state.selectedBrokerName != 'All') {
        queryParams['broker_name'] = state.selectedBrokerName;
      }
      if (state.searchQuery.trim().isNotEmpty) {
        queryParams['search'] = state.searchQuery.trim();
      }

      final response = await _dio.get(
        '${ApiConstants.baseUrl}/import-files/operational-dashboard',
        queryParameters: queryParams,
        cancelToken: _cancelToken,
      );

      final parsed = OperationalDashboardData.fromJson(response.data);
      state = state.copyWith(data: AsyncValue.data(parsed));
    } on DioException catch (e, stack) {
      if (CancelToken.isCancel(e)) return;
      if (e.type == DioExceptionType.connectionError ||
          e.type == DioExceptionType.connectionTimeout ||
          e.error.toString().contains('XMLHttpRequest') ||
          e.error.toString().contains('SocketException')) {
        final fallbackData = OperationalDashboardData(
          shipmentCount: 0,
          shipments: [],
          lastUpdatedAt: DateTime.now().toIso8601String(),
          availableBrokers: [
            DashboardBroker(brokerId: 1, brokerName: 'الأمين للتخليص الجمركي'),
            DashboardBroker(brokerId: 2, brokerName: 'النصر للخدمات اللوجستية'),
          ],
          phaseCounts: {for (var i = 1; i <= 10; i++) 'Phase $i': 0},
        );
        state = state.copyWith(data: AsyncValue.data(fallbackData));
      } else {
        state = state.copyWith(data: AsyncValue.error(e, stack));
      }
    } catch (e, stack) {
      state = state.copyWith(data: AsyncValue.error(e, stack));
    }
  }

  void setScope(DashboardScope newScope) {
    if (newScope == state.scope) return;
    if (newScope == DashboardScope.global) {
      resetToGlobal();
      return;
    }
    state = state.copyWith(scope: newScope);
    if (newScope == DashboardScope.project) {
      fetchDashboard();
    }
  }

  void selectProject(int? projectId) {
    if (projectId != null) {
      state = state.copyWith(
        scope: DashboardScope.project,
        selectedProjectId: projectId,
        clearFocusShipment: true,
      );
    } else {
      state = state.copyWith(
        scope: DashboardScope.global,
        clearProject: true,
        clearFocusShipment: true,
      );
    }
    fetchDashboard();
  }

  void selectShipment(ImportFileModel? shipment) {
    if (shipment != null) {
      state = state.copyWith(
        scope: DashboardScope.singleShipment,
        focusedShipment: shipment,
        selectedShipmentId: shipment.importFileId,
      );
    } else {
      clearShipmentFocus();
    }
  }

  void clearShipmentFocus() {
    final targetScope = state.selectedProjectId != null
        ? DashboardScope.project
        : DashboardScope.global;
    state = state.copyWith(
      scope: targetScope,
      clearFocusShipment: true,
    );
  }

  void resetToGlobal() {
    state = state.copyWith(
      scope: DashboardScope.global,
      clearProject: true,
      clearFocusShipment: true,
    );
    fetchDashboard();
  }

  void togglePhase(String phase) {
    state = (state.selectedPhase == phase)
        ? state.copyWith(clearPhase: true)
        : state.copyWith(selectedPhase: phase);
    fetchDashboard();
  }

  void setPriority(String priority) {
    state = state.copyWith(selectedPriority: priority);
    fetchDashboard();
  }

  void setBroker(String? brokerName) {
    state = (brokerName == null || brokerName == 'All')
        ? state.copyWith(clearBroker: true)
        : state.copyWith(selectedBrokerName: brokerName);
    fetchDashboard();
  }

  void setSearchQuery(String query) {
    state = state.copyWith(searchQuery: query);
    _debounceTimer?.cancel();
    _debounceTimer = Timer(const Duration(milliseconds: 250), () {
      fetchDashboard();
    });
  }

  void resetFilters() {
    state = OperationalDashboardState();
    fetchDashboard();
  }

  @override
  void dispose() {
    _debounceTimer?.cancel();
    _cancelToken?.cancel('notifier_disposed');
    super.dispose();
  }
}
