import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/app_status_badge.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../container_tracking_provider.dart';

/// Container Tracking Table displaying individual units and operational parameters.
class ContainerTrackerTable extends ConsumerWidget {
  final List<ContainerUnitData> containers;
  final VoidCallback onRefresh;
  final ValueChanged<ContainerUnitData> onSelectTimeline;
  final ValueChanged<ContainerUnitData> onSelectDemurrage;

  const ContainerTrackerTable({
    super.key,
    required this.containers,
    required this.onRefresh,
    required this.onSelectTimeline,
    required this.onSelectDemurrage,
  });

  String _statusLabel(AppLocalizations l10n, String status) {
    switch (status) {
      case 'ON_VESSEL':
        return l10n.containerTrackingStatusOnVessel;
      case 'DISCHARGED':
        return l10n.containerTrackingStatusDischarged;
      case 'GATE_OUT_HELD':
        return l10n.containerTrackingStatusGateOutHeld;
      case 'RETURNED_EMPTY':
        return l10n.containerTrackingStatusReturnedEmpty;
      case 'DAMAGED':
        return l10n.containerTrackingStatusDamaged;
      default:
        return status;
    }
  }

  AppSeverity _statusSeverity(String status) {
    switch (status) {
      case 'RETURNED_EMPTY':
        return AppSeverity.success;
      case 'GATE_OUT_HELD':
      case 'DISCHARGED':
        return AppSeverity.warning;
      case 'DAMAGED':
        return AppSeverity.danger;
      default:
        return AppSeverity.info;
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final headerStyle = TextStyle(fontWeight: FontWeight.bold, fontSize: headerFontSize);

    if (containers.isEmpty) {
      return Center(
        child: Padding(
          padding: density.contentPadding,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.inbox_outlined, size: 48, color: AppTheme.border),
              const SizedBox(height: 12),
              Text(
                l10n.containerTrackingEmpty,
                style: TextStyle(
                  fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize + 1),
                  fontWeight: FontWeight.bold,
                  color: AppTheme.charcoal,
                ),
              ),
              const SizedBox(height: 8),
              AppButton(
                label: l10n.refresh,
                icon: Icons.refresh,
                variant: AppButtonVariant.secondary,
                onPressed: onRefresh,
              ),
            ],
          ),
        ),
      );
    }

    return LayoutBuilder(
      builder: (context, constraints) {
        return SingleChildScrollView(
          scrollDirection: Axis.vertical,
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: ConstrainedBox(
              constraints: BoxConstraints(minWidth: constraints.maxWidth),
              child: DataTable(
                headingRowColor: WidgetStateProperty.all(AppTheme.surfaceAlt),
                headingRowHeight: density.tableHeadingHeight,
                dataRowMinHeight: density.tableRowHeight,
                dataRowMaxHeight: density.tableRowHeight + 8,
                columnSpacing: density.byDensity(20.0, 14.0, 10.0),
                horizontalMargin: density.byDensity(20.0, 14.0, 10.0),
                columns: [
                  DataColumn(label: Text(l10n.containerTrackingColNumber, style: headerStyle)),
                  DataColumn(label: Text(l10n.containerTrackingColType, style: headerStyle)),
                  DataColumn(label: Text(l10n.containerTrackingColSeal, style: headerStyle)),
                  DataColumn(label: Text(l10n.containerTrackingColStatus, style: headerStyle)),
                  DataColumn(label: Text(l10n.containerTrackingColGrossWeight, style: headerStyle)),
                  DataColumn(label: Text(l10n.containerTrackingColDischargeDate, style: headerStyle)),
                  DataColumn(label: Text(l10n.containerTrackingColDemurrage, style: headerStyle)),
                  DataColumn(label: Text(l10n.containerTrackingColActions, style: headerStyle)),
                ],
                rows: containers.map((container) {
                  final demurrage = container.latestDemurrageTotal;
                  return DataRow(
                    cells: [
                      DataCell(
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              container.containerNumber,
                              style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt, fontSize: cellFontSize),
                            ),
                            IconButton(
                              icon: const Icon(Icons.copy, size: 15, color: AppTheme.textSecondary),
                              tooltip: l10n.containerTrackingTooltipCopyContainer,
                              onPressed: () => CopyHelper.copy(context, container.containerNumber),
                            ),
                          ],
                        ),
                      ),
                      DataCell(Text(container.isoType, style: TextStyle(fontSize: cellFontSize))),
                      DataCell(Text(container.sealNumber ?? '—', style: TextStyle(fontSize: cellFontSize))),
                      DataCell(
                        AppStatusBadge(
                          label: _statusLabel(l10n, container.status),
                          severity: _statusSeverity(container.status),
                        ),
                      ),
                      DataCell(
                        Text(
                          container.grossWeight != null ? '${container.grossWeight!.toStringAsFixed(0)} ${l10n.kgUnit}' : '—',
                          style: TextStyle(fontSize: cellFontSize),
                        ),
                      ),
                      DataCell(
                        Text(
                          container.dischargeDate != null
                              ? '${container.dischargeDate!.year}-${container.dischargeDate!.month.toString().padLeft(2, '0')}-${container.dischargeDate!.day.toString().padLeft(2, '0')}'
                              : '—',
                          style: TextStyle(fontSize: cellFontSize),
                        ),
                      ),
                      DataCell(
                        Text(
                          demurrage > 0 ? '${demurrage.toStringAsFixed(2)} ${l10n.usdCurrency}' : l10n.containerTrackingNoDemurrage,
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            fontSize: cellFontSize,
                            color: demurrage > 0 ? AppTheme.crimson : AppTheme.emerald,
                          ),
                        ),
                      ),
                      DataCell(
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            IconButton(
                              icon: const Icon(Icons.timeline, color: AppTheme.cobalt, size: 20),
                              tooltip: l10n.containerTrackingTooltipTimeline,
                              onPressed: () => onSelectTimeline(container),
                            ),
                            IconButton(
                              icon: const Icon(Icons.attach_money, color: AppTheme.orange, size: 20),
                              tooltip: l10n.containerTrackingTooltipDemurrage,
                              onPressed: () => onSelectDemurrage(container),
                            ),
                          ],
                        ),
                      ),
                    ],
                  );
                }).toList(),
              ),
            ),
          ),
        );
      },
    );
  }
}
