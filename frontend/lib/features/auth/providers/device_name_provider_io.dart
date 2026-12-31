import 'dart:io' show Platform;

String resolvePlatformDeviceName() {
  try {
    final host = Platform.localHostname.trim();
    final os = Platform.operatingSystem.trim();
    final raw = host.isNotEmpty ? '$host ($os)' : os;
    final trimmed = raw.trim();
    if (trimmed.isEmpty) return 'Desktop';
    return trimmed.length > 200 ? trimmed.substring(0, 200) : trimmed;
  } catch (_) {
    return 'Desktop';
  }
}
