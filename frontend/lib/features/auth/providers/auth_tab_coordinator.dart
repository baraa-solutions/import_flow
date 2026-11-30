import 'auth_tab_coordinator_interface.dart';
import 'auth_tab_coordinator_stub.dart'
    if (dart.library.js_interop) 'auth_tab_coordinator_web.dart' as platform;

export 'auth_tab_coordinator_interface.dart';

AuthTabCoordinator createAuthTabCoordinator() =>
    platform.createPlatformAuthTabCoordinator();
