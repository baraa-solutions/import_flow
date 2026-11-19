import 'dart:math' as math;
import 'package:flutter/material.dart';

import '../../localization/app_localizations.dart';
import '../../theme/app_theme.dart';
import '../../utils/container_requirement_engine.dart';
import '../copyable_data_helper.dart';

/// Container load allocations summary table.
class CargoLoadPlannerTable extends StatelessWidget {
  final List<ContainerPackingResult> plan;

  const CargoLoadPlannerTable({
    super.key,
    required this.plan,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Table(
      border: TableBorder.all(color: AppTheme.cloudWhite),
      columnWidths: const {
        0: FlexColumnWidth(1.2),
        1: FlexColumnWidth(1.6),
        2: FlexColumnWidth(1.0),
        3: FlexColumnWidth(1.0),
        4: FlexColumnWidth(1.1),
        5: FlexColumnWidth(2.1),
      },
      children: [
        TableRow(
          decoration: BoxDecoration(color: AppTheme.charcoal.withValues(alpha: 0.08)),
          children: [
            Padding(padding: const EdgeInsets.all(6.0), child: Text(l.containerSpecCol, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11))),
            Padding(padding: const EdgeInsets.all(6.0), child: Text(l.packageTypeCol, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11))),
            Padding(padding: const EdgeInsets.all(6.0), child: Text(l.netWeightMetric, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11))),
            Padding(padding: const EdgeInsets.all(6.0), child: Text(l.grossWeightMetric, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11))),
            Padding(padding: const EdgeInsets.all(6.0), child: Text(l.spaceUtilizationCol, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11))),
            Padding(padding: const EdgeInsets.all(6.0), child: Text(l.cargoStackingInstructions, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11))),
          ],
        ),
        ...plan.asMap().entries.map((entry) {
          final idx = entry.key + 1;
          final res = entry.value;
          final placedIds = res.placedItems.map((p) => p.item.itemId).join(', ');
          final totalPlacedCount = res.placedItems.length;

          final double volSpaceUtil = res.spec.internalVolumeCbm > 0 ? (res.totalVolume / res.spec.internalVolumeCbm) * 100 : 0.0;
          final double floorAreaM2 = res.placedItems.fold(0.0, (s, p) => s + p.item.floorAreaM2);
          final double specFloorAreaM2 = (res.spec.internalLength * res.spec.internalWidth) / 10000;
          final double floorUtil = specFloorAreaM2 > 0 ? (floorAreaM2 / specFloorAreaM2) * 100 : 0.0;

          final bool hasNonStackable = res.placedItems.any((p) => !p.item.isStackable);
          final double displaySpaceUtil = hasNonStackable ? math.max(volSpaceUtil, floorUtil) : volSpaceUtil;

          String statusText = '';
          if (res.containerCode == 'FAILED' || !res.fits) {
            statusText = res.failureReason ?? l.operationFailed;
          } else {
            final nonStackInThis = res.placedItems.where((p) => !p.item.isStackable).length;
            if (nonStackInThis > 0) {
              statusText = '${l.nonStackableOption} ($nonStackInThis) - ${floorUtil.toStringAsFixed(1)}%';
            } else {
              statusText = '${l.stackableOption} ($totalPlacedCount)';
            }
          }

          final containerLabel = res.containerCode == 'FAILED' ? l.operationFailed : '$idx: ${res.spec.code}';
          final pkgsLabel = placedIds.isEmpty ? '-' : '$placedIds ($totalPlacedCount)';
          final netWtLabel = res.containerCode == 'FAILED' ? '-' : '${res.totalNetWeight.toStringAsFixed(0)} kg';
          final grossWtLabel = res.containerCode == 'FAILED' ? '-' : '${res.totalWeight.toStringAsFixed(0)} kg';
          final rowSummary = '$containerLabel | $pkgsLabel | Net: $netWtLabel | Gross: $grossWtLabel | ${displaySpaceUtil.toStringAsFixed(1)}% | $statusText';

          return TableRow(
            children: [
              CopyableTableCell(
                value: containerLabel,
                rowSummary: rowSummary,
                child: Padding(
                  padding: const EdgeInsets.all(6.0),
                  child: Text(
                    containerLabel,
                    style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt, fontSize: 11),
                  ),
                ),
              ),
              CopyableTableCell(
                value: pkgsLabel,
                rowSummary: rowSummary,
                child: Padding(
                  padding: const EdgeInsets.all(6.0),
                  child: Text(pkgsLabel, style: const TextStyle(fontSize: 11)),
                ),
              ),
              CopyableTableCell(
                value: netWtLabel,
                rowSummary: rowSummary,
                child: Padding(
                  padding: const EdgeInsets.all(6.0),
                  child: Text(netWtLabel, style: const TextStyle(fontSize: 11)),
                ),
              ),
              CopyableTableCell(
                value: grossWtLabel,
                rowSummary: rowSummary,
                child: Padding(
                  padding: const EdgeInsets.all(6.0),
                  child: Text(grossWtLabel, style: const TextStyle(fontSize: 11)),
                ),
              ),
              CopyableTableCell(
                value: '${displaySpaceUtil.toStringAsFixed(1)}%',
                rowSummary: rowSummary,
                child: Padding(
                  padding: const EdgeInsets.all(6.0),
                  child: Text(
                    '${displaySpaceUtil.toStringAsFixed(1)}%',
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.orange),
                  ),
                ),
              ),
              CopyableTableCell(
                value: statusText,
                rowSummary: rowSummary,
                child: Padding(
                  padding: const EdgeInsets.all(6.0),
                  child: Text(
                    statusText,
                    style: TextStyle(
                      fontSize: 10,
                      fontWeight: FontWeight.w600,
                      color: statusText.contains(l.operationFailed)
                          ? AppTheme.crimson
                          : AppTheme.wcagEmerald,
                    ),
                  ),
                ),
              ),
            ],
          );
        }),
      ],
    );
  }
}
