import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/localization/app_localizations.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/app_status_badge.dart';
import '../../core/widgets/back_to_dashboard_button.dart';
import '../../core/widgets/buttons/app_button.dart';
import '../../core/widgets/copyable_data_helper.dart';
import '../../core/widgets/metric_card.dart';
import '../../core/widgets/page_header.dart';
import 'logistics_exceptions_provider.dart';
import 'widgets/acid_impact_resolver_card.dart';
import 'widgets/exception_logger_dialog.dart';
import 'widgets/valuation_appeal_tracker.dart';

/// Coordinator Screen: Logistics Exceptions & Disruptions (Type C).
/// < 350 lines, Parallel UI Decomposition, Pure Arabic.
class LogisticsExceptionsScreen extends ConsumerStatefulWidget {
  const LogisticsExceptionsScreen({super.key});

  @override
  ConsumerState<LogisticsExceptionsScreen> createState() => _LogisticsExceptionsScreenState();
}

class _LogisticsExceptionsScreenState extends ConsumerState<LogisticsExceptionsScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 3, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  void _openResolveDialog(BuildContext context, LogisticsExceptionModel exception) {
    final l10n = context.l10n;
    final strategyController = TextEditingController();
    showDialog(
      context: context,
      builder: (ctx) => Dialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusLg)),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 480),
          child: SelectionArea(
            child: Padding(
              padding: const EdgeInsets.all(20.0),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(l10n.logisticsExceptionsResolveDialogTitle, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  Text('${l10n.logisticsExceptionsExceptionLabel} ${exception.titleAr}', style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary)),
                  const Divider(height: 20),
                  TextField(
                    controller: strategyController,
                    maxLines: 3,
                    decoration: InputDecoration(labelText: l10n.logisticsExceptionsResolutionPlanLabel),
                  ),
                  const SizedBox(height: 20),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.end,
                    children: [
                      AppButton(label: l10n.cancel, variant: AppButtonVariant.ghost, onPressed: () => Navigator.of(ctx).pop()),
                      const SizedBox(width: 8),
                      AppButton(
                        label: l10n.logisticsExceptionsConfirmResolutionBtn,
                        variant: AppButtonVariant.primary,
                        onPressed: () async {
                          if (strategyController.text.trim().isEmpty) return;
                          await ref.read(logisticsExceptionsActionsProvider).resolveException(
                                exception.id,
                                strategyController.text.trim(),
                              );
                          if (ctx.mounted) Navigator.of(ctx).pop();
                        },
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  List<MetricCardData> _buildMetricCards(BuildContext context, ExceptionMetricsModel m) {
    final l10n = context.l10n;
    return [
      MetricCardData(
        title: l10n.logisticsExceptionsMetricTotal,
        value: '${m.totalExceptions}',
        icon: Icons.alt_route_rounded,
        color: AppTheme.cobalt,
      ),
      MetricCardData(
        title: l10n.logisticsExceptionsMetricCritical,
        value: '${m.criticalExceptions}',
        icon: Icons.report_problem_rounded,
        color: AppTheme.crimson,
      ),
      MetricCardData(
        title: l10n.logisticsExceptionsMetricAcidImpacted,
        value: '${m.acidImpactedCount}',
        icon: Icons.calendar_month_rounded,
        color: AppTheme.orange,
      ),
      MetricCardData(
        title: l10n.logisticsExceptionsMetricKpiSuspended,
        value: '${m.kpiSuspendedCount}',
        icon: Icons.pause_circle_filled_rounded,
        color: AppTheme.orange,
      ),
      MetricCardData(
        title: l10n.logisticsExceptionsMetricTotalDispute,
        value: '${m.totalDisputeAmountEgp.toStringAsFixed(0)} ${l10n.egpCurrency}',
        icon: Icons.monetization_on_rounded,
        color: AppTheme.emerald,
      ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final exceptionsAsync = ref.watch(logisticsExceptionsProvider);
    final metricsAsync = ref.watch(exceptionMetricsProvider);
    final metrics = metricsAsync.value ?? ExceptionMetricsModel.empty;

    return SelectionArea(
      child: Scaffold(
        backgroundColor: AppTheme.surfaceAlt,
        appBar: PageHeader(
          title: l10n.logisticsExceptionsTitle,
          subtitle: l10n.logisticsExceptionsSubtitle,
          icon: Icons.alt_route_rounded,
          actions: [
            AppButton(
              label: l10n.refresh,
              icon: Icons.refresh,
              variant: AppButtonVariant.ghost,
              onPressed: () {
                ref.invalidate(logisticsExceptionsProvider);
                ref.invalidate(exceptionMetricsProvider);
              },
            ),
            const SizedBox(width: 8),
            AppButton(
              label: l10n.logisticsExceptionsNewBtn,
              icon: Icons.add_alert_rounded,
              variant: AppButtonVariant.primary,
              onPressed: () => showDialog(
                context: context,
                builder: (_) => const ExceptionLoggerDialog(),
              ),
            ),
            const SizedBox(width: 8),
            const BackToDashboardButton(),
            const SizedBox(width: 8),
          ],
        ),
        body: Column(
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16.0, vertical: 8.0),
              child: MetricCardStrip(metrics: _buildMetricCards(context, metrics)),
            ),
            Container(
              color: AppTheme.surface,
              child: TabBar(
                controller: _tabController,
                labelColor: AppTheme.cobalt,
                indicatorColor: AppTheme.cobalt,
                tabs: [
                  Tab(icon: const Icon(Icons.list_alt), text: l10n.logisticsExceptionsTabActive),
                  Tab(icon: const Icon(Icons.security), text: l10n.logisticsExceptionsTabAcid),
                  Tab(icon: const Icon(Icons.gavel), text: l10n.logisticsExceptionsTabValuation),
                ],
              ),
            ),
            Expanded(
              child: exceptionsAsync.when(
                loading: () => const Center(child: CircularProgressIndicator()),
                error: (e, _) => Center(child: Text(l10n.logisticsExceptionsSaveError(e))),
                data: (items) => TabBarView(
                  controller: _tabController,
                  children: [
                    _buildAllExceptionsList(context, items),
                    _buildAcidResolversList(context, items.where((x) => x.acidNumber != null || x.delayImpactDays > 0).toList()),
                    _buildValuationAppealsList(context, items.where((x) => x.exceptionType == 'VALUATION_DISPUTE' || (x.valuationDisputeAmount != null && x.valuationDisputeAmount! > 0)).toList()),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildAllExceptionsList(BuildContext context, List<LogisticsExceptionModel> items) {
    final l10n = context.l10n;
    if (items.isEmpty) {
      return Center(child: Text(l10n.logisticsExceptionsEmptyActive));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: items.length,
      itemBuilder: (ctx, idx) {
        final item = items[idx];
        return Card(
          margin: const EdgeInsets.only(bottom: 12),
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              children: [
                Icon(
                  item.severity == 'CRITICAL' ? Icons.error_rounded : Icons.warning_amber_rounded,
                  color: item.severity == 'CRITICAL' ? AppTheme.crimson : AppTheme.orange,
                  size: 28,
                ),
                const SizedBox(width: 16),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Text(item.titleAr, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
                          const SizedBox(width: 8),
                          InkWell(
                            onTap: () => CopyHelper.copy(ctx, item.exceptionCode),
                            child: Text(item.exceptionCode, style: const TextStyle(color: AppTheme.cobalt, fontSize: 12)),
                          ),
                          const Spacer(),
                          AppStatusBadge.fromStatus(status: item.status),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(item.description ?? l10n.logisticsExceptionsNoDesc, style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary)),
                      const SizedBox(height: 6),
                      Wrap(
                        spacing: 12,
                        children: [
                          Text(l10n.logisticsExceptionsTimeImpact(item.delayImpactDays), style: const TextStyle(fontSize: 11, color: AppTheme.crimson)),
                          if (item.delayKpiSuspended)
                            Text(l10n.logisticsExceptionsKpiSuspendedLabel, style: const TextStyle(fontSize: 11, color: AppTheme.orange, fontWeight: FontWeight.bold)),
                        ],
                      ),
                    ],
                  ),
                ),
                if (item.status != 'RESOLVED' && item.status != 'CLOSED') ...[
                  const SizedBox(width: 12),
                  AppButton(
                    label: l10n.logisticsExceptionsResolveAndCloseBtn,
                    variant: AppButtonVariant.secondary,
                    onPressed: () => _openResolveDialog(ctx, item),
                  ),
                ],
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildAcidResolversList(BuildContext context, List<LogisticsExceptionModel> items) {
    final l10n = context.l10n;
    if (items.isEmpty) {
      return Center(child: Text(l10n.logisticsExceptionsEmptyAcid));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: items.length,
      itemBuilder: (ctx, idx) => AcidImpactResolverCard(exception: items[idx]),
    );
  }

  Widget _buildValuationAppealsList(BuildContext context, List<LogisticsExceptionModel> items) {
    final l10n = context.l10n;
    if (items.isEmpty) {
      return Center(child: Text(l10n.logisticsExceptionsEmptyValuation));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: items.length,
      itemBuilder: (ctx, idx) => ValuationAppealTracker(exception: items[idx]),
    );
  }
}
