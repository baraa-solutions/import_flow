import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/api_error_text.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/app_localizations_en.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/core/services/record_lock_service.dart';
import 'package:frontend/core/widgets/widgets.dart' show RecordEditLockBanner;
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';

import 'helpers/localized_app.dart';

DioException _locked423Error({
  String entityType = 'import_file',
  Object entityId = 42,
  String lockedBy = 'ahmed_ali',
  String lockedByName = 'أحمد علي',
  String lockedAt = '2026-12-27T08:30:00Z',
  String expiresAt = '2026-12-27T08:45:00Z',
  String message = 'Record is locked by another user',
}) {
  final reqOpts = RequestOptions(path: '/record-locks/acquire');
  return DioException(
    requestOptions: reqOpts,
    type: DioExceptionType.badResponse,
    response: Response(
      requestOptions: reqOpts,
      statusCode: 423,
      data: {
        'detail': {
          'code': ApiErrorCode.recordLockedByAnotherUser,
          'message': message,
          'entity_type': entityType,
          'entity_id': entityId,
          'locked_by': lockedBy,
          'locked_by_name': lockedByName,
          'locked_at': lockedAt,
          'expires_at': expiresAt,
        },
      },
    ),
  );
}

DioException _structuredError(int statusCode, String code, String message) {
  final reqOpts = RequestOptions(path: '/import-files/42');
  return DioException(
    requestOptions: reqOpts,
    type: DioExceptionType.badResponse,
    response: Response(
      requestOptions: reqOpts,
      statusCode: statusCode,
      data: {
        'detail': {
          'code': code,
          'message': message,
        },
      },
    ),
  );
}

class _FakeHttpClientAdapter implements HttpClientAdapter {
  final Future<ResponseBody> Function(RequestOptions options) handler;
  _FakeHttpClientAdapter(this.handler);

  @override
  void close({bool force = false}) {}

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) =>
      handler(options);
}

class _FakeRecordLockService extends RecordLockService {
  _FakeRecordLockService() : super(Dio());

  int acquireCalls = 0;
  int heartbeatCalls = 0;
  int releaseCalls = 0;
  int statusCalls = 0;
  int forceUnlockCalls = 0;

  final List<bool> heartbeatActiveFlags = <bool>[];
  final List<String?> forceUnlockReasons = <String?>[];
  final List<String> releasedTokens = <String>[];

  Future<RecordLockInfo> Function(String entityType, Object entityId)? onAcquire;
  Future<RecordLockInfo> Function(String lockToken, bool isUserActive)? onHeartbeat;
  Future<RecordLockInfo?> Function(String entityType, Object entityId)? onStatus;
  Future<void> Function(String entityType, Object entityId, String? reason)? onForceUnlock;

  @override
  Future<RecordLockInfo> acquire({
    required String entityType,
    required Object entityId,
  }) async {
    acquireCalls++;
    if (onAcquire != null) return onAcquire!(entityType, entityId);
    return RecordLockInfo(
      lockToken: 'tok-abc-123',
      entityType: entityType,
      entityId: entityId,
      lockedBy: 'me',
      lockedByName: 'Current User',
      lockedAt: DateTime.utc(2026, 12, 27, 8, 30),
      expiresAt: DateTime.utc(2026, 12, 27, 8, 45),
      idleWarningAt: DateTime.utc(2026, 12, 27, 8, 43),
      idleTimeoutAt: DateTime.utc(2026, 12, 27, 8, 45),
      isOwner: true,
    );
  }

  @override
  Future<RecordLockInfo> heartbeat({
    required String entityType,
    required Object entityId,
    required String lockToken,
    required bool isUserActive,
  }) async {
    heartbeatCalls++;
    heartbeatActiveFlags.add(isUserActive);
    if (onHeartbeat != null) return onHeartbeat!(lockToken, isUserActive);
    return RecordLockInfo(
      lockToken: lockToken,
      entityType: entityType,
      entityId: entityId,
      lockedBy: 'me',
      lockedByName: 'Current User',
      lastHeartbeatAt: DateTime.utc(2026, 12, 27, 8, 31),
      expiresAt: DateTime.utc(2026, 12, 27, 8, 46),
      isOwner: true,
    );
  }

  @override
  Future<void> release({
    required String entityType,
    required Object entityId,
    required String lockToken,
  }) async {
    releaseCalls++;
    releasedTokens.add(lockToken);
  }

  @override
  Future<RecordLockInfo?> status({
    required String entityType,
    required Object entityId,
  }) async {
    statusCalls++;
    if (onStatus != null) return onStatus!(entityType, entityId);
    return null;
  }

  @override
  Future<void> forceUnlock({
    required String entityType,
    required Object entityId,
    String? reason,
  }) async {
    forceUnlockCalls++;
    forceUnlockReasons.add(reason);
    if (onForceUnlock != null) {
      await onForceUnlock!(entityType, entityId, reason);
    }
  }
}

Widget _buildBannerHost({
  required Widget banner,
  required Locale locale,
  required PermissionSet permissions,
  List<Override> extraOverrides = const [],
}) {
  return ProviderScope(
    overrides: [
      currentPermissionsProvider.overrideWith((ref) async => permissions),
      ...extraOverrides,
    ],
    child: localizedApp(
      locale: locale,
      home: Scaffold(
        body: Column(
          children: [banner],
        ),
      ),
    ),
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('ApiErrorText lock codes & helpers', () {
    const ar = AppLocalizationsAr();
    const en = AppLocalizationsEn();

    test('exposes frozen lock error codes and predicate helpers', () {
      expect(ApiErrorCode.recordLockedByAnotherUser, 'RECORD_LOCKED_BY_ANOTHER_USER');
      expect(ApiErrorCode.recordLockExpired, 'RECORD_LOCK_EXPIRED');
      expect(ApiErrorCode.recordLockRequired, 'RECORD_LOCK_REQUIRED');
      expect(ApiErrorCode.versionRequired, 'VERSION_REQUIRED');

      final locked = _locked423Error();
      final expired = _structuredError(409, ApiErrorCode.recordLockExpired, 'Expired');
      final required = _structuredError(423, ApiErrorCode.recordLockRequired, 'Lock required');
      final versionReq = _structuredError(428, ApiErrorCode.versionRequired, 'Version required');

      expect(ApiErrorText.isRecordLocked(locked), isTrue);
      expect(ApiErrorText.isLockError(locked), isTrue);
      expect(ApiErrorText.isLockExpired(expired), isTrue);
      expect(ApiErrorText.isLockError(expired), isTrue);
      expect(ApiErrorText.isLockRequired(required), isTrue);
      expect(ApiErrorText.isVersionRequired(versionReq), isTrue);
      expect(ApiErrorText.isLockError(versionReq), isTrue);
    });

    test('renders Arabic and English messages including holder name', () {
      final locked = _locked423Error(lockedByName: 'Sara Hassan');
      expect(ApiErrorText.of(ar, locked), contains('Sara Hassan'));
      expect(ApiErrorText.of(en, locked), contains('Sara Hassan'));
      expect(ApiErrorText.of(en, locked), contains('locked'));

      final expired = _structuredError(409, ApiErrorCode.recordLockExpired, 'Expired');
      expect(ApiErrorText.of(ar, expired), contains('انتهت'));
      expect(ApiErrorText.of(en, expired), contains('expired'));

      final required = _structuredError(423, ApiErrorCode.recordLockRequired, 'Required');
      expect(ApiErrorText.of(ar, required), contains('قفل'));
      expect(ApiErrorText.of(en, required), contains('lock'));

      final versionReq = _structuredError(428, ApiErrorCode.versionRequired, 'Version');
      expect(ApiErrorText.of(ar, versionReq), contains('نسخة'));
      expect(ApiErrorText.of(en, versionReq), contains('version'));

      // Fallback helper works even when catalog params are absent
      expect(
        ApiErrorText.lockMessageForCode(
          ar,
          ApiErrorCode.recordLockedByAnotherUser,
          detail: const {'locked_by_name': 'Sara Hassan'},
        ),
        contains('القراءة فقط'),
      );
      expect(
        ApiErrorText.lockMessageForCode(
          en,
          ApiErrorCode.recordLockedByAnotherUser,
          detail: const {'locked_by_name': 'Sara Hassan'},
        ),
        contains('read-only'),
      );
    });
  });

  group('ApiClient X-Edit-Lock-Token hook & 423 flow', () {
    test('attaches X-Edit-Lock-Token on mutating requests and skips excluded paths', () async {
      final container = ProviderContainer();
      addTearDown(container.dispose);

      final registry = container.read(editLockTokenRegistryProvider);
      registry.setActiveToken('lock-xyz-789');
      registry.registerKeyedToken('import_file:99', 'lock-keyed-99');

      final dio = container.read(dioProvider);
      final capturedHeaders = <String, String?>{};
      dio.httpClientAdapter = _FakeHttpClientAdapter((options) async {
        capturedHeaders['${options.method} ${options.path}'] =
            options.headers[kEditLockTokenHeader]?.toString();
        return ResponseBody.fromString(
          jsonEncode({'ok': true}),
          200,
          headers: {
            Headers.contentTypeHeader: ['application/json'],
          },
        );
      });

      await dio.put<dynamic>('/import-files/10', data: {'notes': 'hi'});
      await dio.get<dynamic>('/import-files/10');
      await dio.get<dynamic>(
        '/import-files/99',
        options: Options(extra: const {kEditLockKeyExtra: 'import_file:99'}),
      );
      await dio.post<dynamic>(
        '/import-files/10',
        data: {'notes': 'override'},
        options: Options(headers: const {kEditLockTokenHeader: 'explicit-tok'}),
      );
      await dio.post<dynamic>(
        '/record-locks/acquire',
        data: {'entity_type': 'import_file', 'entity_id': 10},
      );

      expect(capturedHeaders['PUT /import-files/10'], 'lock-xyz-789');
      expect(capturedHeaders['GET /import-files/10'], isNull);
      expect(capturedHeaders['GET /import-files/99'], 'lock-keyed-99');
      expect(capturedHeaders['POST /import-files/10'], 'explicit-tok');
      expect(capturedHeaders['POST /record-locks/acquire'], isNull);
    });

    test('preserves HTTP 423 Locked response detail cleanly through interceptors', () async {
      final container = ProviderContainer();
      addTearDown(container.dispose);

      final dio = container.read(dioProvider);
      dio.httpClientAdapter = _FakeHttpClientAdapter((options) async {
        return ResponseBody.fromString(
          jsonEncode({
            'detail': {
              'code': ApiErrorCode.recordLockedByAnotherUser,
              'message': 'Locked by another user',
              'locked_by_name': 'Omar',
            },
          }),
          423,
          headers: {
            Headers.contentTypeHeader: ['application/json'],
          },
        );
      });

      DioException? caught;
      try {
        await dio.put<dynamic>('/import-files/42', data: {'notes': 'x'});
      } on DioException catch (e) {
        caught = e;
      }

      expect(caught, isNotNull);
      expect(caught!.response?.statusCode, 423);
      expect(ApiErrorText.isRecordLocked(caught), isTrue);
      expect(ApiErrorText.detail(caught)?['locked_by_name'], 'Omar');
      expect(caught.message, 'Locked by another user');
    });
  });

  group('RecordLockController lifecycle', () {
    const key = RecordLockKey(entityType: 'import_file', entityId: 42);

    test('acquire registers token, heartbeat tracks activity, dispose releases', () async {
      final service = _FakeRecordLockService();
      final registry = EditLockTokenRegistry();
      var currentTime = DateTime.utc(2026, 12, 27, 8, 30);

      final controller = RecordLockController(
        service: service,
        tokenRegistry: registry,
        lockKey: key,
        heartbeatInterval: const Duration(hours: 1),
        idleCheckInterval: const Duration(hours: 1),
        now: () => currentTime,
      );

      final acquired = await controller.acquire();
      expect(acquired, isTrue);
      expect(controller.state.status, RecordLockStatus.lockedByMe);
      expect(controller.state.isOwner, isTrue);
      expect(controller.state.isReadOnly, isFalse);
      expect(registry.tokenForKey(key.registryKey), 'tok-abc-123');
      expect(registry.resolve(RequestOptions(path: '/import-files/42')), 'tok-abc-123');

      // First heartbeat carries initial activity=true, second idle heartbeat carries false.
      await controller.sendHeartbeat();
      await controller.sendHeartbeat();
      expect(service.heartbeatActiveFlags, [true, false]);

      controller.recordUserActivity();
      await controller.sendHeartbeat();
      expect(service.heartbeatActiveFlags.last, isTrue);

      controller.dispose();
      await Future<void>.delayed(Duration.zero);

      expect(registry.tokenForKey(key.registryKey), isNull);
      expect(service.releaseCalls, 1);
      expect(service.releasedTokens, ['tok-abc-123']);
    });

    test('acquire 423 sets lockedByOther read-only state without registering token', () async {
      final service = _FakeRecordLockService()
        ..onAcquire = (_, __) => throw _locked423Error(lockedByName: 'Mona');
      final registry = EditLockTokenRegistry();

      final controller = RecordLockController(
        service: service,
        tokenRegistry: registry,
        lockKey: key,
      );
      addTearDown(controller.dispose);

      final acquired = await controller.acquire();
      expect(acquired, isFalse);
      expect(controller.state.status, RecordLockStatus.lockedByOther);
      expect(controller.state.isReadOnly, isTrue);
      expect(controller.state.lock?.lockedByName, 'Mona');
      expect(controller.state.activeToken, isNull);
      expect(registry.tokenForKey(key.registryKey), isNull);
    });

    test('idle warning at minute 13 clears on activity; auto-releases at minute 15', () async {
      final service = _FakeRecordLockService();
      final registry = EditLockTokenRegistry();
      var currentTime = DateTime.utc(2026, 12, 27, 8, 30);

      final controller = RecordLockController(
        service: service,
        tokenRegistry: registry,
        lockKey: key,
        heartbeatInterval: const Duration(hours: 1),
        idleCheckInterval: const Duration(hours: 1),
        now: () => currentTime,
      );
      addTearDown(controller.dispose);

      await controller.acquire();

      // Minute 12 -> still lockedByMe
      currentTime = currentTime.add(const Duration(minutes: 12));
      await controller.evaluateIdle();
      expect(controller.state.status, RecordLockStatus.lockedByMe);

      // Minute 13 -> idleWarning with 2 minutes left
      currentTime = currentTime.add(const Duration(minutes: 1));
      await controller.evaluateIdle();
      expect(controller.state.status, RecordLockStatus.idleWarning);
      expect(controller.state.isIdleWarning, isTrue);
      expect(controller.state.remainingUntilTimeout, const Duration(minutes: 2));

      // Activity clears idle warning and sends immediate active heartbeat
      controller.recordUserActivity();
      await Future<void>.delayed(Duration.zero);
      expect(controller.state.status, RecordLockStatus.lockedByMe);
      expect(service.heartbeatCalls, 1);
      expect(service.heartbeatActiveFlags.last, isTrue);

      // Idle 15 minutes from last activity -> expired + token unregistered + release called
      currentTime = currentTime.add(const Duration(minutes: 15));
      await controller.evaluateIdle();
      expect(controller.state.status, RecordLockStatus.expired);
      expect(controller.state.isExpired, isTrue);
      expect(controller.state.isReadOnly, isTrue);
      expect(registry.tokenForKey(key.registryKey), isNull);
      expect(service.releaseCalls, 1);
    });

    test('heartbeat 423 and forceUnlock transition state properly', () async {
      final service = _FakeRecordLockService();
      final registry = EditLockTokenRegistry();

      final controller = RecordLockController(
        service: service,
        tokenRegistry: registry,
        lockKey: key,
        heartbeatInterval: const Duration(hours: 1),
        idleCheckInterval: const Duration(hours: 1),
      );
      addTearDown(controller.dispose);

      await controller.acquire();
      service.onHeartbeat = (_, __) => throw _locked423Error(lockedByName: 'Admin');
      await controller.sendHeartbeat();

      expect(controller.state.status, RecordLockStatus.lockedByOther);
      expect(controller.state.lock?.lockedByName, 'Admin');
      expect(registry.tokenForKey(key.registryKey), isNull);

      final ok = await controller.forceUnlock(reason: 'Abandoned session');
      expect(ok, isTrue);
      expect(service.forceUnlockCalls, 1);
      expect(service.forceUnlockReasons, ['Abandoned session']);
      expect(controller.state.status, RecordLockStatus.unlocked);
    });
  });

  group('RecordEditLockBanner widget tests', () {
    final lockedState = RecordLockState(
      status: RecordLockStatus.lockedByOther,
      lock: RecordLockInfo(
        entityType: 'import_file',
        entityId: 42,
        lockedBy: 'ahmed',
        lockedByName: 'أحمد علي',
        lockedAt: DateTime(2026, 12, 27, 10, 15),
        expiresAt: DateTime(2026, 12, 27, 10, 30),
        isOwner: false,
      ),
    );

    testWidgets('hidden when unlocked or owned without warning', (tester) async {
      await tester.pumpWidget(
        _buildBannerHost(
          banner: const RecordEditLockBanner.fromState(
            lockState: RecordLockState(status: RecordLockStatus.unlocked),
          ),
          locale: AppLocales.english,
          permissions: const PermissionSet({'*'}, 'ADMIN'),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('record_edit_lock_banner')), findsNothing);

      await tester.pumpWidget(
        _buildBannerHost(
          banner: const RecordEditLockBanner.fromState(
            lockState: RecordLockState(status: RecordLockStatus.lockedByMe),
          ),
          locale: AppLocales.arabic,
          permissions: const PermissionSet({'*'}, 'ADMIN'),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('record_edit_lock_banner')), findsNothing);
    });

    testWidgets('renders locked-by-other banner in Arabic RTL with editor name, lock time, read-only badge',
        (tester) async {
      await tester.pumpWidget(
        _buildBannerHost(
          banner: RecordEditLockBanner.fromState(lockState: lockedState),
          locale: AppLocales.arabic,
          permissions: const PermissionSet({'import_files.view'}, 'STAFF'),
        ),
      );
      await tester.pumpAndSettle();

      final bannerFinder = find.byKey(const Key('record_edit_lock_banner'));
      expect(bannerFinder, findsOneWidget);
      expect(Directionality.of(tester.element(bannerFinder)), TextDirection.rtl);
      expect(find.textContaining('أحمد علي'), findsOneWidget);
      expect(find.textContaining('2026-12-27 10:15'), findsOneWidget);
      expect(find.byKey(const Key('record_lock_read_only_badge')), findsOneWidget);
      expect(find.text('للقراءة فقط'), findsOneWidget);
      // Non-ADMIN must not see Force Unlock
      expect(find.byKey(const Key('record_lock_force_unlock_btn')), findsNothing);
    });

    testWidgets('renders locked-by-other banner in English LTR', (tester) async {
      await tester.pumpWidget(
        _buildBannerHost(
          banner: RecordEditLockBanner.fromState(
            lockState: RecordLockState(
              status: RecordLockStatus.lockedByOther,
              lock: lockedState.lock!.copyWith(lockedByName: 'Sara Hassan'),
            ),
          ),
          locale: AppLocales.english,
          permissions: const PermissionSet({'import_files.view'}, 'STAFF'),
        ),
      );
      await tester.pumpAndSettle();

      final bannerFinder = find.byKey(const Key('record_edit_lock_banner'));
      expect(bannerFinder, findsOneWidget);
      expect(Directionality.of(tester.element(bannerFinder)), TextDirection.ltr);
      expect(find.textContaining('Sara Hassan'), findsOneWidget);
      expect(find.textContaining('Locked at: 2026-12-27 10:15'), findsOneWidget);
      expect(find.text('Read-only'), findsOneWidget);
      expect(find.byKey(const Key('record_lock_force_unlock_btn')), findsNothing);
    });

    testWidgets('renders minute-13 idle warning and Keep Editing action', (tester) async {
      var keepEditingTapped = false;
      await tester.pumpWidget(
        _buildBannerHost(
          banner: RecordEditLockBanner.fromState(
            lockState: const RecordLockState(
              status: RecordLockStatus.idleWarning,
              idleDuration: Duration(minutes: 13),
              remainingUntilTimeout: Duration(minutes: 2),
            ),
            onKeepEditing: () => keepEditingTapped = true,
          ),
          locale: AppLocales.english,
          permissions: const PermissionSet({'import_files.edit'}, 'STAFF'),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('Inactivity warning'), findsOneWidget);
      expect(find.textContaining('2 min'), findsOneWidget);
      expect(find.byKey(const Key('record_lock_read_only_badge')), findsNothing);

      await tester.tap(find.byKey(const Key('record_lock_keep_editing_btn')));
      await tester.pump();
      expect(keepEditingTapped, isTrue);
    });

    testWidgets('renders minute-15 expired banner with read-only indicator and retry button',
        (tester) async {
      var retried = false;
      await tester.pumpWidget(
        _buildBannerHost(
          banner: RecordEditLockBanner.fromState(
            lockState: const RecordLockState(
              status: RecordLockStatus.expired,
              errorCode: ApiErrorCode.recordLockExpired,
            ),
            onRetryAcquire: () => retried = true,
          ),
          locale: AppLocales.arabic,
          permissions: const PermissionSet({'import_files.edit'}, 'STAFF'),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('انتهت صلاحية قفل التعديل'), findsOneWidget);
      expect(find.text('للقراءة فقط'), findsOneWidget);

      await tester.tap(find.byKey(const Key('record_lock_retry_btn')));
      await tester.pump();
      expect(retried, isTrue);
    });

    testWidgets('ADMIN sees Force Unlock button, opens AppConfirmDialog, cancels cleanly and confirms unlock',
        (tester) async {
      String? capturedReason;
      var unlockCalls = 0;

      await tester.pumpWidget(
        _buildBannerHost(
          banner: RecordEditLockBanner.fromState(
            lockState: lockedState,
            onForceUnlock: (reason) async {
              unlockCalls++;
              capturedReason = reason;
              return true;
            },
          ),
          locale: AppLocales.english,
          permissions: const PermissionSet({'records.force_unlock'}, 'ADMIN'),
        ),
      );
      await tester.pumpAndSettle();

      final forceBtn = find.byKey(const Key('record_lock_force_unlock_btn'));
      expect(forceBtn, findsOneWidget);

      // Cancel path
      await tester.tap(forceBtn);
      await tester.pumpAndSettle();
      expect(find.byType(Dialog), findsOneWidget);
      expect(find.text('Confirm Force Unlock'), findsOneWidget);
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(unlockCalls, 0);

      // Confirm path
      await tester.tap(forceBtn);
      await tester.pumpAndSettle();
      await tester.tap(
        find.descendant(
          of: find.byType(Dialog),
          matching: find.text('Force Unlock'),
        ),
      );
      await tester.pumpAndSettle();
      expect(unlockCalls, 1);
      expect(capturedReason, isNotNull);
      expect(capturedReason!.isNotEmpty, isTrue);
      expect(find.text('Record lock released successfully.'), findsOneWidget);
    });

    testWidgets('bound RecordEditLockBanner triggers controller forceUnlock', (tester) async {
      const key = RecordLockKey(entityType: 'import_file', entityId: 77);
      final fakeService = _FakeRecordLockService()
        ..onAcquire = (_, __) => throw _locked423Error(
              entityId: 77,
              lockedByName: 'Khalid',
            );

      final container = ProviderContainer(
        overrides: [
          currentPermissionsProvider.overrideWith(
            (ref) async => const PermissionSet({'*'}, 'ADMIN'),
          ),
          recordLockServiceProvider.overrideWithValue(fakeService),
        ],
      );
      addTearDown(container.dispose);

      // Acquire -> transitions to lockedByOther
      await container.read(recordLockControllerProvider(key).notifier).acquire();

      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: localizedApp(
            locale: AppLocales.english,
            home: const Scaffold(
              body: Column(
                children: [
                  RecordEditLockBanner(lockKey: key),
                ],
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('Khalid'), findsOneWidget);
      await tester.tap(find.byKey(const Key('record_lock_force_unlock_btn')));
      await tester.pumpAndSettle();
      await tester.tap(
        find.descendant(
          of: find.byType(Dialog),
          matching: find.text('Force Unlock'),
        ),
      );
      await tester.pumpAndSettle();

      expect(fakeService.forceUnlockCalls, 1);
      expect(
        container.read(recordLockControllerProvider(key)).status,
        RecordLockStatus.unlocked,
      );
      expect(find.byKey(const Key('record_edit_lock_banner')), findsNothing);
    });

    test('barrel widgets.dart exports RecordEditLockBanner', () {
      const banner = RecordEditLockBanner.fromState(
        lockState: RecordLockState(status: RecordLockStatus.unlocked),
      );
      expect(banner, isNotNull);
    });
  });
}
