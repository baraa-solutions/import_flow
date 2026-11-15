import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/locale_provider.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../import_files/models/import_file_model.dart';
import '../../providers/operational_dashboard_provider.dart';
import 'cockpit_phase_node_card.dart';
import 'cockpit_scope_selector_bar.dart';

export 'cockpit_phase_node_card.dart';

/// Interactive 6-Phase (25 Steps) GPS Ribbon for the Operational Dashboard.
class CockpitLifecycleGpsRibbon extends ConsumerWidget {
  const CockpitLifecycleGpsRibbon({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scope = ref.watch(cockpitScopeProvider);
    final focusedShipment = ref.watch(cockpitFocusedShipmentProvider);
    final selectedProjectId = ref.watch(cockpitSelectedProjectIdProvider);
    final dashboardState = ref.watch(operationalDashboardProvider);
    final notifier = ref.read(operationalDashboardProvider.notifier);
    final isDark = AppTheme.isDark(context);
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';

    final allShipments = dashboardState.data.asData?.value.shipments ?? const <ImportFileModel>[];
    final selectedPhase = dashboardState.selectedPhase;

    return SelectionArea(
      child: Container(
        width: double.infinity,
        padding: const EdgeInsetsDirectional.fromSTEB(12, 8, 12, 8),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkCardBackground : AppTheme.surface,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.route_outlined, size: 16, color: AppTheme.cobalt),
                const SizedBox(width: 6),
                Flexible(
                  child: Text(
                    isArabic
                        ? 'مسار دورة حياة الشحنة (6 مراحل و 25 خطوة)'
                        : 'Shipment Lifecycle Pipeline (6 Phases & 25 Steps)',
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.bold,
                      color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                if (scope == CockpitScope.focusedShipment && focusedShipment != null)
                  _buildHeaderBadge(
                    isArabic
                        ? 'كابينة الشحنة: ${focusedShipment.importFileCode}'
                        : 'Shipment Cabin: ${focusedShipment.importFileCode}',
                    AppTheme.cobalt,
                    isDark,
                  )
                else if (selectedPhase != null) ...[
                  _buildHeaderBadge(
                    isArabic
                        ? 'تصفية نشطة: $selectedPhase'
                        : 'Active Filter: $selectedPhase',
                    AppTheme.cobalt,
                    isDark,
                  ),
                  const SizedBox(width: 8),
                  AppButton(
                    label: isArabic ? 'إلغاء التصفية' : 'Clear Filter',
                    icon: Icons.filter_alt_off_outlined,
                    variant: AppButtonVariant.outline,
                    size: AppButtonSize.small,
                    onPressed: () => notifier.togglePhase(selectedPhase),
                  ),
                ],
              ],
            ),
            const SizedBox(height: 8),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  for (int i = 0; i < kCanonical9Phases.length; i++) ...[
                    CockpitPhaseNodeCard(
                      phase: kCanonical9Phases[i],
                      scope: scope,
                      focusedShipment: focusedShipment,
                      selectedProjectId: selectedProjectId,
                      allShipments: allShipments,
                      selectedPhase: selectedPhase,
                      notifier: notifier,
                      isDark: isDark,
                      isArabic: isArabic,
                    ),
                    if (i < kCanonical9Phases.length - 1)
                      Padding(
                        padding: const EdgeInsetsDirectional.fromSTEB(2, 0, 2, 0),
                        child: Icon(
                          isArabic ? Icons.chevron_left_rounded : Icons.chevron_right_rounded,
                          size: 16,
                          color: isDark ? AppTheme.darkBorder : AppTheme.borderStrong,
                        ),
                      ),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHeaderBadge(String label, Color color, bool isDark) {
    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(8, 3, 8, 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: isDark ? 0.20 : 0.08),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: color.withValues(alpha: 0.3)),
      ),
      child: Text(
        label,
        style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: color),
      ),
    );
  }
}
