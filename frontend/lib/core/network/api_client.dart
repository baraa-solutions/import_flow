import 'dart:async';
import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../features/auth/providers/auth_provider.dart';
import '../constants/api_constants.dart';
import '../performance/client_diagnostics_service.dart';
import '../services/backend_launcher.dart';
import 'api_error.dart';
import 'network_security.dart';

const String _kAuthRetriedExtraKey = '_auth_retried';
const String _kProactiveRefreshTransientFailKey =
    '_proactive_refresh_transient_fail';

/// HTTP header used to send the active pessimistic edit-lock token.
const String kEditLockTokenHeader = 'X-Edit-Lock-Token';

/// Optional `RequestOptions.extra` key specifying which keyed lock token to attach.
const String kEditLockKeyExtra = 'edit_lock_key';

/// Signature for resolving an edit-lock token dynamically per outgoing request.
typedef EditLockTokenResolver = String? Function(RequestOptions options);

/// Registry hook allowing edit-lock controllers/screens to register active
/// `X-Edit-Lock-Token` values without coupling [api_client.dart] to feature code.
class EditLockTokenRegistry {
  String? _activeToken;
  EditLockTokenResolver? _resolver;
  final Map<String, String> _keyedTokens = <String, String>{};

  /// Registers a dynamic per-request resolver (checked before fallback token).
  void setResolver(EditLockTokenResolver? resolver) {
    _resolver = resolver;
  }

  /// Sets or clears a fallback active token for the currently edited record.
  void setActiveToken(String? token) {
    final cleaned = token?.trim();
    _activeToken = (cleaned == null || cleaned.isEmpty) ? null : cleaned;
  }

  /// Clears the fallback active token only if it matches [token].
  void clearActiveToken(String? token) {
    if (token == null) return;
    if (_activeToken == token.trim()) {
      _activeToken = null;
    }
  }

  /// Registers a lock token under a logical record key (e.g. `import_file:42`).
  void registerKeyedToken(String key, String token) {
    final cleaned = token.trim();
    if (cleaned.isEmpty) return;
    _keyedTokens[key] = cleaned;
  }

  /// Removes a keyed lock token (optionally only when matching [expectedToken]).
  void unregisterKeyedToken(String key, {String? expectedToken}) {
    if (expectedToken != null && _keyedTokens[key] != expectedToken.trim()) {
      return;
    }
    _keyedTokens.remove(key);
  }

  /// Returns the registered token for [key], if any.
  String? tokenForKey(String key) => _keyedTokens[key];

  /// Resolves the `X-Edit-Lock-Token` to attach for [options], or `null`.
  String? resolve(RequestOptions options) {
    final extraKey = options.extra[kEditLockKeyExtra]?.toString();
    if (extraKey != null && extraKey.isNotEmpty) {
      final keyed = _keyedTokens[extraKey]?.trim();
      return (keyed != null && keyed.isNotEmpty) ? keyed : null;
    }
    final resolved = _resolver?.call(options)?.trim();
    if (resolved != null && resolved.isNotEmpty) {
      return resolved;
    }
    final targetKey = resolveEditLockRegistryKey(options);
    if (targetKey != null) {
      final exact = _keyedTokens[targetKey]?.trim();
      if (exact != null && exact.isNotEmpty) {
        return exact;
      }
      // Support singular legacy alias (e.g. `import_file:42` for `/import-files/42`).
      final legacyAlias = _singularAliasForKey(targetKey);
      if (legacyAlias != null) {
        final aliasTok = _keyedTokens[legacyAlias]?.trim();
        if (aliasTok != null && aliasTok.isNotEmpty) {
          return aliasTok;
        }
      }
      // Never poison an unrelated entity with a fallback token when scoped locks exist.
      if (_activeToken == null) {
        return null;
      }
    } else if (_activeToken == null) {
      return null;
    }
    final fallback = _activeToken?.trim();
    if (fallback != null && fallback.isNotEmpty) {
      return fallback;
    }
    return null;
  }

  static String? _singularAliasForKey(String registryKey) {
    final idx = registryKey.indexOf(':');
    if (idx <= 0) return null;
    final entityType = registryKey.substring(0, idx);
    final entityId = registryKey.substring(idx + 1);
    const aliases = <String, String>{
      'import_files': 'import_file',
      'customs_clearance_records': 'customs_clearance',
      'acid_registration_sessions': 'acid_session',
      'banking_document_sessions': 'banking_document',
      'file_closure_records': 'file_closure',
      'financial_settlement_records': 'financial_settlement',
    };
    final mapped = aliases[entityType];
    return mapped == null ? null : '$mapped:$entityId';
  }

  /// Clears all registered hooks and tokens.
  void clearAll() {
    _activeToken = null;
    _resolver = null;
    _keyedTokens.clear();
  }
}

/// Resolves the canonical `BATCH-D-BE` lock key (`entity_type:entity_id`) from [options].
String? resolveEditLockRegistryKey(RequestOptions options) {
  final rawPath = options.path.split('?').first;
  String normalized = rawPath.trim();
  // Strip scheme/host if a full URL (e.g. from ApiConstants.baseUrl) was passed.
  final uri = Uri.tryParse(normalized);
  if (uri != null && uri.hasAuthority) {
    normalized = uri.path;
  }
  if (normalized.startsWith('/api/v1/')) {
    normalized = normalized.substring('/api/v1'.length);
  } else if (normalized.startsWith('api/v1/')) {
    normalized = '/${normalized.substring('api/v1/'.length)}';
  } else if (!normalized.startsWith('/')) {
    normalized = '/$normalized';
  }
  final segments = normalized.split('/').where((s) => s.isNotEmpty).toList();
  if (segments.isEmpty) return null;

  String? numericOrId(int idx) {
    if (idx >= segments.length) return null;
    final seg = segments[idx].trim();
    if (seg.isEmpty) return null;
    return seg;
  }

  final first = segments[0];
  if (first == 'import-files') {
    final id = numericOrId(1);
    return id != null ? 'import_files:$id' : null;
  }
  if (first == 'customs-clearance') {
    if (segments.length >= 3 && segments[1] == 'invoices') {
      return 'clearance_expense_invoices:${segments[2]}';
    }
    if (segments.length >= 3 && segments[1] == 'adjustments') {
      return 'customs_declaration_adjustments:${segments[2]}';
    }
    if (segments.length >= 3 &&
        (segments[1] == 'lock-declaration' ||
            segments[1] == 'exemption-resolution') &&
        RegExp(r'^\d+$').hasMatch(segments[2])) {
      return 'customs_clearance_records:${segments[2]}';
    }
    if (segments.length >= 2 && RegExp(r'^\d+$').hasMatch(segments[1])) {
      return 'customs_clearance_records:${segments[1]}';
    }
    // Body-keyed action endpoints (tariff-coding, bank-link-accepted, pay-duty, release, etc.)
    final data = options.data;
    if (data is Map) {
      final ccId = data['customs_clearance_id'] ?? data['clearance_id'];
      if (ccId != null && ccId.toString().trim().isNotEmpty) {
        return 'customs_clearance_records:${ccId.toString().trim()}';
      }
    }
    return null;
  }
  if (first == 'import-documentation') {
    if (segments.length >= 3 && segments[1] == 'acid-sessions') {
      return 'acid_registration_sessions:${segments[2]}';
    }
    if (segments.length >= 3 && segments[1] == 'banking-documents') {
      return 'banking_document_sessions:${segments[2]}';
    }
    return null;
  }
  if (first == 'bank-form4') {
    if (segments.length >= 2 && RegExp(r'^\d+$').hasMatch(segments[1])) {
      return 'bank_form4_records:${segments[1]}';
    }
    return null;
  }
  if (first == 'logistics-invoices') {
    if (segments.length >= 3 && segments[1] == 'advances') {
      return 'clearance_advance_payments:${segments[2]}';
    }
    if (segments.length >= 2 && RegExp(r'^\d+$').hasMatch(segments[1])) {
      return 'logistics_service_invoices:${segments[1]}';
    }
    return null;
  }
  if (first == 'file-closure') {
    if (segments.length >= 2 && RegExp(r'^\d+$').hasMatch(segments[1])) {
      return 'file_closure_records:${segments[1]}';
    }
    return null;
  }
  if (first == 'financial-settlement') {
    if (segments.length >= 2 && RegExp(r'^\d+$').hasMatch(segments[1])) {
      return 'financial_settlement_records:${segments[1]}';
    }
    return null;
  }
  return null;
}

/// Shared registry used by [dioProvider] and [uploadDioProvider] to attach
/// `X-Edit-Lock-Token` headers when an edit lock is active.
final editLockTokenRegistryProvider = Provider<EditLockTokenRegistry>(
  (ref) => EditLockTokenRegistry(),
);

bool _isEditLockExcludedPath(String rawPath) {
  if (_isAuthRefreshExcludedPath(rawPath)) return true;
  final cleanPath = rawPath.split('?').first.toLowerCase();
  return cleanPath.startsWith('record-locks/') ||
      cleanPath.startsWith('/record-locks/') ||
      cleanPath.contains('/record-locks/');
}

bool _isMutatingMethod(String method) {
  switch (method.toUpperCase()) {
    case 'POST':
    case 'PUT':
    case 'PATCH':
    case 'DELETE':
      return true;
    default:
      return false;
  }
}

bool _hasHeaderIgnoreCase(Map<String, dynamic> headers, String headerName) {
  final target = headerName.toLowerCase();
  for (final entry in headers.entries) {
    if (entry.key.toLowerCase() == target) {
      final value = entry.value?.toString().trim();
      return value != null && value.isNotEmpty;
    }
  }
  return false;
}

bool _isAuthRefreshExcludedPath(String rawPath) {
  final cleanPath = rawPath.split('?').first.toLowerCase();
  return cleanPath == 'auth/login' ||
      cleanPath.endsWith('/auth/login') ||
      cleanPath == 'auth/refresh' ||
      cleanPath.endsWith('/auth/refresh') ||
      cleanPath == 'auth/logout' ||
      cleanPath.endsWith('/auth/logout');
}

String? _extractBearerToken(Object? rawHeader) {
  if (rawHeader == null) return null;
  final text = rawHeader.toString().trim();
  if (text.length <= 7) return null;
  if (text.substring(0, 7).toLowerCase() != 'bearer ') return null;
  final token = text.substring(7).trim();
  return token.isEmpty ? null : token;
}

const String kSessionRenewedRetryMessage =
    'تم تجديد الجلسة تلقائياً. يرجى إعادة المحاولة.';

dynamic _cloneRetryBody(dynamic data) {
  if (data is FormData) {
    return _prepareRetryFormData(data);
  }
  return data;
}

/// Clones a [FormData] body for a single 401 retry and verifies synchronously
/// that each [MultipartFile] stream can be listened to again.
///
/// Deprecated single-subscription `MultipartFile(stream, length)` instances
/// throw [StateError] here before a truncated retry ever hits the network.
FormData _prepareRetryFormData(FormData original) {
  final cloned = FormData(
    boundaryName: original.boundaryName,
    camelCaseContentDisposition: original.camelCaseContentDisposition,
  );
  cloned.fields.addAll(original.fields);
  final openSubs = <StreamSubscription<Uint8List>>[];
  try {
    for (final entry in original.files) {
      final fileClone = entry.value.clone();
      final stream = fileClone.finalize();
      late StreamController<List<int>> proxy;
      StreamSubscription<Uint8List>? sub;
      proxy = StreamController<List<int>>(
        onListen: () => sub?.resume(),
        onPause: () => sub?.pause(),
        onResume: () => sub?.resume(),
        onCancel: () => sub?.cancel(),
      );
      sub = stream.listen(
        proxy.add,
        onError: proxy.addError,
        onDone: proxy.close,
      );
      sub.pause();
      openSubs.add(sub);
      cloned.files.add(
        MapEntry(
          entry.key,
          MultipartFile.fromStream(
            () => proxy.stream,
            fileClone.length,
            filename: fileClone.filename,
            contentType: fileClone.contentType,
            headers: fileClone.headers,
          ),
        ),
      );
    }
    return cloned;
  } catch (_) {
    for (final sub in openSubs) {
      unawaited(sub.cancel());
    }
    rethrow;
  }
}

void _attachAuthInterceptors(
  Dio dio,
  Ref ref, {
  bool enableDebugLogging = false,
}) {
  // Configure TLS certificate validation for LAN / local HTTPS
  configureDioTls(dio);

  // Self-heal the local backend on connection errors (see backend_launcher.dart).
  dio.interceptors.add(BackendRecoveryInterceptor(() => ref.read(backendLauncherProvider)));

  // ── Auth Token & Role Header & X-Request-ID Interceptor ───────
  dio.interceptors.add(
    InterceptorsWrapper(
      onRequest: (options, handler) async {
        try {
          // Prevent /api/v1/api/v1/ path doubling trap before excluded-path check
          if (options.path.startsWith('/api/v1/')) {
            options.path = options.path.substring(7);
          } else if (options.path.startsWith('api/v1/')) {
            options.path = options.path.substring(6);
          }

          if (!_isAuthRefreshExcludedPath(options.path)) {
            final outcome =
                await ref.read(authProvider.notifier).ensureFreshToken();
            if (outcome == TokenRefreshOutcome.transientError) {
              options.extra[_kProactiveRefreshTransientFailKey] = true;
            } else if (outcome == TokenRefreshOutcome.authRejected) {
              handler.reject(
                DioException(
                  requestOptions: options,
                  type: DioExceptionType.badResponse,
                  response: Response(
                    requestOptions: options,
                    statusCode: 401,
                    data: {'detail': 'Session expired'},
                  ),
                  message: ref.read(authProvider).errorMessage,
                ),
              );
              return;
            }
          }

          final authState = ref.read(authProvider);
          if (authState.token != null && authState.token!.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer ${authState.token}';
          }
          if (authState.user != null) {
            options.headers['x-user-role'] = authState.user!.role;
            options.headers['x-user-name'] = authState.user!.username;
          }
          // Attach active pessimistic edit-lock token when registered for this request.
          if (!_isEditLockExcludedPath(options.path) &&
              !_hasHeaderIgnoreCase(options.headers, kEditLockTokenHeader) &&
              (_isMutatingMethod(options.method) ||
                  options.extra.containsKey(kEditLockKeyExtra))) {
            final lockToken = ref.read(editLockTokenRegistryProvider).resolve(options);
            if (lockToken != null && lockToken.isNotEmpty) {
              options.headers[kEditLockTokenHeader] = lockToken;
            }
          }
          // Inject Correlation ID & Client Version
          final reqId =
              'req_${DateTime.now().millisecondsSinceEpoch}_${(DateTime.now().microsecondsSinceEpoch % 10000).toString().padLeft(4, '0')}';
          options.headers['X-Request-ID'] = reqId;
          options.headers['X-Client-Version'] = ApiConstants.clientVersion;
          options.extra['request_start_time'] = DateTime.now().millisecondsSinceEpoch;
        } catch (_) {}
        handler.next(options);
      },
      onResponse: (response, handler) {
        try {
          final start = response.requestOptions.extra['request_start_time'] as int?;
          final durationMs = start != null ? DateTime.now().millisecondsSinceEpoch - start : 0;
          ClientDiagnosticsService.instance.recordNetworkEvent(
            method: response.requestOptions.method,
            path: response.requestOptions.path,
            statusCode: response.statusCode ?? 200,
            durationMs: durationMs,
            requestId: response.requestOptions.headers['X-Request-ID']?.toString(),
          );
        } catch (_) {}
        handler.next(response);
      },
    ),
  );

  if (enableDebugLogging) {
    // ── Logging Interceptor (debug only) ──────────────────────
    dio.interceptors.add(
      LogInterceptor(
        // Never log headers or bodies: they may carry JWTs or refresh tokens.
        requestHeader: false,
        requestBody: false,
        responseBody: false,
        logPrint: (obj) => debugPrintSynchronously('[DIO] $obj'),
      ),
    );
  }

  // ── Error & Silent Token Refresh Interceptor ──────────────
  dio.interceptors.add(
    InterceptorsWrapper(
      onError: (DioException error, ErrorInterceptorHandler handler) async {
        try {
          final start = error.requestOptions.extra['request_start_time'] as int?;
          final durationMs = start != null ? DateTime.now().millisecondsSinceEpoch - start : 0;
          ClientDiagnosticsService.instance.recordNetworkEvent(
            method: error.requestOptions.method,
            path: error.requestOptions.path,
            statusCode: error.response?.statusCode ?? 500,
            durationMs: durationMs,
            requestId: error.requestOptions.headers['X-Request-ID']?.toString(),
          );
          ClientDiagnosticsService.instance.recordError(
            '${error.requestOptions.method} ${error.requestOptions.path} error',
            requestId: error.requestOptions.headers['X-Request-ID']?.toString(),
            error: error.message,
          );
        } catch (_) {}

        final statusCode = error.response?.statusCode;
        final path = error.requestOptions.path;
        final alreadyRetried = error.requestOptions.extra[_kAuthRetriedExtraKey] == true;
        final proactiveTransientFailed =
            error.requestOptions.extra[_kProactiveRefreshTransientFailKey] == true;

        if (statusCode == 401 && !_isAuthRefreshExcludedPath(path)) {
          final authNotifier = ref.read(authProvider.notifier);

          if (alreadyRetried) {
            await authNotifier.handleSessionExpired();
          } else if (!proactiveTransientFailed) {
            final failedAccessToken = _extractBearerToken(error.requestOptions.headers['Authorization']);
            final outcome = await authNotifier.refreshTokenDetailed(
              failedAccessToken: failedAccessToken,
            );

            if (outcome == TokenRefreshOutcome.success) {
              if (error.requestOptions.data is Stream) {
                return handler.next(error.copyWith(message: kSessionRenewedRetryMessage));
              }
              final updatedAuth = ref.read(authProvider);
              final newToken = updatedAuth.token;
              if (newToken != null && newToken.isNotEmpty) {
                final retryHeaders = Map<String, dynamic>.from(error.requestOptions.headers)
                  ..['Authorization'] = 'Bearer $newToken';
                if (updatedAuth.user != null) {
                  retryHeaders['x-user-role'] = updatedAuth.user!.role;
                  retryHeaders['x-user-name'] = updatedAuth.user!.username;
                }
                final retryExtra = Map<String, dynamic>.from(error.requestOptions.extra)
                  ..[_kAuthRetriedExtraKey] = true;
                final retryOptions = Options(
                  method: error.requestOptions.method,
                  headers: retryHeaders,
                  responseType: error.requestOptions.responseType,
                  contentType: error.requestOptions.contentType,
                  extra: retryExtra,
                  sendTimeout: error.requestOptions.sendTimeout,
                  receiveTimeout: error.requestOptions.receiveTimeout,
                  validateStatus: error.requestOptions.validateStatus,
                  followRedirects: error.requestOptions.followRedirects,
                );
                try {
                  final retryResponse = await dio.request<dynamic>(
                    error.requestOptions.path,
                    data: _cloneRetryBody(error.requestOptions.data),
                    queryParameters: error.requestOptions.queryParameters,
                    cancelToken: error.requestOptions.cancelToken,
                    onSendProgress: error.requestOptions.onSendProgress,
                    onReceiveProgress: error.requestOptions.onReceiveProgress,
                    options: retryOptions,
                  );
                  return handler.resolve(retryResponse);
                } catch (retryErr) {
                  if (error.requestOptions.data is FormData &&
                      (retryErr is StateError ||
                          retryErr is FileSystemException ||
                          (retryErr is DioException &&
                              (retryErr.error is StateError ||
                                  retryErr.error is FileSystemException)))) {
                    return handler.next(
                      error.copyWith(message: kSessionRenewedRetryMessage),
                    );
                  }
                  if (retryErr is DioException) {
                    error = retryErr;
                  }
                }
              }
            } else if (outcome == TokenRefreshOutcome.authRejected) {
              if (ref.read(authProvider).isAuthenticated) {
                await authNotifier.handleSessionExpired();
              }
            }
            // Note: TokenRefreshOutcome.transientError (network / 5xx) intentionally keeps
            // the session authenticated and forwards the error without logging the user out.
          }
        }

        // 403 PASSWORD_CHANGE_REQUIRED: flag the user so the password-change
        // gate replaces the app shell (the screens that fired the call unmount).
        if (ApiError.isPasswordChangeRequired(error)) {
          ref.read(authProvider.notifier).markPasswordChangeRequired();
        }

        // Normalize error messages for UI display
        if (error.response != null) {
          final data = error.response!.data;
          if (data is Map && data.containsKey('detail')) {
            error = error.copyWith(
              // Structured details ({code, message}) surface their message.
              message: (ApiError.isPasswordChangeRequired(error) || statusCode == 423)
                  ? ApiError.message(error)
                  : data['detail'].toString(),
            );
          }
        }
        handler.next(error);
      },
    ),
  );
}

/// Centralized Dio HTTP client provider for Sorour Logistics ERP.
/// All features must use this provider instead of creating their own Dio().
///
/// Features:
/// - Unified base URL from ApiConstants
/// - Consistent timeouts (connect: 120s, receive: 180s for large uploads)
/// - Centralized error & silent refresh interceptor
/// - Auth token and role headers injection
final dioProvider = Provider<Dio>((ref) {
  final dio = Dio(
    BaseOptions(
      baseUrl: ApiConstants.baseUrl,
      connectTimeout: const Duration(seconds: 120),
      receiveTimeout: const Duration(seconds: 180),
      sendTimeout: const Duration(seconds: 180),
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        'Accept-Encoding': 'gzip',
      },
    ),
  );

  _attachAuthInterceptors(dio, ref, enableDebugLogging: true);
  return dio;
});

/// Upload-optimized Dio client (180s timeout, no JSON content-type).
/// Shares the same silent token refresh and retry pipeline as [dioProvider].
final uploadDioProvider = Provider<Dio>((ref) {
  final dio = Dio(
    BaseOptions(
      baseUrl: ApiConstants.baseUrl,
      connectTimeout: const Duration(seconds: 120),
      receiveTimeout: const Duration(seconds: 180),
      sendTimeout: const Duration(seconds: 180),
    ),
  );

  _attachAuthInterceptors(dio, ref);
  return dio;
});
