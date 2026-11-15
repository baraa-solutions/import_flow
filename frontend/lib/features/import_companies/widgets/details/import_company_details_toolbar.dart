import 'package:flutter/material.dart';

import '../../../../core/export/widgets/export_language_dialog.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/services/master_data_export_service.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../models/import_company_model.dart';
import 'import_company_share_modals.dart';

/// شريط إجراءات تفاصيل الشركة المستوردة (طباعة، تصدير، مشاركة وتعديل)
class ImportCompanyDetailsToolbar extends StatelessWidget {
  final ImportCompanyModel company;
  final VoidCallback? onEdit;

  const ImportCompanyDetailsToolbar({
    super.key,
    required this.company,
    this.onEdit,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 20, vertical: 14),
      decoration: BoxDecoration(
        color: AppTheme.surfaceOf(context),
        borderRadius: const BorderRadius.vertical(bottom: Radius.circular(16)),
        border: Border(top: BorderSide(color: AppTheme.borderOf(context))),
      ),
      child: Wrap(
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: 8,
        runSpacing: 8,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              // 1. Copy All Info
              AppButton(
                icon: Icons.copy_all_rounded,
                label: l10n.importCompanyCopySummaryBtn,
                variant: AppButtonVariant.secondary,
                onPressed: () {
                  final fullText = MasterDataExportService.generateImporterWhatsAppText(
                    company,
                    isArabic: context.l10n.isArabic,
                  );
                  CopyHelper.copy(context, fullText, customMessage: l10n.importCompanyCopySummarySuccess);
                },
              ),

              // 2. Print / Save PDF
              AppButton(
                icon: Icons.print_rounded,
                label: l10n.printSavePdfBtn,
                variant: AppButtonVariant.secondary,
                onPressed: () async {
                  final lang = await ExportLanguageDialog.show(context);
                  if (lang == null) return;
                  await MasterDataExportService.printOrSaveImporterPdf(company, lang: lang);
                },
              ),

              // 3. Export Excel
              AppButton(
                icon: Icons.table_view_rounded,
                label: l10n.downloadExcelBtn,
                variant: AppButtonVariant.success,
                onPressed: () async {
                  final lang = await ExportLanguageDialog.show(context);
                  if (lang == null) return;
                  if (!context.mounted) return;
                  final path = await MasterDataExportService.exportImporterToExcel(context, company, lang: lang);
                  if (context.mounted && path != null) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      AppTheme.snackBar(context, l10n.excelSavedSuccess(path), severity: AppSeverity.success),
                    );
                  }
                },
              ),

              // 4. Export CSV
              AppButton(
                icon: Icons.description_rounded,
                label: l10n.tableExportCsv,
                variant: AppButtonVariant.outline,
                onPressed: () async {
                  final lang = await ExportLanguageDialog.show(context);
                  if (lang == null) return;
                  if (!context.mounted) return;
                  final path = await MasterDataExportService.exportImporterToCsv(context, company, lang: lang);
                  if (context.mounted && path != null) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      AppTheme.snackBar(context, l10n.excelSavedSuccess(path), severity: AppSeverity.success),
                    );
                  }
                },
              ),

              // 5. WhatsApp Share
              AppButton(
                icon: Icons.chat_bubble_outline_rounded,
                label: l10n.whatsappShareBtn,
                variant: AppButtonVariant.outline,
                onPressed: () => ImportCompanyShareModals.showWhatsApp(context, company),
              ),

              // 6. Email Share
              AppButton(
                icon: Icons.mail_outline_rounded,
                label: l10n.emailShareBtn,
                variant: AppButtonVariant.outline,
                onPressed: () => ImportCompanyShareModals.showEmail(context, company),
              ),
            ],
          ),

          // Right Action Buttons: Edit & Close
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (onEdit != null)
                AppButton(
                  icon: Icons.edit,
                  label: l10n.edit,
                  variant: AppButtonVariant.outline,
                  onPressed: () {
                    Navigator.pop(context);
                    onEdit!();
                  },
                ),
              const SizedBox(width: 8),
              AppButton(
                label: l10n.close,
                variant: AppButtonVariant.secondary,
                onPressed: () => Navigator.pop(context),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
