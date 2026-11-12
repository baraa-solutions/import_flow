/// Helper utility for extracting time (HH:mm) and combining date with time string.
class BookingFormDateTimeHelper {
  static String extractTime(String? iso) {
    if (iso == null || iso.isEmpty) return '18:00';
    final dt = DateTime.tryParse(iso);
    if (dt == null) return '18:00';
    final h = dt.hour.toString().padLeft(2, '0');
    final m = dt.minute.toString().padLeft(2, '0');
    return '$h:$m';
  }

  static DateTime? combine(DateTime? d, String timeStr) {
    if (d == null) return null;
    final parts = timeStr.trim().split(':');
    final h = parts.isNotEmpty ? (int.tryParse(parts[0]) ?? 0) : 0;
    final m = parts.length > 1 ? (int.tryParse(parts[1]) ?? 0) : 0;
    return DateTime(d.year, d.month, d.day, h, m);
  }
}
