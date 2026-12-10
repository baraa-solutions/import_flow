import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/domain_enum_labels.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/ltr_text.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/customs_clearance_model.dart';
import '../services/drawing_samples_export_service.dart';
import 'customs_ui.dart';

/// Wide horizontal-scrollable table for drawn inspection samples,
/// wired to [displayDensityProvider].
class DrawingSamplesTable extends ConsumerWidget {
  final List<CustomsClearanceModel> samples;
  final List<ImportFileModel> allFiles;
  final String Function(List<ImportFileModel> allFiles, int importFileId) fileCodeResolver;

  const DrawingSamplesTable({
    super.key,
    required this.samples,
    required this.allFiles,
    required this.fileCodeResolver,
  });

  Widget _codeBadge(BuildContext context, String text, AppSeverity severity, double fontSize, {bool isMonospace = false}) {
    final l = context.l10n;
    final fg = AppTheme.severityForegroundOf(context, severity);
    return InkWell(
      borderRadius: BorderRadius.circular(AppTheme.radiusSm),
      onTap: () => CopyHelper.copy(context, text, customMessage: l.drawingSamplesCopyFieldTooltip),
      child: Tooltip(
        message: l.drawingSamplesCopyFieldTooltip,
        child: Container(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
          decoration: BoxDecoration(
            color: AppTheme.severityBackgroundOf(context, severity),
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            border: Border.all(color: fg.withValues(alpha: 0.3)),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              LtrText(
                text,
                style: TextStyle(
                  fontSize: fontSize,
                  fontWeight: FontWeight.bold,
                  color: fg,
                  fontFamily: isMonospace ? 'monospace' : null,
                ),
              ),
              const SizedBox(width: 4),
              Icon(Icons.copy_rounded, size: 12, color: fg.withValues(alpha: 0.7)),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);
    final badgeFontSize = DisplayDensityMode.clampFontSize(11.0);

    DataColumn col(String label, {bool numeric = false}) => DataColumn(
          numeric: numeric,
          label: Text(label, style: TextStyle(fontWeight: FontWeight.bold, fontSize: headerFontSize)),
        );

    return LayoutBuilder(
      builder: (context, constraints) => SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: ConstrainedBox(
          constraints: BoxConstraints(minWidth: constraints.maxWidth),
          child: DataTable(
            headingRowHeight: density.tableHeadingHeight,
            dataRowMinHeight: density.tableRowHeight,
            dataRowMaxHeight: density.tableRowHeight + 8,
            columnSpacing: density.byDensity(20.0, 14.0, 10.0),
            horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
            headingRowColor: WidgetStateProperty.all(AppTheme.surfaceAltOf(context)),
            dataTextStyle: TextStyle(fontSize: cellFontSize, color: AppTheme.textPrimaryOf(context)),
            columns: [
              col(l.drawingSamplesColSampleCode),
              col(l.drawingSamplesColFileCode),
              col(l.drawingSamplesColSampledBodies),
              col(l.drawingSamplesColSamplingDate),
              col(l.drawingSamplesColGoeicCert),
              col(l.drawingSamplesColTestStatus),
              col(l.drawingSamplesColLabResult),
              col(l.drawingSamplesFieldNotes),
              col(l.drawingSamplesCopyRowSummaryBtn),
            ],
            rows: samples.map((s) {
              final isPassed = s.sampleTestStatus == 'Approved' || s.labTestResult == 'CONFORMING';
              final isPending = s.sampleTestStatus == 'Samples Under Testing' || s.labTestResult == 'PENDING';
              final fileCode = fileCodeResolver(allFiles, s.importFileId);
              final recordNo = s.samplingRecordNo ?? '—';
              final bodies = s.sampledRegulatoryBodies.isEmpty
                  ? '—'
                  : s.sampledRegulatoryBodies
                      .map((b) => DomainEnums.label(l, DomainEnumType.regulatoryBody, b))
                      .join(', ');
              final statusStr = DrawingSamplesExportService.getSampleStatusLabel(context, s.sampleTestStatus);
              final rowSummary =
                  '$recordNo\t$fileCode\t$bodies\t${s.samplingDate ?? '—'}\t${s.goeicCertificateNo ?? '—'}\t$statusStr\t${s.labTestResult}\t${s.inspectionNotes ?? '—'}';

              DataCell cell(String value, Widget child) =>
                  DataCell(CopyableTableCell(value: value, rowSummary: rowSummary, child: child));

              return DataRow(cells: [
                cell(recordNo, _codeBadge(context, recordNo, AppSeverity.info, badgeFontSize)),
                cell(fileCode, _codeBadge(context, fileCode, AppSeverity.info, badgeFontSize)),
                cell(bodies, Text(bodies, style: TextStyle(fontWeight: FontWeight.w600, fontSize: cellFontSize))),
                cell(s.samplingDate ?? '—', LtrText(s.samplingDate ?? '—', style: TextStyle(fontSize: cellFontSize))),
                cell(
                  s.goeicCertificateNo ?? '—',
                  _codeBadge(context, s.goeicCertificateNo ?? '—', AppSeverity.info, badgeFontSize, isMonospace: true),
                ),
                cell(
                  statusStr,
                  CcStatusChip(
                    label: statusStr,
                    severity: isPassed
                        ? AppSeverity.success
                        : (isPending ? AppSeverity.warning : AppSeverity.danger),
                    icon: isPassed
                        ? Icons.check_circle_outline
                        : (isPending ? Icons.hourglass_top_outlined : Icons.cancel_outlined),
                  ),
                ),
                cell(
                  s.labTestResult,
                  Text(s.labTestResult, style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize)),
                ),
                cell(s.inspectionNotes ?? '—', Text(s.inspectionNotes ?? '—', style: TextStyle(fontSize: cellFontSize))),
                DataCell(
                  IconButton(
                    icon: const Icon(Icons.copy_rounded, size: 16, color: AppTheme.cobalt),
                    tooltip: l.drawingSamplesCopyRowSummaryBtn,
                    onPressed: () => CopyHelper.copy(
                      context,
                      rowSummary,
                      customMessage: l.drawingSamplesCopyRowSummarySuccess,
                    ),
                  ),
                ),
              ]);
            }).toList(),
          ),
        ),
      ),
    );
  }
}
