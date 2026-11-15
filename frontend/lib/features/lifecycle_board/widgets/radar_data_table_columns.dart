import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';
import 'radar_quick_actions_cell.dart';
import 'radar_table_cells.dart';

/// Helper class to construct canonical enterprise columns for [RadarDataTable].
class RadarDataTableColumns {
  const RadarDataTableColumns._();

  static List<EnterpriseColumn<LiveLogisticsTrackingItemModel>> build({
    required BuildContext context,
    required List<ImportFileModel> allImportFiles,
    required bool isDark,
    required bool isAr,
    required AppLocalizations l10n,
  }) {
    return [
      EnterpriseColumn<LiveLogisticsTrackingItemModel>(
        id: 'shipmentName',
        title: l10n.operationalTsvHeaderShipmentName,
        width: 250,
        exportValue: (item) => DisplayNameResolver.resolveShipmentTitleByCode(
          item.importFileCode,
          shipments: allImportFiles,
          isArabic: isAr,
          includeCodeSecondary: true,
        ),
        searchValue: (item) => '${item.importFileCode} ${item.companyName} ${item.supplierName}',
        cellBuilder: (context, item, index) {
          final shipmentTitle = DisplayNameResolver.resolveShipmentTitleByCode(
            item.importFileCode,
            shipments: allImportFiles,
            isArabic: isAr,
            includeCodeSecondary: true,
          );
          return CopyableTableCell(
            value: shipmentTitle,
            child: RadarShipmentNameCell(
              item: item,
              allImportFiles: allImportFiles,
              isDark: isDark,
              isAr: isAr,
            ),
          );
        },
      ),
      EnterpriseColumn<LiveLogisticsTrackingItemModel>(
        id: 'vesselAndBl',
        title: l10n.colVesselAndBl,
        width: 200,
        exportValue: (item) =>
            '${item.carrierName ?? l10n.colCarrierUnderPrep} (${item.vesselName ?? "-"}) - ${item.blNumber ?? l10n.colCarrierUnderPrep}',
        searchValue: (item) => '${item.carrierName} ${item.vesselName} ${item.blNumber}',
        cellBuilder: (context, item, index) => RadarVesselBlCell(
          item: item,
          isDark: isDark,
          l10n: l10n,
        ),
      ),
      EnterpriseColumn<LiveLogisticsTrackingItemModel>(
        id: 'etaCountdown',
        title: l10n.colEtaCountdown,
        width: 160,
        exportValue: (item) => '${l10n.colEtaPrefix}: ${item.eta ?? "-"} (${item.arrivalStatus})',
        cellBuilder: (context, item, index) => RadarEtaCountdownCell(
          item: item,
          isDark: isDark,
          l10n: l10n,
        ),
      ),
      EnterpriseColumn<LiveLogisticsTrackingItemModel>(
        id: 'demurrageRisk',
        title: l10n.colDemurrageRisk,
        width: 170,
        exportValue: (item) => item.accumulatedDemurrageFx > 0
            ? l10n.demurrageFeesFormatted(
                item.accumulatedDemurrageFx.toStringAsFixed(0),
                item.accumulatedDemurrageEgp.toStringAsFixed(0),
              )
            : (item.freeDaysTotal != null ? l10n.freeDaysConsumed(item.usedFreeDays, item.freeDaysTotal) : '-'),
        cellBuilder: (context, item, index) => RadarDemurrageCell(
          item: item,
          isDark: isDark,
          l10n: l10n,
        ),
      ),
      EnterpriseColumn<LiveLogisticsTrackingItemModel>(
        id: 'sampleTesting',
        title: l10n.colSampleTesting,
        width: 150,
        exportValue: (item) => item.sampleTestStatus,
        cellBuilder: (context, item, index) {
          Color sampleColor = isDark ? AppTheme.darkTextSecondary : AppTheme.textCaption;
          if (item.sampleTestStatus == 'Under Testing') {
            sampleColor = AppTheme.orange;
          } else if (item.sampleTestStatus == 'Approved') {
            sampleColor = AppTheme.emerald;
          } else if (item.sampleTestStatus == 'Rejected') {
            sampleColor = AppTheme.crimson;
          }

          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: sampleColor.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(4),
                  border: Border.all(color: sampleColor.withValues(alpha: 0.3)),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.biotech, size: 11, color: sampleColor),
                    const SizedBox(width: 3),
                    Flexible(
                      child: Text(
                        item.sampleTestStatus,
                        style: TextStyle(fontSize: 11.0, fontWeight: FontWeight.bold, color: sampleColor),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 2),
              Text(
                item.labReceiptNumber != null
                    ? '${item.regulatoryAgency ?? "GOEIC"} | ${item.labReceiptNumber}'
                    : (item.regulatoryAgency ?? "-"),
                style: TextStyle(
                  fontSize: 11.0,
                  color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ],
          );
        },
      ),
      EnterpriseColumn<LiveLogisticsTrackingItemModel>(
        id: 'docReadiness',
        title: l10n.colDocReadiness,
        width: 140,
        exportValue: (item) => '${item.docReadinessPercent.toStringAsFixed(0)}%',
        cellBuilder: (context, item, index) {
          Color docColor = AppTheme.emerald;
          if (item.docReadinessPercent < 50.0) {
            docColor = AppTheme.crimson;
          } else if (item.docReadinessPercent < 80.0) {
            docColor = AppTheme.orange;
          }

          return Tooltip(
            message: item.missingDocuments.isEmpty
                ? l10n.allDocsCompleted
                : '${l10n.missingDocsTooltip}${item.missingDocuments.join(", ")}',
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Row(
                  children: [
                    Text(
                      '${item.docReadinessPercent.toStringAsFixed(0)}%',
                      style: TextStyle(fontSize: 11.0, fontWeight: FontWeight.bold, color: docColor),
                    ),
                    const SizedBox(width: 4),
                    Icon(
                      item.docReadinessPercent >= 100.0 ? Icons.task_alt : Icons.hourglass_top,
                      size: 11,
                      color: docColor,
                    ),
                  ],
                ),
                const SizedBox(height: 3),
                SizedBox(
                  width: 80,
                  height: 5,
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(3),
                    child: LinearProgressIndicator(
                      value: item.docReadinessPercent / 100.0,
                      backgroundColor: isDark ? AppTheme.darkBorder : AppTheme.border,
                      valueColor: AlwaysStoppedAnimation<Color>(docColor),
                    ),
                  ),
                ),
              ],
            ),
          );
        },
      ),
      EnterpriseColumn<LiveLogisticsTrackingItemModel>(
        id: 'quickActions',
        title: l10n.colQuickActions,
        width: 250,
        isSortable: false,
        isSearchable: false,
        cellBuilder: (context, item, index) => RadarQuickActionsCell(
          item: item,
          isAr: isAr,
          l10n: l10n,
        ),
      ),
    ];
  }
}
