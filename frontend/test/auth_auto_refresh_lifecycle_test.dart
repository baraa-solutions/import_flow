import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/constants/api_constants.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/core/performance/client_diagnostics_service.dart';
import 'package:frontend/features/auth/providers/auth_provider.dart';
import 'package:frontend/features/auth/providers/auth_tab_coordinator.dart';
import 'package:frontend/features/auth/screens/login_screen.dart';
import 'package:frontend/features/home/home_screen.dart';
import 'package:frontend/main.dart';
import 'package:shared_preferences/shared_preferences.dart';

String _makeJwt({required int expOffsetSeconds, String tag = 'v1'}) {
  String enc(Map<String, dynamic> m) =>
      base64Url.encode(utf8.encode(jsonEncode(m))).replaceAll('=', '');
  final nowSec = DateTime.now().millisecondsSinceEpoch ~/ 1000;
  return '${enc({'alg': 'HS256', 'typ': 'JWT'})}.'
      '${enc({'sub': '1', 'username': 'admin', 'role': 'ADMIN', 'tag': tag, 'iat': nowSec, 'exp': nowSec + expOffsetSeconds})}.sig_$tag';
}

Map<String, dynamic> _adminUserJson() => {
      'user_id': 1,
      'username': 'admin',
      'email': 'admin@importflow.com',
      'full_name': 'System Admin',
      'role': 'ADMIN',
      'is_active': true,
      'must_change_password': false,
    };

ResponseBody _jsonBody(Object data, {int statusCode = 200}) =>
    ResponseBody.fromString(
      jsonEncode(data),
      statusCode,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );

ResponseBody _bytesBody(List<int> bytes, {int statusCode = 200}) =>
    ResponseBody.fromBytes(
      bytes,
      statusCode,
      headers: {
        Headers.contentTypeHeader: ['application/octet-stream'],
      },
    );

typedef _AdapterResponder = Future<ResponseBody> Function(
  RequestOptions options,
  List<int>? bodyBytes,
);

class _FakeHttpAdapter implements HttpClientAdapter {
  final _AdapterResponder responder;

  _FakeHttpAdapter(this.responder);

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    List<int>? collected;
    if (requestStream != null) {
      final chunks = <int>[];
      await for (final chunk in requestStream) {
        chunks.addAll(chunk);
      }
      collected = chunks;
    }
    return responder(options, collected);
  }

  @override
  void close({bool force = false}) {}
}

/// Shared in-memory secure storage to let two simulated browser tabs share storage cleanly.
class _SharedMockSecureStorage extends FlutterSecureStorage {
  final Map<String, String> _backing;

  _SharedMockSecureStorage([Map<String, String>? initial])
      : _backing = Map<String, String>.from(initial ?? const {});

  @override
  Future<String?> read({
    required String key,
    IOSOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    MacOsOptions? mOptions,
    WindowsOptions? wOptions,
  }) async =>
      _backing[key];

  @override
  Future<void> write({
    required String key,
    required String? value,
    IOSOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    MacOsOptions? mOptions,
    WindowsOptions? wOptions,
  }) async {
    if (value == null) {
      _backing.remove(key);
    } else {
      _backing[key] = value;
    }
  }

  @override
  Future<void> delete({
    required String key,
    IOSOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    MacOsOptions? mOptions,
    WindowsOptions? wOptions,
  }) async {
    _backing.remove(key);
  }
}

/// Shared mutex + BroadcastChannel simulation across two browser tabs.
class _SharedTabBus {
  final StreamController<(String senderId, AuthSessionSyncEvent event)> _bus =
      StreamController.broadcast();
  Completer<void>? _lockChain;

  Future<T> runLocked<T>(Future<T> Function() action) async {
    final prev = _lockChain;
    final next = Completer<void>();
    _lockChain = next;
    if (prev != null) {
      await prev.future;
    }
    try {
      return await action();
    } finally {
      next.complete();
    }
  }

  void publish(String senderId, AuthSessionSyncEvent event) {
    if (!_bus.isClosed) {
      _bus.add((senderId, event));
    }
  }

  Stream<AuthSessionSyncEvent> streamFor(String selfId) =>
      _bus.stream.where((e) => e.$1 != selfId).map((e) => e.$2);

  void dispose() => _bus.close();
}

class _PeerTabCoordinator implements AuthTabCoordinator {
  final _SharedTabBus bus;
  final String tabId;

  _PeerTabCoordinator(this.bus, this.tabId);

  @override
  Stream<AuthSessionSyncEvent> get events => bus.streamFor(tabId);

  @override
  Future<T> runWithRefreshLock<T>(Future<T> Function() action) =>
      bus.runLocked(action);

  @override
  void notifySessionUpdated() => bus.publish(tabId, AuthSessionSyncEvent.updated);

  @override
  void notifySessionCleared() => bus.publish(tabId, AuthSessionSyncEvent.loggedOut);

  @override
  void dispose() {}
}

Future<void> _settleInit() async {
  for (var i = 0; i < 20; i++) {
    await Future<void>.delayed(Duration.zero);
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  group('Auto Access Token Refresh & Edge Cases', () {
    test('Concurrent 401 requests coalesce into ONE refresh and retry each request ONCE', () async {
      final expiredJwt = _makeJwt(expOffsetSeconds: 3600, tag: 'expired_short');
      final freshJwt = _makeJwt(expOffsetSeconds: 11940, tag: 'v2');
      const r1 = 'refresh_token_one';
      const r2 = 'refresh_token_two';

      final storage = _SharedMockSecureStorage({
        'importflow_jwt_token': expiredJwt,
        'importflow_refresh_token': r1,
        'importflow_user_profile': jsonEncode(_adminUserJson()),
      });

      final authDio = Dio();
      var refreshCalls = 0;
      authDio.httpClientAdapter = _FakeHttpAdapter((options, bytes) async {
        if (options.path.endsWith('/auth/me')) {
          return _jsonBody(_adminUserJson());
        }
        if (options.path.endsWith('/auth/refresh')) {
          refreshCalls++;
          await Future<void>.delayed(const Duration(milliseconds: 30));
          final decoded = jsonDecode(utf8.decode(bytes ?? const [])) as Map<String, dynamic>;
          expect(decoded['refresh_token'], equals(r1));
          return _jsonBody({
            'access_token': freshJwt,
            'refresh_token': r2,
            'token_type': 'bearer',
            'expires_in': 11940,
            'user': _adminUserJson(),
          });
        }
        return _jsonBody({}, statusCode: 404);
      });

      final container = ProviderContainer(
        overrides: [
          authProvider.overrideWith((ref) => AuthNotifier(authDio, storage)),
        ],
      );
      addTearDown(container.dispose);
      container.read(authProvider);
      await _settleInit();

      final apiDio = container.read(dioProvider);
      final hitTokens = <String, List<String?>>{};
      apiDio.httpClientAdapter = _FakeHttpAdapter((options, _) async {
        final auth = options.headers['Authorization'] as String?;
        hitTokens.putIfAbsent(options.path, () => []).add(auth);
        if (auth == 'Bearer $freshJwt') {
          return _jsonBody({'ok': true});
        }
        return _jsonBody({'detail': 'Expired'}, statusCode: 401);
      });

      // Fire 4 concurrent requests simultaneously -> all 4 get 401 -> 1 refresh -> 1 retry each
      final results = await Future.wait([
        apiDio.get('/import-files'),
        apiDio.get('/notifications'),
        apiDio.get('/purchase-orders'),
        apiDio.get('/suppliers'),
      ]);

      expect(results.every((r) => r.statusCode == 200), isTrue);
      expect(refreshCalls, equals(1));
      expect(hitTokens.length, equals(4));
      for (final calls in hitTokens.values) {
        expect(calls, equals(['Bearer $expiredJwt', 'Bearer $freshJwt']));
      }
      expect(container.read(authProvider).token, equals(freshJwt));
      expect(container.read(authProvider).refreshToken, equals(r2));
    });

    test('Binary export/download (ResponseType.bytes) and multipart FormData upload retry cleanly after 401', () async {
      final tOld = _makeJwt(expOffsetSeconds: 3600, tag: 'old_exp');
      final tNew = _makeJwt(expOffsetSeconds: 11940, tag: 'fresh');
      const r1 = 'rt_initial';
      const r2 = 'rt_rotated';

      final storage = _SharedMockSecureStorage({
        'importflow_jwt_token': tOld,
        'importflow_refresh_token': r1,
        'importflow_user_profile': jsonEncode(_adminUserJson()),
      });

      final authDio = Dio();
      var refreshCalls = 0;
      authDio.httpClientAdapter = _FakeHttpAdapter((options, _) async {
        if (options.path.endsWith('/auth/me')) {
          return _jsonBody(_adminUserJson());
        }
        if (options.path.endsWith('/auth/refresh')) {
          refreshCalls++;
          return _jsonBody({
            'access_token': tNew,
            'refresh_token': r2,
            'token_type': 'bearer',
            'expires_in': 11940,
            'user': _adminUserJson(),
          });
        }
        return _jsonBody({}, statusCode: 404);
      });

      final container = ProviderContainer(
        overrides: [authProvider.overrideWith((ref) => AuthNotifier(authDio, storage))],
      );
      addTearDown(container.dispose);
      container.read(authProvider);
      await _settleInit();

      final apiDio = container.read(dioProvider);
      final sampleExportBytes = Uint8List.fromList([0x50, 0x4B, 0x03, 0x04, 1, 2, 3]);

      apiDio.httpClientAdapter = _FakeHttpAdapter((options, _) async {
        final auth = options.headers['Authorization'] as String?;
        if (options.path.endsWith('/import-files/export-excel')) {
          if (auth == 'Bearer $tNew') {
            return _bytesBody(sampleExportBytes, statusCode: 200);
          }
          return _jsonBody({'detail': 'Expired'}, statusCode: 401);
        }
        return _jsonBody({}, statusCode: 404);
      });

      // 1. Binary export/blob download hits 401 -> refreshes -> retries cleanly and returns bytes
      final exportRes = await apiDio.get<List<int>>(
        '${ApiConstants.baseUrl}/import-files/export-excel',
        options: Options(responseType: ResponseType.bytes),
      );
      expect(exportRes.statusCode, equals(200));
      expect(exportRes.data, equals(sampleExportBytes));
      expect(refreshCalls, equals(1));

      // 2. uploadDioProvider hits 401 on real serialized FormData -> refreshes -> clones FormData -> succeeds
      final uploadStorage = _SharedMockSecureStorage({
        'importflow_jwt_token': tOld,
        'importflow_refresh_token': 'r_up_1',
        'importflow_user_profile': jsonEncode(_adminUserJson()),
      });
      final uploadAuthDio = Dio();
      var uploadRefreshCalls = 0;
      const freshUploadJwt = 'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIiwiZXhwIjo5OTk5OTk5OTk5fQ.sig_up';
      uploadAuthDio.httpClientAdapter = _FakeHttpAdapter((opt, _) async {
        if (opt.path.endsWith('/auth/me')) {
          return _jsonBody(_adminUserJson());
        }
        if (opt.path.endsWith('/auth/refresh')) {
          uploadRefreshCalls++;
          return _jsonBody({
            'access_token': freshUploadJwt,
            'refresh_token': 'r_up_2',
            'token_type': 'bearer',
            'expires_in': 11940,
            'user': _adminUserJson(),
          });
        }
        return _jsonBody({}, statusCode: 404);
      });

      final uploadContainer = ProviderContainer(
        overrides: [authProvider.overrideWith((ref) => AuthNotifier(uploadAuthDio, uploadStorage))],
      );
      addTearDown(uploadContainer.dispose);
      uploadContainer.read(authProvider);
      await _settleInit();

      final uploadDio = uploadContainer.read(uploadDioProvider);
      var uploadAttempts = 0;
      uploadDio.httpClientAdapter = _FakeHttpAdapter((options, bodyBytes) async {
        uploadAttempts++;
        // Verify multipart body bytes arrived intact even after FormData.clone() on retry!
        expect(bodyBytes, isNotNull);
        expect(utf8.decode(bodyBytes!, allowMalformed: true), contains('invoice.pdf'));
        if (options.headers['Authorization'] == 'Bearer $freshUploadJwt') {
          return _jsonBody({'uploaded': true});
        }
        return _jsonBody({'detail': 'Expired'}, statusCode: 401);
      });

      final uploadForm = FormData.fromMap({
        'file': MultipartFile.fromBytes([10, 20, 30], filename: 'invoice.pdf'),
      });
      final upResp = await uploadDio.post('/smart-upload/upload', data: uploadForm);
      expect(upResp.statusCode, equals(200));
      expect(uploadRefreshCalls, equals(1));
      expect(uploadAttempts, equals(2));
      expect(upResp.data['uploaded'], isTrue);
    });

    test('Login & refresh paths never trigger 401 interceptor loop; retried 401 stops after 1 retry', () async {
      final t1 = _makeJwt(expOffsetSeconds: 3600);
      final t2 = _makeJwt(expOffsetSeconds: 11940, tag: 't2');
      final storage = _SharedMockSecureStorage({
        'importflow_jwt_token': t1,
        'importflow_refresh_token': 'rt_1',
        'importflow_user_profile': jsonEncode(_adminUserJson()),
      });

      var refreshCalls = 0;
      final authDio = Dio();
      authDio.httpClientAdapter = _FakeHttpAdapter((options, _) async {
        if (options.path.endsWith('/auth/me')) {
          return _jsonBody(_adminUserJson());
        }
        if (options.path.endsWith('/auth/refresh')) {
          refreshCalls++;
          return _jsonBody({
            'access_token': t2,
            'refresh_token': 'rt_2',
            'token_type': 'bearer',
            'expires_in': 11940,
            'user': _adminUserJson(),
          });
        }
        return _jsonBody({}, statusCode: 404);
      });

      final container = ProviderContainer(
        overrides: [authProvider.overrideWith((ref) => AuthNotifier(authDio, storage))],
      );
      addTearDown(container.dispose);
      container.read(authProvider);
      await _settleInit();

      final apiDio = container.read(dioProvider);
      var endpointCalls = 0;
      apiDio.httpClientAdapter = _FakeHttpAdapter((options, _) async {
        endpointCalls++;
        return _jsonBody({'detail': 'Always 401'}, statusCode: 401);
      });

      await expectLater(apiDio.post('/auth/login', data: {}), throwsA(isA<DioException>()));
      await expectLater(apiDio.post('/auth/refresh', data: {}), throwsA(isA<DioException>()));
      expect(refreshCalls, equals(0));
      expect(container.read(authProvider).isAuthenticated, isTrue);

      // Business route still returning 401 even AFTER refresh must retry ONLY once, then expire session
      endpointCalls = 0;
      await expectLater(apiDio.get('/import-files'), throwsA(isA<DioException>()));
      expect(refreshCalls, equals(1));
      expect(endpointCalls, equals(2)); // initial + 1 retry
      expect(container.read(authProvider).isAuthenticated, isFalse);
    });

    testWidgets('Expired/revoked refresh (401 or 403) clears session and switches AuthGate to LoginScreen', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      for (final failCode in [401, 403]) {
        final t1 = _makeJwt(expOffsetSeconds: 3600);
        final storage = _SharedMockSecureStorage({
          'importflow_jwt_token': t1,
          'importflow_refresh_token': 'revoked_rt_$failCode',
          'importflow_user_profile': jsonEncode(_adminUserJson()),
        });

        final authDio = Dio();
        authDio.httpClientAdapter = _FakeHttpAdapter((options, _) async {
          if (options.path.endsWith('/auth/me')) {
            return _jsonBody(_adminUserJson());
          }
          if (options.path.endsWith('/auth/refresh')) {
            return _jsonBody({'detail': 'Revoked'}, statusCode: failCode);
          }
          return _jsonBody({}, statusCode: 404);
        });

        final container = ProviderContainer(
          overrides: [authProvider.overrideWith((ref) => AuthNotifier(authDio, storage))],
        );
        addTearDown(container.dispose);
        container.read(authProvider);
        await tester.runAsync(_settleInit);

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: const MaterialApp(
              home: AppLocalizationsProvider(
                locale: Locale('en'),
                child: AuthGate(),
              ),
            ),
          ),
        );
        await tester.pump();
        expect(find.byType(HomeScreen), findsOneWidget);

        final apiDio = container.read(dioProvider);
        apiDio.httpClientAdapter = _FakeHttpAdapter((options, _) async {
          return _jsonBody({'detail': 'Expired'}, statusCode: 401);
        });

        await tester.runAsync(() async {
          try {
            await apiDio.get('/import-files');
          } catch (_) {}
        });
        await tester.pumpAndSettle();

        expect(container.read(authProvider).isAuthenticated, isFalse);
        expect(await storage.read(key: 'importflow_jwt_token'), isNull);
        expect(await storage.read(key: 'importflow_refresh_token'), isNull);
        expect(find.byType(LoginScreen), findsOneWidget);
        expect(find.byType(HomeScreen), findsNothing);
      }
    });

    test('Network failure and HTTP 5xx during /auth/refresh DO NOT log user out', () async {
      final t1 = _makeJwt(expOffsetSeconds: 3600);
      final t2 = _makeJwt(expOffsetSeconds: 11940, tag: 'recovered');
      const r1 = 'rt_keep_alive';

      final storage = _SharedMockSecureStorage({
        'importflow_jwt_token': t1,
        'importflow_refresh_token': r1,
        'importflow_user_profile': jsonEncode(_adminUserJson()),
      });

      var refreshMode = 'network'; // -> '503' -> 'ok'
      final authDio = Dio();
      authDio.httpClientAdapter = _FakeHttpAdapter((options, _) async {
        if (options.path.endsWith('/auth/me')) {
          return _jsonBody(_adminUserJson());
        }
        if (options.path.endsWith('/auth/refresh')) {
          if (refreshMode == 'network') {
            throw DioException(
              requestOptions: options,
              type: DioExceptionType.connectionError,
              error: 'Socket closed',
            );
          }
          if (refreshMode == '503') {
            return _jsonBody({'detail': 'Server down'}, statusCode: 503);
          }
          return _jsonBody({
            'access_token': t2,
            'refresh_token': 'rt_after_recovery',
            'token_type': 'bearer',
            'expires_in': 11940,
            'user': _adminUserJson(),
          });
        }
        return _jsonBody({}, statusCode: 404);
      });

      final container = ProviderContainer(
        overrides: [authProvider.overrideWith((ref) => AuthNotifier(authDio, storage))],
      );
      addTearDown(container.dispose);
      container.read(authProvider);
      await _settleInit();

      final apiDio = container.read(dioProvider);
      apiDio.httpClientAdapter = _FakeHttpAdapter((options, _) async {
        if (options.headers['Authorization'] == 'Bearer $t2') {
          return _jsonBody({'ok': true});
        }
        return _jsonBody({'detail': 'Expired'}, statusCode: 401);
      });

      // 1. Network disconnect during refresh -> throws but session stays intact!
      await expectLater(apiDio.get('/import-files'), throwsA(isA<DioException>()));
      expect(container.read(authProvider).isAuthenticated, isTrue);
      expect(await storage.read(key: 'importflow_refresh_token'), equals(r1));

      // 2. 503 during refresh -> throws but session stays intact!
      refreshMode = '503';
      await expectLater(apiDio.get('/import-files'), throwsA(isA<DioException>()));
      expect(container.read(authProvider).isAuthenticated, isTrue);
      expect(await storage.read(key: 'importflow_refresh_token'), equals(r1));

      // 3. Connectivity recovers -> silent refresh works and succeeds!
      refreshMode = 'ok';
      final recovered = await apiDio.get('/import-files');
      expect(recovered.statusCode, equals(200));
      expect(container.read(authProvider).token, equals(t2));
    });

    test('Two tabs sharing storage & strict single-use rotation server never race and never leak tokens in logs', () async {
      final t1 = _makeJwt(expOffsetSeconds: 3600, tag: 't1');
      final t2 = _makeJwt(expOffsetSeconds: 11940, tag: 't2');
      const r1 = 'secret_single_use_rt_1';
      const r2 = 'secret_single_use_rt_2';

      final sharedStorage = _SharedMockSecureStorage({
        'importflow_jwt_token': t1,
        'importflow_refresh_token': r1,
        'importflow_user_profile': jsonEncode(_adminUserJson()),
      });
      final bus = _SharedTabBus();
      addTearDown(bus.dispose);

      // Strict single-use backend: r1 can ONLY be accepted once; a 2nd attempt returns 401!
      var currentServerRefresh = r1;
      var serverRefreshCalls = 0;

      Dio buildAuthDio() {
        final d = Dio();
        d.httpClientAdapter = _FakeHttpAdapter((options, bytes) async {
          if (options.path.endsWith('/auth/me')) {
            return _jsonBody(_adminUserJson());
          }
          if (options.path.endsWith('/auth/refresh')) {
            serverRefreshCalls++;
            await Future<void>.delayed(const Duration(milliseconds: 30));
            final decoded = jsonDecode(utf8.decode(bytes ?? const [])) as Map<String, dynamic>;
            if (decoded['refresh_token'] != currentServerRefresh) {
              return _jsonBody({'detail': 'Reuse attack detected'}, statusCode: 401);
            }
            currentServerRefresh = r2;
            return _jsonBody({
              'access_token': t2,
              'refresh_token': r2,
              'token_type': 'bearer',
              'expires_in': 11940,
              'user': _adminUserJson(),
            });
          }
          if (options.path.endsWith('/auth/logout')) {
            return _jsonBody({'status': 'success'});
          }
          return _jsonBody({}, statusCode: 404);
        });
        return d;
      }

      final tab1Container = ProviderContainer(
        overrides: [
          authProvider.overrideWith(
            (ref) => AuthNotifier(buildAuthDio(), sharedStorage, tabCoordinator: _PeerTabCoordinator(bus, 'tab_1')),
          ),
        ],
      );
      final tab2Container = ProviderContainer(
        overrides: [
          authProvider.overrideWith(
            (ref) => AuthNotifier(buildAuthDio(), sharedStorage, tabCoordinator: _PeerTabCoordinator(bus, 'tab_2')),
          ),
        ],
      );
      addTearDown(tab1Container.dispose);
      addTearDown(tab2Container.dispose);

      tab1Container.read(authProvider);
      tab2Container.read(authProvider);
      await _settleInit();

      final dio1 = tab1Container.read(dioProvider);
      final dio2 = tab2Container.read(dioProvider);

      void wireAppApi(Dio d) {
        d.httpClientAdapter = _FakeHttpAdapter((options, _) async {
          if (options.headers['Authorization'] == 'Bearer $t2') {
            return _jsonBody({'ok': true});
          }
          return _jsonBody({'detail': 'Expired'}, statusCode: 401);
        });
      }

      wireAppApi(dio1);
      wireAppApi(dio2);

      final capturedLogs = <String>[];
      final origDebugPrint = debugPrint;
      debugPrint = (String? message, {int? wrapWidth}) {
        if (message != null) capturedLogs.add(message);
      };
      try {
        // Trigger 401 simultaneously on BOTH Tab 1 and Tab 2
        final responses = await Future.wait([
          dio1.get('/import-files'),
          dio2.get('/purchase-orders'),
        ]);

        expect(responses.map((r) => r.statusCode).toList(), equals([200, 200]));
        // Cross-tab lock + storage adoption ensures ONLY ONE /auth/refresh HTTP call happened!
        expect(serverRefreshCalls, equals(1));
        expect(tab1Container.read(authProvider).token, equals(t2));
        expect(tab2Container.read(authProvider).token, equals(t2));
        expect(tab1Container.read(authProvider).refreshToken, equals(r2));
        expect(tab2Container.read(authProvider).refreshToken, equals(r2));

        // Logout on Tab 1 must clear Tab 2 via peer sync too
        await tab1Container.read(authProvider.notifier).logout();
        await Future<void>.delayed(Duration.zero);
        expect(tab1Container.read(authProvider).isAuthenticated, isFalse);
        expect(tab2Container.read(authProvider).isAuthenticated, isFalse);

        // Zero raw tokens appear in logs or diagnostics export
        final combinedLogs =
            '${capturedLogs.join('\n')}\n${ClientDiagnosticsService.instance.exportLogText()}';
        for (final secret in [t1, t2, r1, r2]) {
          expect(combinedLogs, isNot(contains(secret)));
        }
      } finally {
        debugPrint = origDebugPrint;
      }
    });

    test('Two tabs proactive refresh within 2-minute window adopts peer token and avoids REUSE_DETECTED', () async {
      final t1 = _makeJwt(expOffsetSeconds: 60, tag: 'expiring_soon');
      final t2 = _makeJwt(expOffsetSeconds: 3600, tag: 'proactive_v2');
      const r1 = 'proactive_single_use_rt_1';
      const r2 = 'proactive_single_use_rt_2';

      final sharedStorage = _SharedMockSecureStorage({
        'importflow_jwt_token': t1,
        'importflow_refresh_token': r1,
        'importflow_user_profile': jsonEncode(_adminUserJson()),
      });
      final bus = _SharedTabBus();
      addTearDown(bus.dispose);

      var currentServerRefresh = r1;
      var serverRefreshCalls = 0;

      Dio buildAuthDio() {
        final d = Dio();
        d.httpClientAdapter = _FakeHttpAdapter((options, bytes) async {
          if (options.path.endsWith('/auth/me')) {
            return _jsonBody(_adminUserJson());
          }
          if (options.path.endsWith('/auth/refresh')) {
            serverRefreshCalls++;
            await Future<void>.delayed(const Duration(milliseconds: 25));
            final decoded = jsonDecode(utf8.decode(bytes ?? const [])) as Map<String, dynamic>;
            if (decoded['refresh_token'] != currentServerRefresh) {
              return _jsonBody({'detail': 'REUSE_DETECTED'}, statusCode: 401);
            }
            currentServerRefresh = r2;
            return _jsonBody({
              'access_token': t2,
              'refresh_token': r2,
              'token_type': 'bearer',
              'expires_in': 3600,
              'user': _adminUserJson(),
            });
          }
          return _jsonBody({}, statusCode: 404);
        });
        return d;
      }

      final tab1Container = ProviderContainer(
        overrides: [
          authProvider.overrideWith(
            (ref) => AuthNotifier(buildAuthDio(), sharedStorage, tabCoordinator: _PeerTabCoordinator(bus, 'tab_p1')),
          ),
        ],
      );
      final tab2Container = ProviderContainer(
        overrides: [
          authProvider.overrideWith(
            (ref) => AuthNotifier(buildAuthDio(), sharedStorage, tabCoordinator: _PeerTabCoordinator(bus, 'tab_p2')),
          ),
        ],
      );
      addTearDown(tab1Container.dispose);
      addTearDown(tab2Container.dispose);

      tab1Container.read(authProvider);
      tab2Container.read(authProvider);
      await _settleInit();

      final dio1 = tab1Container.read(dioProvider);
      final dio2 = tab2Container.read(dioProvider);
      final seenAuthHeaders = <String?>[];

      void wireAppApi(Dio d) {
        d.httpClientAdapter = _FakeHttpAdapter((options, _) async {
          seenAuthHeaders.add(options.headers['Authorization'] as String?);
          if (options.headers['Authorization'] == 'Bearer $t2') {
            return _jsonBody({'ok': true});
          }
          return _jsonBody({'detail': 'Expired'}, statusCode: 401);
        });
      }

      wireAppApi(dio1);
      wireAppApi(dio2);

      // Both tabs fire requests with t1 expiring in 60s -> proactive ensureFreshToken()
      // passes failedAccessToken: t1 so tab 2 adopts t2 from storage with zero reuse error.
      final responses = await Future.wait([
        dio1.get('/import-files'),
        dio2.get('/purchase-orders'),
      ]);

      expect(responses.map((r) => r.statusCode).toList(), equals([200, 200]));
      expect(serverRefreshCalls, equals(1));
      expect(seenAuthHeaders, equals(['Bearer $t2', 'Bearer $t2']));
      expect(tab1Container.read(authProvider).token, equals(t2));
      expect(tab2Container.read(authProvider).token, equals(t2));
      expect(tab1Container.read(authProvider).refreshToken, equals(r2));
      expect(tab2Container.read(authProvider).refreshToken, equals(r2));
    });
  });
}
