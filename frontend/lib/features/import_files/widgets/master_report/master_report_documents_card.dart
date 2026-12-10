import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/services/display_name_resolver.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/widgets.dart';
import '../../models/import_file_model.dart';
import '../sections/import_files_export_helper.dart';
import 'master_report_documents_export_helper.dart';

/// Section 1: Master Operational & Documents Tracking Matrix.
class MasterReportDocumentsCard extends ConsumerWidget {
  final List<ImportFileModel> displayFiles;
  final int totalFiles;
  final bool isDark;
  final ValueChanged<ImportFileModel> onFileTapped;
  final ValueChanged<int> onTimelineRadarTapped;

  const MasterReportDocumentsCard({
    super.key,
    required this.displayFiles,
    required this.totalFiles,
    required this.isDark,
    required this.onFileTapped,
    required this.onTimelineRadarTapped,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final density = ref.watch(displayDensityProvider);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);
    final primaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 12,
          runSpacing: 8,
          children: [
            Text(
              '📋 ${l.operationalTrackingMatrixSection}',
              style: TextStyle(
                fontWeight: FontWeight.bold,
                fontSize: DisplayDensityMode.clampFontSize(density.byDensity(15.0, 14.0, 13.0)),
                color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
              ),
            ),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                AppButton(
                  label: isAr ? 'تصدير إكسيل' : 'Export Excel',
                  icon: Icons.table_chart,
                  variant: AppButtonVariant.success,
                  size: AppButtonSize.small,
                  onPressed: () => MasterReportDocumentsExportHelper.exportExcel(context, displayFiles),
                ),
                AppButton(
                  label: isAr ? 'تصدير PDF' : 'Export PDF',
                  icon: Icons.picture_as_pdf,
                  variant: AppButtonVariant.danger,
                  size: AppButtonSize.small,
                  onPressed: () => MasterReportDocumentsExportHelper.exportPdf(context, displayFiles, totalFiles),
                ),
                AppButton(
                  label: isAr ? 'نسخ الجدول' : 'Copy Table',
                  icon: Icons.content_copy,
                  variant: AppButtonVariant.primary,
                  size: AppButtonSize.small,
                  onPressed: () => MasterReportDocumentsExportHelper.copyTable(context, displayFiles),
                ),
              ],
            ),
          ],
        ),
        SizedBox(height: density.byDensity(8.0, 6.0, 4.0)),
        Card(
          elevation: isDark ? 0 : 2,
          color: isDark ? AppTheme.darkSurface : Colors.white,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(8),
            side: BorderSide(color: isDark ? AppTheme.darkBorder : Colors.transparent),
          ),
          clipBehavior: Clip.antiAlias,
          child: LayoutBuilder(
            builder: (context, constraints) => SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: ConstrainedBox(
                constraints: BoxConstraints(minWidth: constraints.maxWidth),
                child: DataTable(
                  headingRowColor: WidgetStateProperty.all(
                    isDark ? AppTheme.darkCardBackground : AppTheme.charcoal.withValues(alpha: 0.06),
                  ),
                  headingTextStyle: TextStyle(
                    color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                    fontWeight: FontWeight.bold,
                    fontSize: headerFontSize,
                  ),
                  headingRowHeight: density.tableHeadingHeight,
                  dataRowMinHeight: density.tableRowHeight,
                  dataRowMaxHeight: density.tableRowHeight + 10,
                  columnSpacing: density.byDensity(20.0, 14.0, 10.0),
                  horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
                  columns: [
                    DataColumn(label: Text(l.responsiblePersonLabel)),
                    DataColumn(label: Text(l.importFileIdLabel)),
                    DataColumn(label: Text(l.foreignSupplier)),
                    DataColumn(label: Text(l.projectsAndCostCenters)),
                    DataColumn(label: Text(l.poInvoiceLabel)),
                    DataColumn(label: Text(l.transportModeIncoterm)),
                    DataColumn(label: Text(l.colIncoterms)),
                    DataColumn(label: Text(l.totalCostMetric)),
                    DataColumn(label: Text(l.colPickupDate)),
                    DataColumn(label: Text(l.targetEta)),
                    DataColumn(label: Text(l.colPort)),
                    DataColumn(label: Text(l.colCarrier)),
                    DataColumn(label: Text(l.customsDeclBlNumberLabel)),
                    DataColumn(label: Text(l.nextActionLabel)),
                    DataColumn(label: Text(l.colAcid)),
                    DataColumn(label: Text(l.colForm4)),
                    DataColumn(label: Text(l.colSwift)),
                    DataColumn(label: Text(l.colForm46)),
                    DataColumn(label: Text(l.finalDutyColReleasePermit)),
                    DataColumn(label: Text(l.status)),
                    DataColumn(label: Text(isAr ? '⏱️ الرادار الزمني' : '⏱️ Timeline Radar')),
                  ],
                  rows: displayFiles.map((f) {
                    final double piVal = f.invoicesData.isNotEmpty
                        ? f.invoicesData.fold(0.0, (sum, i) => sum + i.amount)
                        : f.estimatedCost;
                    final ownerText = f.owner.contains('Broker') ? f.owner : l.customsBrokerLabel;
                    final shipName = DisplayNameResolver.resolveShipmentName(f, isArabic: isAr);
                    final resolvedStage = DisplayNameResolver.resolveStepName(f.displayStepKey, isArabic: isAr);
                    final resolvedAction = f.displayNextAction(l);
                    final stageProgressText = '$resolvedStage (${f.progressPercent.toInt()}%) - $resolvedAction';
                    final carrierVessel = f.vesselName != null
                        ? '${f.vesselName} (${f.bookingNo ?? ""})'.trim()
                        : (f.selectedScenario ?? '—');
                    final bookingBl = f.blNumber ?? f.bookingNo ?? '—';
                    final routeText = '${f.portOfLoading ?? "—"} → ${f.portOfDischarge ?? "—"}';

                    return DataRow(
                      cells: [
                        DataCell(CopyableTableCell(value: ownerText, child: Text(ownerText, style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(
                          CopyableTableCell(
                            value: f.primaryNameWithCode,
                            child: InkWell(
                              onTap: () => onFileTapped(f),
                              child: Column(
                                mainAxisSize: MainAxisSize.min,
                                mainAxisAlignment: MainAxisAlignment.center,
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    shipName,
                                    style: TextStyle(
                                      fontWeight: FontWeight.bold,
                                      color: AppTheme.cobalt,
                                      decoration: TextDecoration.underline,
                                      fontSize: primaryFontSize,
                                    ),
                                  ),
                                  LtrText(f.importFileCode, style: TextStyle(fontSize: cellFontSize, color: Colors.grey)),
                                ],
                              ),
                            ),
                          ),
                        ),
                        DataCell(CopyableTableCell(value: f.supplierName, child: Text(f.supplierName, style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.w600)))),
                        DataCell(CopyableTableCell(value: f.projectNames ?? '—', child: Text(f.projectNames ?? '—', style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: '\$ ${piVal.toStringAsFixed(2)}', child: Text('\$ ${piVal.toStringAsFixed(2)}', style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.emerald, fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: f.shipmentMode, child: Text(f.shipmentMode, style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: f.incotermCode, child: Text(f.incotermCode, style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: '\$ ${f.estimatedCost.toStringAsFixed(0)}', child: Text('\$ ${f.estimatedCost.toStringAsFixed(0)}', style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: f.cargoReadyDate ?? '—', child: Text(f.cargoReadyDate ?? '—', style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: f.requiredEta ?? '—', child: Text(f.requiredEta ?? '—', style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: routeText, child: Text(routeText, style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: carrierVessel, child: Text(carrierVessel, style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: bookingBl, child: Text(bookingBl, style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.w600)))),
                        DataCell(
                          CopyableTableCell(
                            value: stageProgressText,
                            child: SizedBox(
                              width: 240,
                              child: Text(
                                stageProgressText,
                                style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.w600, color: AppTheme.charcoal),
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                          ),
                        ),
                        DataCell(CopyableTableCell(value: f.acidNumber ?? '—', child: Text(f.acidNumber ?? '—', style: TextStyle(fontSize: cellFontSize, fontWeight: FontWeight.bold, color: AppTheme.cobalt)))),
                        DataCell(CopyableTableCell(value: f.form4No ?? '—', child: Text(f.form4No ?? '—', style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: f.swiftNo ?? '—', child: Text(f.swiftNo ?? '—', style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: f.form46No ?? '—', child: Text(f.form46No ?? '—', style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(CopyableTableCell(value: f.customsReleasePermitNo ?? '—', child: Text(f.customsReleasePermitNo ?? '—', style: TextStyle(fontSize: cellFontSize)))),
                        DataCell(
                          CopyableTableCell(
                            value: ImportFilesExportHelper.getStatusLabel(f.status, l),
                            child: AppStatusBadge.fromStatus(
                              status: f.status,
                              label: ImportFilesExportHelper.getStatusLabel(f.status, l),
                              size: AppStatusBadgeSize.small,
                            ),
                          ),
                        ),
                        DataCell(
                          AppButton(
                            label: isAr ? '36 محطة' : '36 Steps',
                            icon: Icons.history_toggle_off_rounded,
                            variant: AppButtonVariant.primary,
                            size: AppButtonSize.small,
                            onPressed: () => onTimelineRadarTapped(f.importFileId),
                          ),
                        ),
                      ],
                    );
                  }).toList(),
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }
}
