import 'cockpit/cockpit_scope_selector_bar.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/providers/navigation_provider.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/app_shimmer_skeleton.dart';
import '../../import_files/models/import_file_model.dart';
import '../../import_files/widgets/close_shipment_dialog.dart';
import '../../lifecycle_board/widgets/skip_step_dialog_helper.dart';
import '../../shipment_updates/widgets/shipment_update_dialog.dart';
import '../../smart_tasks/models/smart_task_model.dart';
import '../../smart_tasks/providers/smart_tasks_provider.dart';
import '../providers/operational_dashboard_provider.dart';
import 'operational_format_helper.dart';
import 'operational_shipment_card.dart';
import 'operational_state_cards.dart';

/// Zone 4: Virtualized shipment cards list sliver for Operational Dashboard.
class OperationalDashboardShipmentsSliver extends ConsumerWidget {
  final OperationalDashboardState dashboardState;
  final OperationalDashboardNotifier notifier;
  final TextEditingController searchController;
  final bool isArabic;
  final Map<int, List<SmartTaskModel>> openTasksByFileId;

  const OperationalDashboardShipmentsSliver({
    super.key,
    required this.dashboardState,
    required this.notifier,
    required this.searchController,
    required this.isArabic,
    required this.openTasksByFileId,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;

    return dashboardState.data.when(
      loading: () => ShipmentListShimmerSkeleton.sliver(count: 3),
      error: (err, _) => SliverToBoxAdapter(
        child: Padding(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: 20),
          child: OperationalErrorCard(notifier: notifier),
        ),
      ),
      data: (dashboardData) {
        final cockpitShipment = ref.watch(cockpitFocusedShipmentProvider);
        final cockpitProjectId = ref.watch(cockpitSelectedProjectIdProvider);
        List<ImportFileModel> shipments = dashboardData.shipments;
        if (cockpitShipment != null) {
          shipments = shipments.where((s) => s.importFileId == cockpitShipment.importFileId).toList();
          if (shipments.isEmpty) shipments = [cockpitShipment];
        } else if (cockpitProjectId != null) {
          shipments = shipments.where((s) => s.projectIds.contains(cockpitProjectId)).toList();
        }
        if (shipments.isEmpty) {
          return SliverToBoxAdapter(
            child: Padding(
              padding: const EdgeInsetsDirectional.fromSTEB(20, 0, 20, 40),
              child: OperationalEmptyStateCard(
                notifier: notifier,
                searchController: searchController,
              ),
            ),
          );
        }
        return SliverPadding(
          padding: const EdgeInsetsDirectional.fromSTEB(20, 0, 20, 20),
          sliver: SliverList(
            delegate: SliverChildBuilderDelegate(
              (ctx, idx) {
                final s = shipments[idx];
                final fileTasks = openTasksByFileId[s.importFileId] ?? const [];
                return _buildShipmentCard(ctx, ref, s, isArabic, fileTasks, l);
              },
              childCount: shipments.length,
            ),
          ),
        );
      },
    );
  }

  Widget _buildShipmentCard(
    BuildContext context,
    WidgetRef ref,
    ImportFileModel s,
    bool isArabic,
    List<SmartTaskModel> linkedTasks,
    AppLocalizations l,
  ) {
    return OperationalShipmentCard(
      shipment: s,
      isArabic: isArabic,
      linkedTasks: linkedTasks,
      onOpenComprehensiveReport: () => openComprehensiveReportForFile(ref, s.importFileId),
      onRecordDailyUpdate: () => ShipmentUpdateDialog.show(
        context,
        initialFileId: s.importFileId,
        initialFileCode: DisplayNameResolver.resolveShipmentTitle(s, isArabic: isArabic),
        initialTargetPhase: s.currentModule,
      ),
      onSkipStep: s.status != 'Closed'
          ? () => SkipStepDialogHelper.show(
                context: context,
                ref: ref,
                importFileCode: s.importFileCode,
                currentStepCode: s.currentStepCode ?? s.currentStage,
                currentStepName: OperationalFormatHelper.formatStageName(
                  s.displayStepKey,
                  isArabic: isArabic,
                ),
                onSuccess: () => ref.read(operationalDashboardProvider.notifier).fetchDashboard(),
              )
          : null,
      onCloseShipment: s.status != 'Closed'
          ? () async {
              final closed = await showDialog<bool>(
                context: context,
                builder: (c) => CloseShipmentDialog(
                  importFileId: s.importFileId,
                  importFileCode: DisplayNameResolver.resolveShipmentTitle(s, isArabic: isArabic),
                  currentPhaseName: s.codedStageLabel(l) ??
                      DisplayNameResolver.resolvePhaseName(s.currentModule, isArabic: isArabic),
                ),
              );
              if (closed == true) {
                ref.read(operationalDashboardProvider.notifier).fetchDashboard();
              }
            }
          : null,
      onTaskStatusChanged: (task, isCompleted) async {
        if (isCompleted) {
          try {
            await ref.read(smartTasksProvider.notifier).updateTask(task.taskId, {'status': 'Completed'});
            if (context.mounted) {
              ScaffoldMessenger.of(context).showSnackBar(
                AppTheme.snackBar(
                  context,
                  '${l.taskCompletedSuccessfully}: ${task.displayTitle(context.l10n)}',
                  severity: AppSeverity.success,
                ),
              );
            }
          } catch (e) {
            if (context.mounted) {
              ScaffoldMessenger.of(context).showSnackBar(
                AppTheme.snackBar(context, e.toString(), severity: AppSeverity.danger),
              );
            }
          }
        }
      },
      onNavigate: (index) => selectNavigationIndex(ref, index),
      onManageAllTasks: () => selectNavigationIndex(ref, 40),
    );
  }
}
