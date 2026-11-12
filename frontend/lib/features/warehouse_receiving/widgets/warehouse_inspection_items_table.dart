import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/ltr_text.dart';
import '../models/warehouse_receiving_model.dart';
import 'ops_ui_kit.dart';

/// Items table and metric strip for Warehouse Inspection Protocol
class WarehouseInspectionItemsTable extends StatelessWidget {
  final WarehouseReceivingModel record;
  final int totalDiscrepancy;
  final String discrepancyRate;

  const WarehouseInspectionItemsTable({
    super.key,
    required this.record,
    required this.totalDiscrepancy,
    required this.discrepancyRate,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _buildMetricStrip(context, l10n),
        const SizedBox(height: 16),
        if (record.grnItems.isNotEmpty) ...[
          _buildItemsTable(context, l10n),
          const SizedBox(height: 16),
        ],
      ],
    );
  }

  Widget _buildMetricStrip(BuildContext context, AppLocalizations l10n) {
    return Container(
      key: const Key('inspectionMetricStrip'),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Row(
        children: [
          _buildMetricTile(context, l10n.warehouseReceivingMetricInvoiced, '${record.totalInvoicedQty}', AppTheme.charcoal),
          _buildMetricTile(context, l10n.warehouseReceivingMetricAccepted, '${record.totalAcceptedQty}', AppTheme.emerald),
          _buildMetricTile(
            context,
            l10n.warehouseReceivingMetricShortage,
            '${record.totalShortageQty}',
            totalDiscrepancy > 0 ? AppTheme.orange : AppTheme.charcoal,
          ),
          _buildMetricTile(
            context,
            l10n.warehouseReceivingMetricDamaged,
            '${record.totalDamagedQty}',
            record.totalDamagedQty > 0 ? AppTheme.crimson : AppTheme.charcoal,
          ),
          _buildMetricTile(
            context,
            l10n.wrInspMetricRate,
            '$discrepancyRate%',
            totalDiscrepancy > 0 ? AppTheme.crimson : AppTheme.emerald,
          ),
        ],
      ),
    );
  }

  Widget _buildItemsTable(BuildContext context, AppLocalizations l10n) {
    const headStyle = TextStyle(fontSize: 11, fontWeight: FontWeight.bold);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(l10n.wrInspItemsHeader, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
        const SizedBox(height: 6),
        Container(
          decoration: BoxDecoration(
            border: Border.all(color: AppTheme.borderOf(context)),
            borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          ),
          constraints: const BoxConstraints(maxHeight: 140),
          child: SingleChildScrollView(
            scrollDirection: Axis.vertical,
            child: DataTable(
              headingRowHeight: 34,
              dataRowMinHeight: 32,
              dataRowMaxHeight: 34,
              headingRowColor: OpsTableStyle.headingColor(context),
              columnSpacing: 18,
              columns: [
                DataColumn(label: Text(l10n.wrItemCodeLabel, style: headStyle)),
                DataColumn(label: Text(l10n.wrColItemName, style: headStyle)),
                DataColumn(label: Text(l10n.wrColInvoiced, style: headStyle), numeric: true),
                DataColumn(label: Text(l10n.wrColAccepted, style: headStyle), numeric: true),
                DataColumn(label: Text(l10n.wrColShortage, style: headStyle), numeric: true),
                DataColumn(label: Text(l10n.wrColDamaged, style: headStyle), numeric: true),
              ],
              rows: record.grnItems.map((item) {
                return DataRow(cells: [
                  DataCell(LtrText(item.itemCode, style: const TextStyle(fontSize: 11))),
                  DataCell(Text(item.itemName, style: const TextStyle(fontSize: 11))),
                  DataCell(Text('${item.invoicedQty}', style: const TextStyle(fontSize: 11))),
                  DataCell(Text('${item.acceptedQty}',
                      style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.emerald))),
                  DataCell(Text('${item.shortageQty}',
                      style: TextStyle(fontSize: 11, color: item.shortageQty > 0 ? AppTheme.orange : null))),
                  DataCell(Text('${item.damagedQty}',
                      style: TextStyle(fontSize: 11, color: item.damagedQty > 0 ? AppTheme.crimson : null))),
                ]);
              }).toList(),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildMetricTile(BuildContext context, String title, String value, Color color) {
    return Expanded(
      child: Column(
        children: [
          Text(title, style: TextStyle(fontSize: 11.5, color: AppTheme.textSecondaryOf(context))),
          const SizedBox(height: 2),
          Text(
            value,
            style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: color),
          ),
        ],
      ),
    );
  }
}
