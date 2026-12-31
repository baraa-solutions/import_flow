import 'device_name_provider_stub.dart'
    if (dart.library.io) 'device_name_provider_io.dart' as platform;

/// Returns a bounded, human-readable identifier for this client device
/// (hostname and OS on desktop/IO, `'Web Browser'` on web).
String resolveLoginDeviceName() => platform.resolvePlatformDeviceName();
