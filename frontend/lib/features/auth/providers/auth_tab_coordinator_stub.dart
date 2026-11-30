import 'dart:async';

import 'auth_tab_coordinator_interface.dart';

class _StubAuthTabCoordinator implements AuthTabCoordinator {
  final StreamController<AuthSessionSyncEvent> _controller =
      StreamController<AuthSessionSyncEvent>.broadcast();

  @override
  Stream<AuthSessionSyncEvent> get events => _controller.stream;

  @override
  Future<T> runWithRefreshLock<T>(Future<T> Function() action) => action();

  @override
  void notifySessionUpdated() {}

  @override
  void notifySessionCleared() {}

  @override
  void dispose() {
    _controller.close();
  }
}

AuthTabCoordinator createPlatformAuthTabCoordinator() => _StubAuthTabCoordinator();
