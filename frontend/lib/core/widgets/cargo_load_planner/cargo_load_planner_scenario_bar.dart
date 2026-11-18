import 'package:flutter/material.dart';

import '../../localization/app_localizations.dart';
import '../../theme/app_theme.dart';
import '../../utils/container_requirement_engine.dart';

/// Stacking scenarios and projection view toggles for Cargo Load Planner.
class CargoLoadPlannerScenarioBar extends StatelessWidget {
  final bool? activeStackingMode;
  final CargoOrientationPreference activeOrientationMode;
  final String viewProjection;
  final void Function(CargoOrientationPreference orientation, bool? stacking) onScenarioChanged;
  final ValueChanged<String> onViewProjectionChanged;

  const CargoLoadPlannerScenarioBar({
    super.key,
    required this.activeStackingMode,
    required this.activeOrientationMode,
    required this.viewProjection,
    required this.onScenarioChanged,
    required this.onViewProjectionChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkElevatedSurface : AppTheme.charcoalSurface,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.cloudWhite),
      ),
      child: Wrap(
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: 12,
        runSpacing: 8,
        children: [
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                l.chooseStackingScenario,
                style: TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: 12,
                  color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                ),
              ),
              const SizedBox(width: 8),
              Wrap(
                spacing: 6,
                runSpacing: 4,
                children: [
                  ChoiceChip(
                    label: Text(l.smartHybridOption),
                    selected: activeOrientationMode == CargoOrientationPreference.smartHybrid && activeStackingMode != false,
                    selectedColor: AppTheme.emerald,
                    labelStyle: TextStyle(
                      color: activeOrientationMode == CargoOrientationPreference.smartHybrid && activeStackingMode != false
                          ? AppTheme.white
                          : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                      fontWeight: FontWeight.bold,
                      fontSize: 11,
                    ),
                    onSelected: (val) {
                      if (val) onScenarioChanged(CargoOrientationPreference.smartHybrid, true);
                    },
                  ),
                  ChoiceChip(
                    label: Text(l.flatOnlyOption),
                    selected: activeOrientationMode == CargoOrientationPreference.flatOnly && activeStackingMode != false,
                    selectedColor: AppTheme.wcagCobalt,
                    labelStyle: TextStyle(
                      color: activeOrientationMode == CargoOrientationPreference.flatOnly && activeStackingMode != false
                          ? AppTheme.white
                          : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                      fontWeight: FontWeight.bold,
                      fontSize: 11,
                    ),
                    onSelected: (val) {
                      if (val) onScenarioChanged(CargoOrientationPreference.flatOnly, true);
                    },
                  ),
                  ChoiceChip(
                    label: Text(l.allNonStackableOption),
                    selected: activeStackingMode == false,
                    selectedColor: AppTheme.wcagOrange,
                    labelStyle: TextStyle(
                      color: activeStackingMode == false
                          ? AppTheme.white
                          : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                      fontWeight: FontWeight.bold,
                      fontSize: 11,
                    ),
                    onSelected: (val) {
                      if (val) onScenarioChanged(activeOrientationMode, false);
                    },
                  ),
                  ChoiceChip(
                    label: Text(l.mixedStackingOption),
                    selected: activeStackingMode == null,
                    selectedColor: AppTheme.cobalt,
                    labelStyle: TextStyle(
                      color: activeStackingMode == null
                          ? AppTheme.white
                          : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                      fontWeight: FontWeight.bold,
                      fontSize: 11,
                    ),
                    onSelected: (val) {
                      if (val) onScenarioChanged(activeOrientationMode, null);
                    },
                  ),
                ],
              ),
            ],
          ),
          Wrap(
            spacing: 6,
            runSpacing: 4,
            children: [
              ChoiceChip(
                label: Text(l.poBothViews),
                selected: viewProjection == 'both',
                selectedColor: AppTheme.cobalt,
                labelStyle: TextStyle(
                  color: viewProjection == 'both' ? AppTheme.white : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                  fontWeight: FontWeight.bold,
                  fontSize: 11,
                ),
                onSelected: (val) {
                  if (val) onViewProjectionChanged('both');
                },
              ),
              ChoiceChip(
                label: Text(l.sideView),
                selected: viewProjection == 'side',
                selectedColor: AppTheme.cobalt,
                labelStyle: TextStyle(
                  color: viewProjection == 'side' ? AppTheme.white : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                  fontWeight: FontWeight.bold,
                  fontSize: 11,
                ),
                onSelected: (val) {
                  if (val) onViewProjectionChanged('side');
                },
              ),
              ChoiceChip(
                label: Text(l.topView),
                selected: viewProjection == 'top',
                selectedColor: AppTheme.cobalt,
                labelStyle: TextStyle(
                  color: viewProjection == 'top' ? AppTheme.white : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                  fontWeight: FontWeight.bold,
                  fontSize: 11,
                ),
                onSelected: (val) {
                  if (val) onViewProjectionChanged('top');
                },
              ),
            ],
          ),
        ],
      ),
    );
  }
}
