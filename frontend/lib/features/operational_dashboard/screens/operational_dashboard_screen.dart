import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/performance/dispose_tracker.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/page_header.dart';
import '../../lifecycle_board/providers/lifecycle_board_provider.dart';
import '../../shipment_updates/providers/shipment_updates_provider.dart';
import '../../smart_tasks/models/smart_task_model.dart';
import '../../smart_tasks/providers/smart_tasks_provider.dart';
import '../../vessel_tracking/providers/vessel_tracking_provider.dart';
import '../providers/operational_dashboard_provider.dart';
import '../widgets/operational_dashboard_shipments_sliver.dart';
import '../widgets/operational_dashboard_sliver_content.dart';

/// Coordinator screen for the Sorour Logistics Operational Dashboard.
/// Screen 1: "Operational Workspace Dashboard"
class OperationalDashboardScreen extends ConsumerStatefulWidget {
  const OperationalDashboardScreen({super.key});

  @override
  ConsumerState<OperationalDashboardScreen> createState() =>
      _OperationalDashboardScreenState();
}

class _OperationalDashboardScreenState
    extends ConsumerState<OperationalDashboardScreen>
    with DisposeTrackerMixin<OperationalDashboardScreen> {
  final TextEditingController _searchController = TextEditingController();

  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      _refreshAll();
    });
  }

  void _refreshAll() {
    ref.invalidate(operationalDashboardProvider);
    ref.invalidate(lifecycleBoardSummaryProvider);
    ref.invalidate(smartTasksProvider);
    ref.invalidate(shipmentUpdatesProvider);
    ref.invalidate(vesselTrackingRadarProvider);
    ref.read(operationalDashboardProvider.notifier).fetchDashboard();
    ref.read(smartTasksProvider.notifier).fetchTasks();
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final dashboardState = ref.watch(operationalDashboardProvider);
    final boardAsync = ref.watch(lifecycleBoardSummaryProvider);
    final notifier = ref.read(operationalDashboardProvider.notifier);
    final density = ref.watch(displayDensityProvider);
    final l = context.l10n;
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';
    final tasksState = ref.watch(smartTasksProvider);

    // Memoize / pre-group open tasks by importFileId once per build (O(N) instead of O(N*M))
    final Map<int, List<SmartTaskModel>> openTasksByFileId = {};
    for (final t in tasksState.tasks) {
      if (t.importFileId != null && t.status != 'Completed') {
        (openTasksByFileId[t.importFileId!] ??= []).add(t);
      }
    }

    final regTasks = tasksState.tasks
        .where((t) =>
            (t.taskType == 'Regulatory Compliance' ||
                (t.phaseName != null && t.phaseName!.contains('STEP_03'))) &&
            t.status != 'Completed')
        .toList();

    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: PageHeader(
        icon: Icons.dashboard_outlined,
        iconColor: AppTheme.cobalt,
        title: l.operationalDashboardTitle,
        elevation: 2,
        actions: [
          AppButton(
            label: l.refresh,
            icon: Icons.refresh,
            size: AppButtonSize.small,
            variant: AppButtonVariant.primary,
            onPressed: _refreshAll,
          ),
          const SizedBox(width: 8),
        ],
      ),
      body: SelectionArea(
        child: CustomScrollView(
          slivers: [
            // Zone 0 to Zone 3: Executive Header Content
            OperationalDashboardSliverContent(
              dashboardState: dashboardState,
              notifier: notifier,
              density: density,
              isArabic: isArabic,
              searchController: _searchController,
              boardData: boardAsync.valueOrNull,
              isBoardLoading: boardAsync.isLoading,
              regTasks: regTasks,
            ),

            // Zone 4: Virtualized Shipment Cards List
            OperationalDashboardShipmentsSliver(
              dashboardState: dashboardState,
              notifier: notifier,
              searchController: _searchController,
              isArabic: isArabic,
              openTasksByFileId: openTasksByFileId,
            ),

            // 5. Anti-Overlap Clearance (+72px buffer for floating AI Assistant launcher)
            const SliverToBoxAdapter(
              child: SizedBox(height: 72),
            ),
          ],
        ),
      ),
    );
  }
}
