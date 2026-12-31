import 'dart:async';
import 'dart:convert';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import '../../../core/constants/api_constants.dart';
import '../../../core/network/network_security.dart';
import '../models/user_model.dart';
import 'auth_tab_coordinator.dart';
import 'device_name_provider.dart';

/// Explicit outcome of an access-token refresh attempt so transient network or
/// 5xx server failures never log the user out, while definitive 401/403 auth
/// rejections clear the session cleanly.
enum TokenRefreshOutcome {
  success,
  authRejected,
  transientError,
}

class AuthState {
  final UserModel? user;
  final String? token;
  final String? refreshToken;
  final bool isAuthenticated;
  final bool isLoading;
  final String? errorMessage;
  final Object? loginError;

  const AuthState({
    this.user,
    this.token,
    this.refreshToken,
    this.isAuthenticated = false,
    this.isLoading = false,
    this.errorMessage,
    this.loginError,
  });

  AuthState copyWith({
    UserModel? user,
    String? token,
    String? refreshToken,
    bool? isAuthenticated,
    bool? isLoading,
    String? errorMessage,
    Object? loginError,
  }) {
    return AuthState(
      user: user ?? this.user,
      token: token ?? this.token,
      refreshToken: refreshToken ?? this.refreshToken,
      isAuthenticated: isAuthenticated ?? this.isAuthenticated,
      isLoading: isLoading ?? this.isLoading,
      errorMessage: errorMessage,
      loginError: loginError,
    );
  }
}

class AuthNotifier extends StateNotifier<AuthState> {
  final Dio _dio;
  final FlutterSecureStorage _storage;
  final AuthTabCoordinator _tabCoordinator;

  static const String _tokenKey = 'importflow_jwt_token';
  static const String _refreshTokenKey = 'importflow_refresh_token';
  static const String _userKey = 'importflow_user_profile';

  Completer<TokenRefreshOutcome>? _refreshCompleter;
  StreamSubscription<AuthSessionSyncEvent>? _syncSub;
  bool _persistedToStorage = false;

  AuthNotifier(
    this._dio,
    this._storage, {
    AuthTabCoordinator? tabCoordinator,
  })  : _tabCoordinator = tabCoordinator ?? createAuthTabCoordinator(),
        super(const AuthState(
          isAuthenticated: false,
          user: null,
        )) {
    _syncSub = _tabCoordinator.events.listen(_onPeerSessionEvent);
    _initFromStorage();
  }

  void _onPeerSessionEvent(AuthSessionSyncEvent event) {
    if (!mounted) return;
    if (event == AuthSessionSyncEvent.updated) {
      unawaited(_syncStateFromStorage());
    } else if (event == AuthSessionSyncEvent.loggedOut) {
      _persistedToStorage = false;
      state = const AuthState(
        isAuthenticated: false,
        user: null,
        token: null,
        refreshToken: null,
        errorMessage: 'انتهت صلاحية الجلسة. يرجى تسجيل الدخول مرة أخرى.',
      );
    }
  }

  Future<void> _syncStateFromStorage() async {
    try {
      final savedToken = await _storage.read(key: _tokenKey);
      final savedRefresh = await _storage.read(key: _refreshTokenKey);
      final savedUserJson = await _storage.read(key: _userKey);
      if (!mounted) return;
      if (savedToken != null && savedToken.isNotEmpty && savedUserJson != null) {
        final userData = jsonDecode(savedUserJson) as Map<String, dynamic>;
        final user = UserModel.fromJson(userData);
        _persistedToStorage = true;
        state = state.copyWith(
          user: user,
          token: savedToken,
          refreshToken: savedRefresh ?? state.refreshToken,
          isAuthenticated: true,
          errorMessage: null,
        );
      }
    } catch (_) {}
  }

  @override
  void dispose() {
    _syncSub?.cancel();
    _tabCoordinator.dispose();
    super.dispose();
  }

  static bool isTokenExpired(String token) {
    try {
      final parts = token.split('.');
      if (parts.length != 3) return true;
      final normalized = base64Url.normalize(parts[1]);
      final payloadBytes = base64Url.decode(normalized);
      final payload = jsonDecode(utf8.decode(payloadBytes)) as Map<String, dynamic>;
      final exp = payload['exp'];
      if (exp == null) return true;
      final expSec = exp is int ? exp : int.tryParse(exp.toString()) ?? 0;
      final nowSec = DateTime.now().millisecondsSinceEpoch ~/ 1000;
      // 15-second buffer to avoid race conditions
      return nowSec >= (expSec - 15);
    } catch (_) {
      return true;
    }
  }

  /// Checks whether a newly rotated [candidate] token stored by another request or
  /// tab can be adopted without triggering a duplicate refresh (tolerating short
  /// test TTLs < 15s and opaque test tokens without a JWT `exp` claim).
  static bool _canAdoptToken(String? candidate, String failedAccessToken) {
    if (candidate == null || candidate.isEmpty || candidate == failedAccessToken) {
      return false;
    }
    try {
      final parts = candidate.split('.');
      if (parts.length != 3) return true;
      final normalized = base64Url.normalize(parts[1]);
      final payloadBytes = base64Url.decode(normalized);
      final payload = jsonDecode(utf8.decode(payloadBytes)) as Map<String, dynamic>;
      final exp = payload['exp'];
      if (exp == null) return true;
      final expSec = exp is int ? exp : int.tryParse(exp.toString());
      if (expSec == null) return true;
      final nowSec = DateTime.now().millisecondsSinceEpoch ~/ 1000;
      return nowSec < expSec;
    } catch (_) {
      return false;
    }
  }

  static bool tokenExpiresWithin(String token, Duration window) {
    try {
      final parts = token.split('.');
      if (parts.length != 3) return true;
      final normalized = base64Url.normalize(parts[1]);
      final payloadBytes = base64Url.decode(normalized);
      final payload = jsonDecode(utf8.decode(payloadBytes)) as Map<String, dynamic>;
      final exp = payload['exp'];
      if (exp == null) return true;
      final expSec = exp is int ? exp : int.tryParse(exp.toString()) ?? 0;
      final nowSec = DateTime.now().millisecondsSinceEpoch ~/ 1000;
      return nowSec >= (expSec - window.inSeconds);
    } catch (_) {
      return true;
    }
  }

  Future<void> _initFromStorage() async {
    try {
      final savedToken = await _storage.read(key: _tokenKey);
      final savedRefreshToken = await _storage.read(key: _refreshTokenKey);
      final savedUserJson = await _storage.read(key: _userKey);

      if (savedToken != null && savedToken.isNotEmpty && savedUserJson != null) {
        final userData = jsonDecode(savedUserJson) as Map<String, dynamic>;
        final user = UserModel.fromJson(userData);
        _persistedToStorage = true;

        if (!isTokenExpired(savedToken)) {
          state = state.copyWith(
            token: savedToken,
            refreshToken: savedRefreshToken,
            user: user,
            isAuthenticated: true,
          );
          // The stored profile may predate a password reset (or an older
          // backend): re-read /auth/me so must_change_password is current.
          unawaited(refreshCurrentUser());
          return;
        }

        // Token expired -> attempt silent refresh using refresh token before clearing
        if (savedRefreshToken != null && savedRefreshToken.isNotEmpty) {
          final outcome = await refreshTokenDetailed(failedAccessToken: savedToken);
          if (outcome == TokenRefreshOutcome.success) {
            return;
          }
          if (outcome == TokenRefreshOutcome.transientError) {
            // Transient network/5xx during startup check: preserve stored refresh token
            // and profile so user isn't permanently evicted by a brief connectivity blip.
            if (!mounted) return;
            state = state.copyWith(
              user: user,
              token: savedToken,
              refreshToken: savedRefreshToken,
              isAuthenticated: true,
              errorMessage: null,
            );
            return;
          }
        }

        // Definitive auth rejection or missing refresh token -> clear stale session
        await _clearStorage();
        _persistedToStorage = false;
        state = state.copyWith(
          user: null,
          token: null,
          refreshToken: null,
          isAuthenticated: false,
          errorMessage: 'انتهت صلاحية جلسة العمل السابقة. يرجى تسجيل الدخول مجددًا.',
        );
      } else {
        // No valid token stored -> stay unauthenticated, display LoginScreen
        state = state.copyWith(
          user: null,
          token: null,
          refreshToken: null,
          isAuthenticated: false,
        );
      }
    } catch (_) {
      state = state.copyWith(
        user: null,
        token: null,
        refreshToken: null,
        isAuthenticated: false,
      );
    }
  }

  /// Default lead time before JWT expiry to trigger proactive renewal.
  static const Duration proactiveRefreshWindow = Duration(minutes: 2);

  /// Refreshes token with concurrency coalescing (boolean convenience wrapper).
  Future<bool> refreshToken() async {
    return (await refreshTokenDetailed()) == TokenRefreshOutcome.success;
  }

  /// Ensures the current access token is not within [window] of expiring.
  ///
  /// Passes `failedAccessToken: token` into [refreshTokenDetailed] so cross-tab
  /// lock and storage adoption prevent refresh-token reuse detection races.
  Future<TokenRefreshOutcome> ensureFreshToken({
    Duration window = proactiveRefreshWindow,
  }) {
    final token = state.token;
    if (!state.isAuthenticated || token == null || token.isEmpty) {
      return Future.value(TokenRefreshOutcome.success);
    }
    if (!tokenExpiresWithin(token, window)) {
      return Future.value(TokenRefreshOutcome.success);
    }
    return refreshTokenDetailed(failedAccessToken: token);
  }

  /// Refreshes the access token with in-process Completer coalescing, cross-tab
  /// lock & storage adoption, and strict separation of auth failures (401/403)
  /// vs transient network/5xx failures.
  Future<TokenRefreshOutcome> refreshTokenDetailed({String? failedAccessToken}) async {
    if (_refreshCompleter != null) {
      return _refreshCompleter!.future;
    }

    // Fast path: an active non-expired token was already rotated since this request started.
    final inMemoryToken = state.token;
    if (failedAccessToken != null && _canAdoptToken(inMemoryToken, failedAccessToken)) {
      return TokenRefreshOutcome.success;
    }

    final completer = Completer<TokenRefreshOutcome>();
    _refreshCompleter = completer;

    try {
      final outcome = await _tabCoordinator.runWithRefreshLock<TokenRefreshOutcome>(() async {
        final storedAccess = await _storage.read(key: _tokenKey);
        final storedRefresh = await _storage.read(key: _refreshTokenKey);
        final storedUserJson = await _storage.read(key: _userKey);

        // Double-checked peer-tab sync: if another tab already rotated tokens into
        // storage while we waited for the lock, adopt them with zero extra /refresh HTTP call.
        if (failedAccessToken != null && _canAdoptToken(storedAccess, failedAccessToken)) {
          UserModel? user = state.user;
          if (storedUserJson != null && storedUserJson.isNotEmpty) {
            try {
              user = UserModel.fromJson(jsonDecode(storedUserJson) as Map<String, dynamic>);
            } catch (_) {}
          }
          _persistedToStorage = true;
          if (mounted) {
            state = state.copyWith(
              user: user,
              token: storedAccess!,
              refreshToken: (storedRefresh != null && storedRefresh.isNotEmpty)
                  ? storedRefresh
                  : state.refreshToken,
              isAuthenticated: true,
              errorMessage: null,
            );
          }
          return TokenRefreshOutcome.success;
        }

        // If another tab already cleared storage (e.g. logout or refresh 401/403), follow immediately.
        if ((storedRefresh == null || storedRefresh.isEmpty) &&
            _persistedToStorage &&
            (storedAccess == null || storedAccess.isEmpty)) {
          await handleSessionExpired(broadcast: false);
          return TokenRefreshOutcome.authRejected;
        }

        final tokenToUse =
            (storedRefresh != null && storedRefresh.isNotEmpty) ? storedRefresh : state.refreshToken;
        if (tokenToUse == null || tokenToUse.isEmpty) {
          await handleSessionExpired();
          return TokenRefreshOutcome.authRejected;
        }

        final result = await _performTokenRefresh(tokenToUse);
        if (result == TokenRefreshOutcome.authRejected) {
          await handleSessionExpired();
        }
        return result;
      });

      completer.complete(outcome);
      return outcome;
    } catch (_) {
      completer.complete(TokenRefreshOutcome.transientError);
      return TokenRefreshOutcome.transientError;
    } finally {
      _refreshCompleter = null;
    }
  }

  Future<TokenRefreshOutcome> _performTokenRefresh(String refreshToken) async {
    try {
      final response = await _dio.post(
        '${ApiConstants.baseUrl}/auth/refresh',
        data: {
          'refresh_token': refreshToken,
        },
      );

      final data = response.data;
      if (data is! Map) {
        return TokenRefreshOutcome.authRejected;
      }
      final newAccessToken = data['access_token'] as String?;
      final newRefreshToken = data['refresh_token'] as String?;
      final userJson = data['user'] as Map<String, dynamic>?;

      if (newAccessToken != null && newAccessToken.isNotEmpty && userJson != null) {
        final user = UserModel.fromJson(userJson);
        await _storage.write(key: _tokenKey, value: newAccessToken);
        if (newRefreshToken != null && newRefreshToken.isNotEmpty) {
          await _storage.write(key: _refreshTokenKey, value: newRefreshToken);
        }
        await _storage.write(key: _userKey, value: jsonEncode(userJson));
        _persistedToStorage = true;

        if (mounted) {
          state = state.copyWith(
            user: user,
            token: newAccessToken,
            refreshToken: (newRefreshToken != null && newRefreshToken.isNotEmpty)
                ? newRefreshToken
                : refreshToken,
            isAuthenticated: true,
            errorMessage: null,
          );
        }
        _tabCoordinator.notifySessionUpdated();
        return TokenRefreshOutcome.success;
      }
      return TokenRefreshOutcome.authRejected;
    } on DioException catch (e) {
      final statusCode = e.response?.statusCode;
      if (statusCode == 401 || statusCode == 403) {
        return TokenRefreshOutcome.authRejected;
      }
      // Network errors (no response), timeouts, cancellations, and 5xx MUST NOT log the user out.
      return TokenRefreshOutcome.transientError;
    } catch (_) {
      return TokenRefreshOutcome.transientError;
    }
  }

  /// Re-reads the signed-in user from `GET /auth/me` (allowed by the backend
  /// even while a password change is pending) so flags such as
  /// [UserModel.mustChangePassword] reflect the server. Best effort: network
  /// or auth failures keep the current user and return `false`.
  Future<bool> refreshCurrentUser() async {
    final token = state.token;
    if (!state.isAuthenticated || token == null || token.isEmpty) return false;
    try {
      final response = await _dio.get(
        '${ApiConstants.baseUrl}/auth/me',
        options: Options(headers: {'Authorization': 'Bearer $token'}),
      );
      final data = response.data;
      // Ignore the answer if the session changed while the call was in flight.
      if (data is Map<String, dynamic> && state.token == token && state.isAuthenticated) {
        await applyUserJson(data);
        return true;
      }
    } catch (_) {}
    return false;
  }

  /// Replaces the signed-in user with a backend `UserResponse` (e.g. the body
  /// of `POST /auth/me/change-password`) and persists it.
  Future<void> applyUserJson(Map<String, dynamic> userJson) async {
    if (!state.isAuthenticated) return;
    final user = UserModel.fromJson(userJson);
    final newToken = userJson['access_token'] as String?;
    final newRefreshToken = userJson['refresh_token'] as String?;
    if (newToken != null && newToken.isNotEmpty) {
      await _storage.write(key: _tokenKey, value: newToken);
      if (newRefreshToken != null && newRefreshToken.isNotEmpty) {
        await _storage.write(key: _refreshTokenKey, value: newRefreshToken);
      }
      state = state.copyWith(
        user: user,
        token: newToken,
        refreshToken: newRefreshToken ?? state.refreshToken,
      );
    } else {
      state = state.copyWith(user: user);
    }
    await _persistUser(user);
  }

  /// Called by the HTTP layer when the backend answers
  /// `403 PASSWORD_CHANGE_REQUIRED`: flags the current user so the
  /// password-change gate takes over. Idempotent.
  void markPasswordChangeRequired() {
    final user = state.user;
    if (!state.isAuthenticated || user == null || user.mustChangePassword) return;
    final flagged = user.copyWith(mustChangePassword: true);
    state = state.copyWith(user: flagged);
    unawaited(_persistUser(flagged));
  }

  Future<void> _persistUser(UserModel user) async {
    try {
      await _storage.write(key: _userKey, value: jsonEncode(user.toJson()));
    } catch (_) {}
  }

  Future<void> _clearStorage() async {
    try {
      await _storage.delete(key: _tokenKey);
      await _storage.delete(key: _refreshTokenKey);
      await _storage.delete(key: _userKey);
    } catch (_) {}
  }

  Future<void> handleSessionExpired({bool broadcast = true}) async {
    await _clearStorage();
    _persistedToStorage = false;
    if (mounted) {
      state = const AuthState(
        isAuthenticated: false,
        user: null,
        token: null,
        refreshToken: null,
        errorMessage: 'انتهت صلاحية الجلسة. يرجى تسجيل الدخول مرة أخرى.',
      );
    }
    if (broadcast) {
      _tabCoordinator.notifySessionCleared();
    }
  }

  Future<bool> login(String usernameOrEmail, String password, {String? deviceName}) async {
    state = state.copyWith(isLoading: true, errorMessage: null, loginError: null);
    try {
      final resolvedDevice = (deviceName != null && deviceName.trim().isNotEmpty)
          ? deviceName.trim()
          : resolveLoginDeviceName();
      final response = await _dio.post(
        '${ApiConstants.baseUrl}/auth/login',
        data: {
          'username_or_email': usernameOrEmail.trim(),
          'password': password.trim(),
          'device_name': resolvedDevice,
        },
      );

      final token = response.data['access_token'] as String;
      final refreshToken = response.data['refresh_token'] as String?;
      final userJson = response.data['user'] as Map<String, dynamic>;
      final user = UserModel.fromJson(userJson);

      // Persist to secure storage
      await _storage.write(key: _tokenKey, value: token);
      if (refreshToken != null && refreshToken.isNotEmpty) {
        await _storage.write(key: _refreshTokenKey, value: refreshToken);
      }
      await _storage.write(key: _userKey, value: jsonEncode(userJson));
      _persistedToStorage = true;

      state = state.copyWith(
        user: user,
        token: token,
        refreshToken: refreshToken,
        isAuthenticated: true,
        isLoading: false,
        loginError: null,
      );
      _tabCoordinator.notifySessionUpdated();
      return true;
    } on DioException catch (e) {
      String msg = 'اسم المستخدم أو كلمة المرور غير صحيحة.';
      final data = e.response?.data;
      if (data is Map && data['detail'] != null) {
        final detail = data['detail'];
        if (detail is Map && detail['message'] != null) {
          msg = detail['message'].toString();
        } else {
          msg = detail.toString();
        }
      }
      state = state.copyWith(isLoading: false, errorMessage: msg, loginError: e);
      return false;
    } catch (e) {
      state = state.copyWith(
        isLoading: false,
        errorMessage: 'تعذر الاتصال بخادم المصادقة: $e',
        loginError: e,
      );
      return false;
    }
  }

  /// Demo role switching fabricates a local user profile without a backend
  /// login. It is a development aid only and is disabled in release/profile
  /// builds. Tests may flip it to exercise both paths.
  @visibleForTesting
  static bool demoRoleSwitchEnabled = kDebugMode;

  void switchDemoRole(String role) async {
    if (!demoRoleSwitchEnabled) return;
    UserModel user;
    if (role == 'ADMIN') {
      user = UserModel(
        userId: 1,
        username: 'admin',
        email: 'admin@sorourlogistics.com',
        fullName: 'System Admin (مدير النظام)',
        role: 'ADMIN',
        isActive: true,
      );
    } else if (role == 'MANAGER') {
      user = UserModel(
        userId: 2,
        username: 'manager',
        email: 'manager@sorourlogistics.com',
        fullName: 'General Logistics Manager (مدير العمليات)',
        role: 'MANAGER',
        isActive: true,
      );
    } else {
      user = UserModel(
        userId: 3,
        username: 'operator1',
        email: 'operator1@sorourlogistics.com',
        fullName: 'Ahmed Import Specialist (أخصائي استيراد)',
        role: 'OPERATOR',
        isActive: true,
      );
    }

    await _storage.write(key: _userKey, value: jsonEncode(user.toJson()));
    state = state.copyWith(user: user, isAuthenticated: true);
  }

  Future<void> logout() async {
    try {
      final storedRefresh = await _storage.read(key: _refreshTokenKey);
      final refreshToken = (storedRefresh != null && storedRefresh.isNotEmpty)
          ? storedRefresh
          : state.refreshToken;
      final accessToken = state.token ?? await _storage.read(key: _tokenKey);

      if ((accessToken != null && accessToken.isNotEmpty) ||
          (refreshToken != null && refreshToken.isNotEmpty)) {
        // Invalidate session on backend server (TokenRevocationManager + Refresh family).
        // Passing refresh_token ensures server-side family revocation even when access JWT expired.
        await _dio.post(
          '${ApiConstants.baseUrl}/auth/logout',
          data: {
            if (refreshToken != null && refreshToken.isNotEmpty) 'refresh_token': refreshToken,
          },
          options: Options(
            headers: {
              if (accessToken != null && accessToken.isNotEmpty)
                'Authorization': 'Bearer $accessToken',
            },
          ),
        );
      }
    } catch (_) {}
    await _clearStorage();
    _persistedToStorage = false;
    _tabCoordinator.notifySessionCleared();
    if (mounted) {
      state = const AuthState(isAuthenticated: false, user: null, token: null, refreshToken: null);
    }
  }
}

final secureStorageProvider = Provider<FlutterSecureStorage>((ref) {
  return const FlutterSecureStorage();
});

final authProvider = StateNotifierProvider<AuthNotifier, AuthState>((ref) {
  final storage = ref.watch(secureStorageProvider);
  final dio = Dio(
    BaseOptions(
      connectTimeout: const Duration(seconds: 30),
      receiveTimeout: const Duration(seconds: 30),
      sendTimeout: const Duration(seconds: 30),
    ),
  );
  configureDioTls(dio);
  return AuthNotifier(dio, storage);
});
