import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../customs_clearance/widgets/customs_ui.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/cargo_insurance_model.dart';
import 'cargo_insurance_actions_helper.dart';
import 'cargo_insurance_filter_bar.dart';
export 'cargo_insurance_filter_bar.dart'
    show insuranceStatusLabel, insuranceStatusSeverity;

/// The certificates registry grid: copy-able cells, severity status chips and
/// right-aligned money columns. Pure presentation: every action is a callback.
class InsuranceCertificatesTable extends StatelessWidget {
  const InsuranceCertificatesTable({
    super.key,
    required this.certificates,
    required this.importFiles,
    required this.isArabic,
    required this.onView,
    required this.onEdit,
    required this.onDelete,
    required this.onIssue,
    this.onDefer,
    this.onActivate,
    this.onViewPolicyCard,
  });

  final List<CargoInsuranceModel> certificates;
  final List<ImportFileModel> importFiles;
  final bool isArabic;
  final ValueChanged<CargoInsuranceModel> onView;
  final ValueChanged<CargoInsuranceModel> onEdit;
  final ValueChanged<CargoInsuranceModel> onDelete;
  final ValueChanged<CargoInsuranceModel> onIssue;
  final ValueChanged<CargoInsuranceModel>? onDefer;
  final ValueChanged<CargoInsuranceModel>? onActivate;
  final ValueChanged<CargoInsuranceModel>? onViewPolicyCard;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final head = TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppTheme.textPrimaryOf(context));

    return Container(
      decoration: AppTheme.cardDecorationOf(context),
      clipBehavior: Clip.antiAlias,
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: DataTable(
          headingRowHeight: 42,
          dataRowMinHeight: 48,
          dataRowMaxHeight: 68,
          horizontalMargin: 16,
          columnSpacing: 18,
          columns: [
            DataColumn(label: Text(l.insuranceColActions, style: head)),
            DataColumn(label: Text('#', style: head)),
            DataColumn(label: Text(l.insuranceColCertCode, style: head)),
            DataColumn(label: Text(l.insuranceColIssueDate, style: head)),
            DataColumn(label: Text(l.insuranceColPolicyFile, style: head)),
            DataColumn(label: Text(l.insuranceColInsuredEntity, style: head)),
            DataColumn(label: Text(l.insuranceColInsuranceCo, style: head)),
            DataColumn(label: Text(l.insuranceColTransportRoute, style: head)),
            DataColumn(label: Text(l.insuranceColInsuredValue, style: head), numeric: true),
            DataColumn(label: Text(l.insuranceColCoverageClause, style: head)),
            DataColumn(label: Text(l.insuranceColGrossPremium, style: head), numeric: true),
            DataColumn(label: Text(l.insuranceColStatus, style: head)),
          ],
          rows: certificates.asMap().entries.map((entry) {
            final idx = entry.key + 1;
            final cert = entry.value;
            return _buildRow(context, l, idx, cert);
          }).toList(),
        ),
      ),
    );
  }

  DataRow _buildRow(BuildContext context, AppLocalizations l, int idx, CargoInsuranceModel cert) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final isIssued = cert.status == 'ISSUED';
    final isDeferred = cert.status == 'DEFERRED';
    final isCancelled = cert.status == 'CANCELLED';
    final isClaimed = cert.status == 'CLAIMED';
    final isEditable = cert.status == 'DRAFT';
    final issueDate = cert.issuedAt != null ? cert.issuedAt!.split('T').first : '-';
    final secondary = TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context));
    final linkedFile = importFiles.where((f) => f.importFileId == cert.importFileId).firstOrNull;
    final shipmentCode = linkedFile?.importFileCode;
    final shipmentTitle = shipmentCode != null
        ? DisplayNameResolver.resolveShipmentTitleByCode(shipmentCode, shipments: importFiles, isArabic: isArabic)
        : null;
    final rowSummary =
        '${cert.certificateCode} | ${cert.insuredEntityName} | ${cert.insuredValue.toStringAsFixed(2)} ${cert.currency} | ${cert.status}';

    return DataRow(
      cells: [
        DataCell(CopyableTableCell(
          value: rowSummary,
          rowSummary: rowSummary,
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              RowActionsPill(
                onView: () => onView(cert),
                onEdit: isEditable ? () => onEdit(cert) : null,
                onPrint: () => onView(cert),
                onDelete: isIssued ? null : () => onDelete(cert),
                viewTooltip: l.insuranceViewTooltip,
                editTooltip: l.insuranceEditTooltip,
                printTooltip: l.insurancePrintTooltip,
                deleteTooltip: l.insuranceDeleteTooltip,
              ),
              IconButton(
                icon: const Icon(Icons.badge_outlined, size: 16, color: AppTheme.cobalt),
                tooltip: isArabic ? 'معاينة بطاقة الوثيقة' : 'Preview Policy Card',
                onPressed: () => onViewPolicyCard != null
                    ? onViewPolicyCard!(cert)
                    : CargoInsuranceScreenActions.showPolicyCardPreview(context, cert, onView),
              ),
              if (cert.canDefer && onDefer != null)
                IconButton(
                  key: Key('deferInsuranceBtn_${cert.certificateId}'),
                  icon: const Icon(Icons.schedule_send_rounded, color: AppTheme.orange, size: 18),
                  tooltip: l.insuranceDeferBtn,
                  onPressed: () => onDefer!(cert),
                ),
              if (cert.canActivate && onActivate != null)
                IconButton(
                  key: Key('activateInsuranceBtn_${cert.certificateId}'),
                  icon: const Icon(Icons.verified_user_outlined, color: AppTheme.emerald, size: 18),
                  tooltip: l.insuranceActivateBtn,
                  onPressed: () => onActivate!(cert),
                ),
              if (cert.canDefer)
                IconButton(
                  icon: const Icon(Icons.verified_rounded, color: AppTheme.emerald, size: 18),
                  tooltip: l.insuranceIssueCertificateTooltip,
                  onPressed: () => onIssue(cert),
                ),
            ],
          ),
        )),
        DataCell(CopyableTableCell(
          value: '$idx',
          rowSummary: rowSummary,
          child: Text('$idx', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11)),
        )),
        DataCell(CopyableTableCell(
          value: cert.certificateCode,
          rowSummary: rowSummary,
          child: InkWell(
            onTap: () {
              if (onViewPolicyCard != null) {
                onViewPolicyCard!(cert);
              } else {
                CargoInsuranceScreenActions.showPolicyCardPreview(context, cert, onView);
              }
            },
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.shield_rounded, size: 14, color: AppTheme.cobalt),
                const SizedBox(width: 4),
                LtrText(
                  cert.certificateCode,
                  style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                ),
                const SizedBox(width: 4),
                _copyIcon(
                  context,
                  size: 12,
                  onTap: () => CopyHelper.copy(
                    context,
                    cert.certificateCode,
                    customMessage: l.insuranceCopyBadgeSuccess(l.insuranceColCertCode, cert.certificateCode),
                  ),
                ),
              ],
            ),
          ),
        )),
        DataCell(CopyableTableCell(
          value: issueDate,
          rowSummary: rowSummary,
          child: LtrText(issueDate, style: const TextStyle(fontSize: 12)),
        )),
        DataCell(CopyableTableCell(
          value: '${shipmentTitle ?? (cert.policyNumber ?? "-")} (${cert.policyNumber ?? "-"})',
          rowSummary: rowSummary,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (shipmentTitle != null)
                Padding(
                  padding: const EdgeInsetsDirectional.only(bottom: 2),
                  child: Text(
                    shipmentTitle,
                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: AppTheme.textPrimaryOf(context)),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    cert.policyNumber != null ? l.insPolicyShort(cert.policyNumber!) : '-',
                    style: shipmentTitle == null
                        ? TextStyle(fontWeight: FontWeight.bold, fontSize: 11.5, color: AppTheme.textPrimaryOf(context))
                        : secondary,
                  ),
                  if (cert.policyNumber != null && cert.policyNumber!.isNotEmpty) ...[
                    const SizedBox(width: 4),
                    _copyIcon(
                      context,
                      size: 11,
                      onTap: () => CopyHelper.copy(
                        context,
                        cert.policyNumber!,
                        customMessage: l.insuranceCopyBadgeSuccess(l.insuranceColPolicyFile, cert.policyNumber!),
                      ),
                    ),
                  ],
                  if (shipmentCode != null) ...[
                    const SizedBox(width: 6),
                    AppStatusBadge(
                      label: shipmentCode,
                      severity: AppSeverity.info,
                      size: AppStatusBadgeSize.small,
                    ),
                    const SizedBox(width: 2),
                    _copyIcon(
                      context,
                      size: 11,
                      color: AppTheme.cobalt,
                      onTap: () => CopyHelper.copy(
                        context,
                        shipmentCode,
                        customMessage: l.insuranceCopyBadgeSuccess(l.insuranceFieldLinkImportFile, shipmentCode),
                      ),
                    ),
                  ],
                ],
              ),
            ],
          ),
        )),
        DataCell(CopyableTableCell(
          value: cert.insuredEntityName,
          rowSummary: rowSummary,
          child: SizedBox(
            width: 140,
            child: Text(
              cert.insuredEntityName,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 12),
            ),
          ),
        )),
        DataCell(CopyableTableCell(
          value: cert.insuranceCompanyName ?? '-',
          rowSummary: rowSummary,
          child: SizedBox(
            width: 130,
            child: Text(
              cert.insuranceCompanyName ?? '-',
              overflow: TextOverflow.ellipsis,
              style: TextStyle(fontSize: 12, color: AppTheme.textSecondaryOf(context)),
            ),
          ),
        )),
        DataCell(CopyableTableCell(
          value: '${cert.transportMode} | ${cert.portOfLoading} -> ${cert.portOfDischarge}',
          rowSummary: rowSummary,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    cert.transportMode == 'AIR' ? Icons.flight_takeoff_rounded : Icons.directions_boat_rounded,
                    size: 13,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                  const SizedBox(width: 4),
                  Text(cert.transportMode, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold)),
                ],
              ),
              Text('${cert.portOfLoading} ➔ ${cert.portOfDischarge}', style: secondary),
            ],
          ),
        )),
        DataCell(CopyableTableCell(
          value: '${cert.insuredValue.toStringAsFixed(2)} ${cert.currency}',
          rowSummary: rowSummary,
          child: CcMoneyText(
            cert.insuredValue,
            currency: cert.currency,
            fontSize: 12,
            color: AppTheme.severityForegroundOf(context, AppSeverity.success),
            textAlign: TextAlign.end,
          ),
        )),
        DataCell(CopyableTableCell(
          value: cert.coverageClause,
          rowSummary: rowSummary,
          child: Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
            decoration: BoxDecoration(
              color: AppTheme.surfaceAltOf(context),
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              border: Border.all(color: AppTheme.borderOf(context)),
            ),
            child: LtrText(
              cert.coverageClause,
              style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.textPrimaryOf(context)),
            ),
          ),
        )),
        DataCell(CopyableTableCell(
          value: '${cert.totalPayablePremium.toStringAsFixed(2)} ${cert.currency}',
          rowSummary: rowSummary,
          child: CcMoneyText(cert.totalPayablePremium, currency: cert.currency, fontSize: 12, textAlign: TextAlign.end),
        )),
        DataCell(CopyableTableCell(
          value: cert.status,
          rowSummary: rowSummary,
          child: Wrap(
            spacing: 6,
            runSpacing: 4,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              AppStatusBadge(
                label: insuranceStatusLabel(l, cert.status),
                severity: insuranceStatusSeverity(cert.status),
                icon: isIssued
                    ? Icons.check_circle_outline
                    : (isCancelled || isClaimed)
                        ? Icons.block
                        : (isDeferred ? Icons.schedule_rounded : Icons.hourglass_bottom_rounded),
                size: AppStatusBadgeSize.small,
              ),
              if (cert.cifPremiumRatePct != null)
                LtrText(
                  '${cert.cifPremiumRatePct!.toStringAsFixed(2)}% CIF',
                  style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w600, color: AppTheme.textSecondaryOf(context)),
                ),
              if (cert.hasPendingArrivalAlert)
                AppStatusBadge(
                  key: Key('arrivalAlertBadge_${cert.certificateId}'),
                  label: l.insuranceArrivalAlertBadge,
                  severity: AppSeverity.danger,
                  size: AppStatusBadgeSize.small,
                ),
            ],
          ),
        )),
      ],
    );
  }

  Widget _copyIcon(BuildContext context, {required double size, required VoidCallback onTap, Color? color}) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(AppTheme.radiusSm),
      child: Padding(
        padding: const EdgeInsets.all(2),
        child: Icon(Icons.copy_rounded, size: size, color: color ?? AppTheme.textSecondaryOf(context)),
      ),
    );
  }
}
