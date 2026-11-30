import 'dart:async';

/// Events synchronized across browser tabs / peer app instances (never carries tokens).
enum AuthSessionSyncEvent {
  updated,
  loggedOut,
}

/// Coordinates refresh-token rotation across browser tabs / peers so concurrent
/// refreshes do not race on single-use rotated refresh tokens.
abstract class AuthTabCoordinator {
  Stream<AuthSessionSyncEvent> get events;

  /// Runs [action] inside a shared cross-tab lock when supported by the platform.
  Future<T> runWithRefreshLock<T>(Future<T> Function() action);

  /// Notifies peer tabs that new tokens were persisted to secure storage.
  void notifySessionUpdated();

  /// Notifies peer tabs that the active session ended / was cleared.
  void notifySessionCleared();

  void dispose();
}
