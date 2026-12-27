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
              message: ApiError.isPasswordChangeRequired(error)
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
