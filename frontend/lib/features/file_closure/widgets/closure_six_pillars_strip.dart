import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../warehouse_receiving/widgets/ops_ui_kit.dart';

/// The six audit pillars shown in the pre-closure strip, read from the server checklist.
/// A pillar the server did not report counts as NOT passed (plan FE-07).
class ClosurePillars {
  final bool customs;
  final bool warehouse;
  final bool landedCost;
  final bool dossier;
  final bool emptyContainers;
  final bool tasks;

  const ClosurePillars({
    required this.customs,
    required this.warehouse,
    required this.landedCost,
    required this.dossier,
    required this.emptyContainers,
    required this.tasks,
  });

  factory ClosurePillars.fromStatus(Map<String, bool> status) => ClosurePillars(
        customs: status['customs_cleared'] ?? false,
        warehouse: status['warehouse_received'] ?? false,
        landedCost: status['landed_cost_settled'] ?? false,
        dossier: status['dossier_exported'] ?? false,
        emptyContainers: status['empty_containers_returned'] ?? false,
        tasks: status['tasks_closed'] ?? false,
      );
}

/// Six pillars badge strip widget for the file closure dialog
class ClosureSixPillarsStrip extends StatelessWidget {
  final ClosurePillars pillars;

  const ClosureSixPillarsStrip({
    super.key,
    required this.pillars,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final p = pillars;

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.checklist_rounded, size: 18, color: AppTheme.flatCobalt),
              const SizedBox(width: 6),
              Text(l10n.closurePillarsHeader, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
            ],
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              _pillarBadge('1. ${l10n.closurePillarCustoms}', p.customs, Icons.local_police_outlined),
              _pillarBadge('2. ${l10n.closurePillarWarehouse}', p.warehouse, Icons.warehouse_outlined),
              _pillarBadge('3. ${l10n.closurePillarLandedCost}', p.landedCost, Icons.account_balance_wallet_outlined),
              _pillarBadge('4. ${l10n.closurePillarDossier}', p.dossier, Icons.description_outlined),
              _pillarBadge('5. ${l10n.closurePillarContainers}', p.emptyContainers, Icons.directions_boat_outlined),
              _pillarBadge('6. ${l10n.closurePillarTasks}', p.tasks, Icons.task_alt_outlined),
            ],
          ),
        ],
      ),
    );
  }

  Widget _pillarBadge(String label, bool isOk, IconData icon) {
    return OpsStatusChip(
      label: label,
      severity: isOk ? AppSeverity.success : AppSeverity.danger,
      icon: isOk ? Icons.check_circle_rounded : Icons.cancel_rounded,
    );
  }
}
