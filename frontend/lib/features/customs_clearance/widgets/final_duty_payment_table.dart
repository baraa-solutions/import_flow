import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/ltr_text.dart';
import '../models/customs_clearance_model.dart';
import 'clearance_details_dialog.dart';
import 'customs_ui.dart';
import 'pre_form4_nafeza_workflow_dialog.dart';

/// Wide horizontal-scrollable duty ledger table wired to [displayDensityProvider].
class FinalDutyPaymentTable extends ConsumerWidget {
  final List<CustomsClearanceModel> records;
  final VoidCallback? onRefresh;
  final void Function(CustomsClearanceModel record)? onView;
  final void Function(CustomsClearanceModel record)? onPay;
  final void Function(CustomsClearanceModel record)? onRelease;
  final void Function(CustomsClearanceModel record, AppLocalizations l) onCopyRowSummary;

  const FinalDutyPaymentTable({
    super.key,
    required this.records,
    required this.onCopyRowSummary,
    this.onRefresh,
    this.onView,
    this.onPay,
    this.onRelease,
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
              col(l.customsClearanceColActions),
              col(l.customsClearanceColClearanceCode),
              col(l.customsClearanceColDecl46),
              col(l.customsClearanceColCustomsOffice),
              col(l.customsClearanceChannelLabel),
              col(l.customsClearanceColActualDuty, numeric: true),
              col(l.customsClearanceColEstimatedDuty, numeric: true),
              col(l.customsClearanceColDutyVariance, numeric: true),
              col(l.customsClearanceColPaymentStatus),
              col(l.finalDutyColBankReceipt),
              col(l.finalDutyColReleasePermit),
            ],
            rows: records.map((r) => _buildRow(context, r, l, cellFontSize)).toList(),
          ),
        ),
      ),
    );
  }

  DataCell _codeCell(
    BuildContext context,
    String? value,
    String rowSummary,
    double fontSize, {
    Color? color,
  }) {
    final has = value != null && value.isNotEmpty;
    return DataCell(
      CopyableTableCell(
        value: has ? value : '-',
        rowSummary: rowSummary,
        child: has
            ? InkWell(
                onTap: () => CopyHelper.copy(context, value),
                borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    LtrText(
                      value,
                      style: TextStyle(fontSize: fontSize, fontWeight: FontWeight.w600, color: color),
                    ),
                    const SizedBox(width: 4),
                    Icon(Icons.copy, size: 11, color: color ?? AppTheme.textMutedOf(context)),
                  ],
                ),
              )
            : Text('-', style: TextStyle(color: AppTheme.textMutedOf(context), fontSize: fontSize)),
      ),
    );
  }

  DataRow _buildRow(
    BuildContext context,
    CustomsClearanceModel r,
    AppLocalizations l,
    double cellFontSize,
  ) {
    final isPaid = CcStatus.isPaid(r);
    final isReleased = CcStatus.isReleased(r);
    final canPay = CcStatus.canPay(r);
    final canRelease = CcStatus.canRelease(r);
    final actual = r.effectiveDutyTotal;
    final actualDutyStr = '${CcFormat.money(actual)} ${l.finalDutyCurrencyEgp}';
    final estDutyStr = '${CcFormat.money(r.estimatedDutyTotal)} ${l.finalDutyCurrencyEgp}';
    final varianceStr = '${CcFormat.signedMoney(r.dutyVarianceAmount)} (${CcFormat.percent(r.dutyVariancePercentage)})';
    final paymentStatusStr = isPaid ? l.finalDutyStatusPaidVerified : l.finalDutyStatusPendingPayment;
    final channelLabel = CcUi.channelStyle(l, r.channelType).label;
    final statusLabel = CcUi.statusStyle(l, r.status).label;
    final bankReceiptStr = r.bankReceiptNo ?? '-';
    final releasePermitStr = r.releasePermitNo ?? '-';
    final rowSummary =
        '${r.clearanceCode}\t${r.declaration46No ?? '-'}\t${r.customsOfficeName}\t$channelLabel\t$actualDutyStr\t$estDutyStr\t$varianceStr\t$paymentStatusStr\t$bankReceiptStr\t$releasePermitStr\t$statusLabel';

    DataCell textCell(String value, Widget child) =>
        DataCell(CopyableTableCell(value: value, rowSummary: rowSummary, child: child));

    return DataRow(
      cells: [
        DataCell(
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              IconButton(
                icon: Icon(Icons.copy_rounded, size: 16, color: AppTheme.textSecondaryOf(context)),
                tooltip: l.finalDutyCopyRowSummaryBtn,
                onPressed: () => onCopyRowSummary(r, l),
              ),
              const SizedBox(width: 4),
              if (isPaid || isReleased)
                AppButton(
                  label: l.view,
                  icon: Icons.visibility_outlined,
                  variant: AppButtonVariant.primary,
                  size: AppButtonSize.small,
                  onPressed: () {
                    if (onView != null) {
                      onView!(r);
                    } else {
                      ClearanceDetailsDialog.show(context, record: r);
                    }
                  },
                )
              else ...[
                AppButton(
                  label: l.isArabic ? 'إجراءات نافذة والربط البنكي' : 'Nafeza & Bank Link',
                  icon: Icons.account_balance,
                  variant: AppButtonVariant.secondary,
                  size: AppButtonSize.small,
                  onPressed: () async {
                    final res = await PreForm4NafezaWorkflowDialog.show(
                      context,
                      clearanceRecord: r,
                    );
                    if (res == true && onRefresh != null) {
                      onRefresh!();
                    }
                  },
                ),
                const SizedBox(width: 6),
                AppButton(
                  label: l.customsClearanceBtnPayReconcile,
                  icon: Icons.payment,
                  variant: AppButtonVariant.success,
                  size: AppButtonSize.small,
                  onPressed: canPay && onPay != null ? () => onPay!(r) : null,
                ),
              ],
              if (canRelease) ...[
                const SizedBox(width: 6),
                AppButton(
                  label: l.customsClearanceBtnFinalRelease,
                  icon: Icons.assignment_turned_in,
                  variant: AppButtonVariant.secondary,
                  size: AppButtonSize.small,
                  onPressed: onRelease != null ? () => onRelease!(r) : null,
                ),
              ],
            ],
          ),
        ),
        _codeCell(context, r.clearanceCode, rowSummary, cellFontSize, color: AppTheme.cobalt),
        _codeCell(context, r.declaration46No, rowSummary, cellFontSize),
        textCell(r.customsOfficeName, Text(r.customsOfficeName, style: TextStyle(fontSize: cellFontSize))),
        textCell(channelLabel, Text(channelLabel, style: TextStyle(fontSize: cellFontSize))),
        textCell(
          actualDutyStr,
          LtrText(
            actualDutyStr,
            style: TextStyle(
              fontWeight: FontWeight.bold,
              color: AppTheme.successForeground,
              fontSize: cellFontSize,
            ),
          ),
        ),
        textCell(estDutyStr, LtrText(estDutyStr, style: TextStyle(fontSize: cellFontSize))),
        textCell(
          varianceStr,
          LtrText(
            varianceStr,
            style: TextStyle(
              fontWeight: FontWeight.bold,
              fontSize: cellFontSize,
              color: (r.dutyVarianceAmount ?? 0).abs() > CcUi.varianceWarnThresholdEgp
                  ? AppTheme.warningForeground
                  : AppTheme.textSecondaryOf(context),
            ),
          ),
        ),
        textCell(
          paymentStatusStr,
          CcStatusChip(
            label: paymentStatusStr,
            severity: isPaid ? AppSeverity.success : AppSeverity.warning,
            icon: isPaid ? Icons.check_circle_outline : Icons.warning_amber_rounded,
          ),
        ),
        _codeCell(context, r.bankReceiptNo, rowSummary, DisplayDensityMode.clampFontSize(cellFontSize), color: AppTheme.infoForeground),
        _codeCell(context, r.releasePermitNo, rowSummary, DisplayDensityMode.clampFontSize(cellFontSize), color: AppTheme.successForeground),
      ],
    );
  }
}
