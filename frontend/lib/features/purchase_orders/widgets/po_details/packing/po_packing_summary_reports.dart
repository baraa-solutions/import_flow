import 'package:flutter/material.dart';

import '../../../models/purchase_order_model.dart';
import '../po_resolved_metrics.dart';
import 'po_hs_code_summary_table.dart';
import 'po_packing_type_table.dart';
import 'po_pallet_plan_summary_card.dart';

/// Orchestrator for PO Packing List summary reports:
/// - Pallet & Cargo Floor Footprint / Loss-of-Height analysis card.
/// - HS Code Summary Table with reconciliation status.
/// - Package Type Summary Table with TSV copy capability.
class PoPackingSummaryReports extends StatelessWidget {
  final POResolvedMetrics metrics;
  final List<PackingListItemModel>? packingListItems;
  final List<PalletPlanItemModel>? palletPlanItems;

  const PoPackingSummaryReports({
    super.key,
    required this.metrics,
    this.packingListItems,
    this.palletPlanItems,
  });

  @override
  Widget build(BuildContext context) {
    return SelectionArea(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          PoPalletPlanSummaryCard(
            metrics: metrics,
            packingListItems: packingListItems,
            palletPlanItems: palletPlanItems,
          ),
          PoHsCodeSummaryTable(metrics: metrics),
          if (metrics.packageTypeSummaryMap.isNotEmpty) ...[
            const SizedBox(height: 20),
            PoPackingTypeTable(
              packageTypeSummaryMap: metrics.packageTypeSummaryMap,
            ),
          ],
        ],
      ),
    );
  }
}
