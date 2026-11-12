import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/custom_text_field.dart';
import '../models/vessel_tracking_model.dart';

/// KPI model for radar overview metrics
class VesselKpiItem {
  final String label;
  final String value;
  final IconData icon;
  final Color color;

  const VesselKpiItem(this.label, this.value, this.icon, this.color);
}

/// KPI Cards & Search toolbar for VesselTrackingRadarScreen.
/// Enforces the 400-line ceiling and eliminates raw colors.
class VesselTrackingRadarToolbar extends StatelessWidget {
  final LiveRadarOverviewModel overview;
  final TextEditingController searchController;
  final bool isArabic;
  final VoidCallback onSearchChanged;

  const VesselTrackingRadarToolbar({
    super.key,
    required this.overview,
    required this.searchController,
    required this.isArabic,
    required this.onSearchChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _buildKpiMetrics(context),
        const SizedBox(height: 16),
        _buildSearchBar(context),
      ],
    );
  }

  Widget _buildSearchBar(BuildContext context) {
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 8),
      decoration: AppTheme.cardDecorationOf(context),
      child: CustomTextField(
        controller: searchController,
        label: isArabic
            ? 'البحث باسم السفينة، الخط الملاحي، كود التتبع، أو الميناء...'
            : 'Search by vessel, shipping line, tracking code, or port...',
        icon: Icons.search,
        suffixIcon: searchController.text.isNotEmpty
            ? IconButton(
                icon: const Icon(Icons.clear, size: 18),
                onPressed: () {
                  searchController.clear();
                  onSearchChanged();
                },
              )
            : null,
      ),
    );
  }

  Widget _buildKpiMetrics(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final isDesktop = constraints.maxWidth >= 900;
        final cardWidth = isDesktop
            ? (constraints.maxWidth - (5 * 12)) / 6
            : (constraints.maxWidth - 12) / 2;

        final items = [
          VesselKpiItem(
            isArabic ? 'إجمالي الأسطول' : 'Total Fleet',
            '${overview.totalActiveShipments}',
            Icons.directions_boat,
            AppTheme.cobalt,
          ),
          VesselKpiItem(
            isArabic ? 'في عرض البحر' : 'Underway at Sea',
            '${overview.underwayCount}',
            Icons.waves,
            AppTheme.cobalt,
          ),
          VesselKpiItem(
            isArabic ? 'تقترب من الميناء' : 'Approaching Port',
            '${overview.approachingPortCount}',
            Icons.anchor,
            AppTheme.emerald,
          ),
          VesselKpiItem(
            isArabic ? 'راسي بالميناء' : 'Berthed in Port',
            '${overview.inPortCount}',
            Icons.location_city,
            AppTheme.charcoal,
          ),
          VesselKpiItem(
            isArabic ? 'في الموعد المحدد' : 'On Schedule',
            '${overview.onTimeCount}',
            Icons.check_circle,
            AppTheme.emerald,
          ),
          VesselKpiItem(
            isArabic ? 'تأخير مسجل' : 'Delayed',
            '${overview.delayedCount}',
            Icons.warning_amber_rounded,
            overview.delayedCount > 0 ? AppTheme.crimson : AppTheme.charcoal,
          ),
        ];

        return Wrap(
          spacing: 12,
          runSpacing: 12,
          children: items
              .map((item) => SizedBox(
                    width: cardWidth,
                    child: _buildKpiCard(context, item),
                  ))
              .toList(),
        );
      },
    );
  }

  Widget _buildKpiCard(BuildContext context, VesselKpiItem item) {
    return Container(
      decoration: AppTheme.cardDecorationOf(context),
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 12),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsetsDirectional.all(8),
            decoration: BoxDecoration(
              color: item.color.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Icon(item.icon, color: item.color, size: 22),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  item.value,
                  style: TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.bold,
                    color: item.color,
                  ),
                ),
                Text(
                  item.label,
                  style: TextStyle(fontSize: 12, color: AppTheme.textSecondaryOf(context)),
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
