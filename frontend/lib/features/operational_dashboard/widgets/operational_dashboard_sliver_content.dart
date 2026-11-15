import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/navigation_provider.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/app_shimmer_skeleton.dart';
import '../../../core/widgets/responsive_layout_builder.dart';
import '../../lifecycle_board/models/lifecycle_board_model.dart';
import '../../shipment_updates/providers/shipment_updates_provider.dart';
import '../../shipment_updates/widgets/shipment_update_dialog.dart';
import '../../smart_tasks/models/smart_task_model.dart';
import '../providers/operational_dashboard_provider.dart';
import 'cockpit/cockpit_lifecycle_gps_ribbon.dart';
import 'cockpit/cockpit_scope_selector_bar.dart';
import 'cockpit/shipment_lifecycle_cockpit_card.dart';
import 'container_demurrage_radar_card.dart';
import 'operational_control_bar.dart';
import 'operational_daily_checkins_card.dart';
import 'operational_interactive_board_banner.dart';
import 'operational_kpi_bar_section.dart';
import 'operational_lifecycle_board_summary_card.dart';
import 'operational_quick_actions_bar.dart';
import 'operational_results_header.dart';
import 'operational_risk_alerts_banner.dart';
import 'tracking_sla_radar_card.dart';

/// Zone 0 to Zone 3: Executive header content sliver for Operational Dashboard.
class OperationalDashboardSliverContent extends ConsumerWidget {
  final OperationalDashboardState dashboardState;
  final OperationalDashboardNotifier notifier;
  final DisplayDensityMode density;
  final bool isArabic;
  final TextEditingController searchController;
  final LifecycleBoardSummaryModel? boardData;
  final bool isBoardLoading;
  final List<SmartTaskModel> regTasks;

  const OperationalDashboardSliverContent({
    super.key,
    required this.dashboardState,
    required this.notifier,
    required this.density,
    required this.isArabic,
    required this.searchController,
    required this.boardData,
    required this.isBoardLoading,
    required this.regTasks,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final updatesState = ref.watch(shipmentUpdatesProvider);
    final focusedShipment = ref.watch(cockpitFocusedShipmentProvider);

    return SliverToBoxAdapter(
      child: Padding(
        padding: EdgeInsetsDirectional.fromSTEB(
          context.isMobile ? 12.0 : 20.0,
          context.isMobile ? 12.0 : 20.0,
          context.isMobile ? 12.0 : 20.0,
          0,
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // 0. Cockpit Context Switcher & 10-Phase Lifecycle GPS Ribbon
            const CockpitScopeSelectorBar(),
            const SizedBox(height: 12),
            const CockpitLifecycleGpsRibbon(),
            const SizedBox(height: 16),

            // Focused Shipment Mission Control Cockpit (The 4 Pillars)
            if (focusedShipment != null) ...[
              ShipmentLifecycleCockpitCard(
                shipment: focusedShipment,
                isArabic: isArabic,
                isFocused: true,
                onClearFocus: () => ref.read(cockpitFocusedShipmentProvider.notifier).state = null,
              ),
              const SizedBox(height: 16),
            ],

            // Executive KPI Summary Cards & Risk Alerts
            dashboardState.data.when(
              loading: () => const DashboardKpiShimmerSkeleton(),
              error: (_, __) => const SizedBox.shrink(),
              data: (data) => Column(
                children: [
                  OperationalKpiBarSection(
                    data: data,
                    density: density,
                    onFocusShipment: (shipmentCode) {
                      searchController.text = shipmentCode;
                      notifier.setSearchQuery(shipmentCode);
                    },
                  ),
                  const SizedBox(height: 16),
                  const ContainerDemurrageRadarCard(),
                  const SizedBox(height: 16),
                  const TrackingSlaRadarCard(),
                  const SizedBox(height: 16),
                  OperationalInteractiveBoardBanner(
                    onOpenBoard: () => selectNavigationIndex(ref, 48),
                  ),
                  const SizedBox(height: 16),
                  OperationalQuickActionsBar(
                    onNavigate: (index) => selectNavigationIndex(ref, index),
                  ),
                  const SizedBox(height: 16),
                  OperationalRiskAlertsBanner(
                    shipments: data.shipments,
                    regTasks: regTasks,
                    isArabic: isArabic,
                  ),
                  const SizedBox(height: 16),
                  OperationalDailyCheckinsCard(
                    shipments: data.shipments,
                    logs: updatesState.logs,
                    isArabic: isArabic,
                    onAddDailyUpdate: () => ShipmentUpdateDialog.show(context),
                  ),
                  const SizedBox(height: 16),
                ],
              ),
            ),

            // 1. Shipment Lifecycle Operations Board Summary (6 Phases / 25 Steps)
            OperationalLifecycleBoardSummaryCard(
              boardData: boardData,
              isLoading: isBoardLoading,
              selectedPhase: dashboardState.selectedPhase,
              isArabic: isArabic,
              onTogglePhase: (phase) => notifier.togglePhase(phase),
              onClearFilter: dashboardState.selectedPhase != null
                  ? () => notifier.togglePhase(dashboardState.selectedPhase!)
                  : null,
              onOpenFullBoard: () => selectNavigationIndex(ref, 48),
            ),
            const SizedBox(height: 16),

            // 2. Control Bar (Priority Group, Customs Broker Dropdown & Search)
            OperationalControlBar(
              dashboardState: dashboardState,
              notifier: notifier,
              density: density,
              searchController: searchController,
            ),
            const SizedBox(height: 16),

            // 3. Results Header & Count
            OperationalResultsHeader(
              dashboardState: dashboardState,
              density: density,
              isArabic: isArabic,
            ),
            const SizedBox(height: 12),
          ],
        ),
      ),
    );
  }
}
