import 'package:flutter/material.dart';
import 'package:frontend/core/widgets/widgets.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/services/display_name_resolver.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../import_files/models/import_file_model.dart';
import '../../models/financial_approval_model.dart';
import '../../services/financial_export_service.dart';
import '../financial_ui.dart';

List<EnterpriseColumn<PaymentRequestModel>> buildPaymentRequestRegistryColumns({
  required BuildContext context,
  required AppLocalizations l10n,
  required DisplayDensityMode density,
  required bool isDark,
  required bool isArabic,
  required List<ImportFileModel> allFiles,
  required void Function(PaymentRequestModel) onViewPayment,
  required void Function(PaymentRequestModel) onEditPayment,
  required void Function(PaymentRequestModel) onClonePayment,
  required void Function(PaymentRequestModel) onDeletePayment,
}) {
  final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
  final secondaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

  return [
    EnterpriseColumn<PaymentRequestModel>(
      id: 'actions',
      title: l10n.actionsCol,
      width: 190,
      isSortable: false,
      isSearchable: false,
      cellBuilder: (ctx, p, _) => RowActionsPill(
        onView: () => onViewPayment(p),
        onEdit: () => onEditPayment(p),
        onClone: () => onClonePayment(p),
        onPrint: () => FinancialExportService.printPaymentRequestPdf(payment: p),
        onDelete: () => onDeletePayment(p),
      ),
    ),
    EnterpriseColumn<PaymentRequestModel>(
      id: 'payment_code',
      title: l10n.paymentCodeCol,
      width: 135,
      searchValue: (p) => p.paymentCode,
      exportValue: (p) => p.paymentCode,
      cellBuilder: (ctx, p, _) => InkWell(
        onTap: () => CopyHelper.copy(
          context,
          p.paymentCode,
          customMessage: '${l10n.paymentCodeCol}: ${p.paymentCode}',
        ),
        borderRadius: BorderRadius.circular(6),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
          decoration: BoxDecoration(
            color: AppTheme.cobalt.withValues(alpha: 0.1),
            borderRadius: BorderRadius.circular(6),
            border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.3)),
          ),
          child: LtrText(
            p.paymentCode,
            style: TextStyle(
              fontWeight: FontWeight.bold,
              color: AppTheme.cobalt,
              fontSize: secondaryFontSize,
            ),
          ),
        ),
      ),
    ),
    EnterpriseColumn<PaymentRequestModel>(
      id: 'import_file',
      title: l10n.importFile,
      width: 175,
      searchValue: (p) => '${p.importFileCode ?? ""} ${p.importFileId ?? ""}',
      exportValue: (p) => p.importFileCode ?? '',
      cellBuilder: (ctx, p, _) {
        final rawFileCode =
            p.importFileCode ?? (p.importFileId != null ? 'IMP-${p.importFileId}' : '');
        final resolvedShipName = DisplayNameResolver.resolveShipmentNameByCode(
          rawFileCode,
          shipments: allFiles,
          isArabic: isArabic,
        );
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisAlignment: MainAxisAlignment.center,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              resolvedShipName,
              style: TextStyle(
                fontWeight: FontWeight.bold,
                color: AppTheme.charcoal,
                fontSize: secondaryFontSize,
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
            if (rawFileCode.isNotEmpty)
              Container(
                margin: const EdgeInsets.only(top: 1),
                padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                decoration: BoxDecoration(
                  color: AppTheme.charcoal.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(4),
                ),
                child: Text(
                  rawFileCode,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: secondaryFontSize,
                    color: AppTheme.textStrong,
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ),
          ],
        );
      },
    ),
    EnterpriseColumn<PaymentRequestModel>(
      id: 'beneficiary',
      title: l10n.beneficiarySupplierLabel,
      width: 190,
      searchValue: (p) => '${p.beneficiaryName ?? p.supplierName} ${p.title}',
      exportValue: (p) => '${p.beneficiaryName ?? p.supplierName} - ${p.title}',
      cellBuilder: (ctx, p, _) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.center,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            p.beneficiaryName ?? p.supplierName,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize),
          ),
          Text(
            p.title,
            style: TextStyle(fontSize: secondaryFontSize, color: AppTheme.textSecondary),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ],
      ),
    ),
    EnterpriseColumn<PaymentRequestModel>(
      id: 'bank_swift',
      title: l10n.bankSwiftCol,
      width: 160,
      searchValue: (p) => '${p.bankName ?? ""} ${p.swiftCode ?? ""}',
      exportValue: (p) => '${p.bankName ?? "-"} ${p.swiftCode ?? ""}',
      cellBuilder: (ctx, p, _) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.center,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            p.bankName ?? '-',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: secondaryFontSize, fontWeight: FontWeight.w500),
          ),
          if (p.swiftCode != null && p.swiftCode!.isNotEmpty)
            Text(
              'SWIFT: ${p.swiftCode}',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(fontSize: secondaryFontSize, color: AppTheme.textStrong),
            ),
        ],
      ),
    ),
    EnterpriseColumn<PaymentRequestModel>(
      id: 'payment_type',
      title: l10n.paymentTypeLabel,
      width: 110,
      searchValue: (p) => p.paymentType,
      exportValue: (p) => p.paymentType,
      cellBuilder: (ctx, p, _) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
        decoration: BoxDecoration(
          color: AppTheme.orangeLight,
          borderRadius: BorderRadius.circular(4),
          border: Border.all(color: AppTheme.orange),
        ),
        child: Text(
          p.paymentType,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: TextStyle(
            fontSize: secondaryFontSize,
            fontWeight: FontWeight.bold,
            color: AppTheme.wcagOrange,
          ),
        ),
      ),
    ),
    EnterpriseColumn<PaymentRequestModel>(
      id: 'requested_amount',
      title: l10n.requestedAmountLabel,
      width: 140,
      isNumeric: true,
      searchValue: (p) => '${p.requestedAmount} ${p.currencyCode}',
      exportValue: (p) => '${p.requestedAmount.toStringAsFixed(2)} ${p.currencyCode}',
      cellBuilder: (ctx, p, _) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color: AppTheme.cobaltLight,
          borderRadius: BorderRadius.circular(6),
        ),
        child: LtrText(
          '${p.requestedAmount.toStringAsFixed(2)} ${p.currencyCode}',
          style: TextStyle(
            fontWeight: FontWeight.bold,
            color: AppTheme.wcagCobalt,
            fontSize: secondaryFontSize,
          ),
        ),
      ),
    ),
    EnterpriseColumn<PaymentRequestModel>(
      id: 'equivalent_egp',
      title: l10n.equivalentEgpCol,
      width: 145,
      isNumeric: true,
      searchValue: (p) => '${p.requestedAmountEgp} EGP',
      exportValue: (p) => '${p.requestedAmountEgp.toStringAsFixed(2)} EGP',
      cellBuilder: (ctx, p, _) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkCardBackground : AppTheme.emeraldLight,
          borderRadius: BorderRadius.circular(6),
        ),
        child: LtrText(
          '${p.requestedAmountEgp.toStringAsFixed(2)} EGP',
          style: TextStyle(
            fontWeight: FontWeight.bold,
            color: AppTheme.wcagEmerald,
            fontSize: secondaryFontSize,
          ),
        ),
      ),
    ),
    EnterpriseColumn<PaymentRequestModel>(
      id: 'request_due_date',
      title: l10n.requestDueDateCol,
      width: 185,
      searchValue: (p) => '${p.requestDate} ${p.dueDate}',
      exportValue: (p) => '${p.requestDate} / ${p.dueDate}',
      cellBuilder: (ctx, p, _) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.center,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            '${l10n.requestDateLabel}: ${p.requestDate.isNotEmpty ? p.requestDate : "-"}',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: secondaryFontSize),
          ),
          Text(
            '${l10n.dueDateLabel}: ${p.dueDate}',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: secondaryFontSize, color: AppTheme.textStrong),
          ),
        ],
      ),
    ),
    EnterpriseColumn<PaymentRequestModel>(
      id: 'status',
      title: l10n.statusCol,
      width: 115,
      searchValue: (p) => p.status,
      exportValue: (p) => p.status,
      cellBuilder: (ctx, p, _) => FinancialStatusChip(status: p.status),
    ),
  ];
}
