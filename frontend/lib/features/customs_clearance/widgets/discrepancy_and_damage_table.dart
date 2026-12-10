import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/ltr_text.dart';
import '../services/discrepancy_and_damage_export_service.dart';
import 'customs_ui.dart';

/// Wide horizontal-scrollable table for discrepancy and damage protocols,
/// wired to [displayDensityProvider].
class DiscrepancyAndDamageTable extends ConsumerWidget {
  final List<Map<String, dynamic>> protocols;

  const DiscrepancyAndDamageTable({
    super.key,
    required this.protocols,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final hasScope = context
            .getElementForInheritedWidgetOfExactType<UncontrolledProviderScope>() !=
        null;
    final density = hasScope
        ? ref.watch(displayDensityProvider)
        : DisplayDensityMode.comfortable;
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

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
              col(l.discrepancyDamageColActions),
              col(l.discrepancyDamageColProtocolNo),
              col(l.discrepancyDamageColDeclarationNo),
              col(l.discrepancyDamageColContainerNo),
              col(l.discrepancyDamageColDamageType),
              col(l.discrepancyDamageColDamagedQty, numeric: true),
              col(l.discrepancyDamageColEstimatedLoss, numeric: true),
              col(l.discrepancyDamageColResponsibleParty),
              col(l.discrepancyDamageColClaimStatus),
              col(l.discrepancyDamageColDate),
            ],
            rows: protocols.map((p) => _buildRow(context, l, density, cellFontSize, p)).toList(),
          ),
        ),
      ),
    );
  }

  Widget _codeBadge(BuildContext context, String text, AppSeverity severity, double fontSize, {bool mono = false}) {
    final fg = AppTheme.severityForegroundOf(context, severity);
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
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
              fontFamily: mono ? 'monospace' : null,
            ),
          ),
          const SizedBox(width: 4),
          Icon(Icons.copy, size: 12, color: fg),
        ],
      ),
    );
  }

  DataRow _buildRow(
    BuildContext context,
    AppLocalizations l,
    DisplayDensityMode density,
    double cellFontSize,
    Map<String, dynamic> p,
  ) {
    final status = p['insurance_claim_status'] as String?;
    final isApproved = status == 'APPROVED';
    final isUnderReview = status == 'UNDER_REVIEW';
    final claimStr = DiscrepancyAndDamageExportService.getClaimStatusLabel(context, status);
    final lossValue = (p['estimated_loss_egp'] as num?)?.toDouble() ?? 0.0;
    final loss = lossValue.toStringAsFixed(2);
    final lossStr = '${CcFormat.money(lossValue)} ${l.discrepancyDamageCurrencyEgp}';
    final protoNo = (p['protocol_no'] ?? '').toString();
    final declNo = (p['declaration_no'] ?? '').toString();
    final containerNo = (p['container_no'] ?? '').toString();
    final damageType = (p['damage_type'] ?? '').toString();
    final damagedQty = (p['damaged_qty'] ?? '').toString();
    final party = (p['responsible_party'] ?? '').toString();
    final date = (p['date'] ?? '').toString();
    final notes = (p['notes'] ?? '-').toString();

    final rowSummary =
        '$protoNo\t$declNo\t$containerNo\t$damageType\t$damagedQty\t$loss ${l.discrepancyDamageCurrencyEgp}\t$party\t$claimStr\t$date\t$notes';

    DataCell cell(String value, Widget child) =>
        DataCell(CopyableTableCell(value: value, rowSummary: rowSummary, child: child));

    return DataRow(cells: [
      DataCell(
        IconButton(
          icon: const Icon(Icons.copy_rounded, size: 18, color: AppTheme.cobalt),
          tooltip: l.discrepancyDamageCopyRowSummaryBtn,
          onPressed: () => CopyHelper.copy(
            context,
            rowSummary,
            customMessage: l.discrepancyDamageCopyRowSummarySuccess,
          ),
        ),
      ),
      cell(protoNo, _codeBadge(context, protoNo, AppSeverity.danger, cellFontSize)),
      cell(declNo, _codeBadge(context, declNo, AppSeverity.info, cellFontSize)),
      cell(containerNo, _codeBadge(context, containerNo, AppSeverity.info, cellFontSize, mono: true)),
      cell(damageType, Text(damageType, style: TextStyle(fontWeight: FontWeight.w600, fontSize: cellFontSize))),
      cell(damagedQty, LtrText(damagedQty, style: TextStyle(fontSize: cellFontSize))),
      cell(
        lossStr,
        LtrText(
          lossStr,
          style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.crimson, fontSize: cellFontSize),
        ),
      ),
      cell(party, Text(party, style: TextStyle(fontSize: cellFontSize))),
      cell(
        claimStr,
        CcStatusChip(
          label: claimStr,
          severity: isApproved
              ? AppSeverity.success
              : (isUnderReview ? AppSeverity.warning : AppSeverity.info),
          icon: isApproved
              ? Icons.check_circle_outline
              : (isUnderReview ? Icons.hourglass_top_outlined : Icons.assignment_outlined),
        ),
      ),
      cell(date, LtrText(date, style: TextStyle(fontSize: cellFontSize))),
    ]);
  }
}
