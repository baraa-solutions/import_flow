import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/constants/api_constants.dart';
import '../../../core/network/dio_client.dart';
import '../models/pulse_model.dart';

final pulseTodayProvider = FutureProvider.autoDispose<TodayPulseModel>((ref) async {
  final dio = ref.watch(dioProvider);
  final res = await dio.get(ApiConstants.pulseToday);
  return TodayPulseModel.fromJson(res.data as Map<String, dynamic>);
});
