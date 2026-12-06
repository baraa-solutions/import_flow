import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/network/dio_client.dart';
import '../models/system_parameter_model.dart';
import '../services/system_parameters_service.dart';

final systemParametersServiceProvider = Provider<SystemParametersService>((ref) {
  final dio = ref.watch(dioProvider);
  return SystemParametersService(dio);
});

class SystemParametersState {
  final List<SystemParameterModel> parameters;
  final bool isLoading;
  final String? errorMessage;

  const SystemParametersState({
    this.parameters = const [],
    this.isLoading = false,
    this.errorMessage,
  });

  SystemParametersState copyWith({
    List<SystemParameterModel>? parameters,
    bool? isLoading,
    String? errorMessage,
  }) {
    return SystemParametersState(
      parameters: parameters ?? this.parameters,
      isLoading: isLoading ?? this.isLoading,
      errorMessage: errorMessage,
    );
  }

  /// Parses an active parameter value as a double, returning null if absent or invalid.
  double? getDoubleParameter(String key) {
    final match = parameters.where((p) => p.paramKey == key && p.isActive).firstOrNull;
    if (match == null) return null;
    return double.tryParse(match.paramValue.trim());
  }

  /// Configured deemed insurance percentage (e.g. `1.0` for 1.0%) from `settlement.deemed_insurance_pct`.
  double? get deemedInsurancePct => getDoubleParameter('settlement.deemed_insurance_pct');

  /// Configured deemed freight percentage (e.g. `2.0` for 2.0%) from `settlement.deemed_freight_pct`.
  double? get deemedFreightPct => getDoubleParameter('settlement.deemed_freight_pct');

  /// Configured deemed insurance decimal rate (e.g. `0.01` for 1.0%).
  double? get deemedInsuranceRate {
    final pct = deemedInsurancePct;
    return pct != null ? pct / 100.0 : null;
  }
}

/// Formats a percentage value cleanly for UI display (e.g. `1.0` -> `'1.0'`, `1.25` -> `'1.25'`).
String formatDeemedRatePct(double pct) {
  final oneDec = double.parse(pct.toStringAsFixed(1));
  if ((pct - oneDec).abs() < 1e-6) {
    return pct.toStringAsFixed(1);
  }
  return pct.toStringAsFixed(2);
}

class SystemParametersNotifier extends StateNotifier<SystemParametersState> {
  final SystemParametersService _service;

  SystemParametersNotifier(this._service) : super(const SystemParametersState()) {
    fetchParameters();
  }

  Future<void> fetchParameters() async {
    state = state.copyWith(isLoading: true, errorMessage: null);
    try {
      final list = await _service.getParameters();
      state = state.copyWith(parameters: list, isLoading: false);
    } catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.toString());
    }
  }

  Future<bool> updateParameter({
    required String key,
    required String value,
    required String justification,
  }) async {
    try {
      final updated = await _service.updateParameter(
        key: key,
        value: value,
        justification: justification,
      );
      final list = state.parameters.map((p) => p.paramKey == key ? updated : p).toList();
      state = state.copyWith(parameters: list);
      return true;
    } catch (e) {
      state = state.copyWith(errorMessage: e.toString());
      return false;
    }
  }
}

final systemParametersProvider =
    StateNotifierProvider<SystemParametersNotifier, SystemParametersState>((ref) {
  final service = ref.watch(systemParametersServiceProvider);
  return SystemParametersNotifier(service);
});
