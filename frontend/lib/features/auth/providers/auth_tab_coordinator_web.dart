import 'dart:async';
import 'dart:js_interop';
import 'dart:js_interop_unsafe';
import 'dart:math';

import 'auth_tab_coordinator_interface.dart';

JSObject get _window => globalContext;

class _WebAuthTabCoordinator implements AuthTabCoordinator {
  static const String _lockName = 'importflow_auth_refresh';
  static const String _channelName = 'importflow_auth_session';
  static const String _signalStorageKey = 'importflow_auth_session_signal';
  static const String _fallbackLockStorageKey = 'importflow_auth_refresh_lock';
  static const int _fallbackLockLeaseMs = 15000;

  final StreamController<AuthSessionSyncEvent> _controller =
      StreamController<AuthSessionSyncEvent>.broadcast();
  final String _instanceId =
      '${DateTime.now().microsecondsSinceEpoch}_${Random().nextInt(1 << 30)}';

  JSObject? _channel;
  JSFunction? _channelListener;
  JSFunction? _storageListener;
  bool _disposed = false;

  _WebAuthTabCoordinator() {
    _initChannel();
    _initStorageListener();
  }

  void _initChannel() {
    try {
      final ctor = _window.getProperty<JSAny?>('BroadcastChannel'.toJS);
      if (ctor != null && ctor.isA<JSFunction>()) {
        final channel = (ctor as JSFunction).callAsConstructor<JSObject>(_channelName.toJS);
        final listener = (JSObject event) {
          final data = event.getProperty<JSAny?>('data'.toJS);
          if (data != null && data.isA<JSString>()) {
            _emitFromSignal((data as JSString).toDart);
          }
        }.toJS;
        channel.setProperty('onmessage'.toJS, listener);
        _channel = channel;
        _channelListener = listener;
      }
    } catch (_) {}
  }

  void _initStorageListener() {
    try {
      final listener = (JSObject event) {
        final key = event.getProperty<JSAny?>('key'.toJS);
        if (key == null || !key.isA<JSString>()) return;
        if ((key as JSString).toDart != _signalStorageKey) return;
        final newValue = event.getProperty<JSAny?>('newValue'.toJS);
        if (newValue == null || !newValue.isA<JSString>()) return;
        _emitFromSignal((newValue as JSString).toDart);
      }.toJS;
      _window.callMethod<JSAny?>('addEventListener'.toJS, 'storage'.toJS, listener);
      _storageListener = listener;
    } catch (_) {}
  }

  void _emitFromSignal(String raw) {
    if (_disposed) return;
    // Format: "<senderId>:<updated|logged_out>:<ts>" (never contains any token).
    final parts = raw.split(':');
    if (parts.length < 2) return;
    if (parts[0] == _instanceId) return;
    if (parts[1] == 'updated') {
      _controller.add(AuthSessionSyncEvent.updated);
    } else if (parts[1] == 'logged_out') {
      _controller.add(AuthSessionSyncEvent.loggedOut);
    }
  }

  @override
  Stream<AuthSessionSyncEvent> get events => _controller.stream;

  @override
  Future<T> runWithRefreshLock<T>(Future<T> Function() action) async {
    late T result;
    var hasResult = false;
    Object? caughtError;
    StackTrace? caughtStack;

    try {
      final nav = _window.getProperty<JSAny?>('navigator'.toJS);
      if (nav != null && nav.isA<JSObject>()) {
        final locks = (nav as JSObject).getProperty<JSAny?>('locks'.toJS);
        if (locks != null && locks.isA<JSObject>()) {
          final callback = (JSAny? lock) {
            return () async {
              try {
                result = await action();
                hasResult = true;
              } catch (e, st) {
                caughtError = e;
                caughtStack = st;
              }
            }().toJS;
          }.toJS;

          await (locks as JSObject)
              .callMethod<JSPromise<JSAny?>>('request'.toJS, _lockName.toJS, callback)
              .toDart;
        }
      }
    } catch (_) {
      // If navigator.locks threw before/during acquisition, fall through to storage mutex
      // unless action() already ran and captured its error.
    }

    if (caughtError != null) {
      Error.throwWithStackTrace(caughtError!, caughtStack ?? StackTrace.current);
    }
    if (hasResult) return result;

    return _runWithLocalStorageMutex(action);
  }

  Future<T> _runWithLocalStorageMutex<T>(Future<T> Function() action) async {
    final storage = _localStorage();
    if (storage == null) return action();

    final owner = '$_instanceId:${Random().nextInt(1 << 30)}';
    final deadline = DateTime.now().millisecondsSinceEpoch + _fallbackLockLeaseMs;
    var acquired = false;

    while (!acquired && DateTime.now().millisecondsSinceEpoch < deadline) {
      final now = DateTime.now().millisecondsSinceEpoch;
      final existing = _getItem(storage, _fallbackLockStorageKey);
      final expired = _isLeaseExpired(existing, now);
      if (existing == null || expired) {
        final payload = '$owner:${now + _fallbackLockLeaseMs}';
        _setItem(storage, _fallbackLockStorageKey, payload);
        if (_getItem(storage, _fallbackLockStorageKey) == payload) {
          acquired = true;
          break;
        }
      }
      await Future<void>.delayed(const Duration(milliseconds: 25));
    }

    try {
      return await action();
    } finally {
      if (acquired) {
        final current = _getItem(storage, _fallbackLockStorageKey);
        if (current != null && current.startsWith('$owner:')) {
          _removeItem(storage, _fallbackLockStorageKey);
        }
      }
    }
  }

  bool _isLeaseExpired(String? raw, int nowMs) {
    if (raw == null) return true;
    final parts = raw.split(':');
    if (parts.length < 3) return true;
    final exp = int.tryParse(parts.last);
    return exp == null || nowMs >= exp;
  }

  JSObject? _localStorage() {
    try {
      final ls = _window.getProperty<JSAny?>('localStorage'.toJS);
      return (ls != null && ls.isA<JSObject>()) ? ls as JSObject : null;
    } catch (_) {
      return null;
    }
  }

  String? _getItem(JSObject storage, String key) {
    try {
      final v = storage.callMethod<JSAny?>('getItem'.toJS, key.toJS);
      return (v != null && v.isA<JSString>()) ? (v as JSString).toDart : null;
    } catch (_) {
      return null;
    }
  }

  void _setItem(JSObject storage, String key, String value) {
    try {
      storage.callMethod<JSAny?>('setItem'.toJS, key.toJS, value.toJS);
    } catch (_) {}
  }

  void _removeItem(JSObject storage, String key) {
    try {
      storage.callMethod<JSAny?>('removeItem'.toJS, key.toJS);
    } catch (_) {}
  }

  void _broadcast(String kind) {
    final msg = '$_instanceId:$kind:${DateTime.now().microsecondsSinceEpoch}';
    try {
      _channel?.callMethod<JSAny?>('postMessage'.toJS, msg.toJS);
    } catch (_) {}
    final storage = _localStorage();
    if (storage != null) {
      _setItem(storage, _signalStorageKey, msg);
    }
  }

  @override
  void notifySessionUpdated() => _broadcast('updated');

  @override
  void notifySessionCleared() => _broadcast('logged_out');

  @override
  void dispose() {
    _disposed = true;
    try {
      if (_channel != null && _channelListener != null) {
        _channel!.setProperty('onmessage'.toJS, null);
      }
      _channel?.callMethod<JSAny?>('close'.toJS);
    } catch (_) {}
    try {
      if (_storageListener != null) {
        _window.callMethod<JSAny?>(
            'removeEventListener'.toJS, 'storage'.toJS, _storageListener);
      }
    } catch (_) {}
    _controller.close();
  }
}

AuthTabCoordinator createPlatformAuthTabCoordinator() => _WebAuthTabCoordinator();
