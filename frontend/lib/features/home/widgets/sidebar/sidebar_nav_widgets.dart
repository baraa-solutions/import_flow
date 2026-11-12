import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/locale_provider.dart';
import '../../../../core/providers/navigation_provider.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';

/// Hub tile for expandable sidebar navigation sections.
class SidebarHubTile extends ConsumerWidget {
  final IconData icon;
  final String titleEn;
  final String titleAr;
  final Color color;
  final List<Widget> children;
  final bool initiallyExpanded;
  final String searchQuery;

  const SidebarHubTile({
    super.key,
    required this.icon,
    required this.titleEn,
    required this.titleAr,
    required this.color,
    required this.children,
    this.initiallyExpanded = false,
    this.searchQuery = '',
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isSearching = searchQuery.isNotEmpty;
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';
    final title = isArabic ? titleAr : titleEn;

    return Theme(
      data: Theme.of(context).copyWith(
        dividerColor: Colors.transparent,
        hoverColor: const Color(0x0AFFFFFF),
      ),
      child: Container(
        margin: const EdgeInsetsDirectional.fromSTEB(4, 1.5, 4, 1.5),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(6),
          border: Border.all(color: const Color(0x0DFFFFFF)),
        ),
        child: Material(
          color: const Color(0x08FFFFFF),
          borderRadius: BorderRadius.circular(6),
          child: ExpansionTile(
            key: isSearching ? UniqueKey() : null,
            initiallyExpanded: isSearching ? true : initiallyExpanded,
            tilePadding: const EdgeInsetsDirectional.fromSTEB(6, 0, 6, 0),
            childrenPadding: const EdgeInsetsDirectional.only(bottom: 2),
            leading: Container(
              padding: const EdgeInsetsDirectional.all(4),
              decoration: BoxDecoration(
                color: color.withValues(alpha: 0.2),
                borderRadius: BorderRadius.circular(4),
              ),
              child: Icon(icon, color: color, size: 14),
            ),
            title: Text(
              title,
              style: const TextStyle(
                color: AppTheme.white,
                fontSize: 11,
                fontWeight: FontWeight.bold,
                letterSpacing: 0.1,
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
            iconColor: color,
            collapsedIconColor: const Color(0x8AFFFFFF),
            children: children,
          ),
        ),
      ),
    );
  }
}

/// Menu item for direct screen navigation.
class SidebarMenuItem extends ConsumerWidget {
  final IconData icon;
  final String titleEn;
  final String titleAr;
  final int index;
  final String searchQuery;
  final int selectedIndex;

  const SidebarMenuItem({
    super.key,
    required this.icon,
    required this.titleEn,
    required this.titleAr,
    required this.index,
    required this.searchQuery,
    required this.selectedIndex,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final query = searchQuery.trim().toLowerCase();
    if (query.isNotEmpty &&
        !titleEn.toLowerCase().contains(query) &&
        !titleAr.toLowerCase().contains(query)) {
      return const SizedBox.shrink();
    }

    final isArabic = ref.watch(localeProvider).languageCode == 'ar';
    final density = ref.watch(displayDensityProvider);
    final title = isArabic ? titleAr : titleEn;
    final isSelected = selectedIndex == index;

    final verticalPadding =
        density == DisplayDensityMode.ultraCompact ? 4.0 : 6.0;
    final iconSize =
        density == DisplayDensityMode.ultraCompact ? 13.0 : 14.0;

    return Container(
      margin: const EdgeInsetsDirectional.fromSTEB(3, 1, 3, 1),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(4),
        border: isSelected
            ? const BorderDirectional(
                start: BorderSide(color: AppTheme.cobalt, width: 3))
            : null,
      ),
      child: Material(
        color: isSelected ? AppTheme.cobaltMedium : Colors.transparent,
        borderRadius: BorderRadius.circular(4),
        child: InkWell(
          borderRadius: BorderRadius.circular(4),
          onTap: () => selectNavigationIndex(ref, index),
          child: Padding(
            padding: EdgeInsetsDirectional.fromSTEB(
                6, verticalPadding, 6, verticalPadding),
            child: Row(
              children: [
                Icon(
                  icon,
                  size: iconSize,
                  color: isSelected ? AppTheme.cobalt : const Color(0xCCECF0F1),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    title,
                    style: TextStyle(
                      color: isSelected ? AppTheme.white : AppTheme.cloudWhite,
                      fontWeight:
                          isSelected ? FontWeight.bold : FontWeight.w600,
                      fontSize: density.sidebarNavFontSize,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Action item for dialogs or interactive callbacks.
class SidebarActionMenuItem extends ConsumerWidget {
  final IconData icon;
  final String titleEn;
  final String titleAr;
  final VoidCallback onTap;
  final Color? color;
  final String searchQuery;

  const SidebarActionMenuItem({
    super.key,
    required this.icon,
    required this.titleEn,
    required this.titleAr,
    required this.onTap,
    this.color,
    this.searchQuery = '',
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final query = searchQuery.trim().toLowerCase();
    if (query.isNotEmpty &&
        !titleEn.toLowerCase().contains(query) &&
        !titleAr.toLowerCase().contains(query)) {
      return const SizedBox.shrink();
    }

    final density = ref.watch(displayDensityProvider);
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';
    final title = isArabic ? titleAr : titleEn;
    final verticalPadding =
        density == DisplayDensityMode.ultraCompact ? 4.0 : 6.0;
    final iconSize =
        density == DisplayDensityMode.ultraCompact ? 13.0 : 14.0;

    return Container(
      margin: const EdgeInsetsDirectional.fromSTEB(3, 1, 3, 1),
      decoration: BoxDecoration(borderRadius: BorderRadius.circular(4)),
      child: Material(
        color: Colors.transparent,
        borderRadius: BorderRadius.circular(4),
        child: InkWell(
          borderRadius: BorderRadius.circular(4),
          onTap: onTap,
          child: Padding(
            padding: EdgeInsetsDirectional.fromSTEB(
                6, verticalPadding, 6, verticalPadding),
            child: Row(
              children: [
                Icon(
                  icon,
                  size: iconSize,
                  color: color ?? const Color(0xCCECF0F1),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    title,
                    style: TextStyle(
                      color: color ?? AppTheme.cloudWhite,
                      fontWeight: FontWeight.w600,
                      fontSize: density.sidebarNavFontSize,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
