import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/features/lifecycle_board/providers/live_polling_provider.dart';

void main() {
  late ProviderContainer container;
  late int requests;
  setUp(() {
    requests = 0;
    final dio = Dio();
    dio.interceptors.add(InterceptorsWrapper(onRequest: (req, handler) {
      requests++;
      handler.resolve(Response(
          requestOptions: req, statusCode: 200, data: {'high_risk_demurrage_count': requests == 1 ? 2 : 0}));
    }));
    container = ProviderContainer(overrides: [dioProvider.overrideWithValue(dio)]);
  });

  testWidgets('first poll waits until initialization and adapts the next interval', (tester) async {
    final refreshing = <bool>[];
    container.listen(isRefreshingProvider, (_, value) => refreshing.add(value));
    container.listen(livePollingProvider, (_, __) {});
    expect(requests, 0);
    expect(refreshing, isEmpty);
    // Drain the scheduled fetch and the Dio interceptor event queue.
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 1));
    expect(container.read(livePollingProvider).requireValue.highRiskDemurrageCount, 2);
    expect(refreshing, [true, false]);
    expect(container.read(refreshIntervalProvider).inSeconds, 20);
    await tester.pump(const Duration(seconds: 20));
    expect(requests, 2);
    expect(container.read(refreshIntervalProvider).inSeconds, 60);
    expect(container.read(lastRefreshTimeProvider), isNotNull);
    container.dispose();
  });

  testWidgets('disposing before the first microtask leaves no request or timer', (tester) async {
    container.listen(livePollingProvider, (_, __) {});
    container.dispose();
    await tester.pump(const Duration(minutes: 2));
    expect(requests, 0);
  });
}
