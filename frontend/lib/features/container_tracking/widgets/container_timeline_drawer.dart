import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../container_tracking_provider.dart';

/// Drawer/Panel showing individual container lifecycle milestones and timeline progression.
class ContainerTimelineDrawer extends ConsumerWidget {
  final ContainerUnitData container;
  final VoidCallback onClose;
  final Function(Map<String, dynamic> updatePayload) onUpdateMilestone;

  const ContainerTimelineDrawer({
    super.key,
    required this.container,
    required this.onClose,
    required this.onUpdateMilestone,
  });

  String _formatDate(DateTime? dt, String fallback) {
    if (dt == null) return fallback;
    return '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')}';
  }

  Widget _buildTimelineStep({
    required BuildContext context,
    required DisplayDensityMode density,
    required String title,
    required String dateText,
    required bool isDone,
    required bool isCurrent,
    required IconData icon,
    required String setNowLabel,
    VoidCallback? onSetToday,
  }) {
    final color = isDone
        ? AppTheme.emerald
        : isCurrent
            ? AppTheme.cobalt
            : AppTheme.border;

    return Padding(
      padding: EdgeInsets.symmetric(vertical: density.byDensity(8.0, 6.0, 4.0)),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          CircleAvatar(
            radius: density.byDensity(16.0, 14.0, 12.0),
            backgroundColor: color.withValues(alpha: 0.15),
            child: Icon(icon, size: density.byDensity(18.0, 16.0, 14.0), color: color),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
                    color: isDone || isCurrent ? AppTheme.textPrimaryOf(context) : AppTheme.textSecondaryOf(context),
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  dateText,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize),
                    color: AppTheme.textSecondaryOf(context),
                  ),
                ),
              ],
            ),
          ),
          if (!isDone && onSetToday != null) ...[
            const SizedBox(width: 8),
            AppButton(
              label: setNowLabel,
              icon: Icons.check,
              size: AppButtonSize.small,
              variant: AppButtonVariant.secondary,
              onPressed: onSetToday,
            ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final padding = density.byDensity(20.0, 14.0, 10.0);
    final labelSize = DisplayDensityMode.clampFontSize(density.inputFontSize);

    return SelectionArea(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 360),
        child: Container(
          width: double.infinity,
          color: AppTheme.surfaceOf(context),
          padding: EdgeInsets.all(padding),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Expanded(
                    child: Text(
                      l10n.containerTrackingTimelineDrawerTitle(container.containerNumber),
                      style: TextStyle(
                        fontWeight: FontWeight.bold,
                        fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
                        color: AppTheme.textPrimaryOf(context),
                      ),
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.close),
                    onPressed: onClose,
                  ),
                ],
              ),
              const Divider(),
              SizedBox(height: density.byDensity(8.0, 6.0, 4.0)),

              // Specs Box
              Container(
                padding: density.cardPadding,
                decoration: BoxDecoration(
                  color: AppTheme.surfaceAlt,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: AppTheme.border.withValues(alpha: 0.3)),
                ),
                child: Column(
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Flexible(
                          child: Text(
                            '${l10n.containerTrackingColType}:',
                            style: TextStyle(color: AppTheme.textSecondary, fontSize: labelSize),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text(container.isoType, style: TextStyle(fontWeight: FontWeight.bold, fontSize: labelSize)),
                      ],
                    ),
                    SizedBox(height: density.byDensity(6.0, 4.0, 3.0)),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Flexible(
                          child: Text(
                            '${l10n.containerTrackingColSeal}:',
                            style: TextStyle(color: AppTheme.textSecondary, fontSize: labelSize),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Flexible(
                          child: Text(
                            container.sealNumber ?? l10n.logisticsExceptionsNotRegistered,
                            textAlign: TextAlign.end,
                            style: TextStyle(fontWeight: FontWeight.bold, fontSize: labelSize),
                          ),
                        ),
                      ],
                    ),
                    SizedBox(height: density.byDensity(6.0, 4.0, 3.0)),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Flexible(
                          child: Text(
                            '${l10n.containerTrackingVgmWeightLabel}:',
                            style: TextStyle(color: AppTheme.textSecondary, fontSize: labelSize),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text(
                          container.vgmWeight != null ? '${container.vgmWeight!.toStringAsFixed(0)} ${l10n.kgUnit}' : '—',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: labelSize),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              SizedBox(height: density.byDensity(16.0, 12.0, 8.0)),

              Text(
                l10n.containerTrackingTimelineMilestonesTitle,
                style: TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
                  color: AppTheme.textPrimaryOf(context),
                ),
              ),
              SizedBox(height: density.byDensity(12.0, 8.0, 6.0)),

              Expanded(
                child: ListView(
                  children: [
                    _buildTimelineStep(
                      context: context,
                      density: density,
                      title: l10n.containerTrackingStepVesselDeparture,
                      dateText: l10n.containerTrackingVesselShipped,
                      isDone: true,
                      isCurrent: container.status == 'ON_VESSEL',
                      icon: Icons.directions_boat,
                      setNowLabel: l10n.containerTrackingSetNowBtn,
                    ),
                    _buildTimelineStep(
                      context: context,
                      density: density,
                      title: l10n.containerTrackingStepDischarge,
                      dateText: _formatDate(container.dischargeDate, l10n.containerTrackingMilestoneNotSet),
                      isDone: container.dischargeDate != null,
                      isCurrent: container.status == 'DISCHARGED',
                      icon: Icons.download,
                      setNowLabel: l10n.containerTrackingSetNowBtn,
                      onSetToday: () {
                        final now = DateTime.now();
                        onUpdateMilestone({
                          'discharge_date': '${now.year}-${now.month.toString().padLeft(2, '0')}-${now.day.toString().padLeft(2, '0')}',
                        });
                      },
                    ),
                    _buildTimelineStep(
                      context: context,
                      density: density,
                      title: l10n.containerTrackingStepGateOut,
                      dateText: _formatDate(container.gateOutHeldDate, l10n.containerTrackingMilestoneNotSet),
                      isDone: container.gateOutHeldDate != null,
                      isCurrent: container.status == 'GATE_OUT_HELD',
                      icon: Icons.local_shipping,
                      setNowLabel: l10n.containerTrackingSetNowBtn,
                      onSetToday: () {
                        final now = DateTime.now();
                        onUpdateMilestone({
                          'gate_out_held_date': '${now.year}-${now.month.toString().padLeft(2, '0')}-${now.day.toString().padLeft(2, '0')}',
                        });
                      },
                    ),
                    _buildTimelineStep(
                      context: context,
                      density: density,
                      title: l10n.containerTrackingStepEmptyReturn,
                      dateText: _formatDate(container.emptyReturnedDate, l10n.containerTrackingMilestoneNotSet),
                      isDone: container.emptyReturnedDate != null,
                      isCurrent: container.status == 'RETURNED_EMPTY',
                      icon: Icons.assignment_return,
                      setNowLabel: l10n.containerTrackingSetNowBtn,
                      onSetToday: () {
                        final now = DateTime.now();
                        onUpdateMilestone({
                          'empty_returned_date': '${now.year}-${now.month.toString().padLeft(2, '0')}-${now.day.toString().padLeft(2, '0')}',
                        });
                      },
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
