import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../localization/api_error_text.dart';
import '../network/api_client.dart';
import '../network/api_error.dart';

/// Shared constants for pessimistic record edit locking.
class RecordLockConstants {
  RecordLockConstants._();

  static const String headerName = kEditLockTokenHeader;
  static const String forceUnlockPermission = 'records.force_unlock';

  static const Duration heartbeatInterval = Duration(seconds: 60);
  static const Duration idleWarningThreshold = Duration(minutes: 13);
  static const Duration idleTimeoutThreshold = Duration(minutes: 15);
  static const Duration defaultIdleCheckInterval = Duration(seconds: 15);

  static const String acquirePath = '/record-locks/acquire';
  static const String heartbeatPath = '/record-locks/heartbeat';
  static const String releasePath = '/record-locks/release';
  static const String statusPath = '/record-locks/status';
  static const String forceUnlockPath = '/record-locks/force-unlock';
}

/// Unique key identifying a lockable record.
@immutable
class RecordLockKey {
  final String entityType;
  final Object entityId;

  const RecordLockKey({
    required this.entityType,
    required this.entityId,
  });

  /// Stable string representation used in [EditLockTokenRegistry].
  String get registryKey => '$entityType:$entityId';

  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is RecordLockKey &&
          other.entityType == entityType &&
          other.entityId.toString() == entityId.toString());

  @override
  int get hashCode => Object.hash(entityType, entityId.toString());

  @override
  String toString() => 'RecordLockKey($registryKey)';
}

/// Lock payload returned by the backend record-lock endpoints (or 423 detail).
@immutable
class RecordLockInfo {
  final String? lockToken;
  final String entityType;
  final Object entityId;
  final Object? lockedBy;
  final String? lockedByName;
  final DateTime? lockedAt;
  final DateTime? lastHeartbeatAt;
  final DateTime? expiresAt;
  final DateTime? idleWarningAt;
  final DateTime? idleTimeoutAt;
  final bool isOwner;

  const RecordLockInfo({
    this.lockToken,
    required this.entityType,
    required this.entityId,
    this.lockedBy,
    this.lockedByName,
    this.lockedAt,
    this.lastHeartbeatAt,
    this.expiresAt,
    this.idleWarningAt,
    this.idleTimeoutAt,
    this.isOwner = false,
  });

  factory RecordLockInfo.fromJson(
    Map<String, dynamic> json, {
    String? fallbackEntityType,
    Object? fallbackEntityId,
    bool? fallbackIsOwner,
  }) {
    final token = _parseNonEmptyString(json['lock_token']);
    final isOwnerVal = json['is_owner'] is bool
        ? json['is_owner'] as bool
        : (fallbackIsOwner ?? (token != null));

    return RecordLockInfo(
      lockToken: token,
      entityType: _parseNonEmptyString(json['entity_type']) ?? fallbackEntityType ?? '',
      entityId: json['entity_id'] ?? fallbackEntityId ?? '',
      lockedBy: json['locked_by'],
      lockedByName: _parseNonEmptyString(json['locked_by_name']),
      lockedAt: _parseDateTime(json['locked_at']),
      lastHeartbeatAt: _parseDateTime(json['last_heartbeat_at']),
      expiresAt: _parseDateTime(json['expires_at']),
      idleWarningAt: _parseDateTime(json['idle_warning_at']),
      idleTimeoutAt: _parseDateTime(json['idle_timeout_at']),
      isOwner: isOwnerVal,
    );
  }

  /// Parses an HTTP 423 `RECORD_LOCKED_BY_ANOTHER_USER` error into lock info.
  static RecordLockInfo? fromLockedError(
    Object error, {
    required String entityType,
    required Object entityId,
  }) {
    final detail = ApiErrorText.detail(error);
    if (detail == null) {
      if (error is DioException && error.response?.statusCode == 423) {
        return RecordLockInfo(
          entityType: entityType,
          entityId: entityId,
          isOwner: false,
        );
      }
      return null;
    }
    return RecordLockInfo.fromJson(
      detail,
      fallbackEntityType: entityType,
      fallbackEntityId: entityId,
      fallbackIsOwner: false,
    );
  }

  /// Human-readable name of the user holding the lock.
  String displayLockedBy({required bool isArabic}) {
    final name = lockedByName?.trim();
    if (name != null && name.isNotEmpty) return name;
    final by = lockedBy?.toString().trim();
    if (by != null && by.isNotEmpty) return by;
    return isArabic ? 'مستخدم آخر' : 'Another user';
  }

  RecordLockInfo copyWith({
    String? lockToken,
    Object? lockedBy,
    String? lockedByName,
    DateTime? lockedAt,
    DateTime? lastHeartbeatAt,
    DateTime? expiresAt,
    DateTime? idleWarningAt,
    DateTime? idleTimeoutAt,
    bool? isOwner,
  }) {
    return RecordLockInfo(
      lockToken: lockToken ?? this.lockToken,
      entityType: entityType,
      entityId: entityId,
      lockedBy: lockedBy ?? this.lockedBy,
      lockedByName: lockedByName ?? this.lockedByName,
      lockedAt: lockedAt ?? this.lockedAt,
      lastHeartbeatAt: lastHeartbeatAt ?? this.lastHeartbeatAt,
      expiresAt: expiresAt ?? this.expiresAt,
      idleWarningAt: idleWarningAt ?? this.idleWarningAt,
      idleTimeoutAt: idleTimeoutAt ?? this.idleTimeoutAt,
      isOwner: isOwner ?? this.isOwner,
    );
  }

  static String? _parseNonEmptyString(Object? value) {
    final s = value?.toString().trim();
    return (s == null || s.isEmpty) ? null : s;
  }

  static DateTime? _parseDateTime(Object? value) {
    if (value == null) return null;
    if (value is DateTime) return value;
    final s = value.toString().trim();
    if (s.isEmpty) return null;
    return DateTime.tryParse(s);
  }
}

/// Lifecycle state of an edit lock for a single record.
enum RecordLockStatus {
  unlocked,
  acquiring,
  lockedByMe,
  lockedByOther,
  idleWarning,
  expired,
  error,
}

/// Immutable UI/controller state for a record edit lock.
@immutable
class RecordLockState {
  final RecordLockStatus status;
  final RecordLockInfo? lock;
  final String? errorCode;
  final String? errorMessage;
  final Duration idleDuration;
  final Duration? remainingUntilTimeout;
  final bool isSubmittingForceUnlock;

  const RecordLockState({
    this.status = RecordLockStatus.unlocked,
    this.lock,
    this.errorCode,
    this.errorMessage,
    this.idleDuration = Duration.zero,
    this.remainingUntilTimeout,
    this.isSubmittingForceUnlock = false,
  });

  bool get isOwner =>
      status == RecordLockStatus.lockedByMe ||
      status == RecordLockStatus.idleWarning;

  bool get isLockedByOther => status == RecordLockStatus.lockedByOther;
  bool get isIdleWarning => status == RecordLockStatus.idleWarning;
  bool get isExpired => status == RecordLockStatus.expired;

  /// True when the screen should render its form in read-only mode.
  bool get isReadOnly => isLockedByOther || isExpired;

  /// Active lock token owned by the current user, or `null`.
  String? get activeToken => isOwner ? lock?.lockToken : null;

  RecordLockState copyWith({
    RecordLockStatus? status,
    RecordLockInfo? lock,
    bool clearLock = false,
    String? errorCode,
    bool clearError = false,
    String? errorMessage,
    Duration? idleDuration,
    Duration? remainingUntilTimeout,
    bool clearRemaining = false,
    bool? isSubmittingForceUnlock,
  }) {
    return RecordLockState(
      status: status ?? this.status,
      lock: clearLock ? null : (lock ?? this.lock),
      errorCode: clearError ? null : (errorCode ?? this.errorCode),
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
      idleDuration: idleDuration ?? this.idleDuration,
      remainingUntilTimeout: clearRemaining
          ? null
          : (remainingUntilTimeout ?? this.remainingUntilTimeout),
      isSubmittingForceUnlock:
          isSubmittingForceUnlock ?? this.isSubmittingForceUnlock,
    );
  }
}

/// Thin HTTP client wrapping the frozen `/api/v1/record-locks/*` contract.
class RecordLockService {
  final Dio _dio;

  const RecordLockService(this._dio);

  Future<RecordLockInfo> acquire({
    required String entityType,
    required Object entityId,
  }) async {
    final response = await _dio.post<dynamic>(
      RecordLockConstants.acquirePath,
      data: <String, dynamic>{
        'entity_type': entityType,
        'entity_id': entityId,
      },
    );
    final map = _asMap(response.data);
    return RecordLockInfo.fromJson(
      map,
      fallbackEntityType: entityType,
      fallbackEntityId: entityId,
      fallbackIsOwner: true,
    );
  }

  Future<RecordLockInfo> heartbeat({
    required String entityType,
    required Object entityId,
    required String lockToken,
    required bool isUserActive,
  }) async {
    final response = await _dio.post<dynamic>(
      RecordLockConstants.heartbeatPath,
      data: <String, dynamic>{
        'entity_type': entityType,
        'entity_id': entityId,
        'lock_token': lockToken,
        'is_user_active': isUserActive,
      },
    );
    final map = _asMap(response.data);
    return RecordLockInfo.fromJson(
      map,
      fallbackEntityType: entityType,
      fallbackEntityId: entityId,
      fallbackIsOwner: true,
    );
  }

  Future<void> release({
    required String entityType,
    required Object entityId,
    required String lockToken,
  }) async {
    await _dio.post<dynamic>(
      RecordLockConstants.releasePath,
      data: <String, dynamic>{
        'entity_type': entityType,
        'entity_id': entityId,
        'lock_token': lockToken,
      },
    );
  }

  Future<RecordLockInfo?> status({
    required String entityType,
    required Object entityId,
  }) async {
    final response = await _dio.get<dynamic>(
      RecordLockConstants.statusPath,
      queryParameters: <String, dynamic>{
        'entity_type': entityType,
        'entity_id': entityId,
      },
    );
    final data = response.data;
    if (data == null) return null;
    final map = _asMap(data);
    if (map.isEmpty) return null;
    if (map['is_locked'] == false || map['locked'] == false) {
      return null;
    }
    final nestedLock = map['lock'];
    final lockMap = nestedLock is Map
        ? Map<String, dynamic>.from(nestedLock)
        : map;
    if (lockMap['locked_by'] == null &&
        lockMap['locked_by_name'] == null &&
        lockMap['lock_token'] == null) {
      return null;
    }
    return RecordLockInfo.fromJson(
      lockMap,
      fallbackEntityType: entityType,
      fallbackEntityId: entityId,
    );
  }

  Future<void> forceUnlock({
    required String entityType,
    required Object entityId,
    String? reason,
  }) async {
    await _dio.post<dynamic>(
      RecordLockConstants.forceUnlockPath,
      data: <String, dynamic>{
        'entity_type': entityType,
        'entity_id': entityId,
        if (reason != null && reason.trim().isNotEmpty) 'reason': reason.trim(),
      },
    );
  }

  static Map<String, dynamic> _asMap(dynamic data) {
    if (data is Map<String, dynamic>) return data;
    if (data is Map) return Map<String, dynamic>.from(data);
    return const <String, dynamic>{};
  }
}

/// Manages acquire, 60s heartbeat, minute-13 idle warning, minute-15
/// auto-release, status check, force-unlock, and automatic dispose release.
class RecordLockController extends StateNotifier<RecordLockState> {
  final RecordLockService _service;
  final EditLockTokenRegistry _tokenRegistry;
  final RecordLockKey lockKey;
  final Duration heartbeatInterval;
  final Duration idleWarningThreshold;
  final Duration idleTimeoutThreshold;
  final Duration idleCheckInterval;
  final DateTime Function() _now;
  final bool syncActiveToken;

  Timer? _heartbeatTimer;
  Timer? _idleTimer;
  DateTime? _lastActivityAt;
  bool _hadActivitySinceHeartbeat = false;
  bool _isReleasingForTimeout = false;
  bool _disposed = false;

  RecordLockController({
    required RecordLockService service,
    required EditLockTokenRegistry tokenRegistry,
    required this.lockKey,
    this.heartbeatInterval = RecordLockConstants.heartbeatInterval,
    this.idleWarningThreshold = RecordLockConstants.idleWarningThreshold,
    this.idleTimeoutThreshold = RecordLockConstants.idleTimeoutThreshold,
    this.idleCheckInterval = RecordLockConstants.defaultIdleCheckInterval,
    DateTime Function()? now,
    this.syncActiveToken = true,
  })  : _service = service,
        _tokenRegistry = tokenRegistry,
        _now = now ?? DateTime.now,
        super(const RecordLockState());

  /// Attempts to acquire an edit lock for [lockKey].
  ///
  /// Returns `true` when acquired (or already owned), `false` when locked by
  /// another user or on error.
  Future<bool> acquire() async {
    if (_disposed) return false;
    state = state.copyWith(
      status: RecordLockStatus.acquiring,
      clearError: true,
      idleDuration: Duration.zero,
      clearRemaining: true,
    );
    try {
      final info = await _service.acquire(
        entityType: lockKey.entityType,
        entityId: lockKey.entityId,
      );
      if (_disposed) {
        final token = info.lockToken;
        if (token != null && token.isNotEmpty) {
          unawaited(_bestEffortRelease(token));
        }
        return false;
      }

      if (!info.isOwner) {
        _stopTimers();
        _unregisterToken(info.lockToken);
        state = state.copyWith(
          status: RecordLockStatus.lockedByOther,
          lock: info,
          clearError: true,
          clearRemaining: true,
        );
        return false;
      }

      _lastActivityAt = _now();
      _hadActivitySinceHeartbeat = true;
      _isReleasingForTimeout = false;
      _registerToken(info.lockToken);
      state = state.copyWith(
        status: RecordLockStatus.lockedByMe,
        lock: info,
        clearError: true,
        idleDuration: Duration.zero,
        remainingUntilTimeout: idleTimeoutThreshold,
      );
      _startTimers();
      return true;
    } catch (error) {
      if (_disposed) return false;
      if (ApiErrorText.isRecordLocked(error)) {
        _stopTimers();
        _unregisterToken(state.lock?.lockToken);
        final lockedInfo = RecordLockInfo.fromLockedError(
          error,
          entityType: lockKey.entityType,
          entityId: lockKey.entityId,
        );
        state = state.copyWith(
          status: RecordLockStatus.lockedByOther,
          lock: lockedInfo,
          errorCode: ApiErrorText.code(error) ?? ApiErrorCode.recordLockedByAnotherUser,
          errorMessage: ApiError.message(error),
          clearRemaining: true,
        );
        return false;
      }
      state = state.copyWith(
        status: RecordLockStatus.error,
        errorCode: ApiErrorText.code(error),
        errorMessage: ApiError.message(error),
        clearRemaining: true,
      );
      return false;
    }
  }

  /// Checks current lock status without acquiring a lock.
  Future<RecordLockInfo?> checkStatus() async {
    if (_disposed) return null;
    try {
      final info = await _service.status(
        entityType: lockKey.entityType,
        entityId: lockKey.entityId,
      );
      if (_disposed) return null;
      if (info == null) {
        if (!state.isOwner) {
          state = state.copyWith(
            status: RecordLockStatus.unlocked,
            clearLock: true,
            clearError: true,
            clearRemaining: true,
          );
        }
        return null;
      }
      if (info.isOwner && info.lockToken != null) {
        _registerToken(info.lockToken);
        state = state.copyWith(
          status: state.isIdleWarning
              ? RecordLockStatus.idleWarning
              : RecordLockStatus.lockedByMe,
          lock: info,
          clearError: true,
        );
      } else if (!state.isOwner) {
        state = state.copyWith(
          status: RecordLockStatus.lockedByOther,
          lock: info,
          clearError: true,
          clearRemaining: true,
        );
      }
      return info;
    } catch (error) {
      if (_disposed) return null;
      state = state.copyWith(
        errorCode: ApiErrorText.code(error),
        errorMessage: ApiError.message(error),
      );
      return null;
    }
  }

  /// Records user activity (pointer, keyboard, field edit) to keep the lock
  /// alive and clear the minute-13 idle warning.
  void recordUserActivity({bool sendImmediateHeartbeat = false}) {
    if (_disposed || !state.isOwner) return;
    _lastActivityAt = _now();
    _hadActivitySinceHeartbeat = true;
    final wasWarning = state.isIdleWarning;
    state = state.copyWith(
      status: RecordLockStatus.lockedByMe,
      idleDuration: Duration.zero,
      remainingUntilTimeout: idleTimeoutThreshold,
    );
    if (sendImmediateHeartbeat || wasWarning) {
      unawaited(sendHeartbeat());
    }
  }

  /// Sends a heartbeat immediately (also invoked every [heartbeatInterval]).
  Future<void> sendHeartbeat() async {
    if (_disposed || !state.isOwner) return;
    final token = state.lock?.lockToken;
    if (token == null || token.isEmpty) return;

    final activeFlag = _hadActivitySinceHeartbeat;
    _hadActivitySinceHeartbeat = false;

    try {
      final updated = await _service.heartbeat(
        entityType: lockKey.entityType,
        entityId: lockKey.entityId,
        lockToken: token,
        isUserActive: activeFlag,
      );
      if (_disposed) return;
      state = state.copyWith(
        lock: updated.copyWith(lockToken: updated.lockToken ?? token),
        clearError: true,
      );
    } catch (error) {
      if (_disposed) return;
      if (ApiErrorText.isRecordLocked(error)) {
        _stopTimers();
        _unregisterToken(token);
        state = state.copyWith(
          status: RecordLockStatus.lockedByOther,
          lock: RecordLockInfo.fromLockedError(
            error,
            entityType: lockKey.entityType,
            entityId: lockKey.entityId,
          ),
          errorCode: ApiErrorText.code(error) ?? ApiErrorCode.recordLockedByAnotherUser,
          errorMessage: ApiError.message(error),
          clearRemaining: true,
        );
      } else if (ApiErrorText.isLockExpired(error) ||
          ApiErrorText.isLockRequired(error) ||
          (error is DioException && error.response?.statusCode == 410)) {
        _stopTimers();
        _unregisterToken(token);
        state = state.copyWith(
          status: RecordLockStatus.expired,
          errorCode: ApiErrorText.code(error) ?? ApiErrorCode.recordLockExpired,
          errorMessage: ApiError.message(error),
          clearRemaining: true,
        );
      } else {
        // Restore activity flag so transient failures still report activity next tick.
        if (activeFlag) _hadActivitySinceHeartbeat = true;
      }
    }
  }

  /// Evaluates elapsed idle duration against warning (13m) and timeout (15m).
  ///
  /// Exposed with [evaluateIdle] so tests can verify exact minute-13 / minute-15
  /// transitions deterministically without waiting 15 real minutes.
  @visibleForTesting
  Future<void> evaluateIdle() async {
    if (_disposed || !state.isOwner || _isReleasingForTimeout) return;
    final lastActivity = _lastActivityAt;
    if (lastActivity == null) return;

    final elapsed = _now().difference(lastActivity);
    if (elapsed >= idleTimeoutThreshold) {
      _isReleasingForTimeout = true;
      final token = state.lock?.lockToken;
      _stopTimers();
      _unregisterToken(token);
      state = state.copyWith(
        status: RecordLockStatus.expired,
        idleDuration: elapsed,
        remainingUntilTimeout: Duration.zero,
        errorCode: ApiErrorCode.recordLockExpired,
      );
      if (token != null && token.isNotEmpty) {
        await _bestEffortRelease(token);
      }
      _isReleasingForTimeout = false;
      return;
    }

    final remaining = idleTimeoutThreshold - elapsed;
    if (elapsed >= idleWarningThreshold) {
      state = state.copyWith(
        status: RecordLockStatus.idleWarning,
        idleDuration: elapsed,
        remainingUntilTimeout: remaining,
      );
    } else if (state.idleDuration != elapsed ||
        state.remainingUntilTimeout != remaining) {
      state = state.copyWith(
        idleDuration: elapsed,
        remainingUntilTimeout: remaining,
      );
    }
  }

  /// Explicitly releases the current lock if owned.
  Future<void> release() async {
    final token = state.lock?.lockToken;
    _stopTimers();
    _unregisterToken(token);
    if (!_disposed) {
      state = const RecordLockState(status: RecordLockStatus.unlocked);
    }
    if (token != null && token.isNotEmpty) {
      await _bestEffortRelease(token);
    }
  }

  /// Forces removal of an existing lock (backend requires `records.force_unlock` / ADMIN).
  Future<bool> forceUnlock({String? reason}) async {
    if (_disposed) return false;
    state = state.copyWith(isSubmittingForceUnlock: true, clearError: true);
    try {
      await _service.forceUnlock(
        entityType: lockKey.entityType,
        entityId: lockKey.entityId,
        reason: reason,
      );
      if (_disposed) return true;
      _stopTimers();
      _unregisterToken(state.lock?.lockToken);
      state = const RecordLockState(status: RecordLockStatus.unlocked);
      return true;
    } catch (error) {
      if (_disposed) return false;
      state = state.copyWith(
        isSubmittingForceUnlock: false,
        errorCode: ApiErrorText.code(error),
        errorMessage: ApiError.message(error),
      );
      rethrow;
    }
  }

  void _startTimers() {
    _stopTimers();
    _heartbeatTimer = Timer.periodic(
      heartbeatInterval,
      (_) => unawaited(sendHeartbeat()),
    );
    _idleTimer = Timer.periodic(
      idleCheckInterval,
      (_) => unawaited(evaluateIdle()),
    );
  }

  void _stopTimers() {
    _heartbeatTimer?.cancel();
    _heartbeatTimer = null;
    _idleTimer?.cancel();
    _idleTimer = null;
  }

  void _registerToken(String? token) {
    if (token == null || token.isEmpty) return;
    _tokenRegistry.registerKeyedToken(lockKey.registryKey, token);
    if (syncActiveToken) {
      _tokenRegistry.setActiveToken(token);
    }
  }

  void _unregisterToken(String? token) {
    _tokenRegistry.unregisterKeyedToken(
      lockKey.registryKey,
      expectedToken: token,
    );
    if (syncActiveToken) {
      _tokenRegistry.clearActiveToken(token);
    }
  }

  Future<void> _bestEffortRelease(String token) async {
    try {
      await _service.release(
        entityType: lockKey.entityType,
        entityId: lockKey.entityId,
        lockToken: token,
      );
    } catch (_) {
      // Best-effort release on timeout/dispose must never crash teardown.
    }
  }

  @override
  void dispose() {
    final token = state.activeToken;
    _disposed = true;
    _stopTimers();
    _unregisterToken(token);
    if (token != null && token.isNotEmpty) {
      unawaited(_bestEffortRelease(token));
    }
    super.dispose();
  }
}

/// Provides the shared [RecordLockService] backed by [dioProvider].
final recordLockServiceProvider = Provider<RecordLockService>(
  (ref) => RecordLockService(ref.read(dioProvider)),
);

/// Family controller managing pessimistic edit lock state per record.
final recordLockControllerProvider = StateNotifierProvider.autoDispose
    .family<RecordLockController, RecordLockState, RecordLockKey>(
  (ref, key) => RecordLockController(
    service: ref.read(recordLockServiceProvider),
    tokenRegistry: ref.read(editLockTokenRegistryProvider),
    lockKey: key,
    syncActiveToken: false,
  ),
);
