import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/services/display_name_resolver.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../../core/widgets/row_actions_pill.dart';
import '../../../import_files/models/import_file_model.dart';
import '../../models/shipping_scenario_model.dart';

/// Helper to construct DataRow items for ShippingScenariosDataTable.
class ShippingScenariosTableRows {
  static List<DataRow> buildRows({
    required BuildContext context,
    required List<ShippingEvaluationModel> sessions,
    required List<ImportFileModel> importFiles,
    required bool isDark,
    required AppLocalizations l,
    required void Function(ShippingEvaluationModel sess) onView,
    required void Function(ShippingEvaluationModel sess) onEdit,
    required void Function(ShippingEvaluationModel sess) onClone,
    required void Function(ShippingEvaluationModel sess) onPrint,
    required void Function(ShippingEvaluationModel sess) onDeleteOrRestore,
  }) {
    return sessions.asMap().entries.map((entry) {
      final idx = entry.key;
      final sess = entry.value;
      final isEven = idx.isEven;
      final rowColor = !sess.isActive
          ? (AppTheme.crimsonLight)
          : isEven
              ? (isDark ? AppTheme.darkCardBackground : AppTheme.white)
              : (isDark ? AppTheme.darkInputBackground : AppTheme.charcoalSurface);

      final isArabic = Localizations.localeOf(context).languageCode == 'ar';
      final rawFileCode =
          sess.importFileCode ?? (sess.importFileId != null ? 'IMP-${sess.importFileId}' : '—');
      final shipmentTitle = (rawFileCode != '—')
          ? DisplayNameResolver.resolveShipmentTitleByCode(
              rawFileCode,
              shipments: importFiles,
              isArabic: isArabic,
            )
          : '—';

      final rowSummary =
          '${sess.sessionCode} | ${sess.title ?? ""} | $shipmentTitle | ${sess.avgExpectedTransitDays.toStringAsFixed(1)}d | WH: ${sess.avgExpectedWarehouseArrivalDate ?? "-"} | ${sess.recommendedScenarioProvider ?? "-"}';

      return DataRow(
        color: WidgetStateProperty.all(rowColor),
        onSelectChanged: (_) => onView(sess),
        cells: [
          // 1. ACTIONS
          DataCell(
            RowActionsPill(
              onView: () => onView(sess),
              onEdit: () => onEdit(sess),
              onClone: () => onClone(sess),
              onPrint: () => onPrint(sess),
              onDelete: () => onDeleteOrRestore(sess),
            ),
          ),

          // 2. Study Code
          DataCell(
            CopyableTableCell(
              value: sess.sessionCode,
              rowSummary: rowSummary,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: (sess.isActive ? AppTheme.cobalt : AppTheme.crimson).withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(
                    color: (sess.isActive ? AppTheme.cobalt : AppTheme.crimson).withValues(alpha: 0.3),
                    width: 1,
                  ),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      sess.isActive ? Icons.analytics_outlined : Icons.delete_outline,
                      size: 13,
                      color: sess.isActive ? AppTheme.cobalt : AppTheme.crimson,
                    ),
                    const SizedBox(width: 5),
                    CopyableText(
                      sess.sessionCode,
                      style: TextStyle(
                        fontWeight: FontWeight.bold,
                        color: sess.isActive ? AppTheme.cobalt : AppTheme.crimson,
                        fontSize: 12,
                        decoration: sess.isActive ? TextDecoration.none : TextDecoration.lineThrough,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),

          // 3. Import File
          DataCell(
            CopyableTableCell(
              value: rawFileCode != '—' ? '$shipmentTitle ($rawFileCode)' : '—',
              rowSummary: rowSummary,
              child: rawFileCode == '—'
                  ? const Text('—', style: TextStyle(color: AppTheme.textMuted))
                  : Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                      decoration: BoxDecoration(
                        color: AppTheme.cobalt.withValues(alpha: 0.08),
                        borderRadius: BorderRadius.circular(6),
                        border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.2)),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.folder_outlined, size: 13, color: AppTheme.cobalt),
                          const SizedBox(width: 4),
                          Flexible(
                            child: Text(
                              '$shipmentTitle ($rawFileCode)',
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                fontSize: 11,
                                fontWeight: FontWeight.bold,
                                color: AppTheme.cobalt,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
            ),
          ),

          // 4. Study Title
          DataCell(
            CopyableTableCell(
              value: sess.title ?? '—',
              rowSummary: rowSummary,
              child: SizedBox(
                width: 160,
                child: Text(
                  sess.title ?? '—',
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 12),
                ),
              ),
            ),
          ),

          // 5. Avg Transit Days
          DataCell(
            CopyableTableCell(
              value: '${sess.avgExpectedTransitDays.toStringAsFixed(1)} d',
              rowSummary: rowSummary,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppTheme.cobalt.withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(4),
                ),
                child: Text(
                  '${sess.avgExpectedTransitDays.toStringAsFixed(1)} d',
                  style: const TextStyle(
                    fontWeight: FontWeight.bold,
                    color: AppTheme.cobalt,
                    fontSize: 12,
                  ),
                ),
              ),
            ),
          ),

          // 6. Expected Warehouse Arrival
          DataCell(
            CopyableTableCell(
              value: sess.avgExpectedWarehouseArrivalDate ?? '—',
              rowSummary: rowSummary,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.warehouse_outlined, size: 13, color: AppTheme.textMuted),
                  const SizedBox(width: 4),
                  Text(
                    sess.avgExpectedWarehouseArrivalDate ?? '—',
                    style: const TextStyle(fontSize: 12),
                  ),
                ],
              ),
            ),
          ),

          // 7. Recommended Carrier Option
          DataCell(
            CopyableTableCell(
              value: sess.recommendedScenarioProvider ?? '—',
              rowSummary: rowSummary,
              child: sess.recommendedScenarioProvider != null
                  ? Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                      decoration: BoxDecoration(
                        color: AppTheme.charcoal,
                        borderRadius: BorderRadius.circular(6),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.star_rounded, size: 12, color: AppTheme.orange),
                          const SizedBox(width: 4),
                          Flexible(
                            child: Text(
                              sess.recommendedScenarioProvider!,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(color: AppTheme.white, fontSize: 11, fontWeight: FontWeight.bold),
                            ),
                          ),
                        ],
                      ),
                    )
                  : const Text('—', style: TextStyle(color: AppTheme.textMuted)),
            ),
          ),

          // 8. Options Count
          DataCell(
            CopyableTableCell(
              value: l.optionsCount(sess.items.length),
              rowSummary: rowSummary,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: AppTheme.charcoal,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  l.optionsCount(sess.items.length),
                  style: const TextStyle(
                    fontWeight: FontWeight.bold,
                    color: AppTheme.charcoal,
                    fontSize: 12,
                  ),
                ),
              ),
            ),
          ),

          // 9. Linked PO / Project
          DataCell(
            CopyableTableCell(
              value: sess.poNumber != null
                  ? 'PO: ${sess.poNumber}'
                  : (sess.projectName != null ? 'PRJ: ${sess.projectName}' : l.independentStudy),
              rowSummary: rowSummary,
              child: sess.poNumber != null
                  ? Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Icon(Icons.receipt_long_rounded, size: 13, color: AppTheme.emerald),
                        const SizedBox(width: 4),
                        Text('PO: ${sess.poNumber}', style: const TextStyle(color: AppTheme.emerald, fontSize: 11, fontWeight: FontWeight.w600)),
                      ],
                    )
                  : sess.projectName != null
                      ? Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Icon(Icons.folder_special_rounded, size: 13, color: AppTheme.orange),
                            const SizedBox(width: 4),
                            Text('PRJ: ${sess.projectName}', style: const TextStyle(color: AppTheme.wcagOrange, fontSize: 11, fontWeight: FontWeight.w600)),
                          ],
                        )
                      : Text(l.independentStudy, style: const TextStyle(color: AppTheme.textMuted, fontSize: 11)),
            ),
          ),

          // 10. CRD Date
          DataCell(
            CopyableTableCell(
              value: sess.cargoReadyDate,
              rowSummary: rowSummary,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.event_rounded, size: 13, color: AppTheme.textMuted),
                  const SizedBox(width: 4),
                  Text(sess.cargoReadyDate, style: const TextStyle(fontSize: 12)),
                ],
              ),
            ),
          ),

          // 11. Pick-up Address
          DataCell(
            CopyableTableCell(
              value: sess.pickUpAddress ?? '—',
              rowSummary: rowSummary,
              child: SizedBox(
                width: 140,
                child: Text(
                  sess.pickUpAddress ?? '—',
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
                ),
              ),
            ),
          ),
        ],
      );
    }).toList();
  }
}
