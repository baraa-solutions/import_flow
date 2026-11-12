import 'package:flutter/material.dart';

import '../../../core/helpers/table_copy_helper.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/services/table_export_service.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/import_documentation_model.dart';

/// DataTable & export actions for ACID Expiry Tracking
class AcidExpiryTable extends StatelessWidget {
  final List<AcidTrackerItemModel> filtered;
  final List<dynamic> importFiles;
  final BoxConstraints constraints;
  final bool isMobile;
  final bool isDark;
  final void Function(AcidTrackerItemModel item)? onCloneTrackerItem;

  const AcidExpiryTable({
    super.key,
    required this.filtered,
    required this.importFiles,
    required this.constraints,
    required this.isMobile,
    required this.isDark,
    this.onCloneTrackerItem,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    if (filtered.isEmpty) {
      return Container(
        width: double.infinity,
        padding: const EdgeInsets.all(32),
        decoration: AppTheme.cardDecorationOf(context),
        child: Column(
          children: [
            Icon(Icons.search_off, size: 48, color: isDark ? AppTheme.darkTextSecondary : AppTheme.borderStrong),
            const SizedBox(height: 12),
            Text(
              l.noAcidsFound,
              style: TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.bold,
                color: isDark ? AppTheme.darkTextSecondary : AppTheme.textStrong,
              ),
            ),
          ],
        ),
      );
    }

    return Container(
      width: double.infinity,
      decoration: AppTheme.cardDecorationOf(context),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: ConstrainedBox(
          constraints: BoxConstraints(
            minWidth: constraints.maxWidth < 750 ? 750 : constraints.maxWidth - (isMobile ? 28 : 40),
          ),
          child: DataTable(
            headingRowColor: WidgetStateProperty.all(isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt),
            columns: [
              DataColumn(label: Text(l.actionCol, style: TextStyle(fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal))),
              DataColumn(label: Text(l.acidNumberCol, style: TextStyle(fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal))),
              DataColumn(label: Text(l.importFile, style: TextStyle(fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal))),
              DataColumn(label: Text(l.foreignExporterCol, style: TextStyle(fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal))),
              DataColumn(label: Text(l.expiryDateCol, style: TextStyle(fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal))),
              DataColumn(label: Text(l.daysRemainingCol, style: TextStyle(fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal))),
              DataColumn(label: Text(l.validityStatusCol, style: TextStyle(fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal))),
            ],
            rows: filtered.map((t) {
              final days = t.daysRemaining;
              final isExp = t.status == 'Expired' || days <= 0;
              final isWarning = !isExp && days <= 14;
              final expDate = t.acidExpiryDate ?? '';
              final matchedFile = importFiles.where((f) => f.importFileId == t.importFileId).firstOrNull;
              final fileLabel = matchedFile?.displayName ?? t.importFileCode ?? '-';
              final poLabel = (matchedFile?.poNumber != null && matchedFile!.poNumber!.isNotEmpty)
                  ? matchedFile.poNumber!
                  : '';
              final statusLabel = isExp ? l.expiredStatusBadge : isWarning ? l.expiringSoonStatusBadge : l.validStatusBadge;
              final rowSummary = [
                t.acidNumber,
                fileLabel,
                poLabel,
                t.supplierName,
                expDate.length >= 10 ? expDate.substring(0, 10) : expDate,
                '$days',
                statusLabel,
              ].join('\t');

              return DataRow(
                cells: [
                  DataCell(
                    IconButton(
                      key: Key('cloneTrackerRowBtn_${t.acidNumber}'),
                      icon: Icon(Icons.copy_all, color: isDark ? AppTheme.wcagEmerald : AppTheme.emerald, size: 20),
                      tooltip: l.cloneAcidRecordTooltip,
                      onPressed: () => onCloneTrackerItem?.call(t),
                    ),
                  ),
                  DataCell(
                    InkWell(
                      onTap: () => CopyHelper.copy(context, t.acidNumber),
                      borderRadius: BorderRadius.circular(4),
                      child: CopyableTableCell(
                        value: t.acidNumber,
                        rowSummary: rowSummary,
                        child: Text(
                          t.acidNumber,
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            color: isDark ? AppTheme.wcagCobalt : AppTheme.cobalt,
                          ),
                        ),
                      ),
                    ),
                  ),
                  DataCell(
                    CopyableTableCell(
                      value: fileLabel,
                      rowSummary: rowSummary,
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(fileLabel, style: TextStyle(fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal)),
                          if (poLabel.isNotEmpty)
                            Text('${l.poLabelPrefix}: $poLabel', style: TextStyle(fontSize: 10, color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary)),
                        ],
                      ),
                    ),
                  ),
                  DataCell(
                    CopyableTableCell(
                      value: t.supplierName,
                      rowSummary: rowSummary,
                      child: Text(t.supplierName, style: TextStyle(color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal)),
                    ),
                  ),
                  DataCell(
                    CopyableTableCell(
                      value: expDate.length >= 10 ? expDate.substring(0, 10) : expDate,
                      rowSummary: rowSummary,
                      child: Text(expDate.length >= 10 ? expDate.substring(0, 10) : expDate, style: TextStyle(color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal)),
                    ),
                  ),
                  DataCell(
                    CopyableTableCell(
                      value: '$days',
                      rowSummary: rowSummary,
                      child: Text(
                        '$days',
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          color: isExp
                              ? AppTheme.crimson
                              : isWarning
                                  ? (isDark ? AppTheme.wcagOrange : AppTheme.orange)
                                  : (isDark ? AppTheme.wcagEmerald : AppTheme.emerald),
                        ),
                      ),
                    ),
                  ),
                  DataCell(
                    CopyableTableCell(
                      value: statusLabel,
                      rowSummary: rowSummary,
                      child: LivePulseBadge.acid(
                        daysRemaining: days,
                        isCustomsReleased: t.isCustomsReleased,
                        customLabel: statusLabel,
                        size: PulseBadgeSize.compact,
                      ),
                    ),
                  ),
                ],
              );
            }).toList(),
          ),
        ),
      ),
    );
  }

  static void copyAcidExpiryAsTsv(BuildContext context, List<AcidTrackerItemModel> list, List<dynamic> importFiles) {
    final l = context.l10n;
    final headers = [
      l.acidNumberCol,
      l.importFile,
      l.foreignExporterCol,
      l.expiryDateCol,
      l.daysRemainingCol,
      l.validityStatusCol,
    ];
    final rows = list.map((t) {
      final days = t.daysRemaining;
      final isExp = t.status == 'Expired' || days <= 0;
      final isWarning = !isExp && days <= 14;
      final matchedFile = importFiles.where((f) => f.importFileId == t.importFileId).firstOrNull;
      final fileLabel = matchedFile?.displayName ?? t.importFileCode ?? '-';
      final statusLabel = isExp ? l.expiredStatusBadge : isWarning ? l.expiringSoonStatusBadge : l.validStatusBadge;
      return [
        t.acidNumber,
        fileLabel,
        t.supplierName,
        t.acidExpiryDate ?? '-',
        days > 0 ? '$days' : '0',
        statusLabel,
      ];
    }).toList();
    TableCopyHelper.copyTable(context, headers, rows);
  }

  static Future<void> exportAcidExpiryToExcel(BuildContext context, List<AcidTrackerItemModel> list, List<dynamic> importFiles) async {
    final l = context.l10n;
    final headers = [
      l.acidNumberCol,
      l.importFile,
      l.foreignExporterCol,
      l.expiryDateCol,
      l.daysRemainingCol,
      l.validityStatusCol,
    ];
    final rows = list.map((t) {
      final days = t.daysRemaining;
      final isExp = t.status == 'Expired' || days <= 0;
      final isWarning = !isExp && days <= 14;
      final matchedFile = importFiles.where((f) => f.importFileId == t.importFileId).firstOrNull;
      final fileLabel = matchedFile?.displayName ?? t.importFileCode ?? '-';
      final statusLabel = isExp ? l.expiredStatusBadge : isWarning ? l.expiringSoonStatusBadge : l.validStatusBadge;
      return [
        t.acidNumber,
        fileLabel,
        t.supplierName,
        t.acidExpiryDate ?? '-',
        days > 0 ? '$days' : '0',
        statusLabel,
      ];
    }).toList();
    await TableExportService.exportTableToExcel(
      context: context,
      headers: headers,
      rows: rows,
      stageName: l.idocBAcidExpiryStage,
      importFileNameOrCode: 'ACID_Expiry_Tracker',
    );
  }

  static Future<void> exportAcidExpiryToPdf(BuildContext context, List<AcidTrackerItemModel> list, List<dynamic> importFiles) async {
    final l = context.l10n;
    final headers = [
      l.acidNumberCol,
      l.importFile,
      l.foreignExporterCol,
      l.expiryDateCol,
      l.daysRemainingCol,
      l.validityStatusCol,
    ];
    final rows = list.map((t) {
      final days = t.daysRemaining;
      final isExp = t.status == 'Expired' || days <= 0;
      final isWarning = !isExp && days <= 14;
      final matchedFile = importFiles.where((f) => f.importFileId == t.importFileId).firstOrNull;
      final fileLabel = matchedFile?.displayName ?? t.importFileCode ?? '-';
      final statusLabel = isExp ? l.expiredStatusBadge : isWarning ? l.expiringSoonStatusBadge : l.validStatusBadge;
      return [
        t.acidNumber,
        fileLabel,
        t.supplierName,
        t.acidExpiryDate ?? '-',
        days > 0 ? '$days' : '0',
        statusLabel,
      ];
    }).toList();
    await TableExportService.exportTableToPdf(
      context: context,
      headers: headers,
      rows: rows,
      stageName: l.idocBAcidExpiryStage,
      importFileNameOrCode: 'ACID_Expiry_Tracker',
    );
  }
}
