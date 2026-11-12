import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../import_files/models/import_file_model.dart';
import '../../shipment_updates/widgets/shipment_update_dialog.dart';
import '../../smart_tasks/providers/smart_tasks_provider.dart';
import '../providers/operational_dashboard_provider.dart';
import 'dashboard_card_drilldown_dialog.dart';
import 'operational_kpi_card.dart';
import 'operational_sla_kpi_badge.dart';

export 'operational_sla_kpi_badge.dart';

/// Compact Horizontal KPI Metric Strip with drill-down modal integrations.
///
/// Follows Type B Master Data & Dashboard layout taxonomy:
/// - Single horizontal scrolling metric strip (NEVER a 2x2 or 2x4 grid)
/// - Height: 78px per card
/// - Pure single-locale BiDi isolation for metrics
/// - Zero hardcoded raw color tokens
class OperationalKpiBarSection extends ConsumerWidget {
  final dynamic data;
  final DisplayDensityMode density;
  final void Function(String shipmentCode) onFocusShipment;

  const OperationalKpiBarSection({
    super.key,
    required this.data,
    required this.density,
    required this.onFocusShipment,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';
    final tasksState = ref.watch(smartTasksProvider);
    final shipments = (data.shipments as List<dynamic>).cast<ImportFileModel>();
    final tasks = tasksState.tasks;

    void onCompleteTask(int taskId) async {
      try {
        await ref.read(smartTasksProvider.notifier).updateTask(taskId, {'status': 'Completed'});
        ref.read(operationalDashboardProvider.notifier).fetchDashboard();
      } catch (e) {
        if (context.mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            AppTheme.snackBar(context, e.toString(), severity: AppSeverity.danger),
          );
        }
      }
    }

    void onDailyUpdate(ImportFileModel shipment) {
      ShipmentUpdateDialog.show(
        context,
        initialFileId: shipment.importFileId,
        initialFileCode: DisplayNameResolver.resolveShipmentTitle(shipment, isArabic: isArabic),
        initialTargetPhase: shipment.currentModule,
      );
    }

    List<DrillDownItem> getRecords(DashboardCardType type) {
      return DashboardDrillDownHelper.getRecords(
        type: type,
        shipments: shipments,
        tasks: tasks,
        isArabic: isArabic,
        l: l,
        onFocusShipment: onFocusShipment,
        onCompleteTask: onCompleteTask,
        onDailyUpdate: onDailyUpdate,
      );
    }

    final todaysTasks = getRecords(DashboardCardType.todaysTasks);
    final pendingTasks = getRecords(DashboardCardType.pendingTasks);
    final upcomingShipments = getRecords(DashboardCardType.upcomingShipments);
    final arrivingThisWeek = getRecords(DashboardCardType.arrivingThisWeek);
    final etaChanges = getRecords(DashboardCardType.etaChanges);
    final waitingForPayment = getRecords(DashboardCardType.waitingForPayment);
    final waitingForForm4 = getRecords(DashboardCardType.waitingForForm4);
    final pendingRequirements = getRecords(DashboardCardType.pendingRequirements);
    final highPriorityAlerts = getRecords(DashboardCardType.highPriorityAlerts);

    return SelectionArea(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const OperationalSlaKpiBadge(),
          const SizedBox(height: 12),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                _buildCard(context, l.kpiTodaysTasks, '\u200E${todaysTasks.length}\u200F ${l.tasksCountUnit}', l.kpiTodaysTasksSub, Icons.today, AppTheme.cobalt, todaysTasks, l, isArabic),
                const SizedBox(width: 10),
                _buildCard(context, l.kpiPendingTasks, '\u200E${pendingTasks.length}\u200F ${l.tasksCountUnit}', l.kpiPendingTasksSub, Icons.pending_actions, AppTheme.orange, pendingTasks, l, isArabic),
                const SizedBox(width: 10),
                _buildCard(context, l.kpiUpcomingShipments, '\u200E${upcomingShipments.length}\u200F ${l.shipmentCountUnit}', l.kpiUpcomingShipmentsSub, Icons.near_me, AppTheme.emerald, upcomingShipments, l, isArabic),
                const SizedBox(width: 10),
                _buildCard(context, l.kpiArrivingThisWeek, '\u200E${arrivingThisWeek.length}\u200F ${l.shipmentCountUnit}', l.kpiArrivingThisWeekSub, Icons.directions_boat, AppTheme.cobalt, arrivingThisWeek, l, isArabic),
                const SizedBox(width: 10),
                _buildCard(context, l.kpiEtaChanges, '\u200E${etaChanges.length}\u200F ${l.shipmentCountUnit}', l.kpiEtaChangesSub, Icons.edit_calendar, AppTheme.orange, etaChanges, l, isArabic),
                const SizedBox(width: 10),
                _buildCard(context, l.kpiWaitingPayment, '\u200E${waitingForPayment.length}\u200F', l.kpiWaitingPaymentSub, Icons.monetization_on, AppTheme.crimson, waitingForPayment, l, isArabic),
                const SizedBox(width: 10),
                _buildCard(context, l.kpiWaitingForm4, '\u200E${waitingForForm4.length}\u200F ${l.shipmentCountUnit}', l.kpiWaitingForm4Sub, Icons.account_balance, AppTheme.orange, waitingForForm4, l, isArabic),
                const SizedBox(width: 10),
                _buildCard(context, l.kpiPendingRequirements, '\u200E${pendingRequirements.length}\u200F ${l.shipmentCountUnit}', l.kpiPendingRequirementsSub, Icons.rule, AppTheme.crimson, pendingRequirements, l, isArabic),
                const SizedBox(width: 10),
                _buildCard(context, l.kpiHighPriorityAlerts, '\u200E${highPriorityAlerts.length}\u200F', l.kpiHighPriorityAlertsSub, Icons.warning_amber, AppTheme.crimson, highPriorityAlerts, l, isArabic),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildCard(
    BuildContext context,
    String title,
    String mainValue,
    String subtitle,
    IconData icon,
    Color color,
    List<DrillDownItem> records,
    AppLocalizations l,
    bool isArabic,
  ) {
    return OperationalKpiCard(
      density: density,
      cardWidth: 200.0,
      title: title,
      mainValue: mainValue,
      subtitle: subtitle,
      icon: icon,
      color: color,
      records: records,
      clickHint: l.drillDownCardClickHint,
      onTap: () => DashboardCardDrillDownDialog.show(
        context: context,
        title: title,
        icon: icon,
        themeColor: color,
        records: records,
        isArabic: isArabic,
      ),
    );
  }
}
