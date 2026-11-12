import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';

/// 🚢 شارة نوع المسار (مباشر مقابل ترانزيت متعدد المراحل)
///
/// Route Type Badge:
/// 🟢 `شحنة مباشرة (Direct Route)`
/// 🟣 `ترانزيت متعدد المراحل (Indirect • X Transshipments: Hub1, Hub2)`
class RouteTypeBadge extends StatelessWidget {
  final bool isDirectRoute;
  final int transshipmentCount;
  final List<String> hubNames;
  final bool isCompact;

  const RouteTypeBadge({
    super.key,
    required this.isDirectRoute,
    this.transshipmentCount = 0,
    this.hubNames = const [],
    this.isCompact = false,
  });

  @override
  Widget build(BuildContext context) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final isDark = AppTheme.isDark(context);

    if (isDirectRoute || transshipmentCount == 0) {
      return _buildDirectBadge(isArabic, isDark);
    }
    return _buildIndirectBadge(isArabic, isDark);
  }

  Widget _buildDirectBadge(bool isArabic, bool isDark) {
    final label = isCompact
        ? (isArabic ? 'شحنة مباشرة (Direct)' : 'Direct Route')
        : (isArabic ? 'شحنة مباشرة (Direct Route)' : 'Direct Route (Single Vessel)');

    const emeraldColor = AppTheme.wcagEmerald;
    final bg = isDark
        ? AppTheme.emeraldLight
        : AppTheme.successBackground;
    final border = isDark
        ? AppTheme.emeraldBorder
        : AppTheme.emerald.withValues(alpha: 0.35);

    return Container(
      padding: EdgeInsetsDirectional.symmetric(
        horizontal: isCompact ? 8 : 10,
        vertical: isCompact ? 3 : 5,
      ),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: border),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.navigation_outlined, size: 14, color: emeraldColor),
          const SizedBox(width: 5),
          Text(
            label,
            style: TextStyle(
              fontSize: isCompact ? 11 : 12,
              fontWeight: FontWeight.bold,
              color: emeraldColor,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildIndirectBadge(bool isArabic, bool isDark) {
    final count = transshipmentCount > 0 ? transshipmentCount : hubNames.length;
    final hubs = hubNames.join(', ');

    final String label;
    if (isCompact) {
      label = isArabic
          ? 'ترانزيت متعدد المراحل ($count)'
          : 'Indirect ($count Transshipments)';
    } else {
      label = isArabic
          ? (hubs.isNotEmpty
              ? 'ترانزيت متعدد المراحل (Indirect • $count Transshipments: $hubs)'
              : 'ترانزيت متعدد المراحل (Indirect • $count Transshipments)')
          : (hubs.isNotEmpty
              ? 'Indirect • $count Transshipments: $hubs'
              : 'Indirect • $count Transshipments');
    }

    // Purple / Indigo palette matching standard logistics transit themes
    const purpleColor = Color(0xFF6366F1);
    final bg = isDark
        ? const Color(0xFF312E81).withValues(alpha: 0.4)
        : const Color(0xFFEEF2FF);
    final border = isDark
        ? const Color(0xFF4F46E5)
        : const Color(0xFFC7D2FE);

    return Tooltip(
      message: hubs.isNotEmpty
          ? (isArabic ? 'محطات الترانزيت: $hubs' : 'Transshipment Hubs: $hubs')
          : '',
      child: Container(
        padding: EdgeInsetsDirectional.symmetric(
          horizontal: isCompact ? 8 : 10,
          vertical: isCompact ? 3 : 5,
        ),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(color: border),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.alt_route_rounded, size: 14, color: purpleColor),
            const SizedBox(width: 5),
            Text(
              label,
              style: TextStyle(
                fontSize: isCompact ? 11 : 12,
                fontWeight: FontWeight.bold,
                color: purpleColor,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
