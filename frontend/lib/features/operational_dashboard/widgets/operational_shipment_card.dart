import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/directional_icon.dart';
import '../../import_files/models/import_file_model.dart';
import '../../import_files/widgets/shipment_milestone_tracker.dart';
import '../../smart_tasks/models/smart_task_model.dart';
import 'operational_format_helper.dart';
import 'operational_linked_tasks_section.dart';
import 'operational_next_step_card.dart';
import 'operational_priority_badge.dart';
import 'operational_shipment_card_actions.dart';
import 'operational_shipment_card_tracking_badge.dart';
import 'operational_stage_pathway.dart';

export 'operational_linked_tasks_section.dart';
export 'operational_priority_badge.dart';
export 'operational_shipment_card_actions.dart';
export 'operational_shipment_card_tracking_badge.dart';
export 'operational_stage_pathway.dart';

/// Standalone Shipment Operational Card displayed in the dashboard list.
class OperationalShipmentCard extends StatelessWidget {
  final ImportFileModel shipment;
  final bool isArabic;
  final List<SmartTaskModel> linkedTasks;
  final VoidCallback? onRecordDailyUpdate;
  final VoidCallback? onSkipStep;
  final VoidCallback? onCloseShipment;
  final VoidCallback? onOpenComprehensiveReport;
  final void Function(SmartTaskModel task, bool isCompleted)? onTaskStatusChanged;
  final ValueChanged<int>? onNavigate;
  final VoidCallback? onManageAllTasks;

  const OperationalShipmentCard({
    super.key,
    required this.shipment,
    this.isArabic = true,
    this.linkedTasks = const [],
    this.onRecordDailyUpdate,
    this.onSkipStep,
    this.onCloseShipment,
    this.onOpenComprehensiveReport,
    this.onTaskStatusChanged,
    this.onNavigate,
    this.onManageAllTasks,
  });

  @override
  Widget build(BuildContext context) {
    final isDark = AppTheme.isDark(context);
    final l = context.l10n;
    final s = shipment;

    return Card(
      margin: const EdgeInsetsDirectional.only(bottom: 12),
      elevation: 2,
      child: Padding(
        padding: const EdgeInsetsDirectional.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _buildHeader(context, s, isDark, l),
            const Divider(height: 20),
            _buildMetadataGrid(context, s, isDark, l),
            // 🚢 72h Ocean Tracking SLA & Route Type Metadata Badge
            OperationalShipmentCardTrackingBadge(
              shipment: s,
              isArabic: isArabic,
            ),
            const SizedBox(height: 8),
            // 3-Way Stage Pathway: Previous -> Current -> Next
            OperationalStagePathway(
              shipment: s,
              isArabic: isArabic,
            ),
            // Milestone Progress Tracker
            ShipmentMilestoneTracker(importFile: s),
            // Next Step & Target Action Card
            OperationalNextStepCard(
              shipment: s,
              isArabic: isArabic,
              onNavigate: onNavigate,
            ),
            // Linked Smart Tasks Section
            OperationalLinkedTasksSection(
              shipment: s,
              linkedTasks: linkedTasks,
              onTaskStatusChanged: onTaskStatusChanged,
              onManageAllTasks: onManageAllTasks,
            ),
            if (s.status == 'Closed' || s.closureReason != null)
              _buildClosedNotice(context, s, isArabic, l),
            const SizedBox(height: 10),
            OperationalShipmentCardActions(
              shipment: s,
              onRecordDailyUpdate: onRecordDailyUpdate,
              onSkipStep: onSkipStep,
              onCloseShipment: onCloseShipment,
              onOpenComprehensiveReport: onOpenComprehensiveReport,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHeader(
    BuildContext context,
    ImportFileModel s,
    bool isDark,
    AppLocalizations l,
  ) {
    return Wrap(
      alignment: WrapAlignment.spaceBetween,
      crossAxisAlignment: WrapCrossAlignment.center,
      spacing: 8,
      runSpacing: 8,
      children: [
        Wrap(
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 8,
          runSpacing: 4,
          children: [
            CopyableText(
              DisplayNameResolver.resolveShipmentName(s, isArabic: isArabic),
              style: TextStyle(
                fontWeight: FontWeight.bold,
                fontSize: 14,
                color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
              ),
            ),
            if (s.customFileNumber != null &&
                s.customFileNumber!.trim().isNotEmpty &&
                s.customFileNumber!.trim() != s.importFileCode)
              Container(
                padding: const EdgeInsetsDirectional.fromSTEB(8, 2, 8, 2),
                decoration: BoxDecoration(
                  color: AppTheme.wcagCobalt.withValues(alpha: isDark ? 0.25 : 0.1),
                  borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                ),
                child: CopyableText(
                  s.importFileCode,
                  textDirection: TextDirection.ltr,
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: 11,
                    color: isDark ? AppTheme.sorourSky : AppTheme.wcagCobalt,
                  ),
                ),
              ),
            CopyableText(
              s.companyName,
              style: TextStyle(
                fontWeight: FontWeight.w600,
                fontSize: 13,
                color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary,
              ),
            ),
            CopyableText(
              '${DirectionalArrow.symbolForArabic(isArabic)} ${s.supplierName}',
              style: TextStyle(
                fontSize: 13,
                color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
              ),
            ),
          ],
        ),
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            OperationalPriorityBadge(priority: s.priority, l: l),
            const SizedBox(width: 6),
            IconButton(
              icon: const Icon(Icons.copy_rounded, size: 16, color: AppTheme.wcagCobalt),
              tooltip: l.copyTooltip,
              onPressed: () {
                final shipmentTitle = DisplayNameResolver.resolveShipmentTitle(
                  s,
                  isArabic: isArabic,
                  includeCodeSecondary: true,
                );
                final arrow = DirectionalArrow.symbolForArabic(isArabic);
                final text =
                    '$shipmentTitle | ${s.companyName} $arrow ${s.supplierName} | ${OperationalFormatHelper.formatStageName(s.displayStepKey, isArabic: isArabic)}';
                CopyHelper.copy(context, text);
              },
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildMetadataGrid(
    BuildContext context,
    ImportFileModel s,
    bool isDark,
    AppLocalizations l,
  ) {
    return LayoutBuilder(
      builder: (context, cardConstraints) {
        final isNarrow = cardConstraints.maxWidth < 520;
        final phaseColumn = Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            CopyableText(
              '${l.currentPhase}: ${OperationalFormatHelper.formatStageName(s.displayStepKey, isArabic: isArabic)}',
              style: TextStyle(
                fontWeight: FontWeight.w600,
                fontSize: 12,
                color: isDark ? AppTheme.darkTextPrimary : null,
              ),
            ),
            CopyableText(
              '${l.operationalStep}: ${s.displayStage(l, (t) => OperationalFormatHelper.formatStageName(t, isArabic: isArabic))}',
              style: TextStyle(
                fontSize: 11,
                color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
              ),
            ),
          ],
        );
        final brokerColumn = Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            CopyableText(
              '${l.customsBrokerLabel} ${s.brokerName ?? l.unassigned}',
              style: TextStyle(
                fontWeight: FontWeight.w600,
                fontSize: 12,
                color: isDark ? AppTheme.darkTextPrimary : null,
              ),
            ),
            CopyableText(
              '${l.purchaseOrder} ${s.poNumber ?? l.unassigned}',
              style: TextStyle(
                fontSize: 11,
                color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
              ),
            ),
          ],
        );
        final progressColumn = Column(
          crossAxisAlignment: isNarrow ? CrossAxisAlignment.start : CrossAxisAlignment.end,
          children: [
            CopyableText(
              '${s.progressPercent.toStringAsFixed(0)}%',
              style: const TextStyle(
                fontWeight: FontWeight.bold,
                color: AppTheme.wcagEmerald,
                fontSize: 14,
              ),
            ),
            SizedBox(
              width: 80,
              child: LinearProgressIndicator(
                value: s.progressPercent / 100.0,
                backgroundColor: isDark ? AppTheme.darkElevatedSurface : AppTheme.border,
                color: AppTheme.wcagEmerald,
              ),
            ),
          ],
        );

        if (isNarrow) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(child: phaseColumn),
                  progressColumn,
                ],
              ),
              const SizedBox(height: 8),
              brokerColumn,
            ],
          );
        }

        return Row(
          children: [
            Expanded(child: phaseColumn),
            Expanded(child: brokerColumn),
            progressColumn,
          ],
        );
      },
    );
  }

  Widget _buildClosedNotice(
    BuildContext context,
    ImportFileModel s,
    bool isArabic,
    AppLocalizations l,
  ) {
    return Container(
      width: double.infinity,
      margin: const EdgeInsetsDirectional.only(top: 10),
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: AppTheme.crimson.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: AppTheme.crimson.withValues(alpha: 0.3)),
      ),
      child: Row(
        children: [
          const Icon(Icons.cancel, color: AppTheme.crimson, size: 18),
          const SizedBox(width: 8),
          Expanded(
            child: CopyableText(
              '🚫 ${l.closedShipment} [${OperationalFormatHelper.formatStageName(s.closedAtPhase ?? s.displayStepKey, isArabic: isArabic)}] — ${s.closureReason ?? s.displayStage(l, (t) => OperationalFormatHelper.formatStageName(t, isArabic: isArabic))}',
              style: const TextStyle(
                fontWeight: FontWeight.bold,
                color: AppTheme.crimson,
                fontSize: 12,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
