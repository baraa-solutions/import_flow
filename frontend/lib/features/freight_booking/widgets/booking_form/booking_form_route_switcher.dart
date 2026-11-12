import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';

/// Segmented-style toggle button switcher for Direct Route vs Multi-Leg Transshipment.
class BookingFormRouteSwitcher extends StatelessWidget {
  final bool isDirectRoute;
  final bool isArabic;
  final ValueChanged<bool> onRouteTypeChanged;

  const BookingFormRouteSwitcher({
    super.key,
    required this.isDirectRoute,
    required this.isArabic,
    required this.onRouteTypeChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsetsDirectional.all(4),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Row(
        children: [
          Expanded(
            child: _RouteOptionButton(
              label: isArabic ? 'شحنة مباشرة' : 'Direct Route',
              icon: Icons.navigation_outlined,
              isSelected: isDirectRoute,
              onTap: () => onRouteTypeChanged(true),
            ),
          ),
          const SizedBox(width: 6),
          Expanded(
            child: _RouteOptionButton(
              label: isArabic ? 'ترانزيت متعدد المراحل' : 'Indirect / Transshipment',
              icon: Icons.alt_route,
              isSelected: !isDirectRoute,
              onTap: () => onRouteTypeChanged(false),
            ),
          ),
        ],
      ),
    );
  }
}

class _RouteOptionButton extends StatelessWidget {
  final String label;
  final IconData icon;
  final bool isSelected;
  final VoidCallback onTap;

  const _RouteOptionButton({
    required this.label,
    required this.icon,
    required this.isSelected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final bgColor = isSelected ? AppTheme.sorourCobalt : const Color(0x00000000);
    final fgColor = isSelected ? AppTheme.white : AppTheme.textSecondaryOf(context);

    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(6),
      child: Container(
        padding: const EdgeInsetsDirectional.symmetric(vertical: 8, horizontal: 8),
        decoration: BoxDecoration(
          color: bgColor,
          borderRadius: BorderRadius.circular(6),
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 16, color: fgColor),
            const SizedBox(width: 6),
            Flexible(
              child: Text(
                label,
                overflow: TextOverflow.ellipsis,
                maxLines: 1,
                style: TextStyle(
                  fontSize: 12.5,
                  fontWeight: isSelected ? FontWeight.bold : FontWeight.w500,
                  color: fgColor,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
