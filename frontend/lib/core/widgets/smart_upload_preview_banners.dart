import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../features/customs_tariff/widgets/tariff_form_dialog.dart';
import '../localization/app_localizations.dart';
import '../theme/app_theme.dart';
import 'buttons/app_button.dart';
import 'smart_upload_field_helpers.dart';
import 'smart_upload_models.dart';
import 'smart_upload_preview_rows.dart';
import 'universal_entity_extractor_dialog.dart';

/// Displays extraction verification and review warnings requiring manual attention.
class SmartUploadWarningsBanner extends StatelessWidget {
  final SmartUploadResult result;

  const SmartUploadWarningsBanner({super.key, required this.result});

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final fg = AppTheme.severityForegroundOf(context, AppSeverity.danger);
    final bg = AppTheme.severityBackgroundOf(context, AppSeverity.danger);
    final textColor = AppTheme.textPrimaryOf(context);

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: fg.withValues(alpha: 0.45), width: 1.2),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.warning_amber_rounded, color: fg, size: 18),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  l.smartUploadManualReviewRequired,
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.bold,
                    color: fg,
                  ),
                ),
              ),
            ],
          ),
          if (result.verificationStatus == 'unverifiable') ...[
            const SizedBox(height: 6),
            Text(
              '• ${l.smartUploadUnverifiableSumWarning}',
              style: TextStyle(fontSize: 11.5, color: textColor),
            ),
          ],
          if (result.sumMismatchWarning != null) ...[
            const SizedBox(height: 6),
            Text(
              '• ${result.sumMismatchWarning!['message'] ?? l.smartUploadSumMismatchFallback}',
              style: TextStyle(
                fontSize: 11.5,
                color: textColor,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
          if (result.numberFormatAmbiguous) ...[
            const SizedBox(height: 6),
            Text(
              '• ${l.smartUploadAmbiguousNumberFormatWarning}',
              style: TextStyle(fontSize: 11.5, color: textColor),
            ),
          ],
          ...result.extractionWarnings
              .where((w) => w['code'] != 'ITEMS_TOTAL_MISMATCH')
              .map(
                (w) => Padding(
                  padding: const EdgeInsetsDirectional.only(top: 6),
                  child: Text(
                    '• ${w['message'] ?? w['code'] ?? w.toString()}',
                    style: TextStyle(fontSize: 11.5, color: textColor),
                  ),
                ),
              ),
        ],
      ),
    );
  }
}

/// Panel showing supplier and importing company verification status against the DB.
class SmartUploadEntityVerificationPanel extends StatelessWidget {
  final SmartUploadResult result;
  final Map<String, dynamic> currentFields;

  const SmartUploadEntityVerificationPanel({
    super.key,
    required this.result,
    required this.currentFields,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final hasSupplier = result.supplierVerified != null;
    final hasImporter = result.importerVerified != null;

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(
                Icons.verified_user_rounded,
                size: 15,
                color: AppTheme.textPrimaryOf(context),
              ),
              const SizedBox(width: 6),
              Text(
                l.verifyPartiesInDb,
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.bold,
                  color: AppTheme.textPrimaryOf(context),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          if (hasSupplier)
            SmartUploadEntityVerificationRow(
              icon: Icons.factory_rounded,
              label: l.foreignSupplier,
              entityName: currentFields['supplier_name']?.toString() ??
                  currentFields['shipper']?.toString() ??
                  '—',
              isVerified: result.supplierVerified!,
              entityCode: result.supplierCode,
              verifiedTooltip: result.supplierCode != null
                  ? l.smartUploadRegisteredWithCode(result.supplierCode!)
                  : l.smartUploadRegisteredInSystem,
              unverifiedTooltip: l.smartUploadSupplierUnverifiedTooltip,
              onRegisterTap: result.supplierVerified!
                  ? null
                  : () => UniversalEntityExtractorDialog.show(
                        context,
                        initialTarget: EntityTarget.supplier,
                      ),
            ),
          if (hasSupplier && hasImporter) const SizedBox(height: 6),
          if (hasImporter)
            SmartUploadEntityVerificationRow(
              icon: Icons.domain_rounded,
              label: l.importingCompany,
              entityName: currentFields['importer_name']?.toString() ??
                  currentFields['consignee']?.toString() ??
                  '—',
              isVerified: result.importerVerified!,
              entityCode: result.importerCode,
              verifiedTooltip: result.importerCode != null
                  ? l.smartUploadCompanyRegisteredWithCode(result.importerCode!)
                  : l.smartUploadCompanyRegisteredInSystem,
              unverifiedTooltip: l.smartUploadCompanyUnverifiedTooltip,
              onRegisterTap: result.importerVerified!
                  ? null
                  : () => UniversalEntityExtractorDialog.show(
                        context,
                        initialTarget: EntityTarget.company,
                      ),
            ),
        ],
      ),
    );
  }
}

/// HS Code compliance warning banner with a Smart Nafeza trigger button.
class SmartUploadHsCodeWarningBanner extends ConsumerWidget {
  final String warningMessage;

  const SmartUploadHsCodeWarningBanner({
    super.key,
    required this.warningMessage,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final fg = AppTheme.severityForegroundOf(context, AppSeverity.warning);
    final bg = AppTheme.severityBackgroundOf(context, AppSeverity.warning);

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: fg.withValues(alpha: 0.45), width: 1.2),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.warning_amber_rounded, color: fg, size: 20),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  warningMessage,
                  style: TextStyle(
                    color: fg,
                    fontSize: 12,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          AppButton(
            label: l.callSmartNafezaDiffBtn,
            variant: AppButtonVariant.warning,
            size: AppButtonSize.small,
            icon: Icons.auto_fix_high,
            onPressed: () => showTariffDialog(context, ref, initialModeIndex: 0),
          ),
        ],
      ),
    );
  }
}

/// Warning banner listing required fields that could not be extracted.
class SmartUploadMissingFieldsBanner extends StatelessWidget {
  final List<String> missingFields;

  const SmartUploadMissingFieldsBanner({
    super.key,
    required this.missingFields,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final fg = AppTheme.severityForegroundOf(context, AppSeverity.warning);
    final bg = AppTheme.severityBackgroundOf(context, AppSeverity.warning);
    final fieldNames = missingFields
        .map((k) => formatSmartUploadFieldName(context, k))
        .join(l.smartUploadListSeparator);

    return Container(
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: fg.withValues(alpha: 0.35)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.info_outline, color: fg, size: 16),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              '${l.missingFieldsWarning} $fieldNames',
              style: Theme.of(context).textTheme.bodySmall?.copyWith(color: fg),
            ),
          ),
        ],
      ),
    );
  }
}
