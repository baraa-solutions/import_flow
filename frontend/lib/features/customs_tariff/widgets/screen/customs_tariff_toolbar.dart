import 'package:flutter/material.dart';
import '../../../../core/helpers/master_data_action_helper.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/action_toolbar.dart';
import '../../providers/customs_tariff_provider.dart';

class CustomsTariffToolbar extends StatelessWidget {
  final DisplayDensityMode density;
  final TextEditingController searchController;
  final bool showInactive;
  final CustomsTariffValidityFilter validityFilter;
  final bool hasTariffs;
  final VoidCallback onAddManual;
  final VoidCallback onSmartNafeza;
  final VoidCallback onDutyCalculator;
  final ValueChanged<String> onMoreActionSelected;
  final ValueChanged<String> onSearchChanged;
  final ValueChanged<bool> onToggleShowInactive;
  final ValueChanged<CustomsTariffValidityFilter>? onValidityFilterChanged;
  final VoidCallback onRefresh;
  final VoidCallback onCopyTsv;

  const CustomsTariffToolbar({
    super.key,
    required this.density,
    required this.searchController,
    required this.showInactive,
    this.validityFilter = CustomsTariffValidityFilter.all,
    required this.hasTariffs,
    required this.onAddManual,
    required this.onSmartNafeza,
    required this.onDutyCalculator,
    required this.onMoreActionSelected,
    required this.onSearchChanged,
    required this.onToggleShowInactive,
    this.onValidityFilterChanged,
    required this.onRefresh,
    required this.onCopyTsv,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return ActionToolbar(
      primaryActions: [
        ElevatedButton.icon(
          style: ElevatedButton.styleFrom(
            backgroundColor: AppTheme.cobalt,
            foregroundColor: Colors.white,
            minimumSize: Size(0, density.buttonHeight),
            padding: density.buttonPadding,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
          ),
          icon: Icon(Icons.add, size: density.buttonIconSize),
          label: Text(
            l10n.addTariffManualBtn,
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: density.buttonFontSize),
          ),
          onPressed: onAddManual,
        ),
        ElevatedButton.icon(
          style: ElevatedButton.styleFrom(
            backgroundColor: AppTheme.orange,
            foregroundColor: Colors.white,
            minimumSize: Size(0, density.buttonHeight),
            padding: density.buttonPadding,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
          ),
          icon: Icon(Icons.auto_fix_high, size: density.buttonIconSize),
          label: Text(
            l10n.smartNafezaDiffEngineBtn,
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: density.buttonFontSize),
          ),
          onPressed: onSmartNafeza,
        ),
        ElevatedButton.icon(
          style: ElevatedButton.styleFrom(
            backgroundColor: AppTheme.emerald,
            foregroundColor: Colors.white,
            minimumSize: Size(0, density.buttonHeight),
            padding: density.buttonPadding,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
          ),
          icon: Icon(Icons.calculate, size: density.buttonIconSize),
          label: Text(
            l10n.dutyCalculatorBtn,
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: density.buttonFontSize),
          ),
          onPressed: onDutyCalculator,
        ),
      ],
      moreActionItems: MasterDataActionHelper.buildStandardMoreActionItems(
        context: context,
        includeTsv: hasTariffs,
      ),
      onMoreActionSelected: onMoreActionSelected,
      searchController: searchController,
      searchHint: l10n.searchTariffsHint,
      onSearchChanged: onSearchChanged,
      filters: [
        if (onValidityFilterChanged != null)
          _buildValidityFilterControl(context),
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              l10n.showInactiveTariffsLabel,
              style: TextStyle(
                fontSize: density.buttonFontSize - 1,
                fontWeight: FontWeight.w600,
                color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal,
              ),
            ),
            const SizedBox(width: 4),
            Transform.scale(
              scale: 0.8,
              child: Switch(
                value: showInactive,
                activeThumbColor: AppTheme.cobalt,
                onChanged: onToggleShowInactive,
              ),
            ),
          ],
        ),
      ],
      quickDataActions: [
        IconButton(
          icon: Icon(Icons.refresh, size: density.buttonIconSize + 2),
          tooltip: l10n.liveRefresh,
          padding: EdgeInsets.zero,
          constraints: BoxConstraints(
            minWidth: density.buttonHeight,
            minHeight: density.buttonHeight,
          ),
          onPressed: onRefresh,
        ),
        if (hasTariffs)
          IconButton(
            icon: Icon(Icons.copy_rounded, size: density.buttonIconSize + 2, color: AppTheme.cobalt),
            tooltip: l10n.customsTariffExportTsvBtn,
            padding: EdgeInsets.zero,
            constraints: BoxConstraints(
              minWidth: density.buttonHeight,
              minHeight: density.buttonHeight,
            ),
            onPressed: onCopyTsv,
          ),
      ],
    );
  }

  Widget _buildValidityFilterControl(BuildContext context) {
    final isRtl = Directionality.of(context) == TextDirection.rtl;
    final labelStyle = TextStyle(
      fontSize: density.buttonFontSize - 1,
      fontWeight: FontWeight.w600,
    );
    final selectedBg = switch (validityFilter) {
      CustomsTariffValidityFilter.active =>
        AppTheme.severityBackgroundOf(context, AppSeverity.success),
      CustomsTariffValidityFilter.expired =>
        AppTheme.severityBackgroundOf(context, AppSeverity.danger),
      CustomsTariffValidityFilter.all => AppTheme.cobalt.withValues(alpha: 0.14),
    };
    final selectedFg = switch (validityFilter) {
      CustomsTariffValidityFilter.active =>
        AppTheme.severityForegroundOf(context, AppSeverity.success),
      CustomsTariffValidityFilter.expired =>
        AppTheme.severityForegroundOf(context, AppSeverity.danger),
      CustomsTariffValidityFilter.all => AppTheme.cobalt,
    };

    return SizedBox(
      height: density.buttonHeight,
      child: SegmentedButton<CustomsTariffValidityFilter>(
        key: const Key('tariffValidityFilter'),
        showSelectedIcon: false,
        style: ButtonStyle(
          visualDensity: VisualDensity.compact,
          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
          padding: const WidgetStatePropertyAll(
            EdgeInsetsDirectional.symmetric(horizontal: 10),
          ),
          side: WidgetStatePropertyAll(
            BorderSide(color: AppTheme.borderOf(context)),
          ),
          shape: WidgetStatePropertyAll(
            RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
          ),
          backgroundColor: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.selected)) return selectedBg;
            return AppTheme.surfaceAltOf(context);
          }),
          foregroundColor: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.selected)) return selectedFg;
            return AppTheme.textSecondaryOf(context);
          }),
        ),
        segments: [
          ButtonSegment(
            value: CustomsTariffValidityFilter.all,
            label: Text(isRtl ? 'الكل' : 'All', style: labelStyle),
          ),
          ButtonSegment(
            value: CustomsTariffValidityFilter.active,
            label: Text(isRtl ? 'سارية' : 'Active', style: labelStyle),
          ),
          ButtonSegment(
            value: CustomsTariffValidityFilter.expired,
            label: Text(isRtl ? 'منتهية' : 'Expired', style: labelStyle),
          ),
        ],
        selected: {validityFilter},
        onSelectionChanged: (selection) => onValidityFilterChanged?.call(selection.first),
      ),
    );
  }
}
