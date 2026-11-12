import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/ltr_text.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../../import_files/models/import_file_model.dart';
import '../services/freight_quotations_export_service.dart';

/// Toolbar component for Freight Quotations Comparison Screen.
/// Encapsulates import file selection, copyable references, and export actions.
class FreightQuotationsToolbar extends StatelessWidget {
  final List<ImportFileModel> importFiles;
  final int? selectedImportFileId;
  final String fileCode;
  final String supplierName;
  final List<dynamic> quotations;
  final ValueChanged<int?> onFileSelected;

  const FreightQuotationsToolbar({
    super.key,
    required this.importFiles,
    required this.selectedImportFileId,
    required this.fileCode,
    required this.supplierName,
    required this.quotations,
    required this.onFileSelected,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    final items = importFiles.map((file) {
      final supplier = file.supplierName.isNotEmpty ? file.supplierName : l10n.unknownSupplierFallback;
      final company = file.companyName.isNotEmpty ? file.companyName : '';
      final label = '${file.primaryNameWithCode} — $supplier ${company.isNotEmpty ? "($company)" : ""}';
      return SearchableDropdownItem<int>(
        value: file.importFileId,
        label: label,
      );
    }).toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          padding: const EdgeInsetsDirectional.all(12),
          decoration: AppTheme.cardDecorationOf(context),
          child: SearchableDropdownField<int>(
            labelText: l10n.selectImportFileDropdownLabel,
            hintText: l10n.selectImportFileDropdownHint,
            value: selectedImportFileId,
            items: items,
            onChanged: onFileSelected,
          ),
        ),
        if (quotations.isNotEmpty) ...[
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 10),
            decoration: AppTheme.toolbarDecorationOf(context),
            child: Wrap(
              spacing: 10,
              runSpacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              alignment: WrapAlignment.spaceBetween,
              children: [
                if (fileCode.isNotEmpty)
                  InkWell(
                    borderRadius: BorderRadius.circular(6),
                    onTap: () => CopyHelper.copy(context, fileCode),
                    child: Container(
                      padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 6),
                      decoration: BoxDecoration(
                        color: AppTheme.cobalt.withValues(alpha: 0.1),
                        borderRadius: BorderRadius.circular(6),
                        border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.3)),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.copy_rounded, size: 14, color: AppTheme.cobalt),
                          const SizedBox(width: 6),
                          LtrText(
                            fileCode,
                            style: const TextStyle(
                              fontWeight: FontWeight.bold,
                              fontSize: 13,
                              color: AppTheme.cobalt,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    AppButton(
                      label: l10n.freightQuotationsExportTsvBtn,
                      icon: Icons.table_chart_outlined,
                      variant: AppButtonVariant.secondary,
                      size: AppButtonSize.small,
                      onPressed: () => FreightQuotationsExportService.exportToTsv(
                        context: context,
                        quotations: quotations,
                        importFileCode: fileCode,
                      ),
                    ),
                    AppButton(
                      label: l10n.freightQuotationsExportExcelBtn,
                      icon: Icons.table_chart,
                      variant: AppButtonVariant.success,
                      size: AppButtonSize.small,
                      onPressed: () => FreightQuotationsExportService.exportToExcel(
                        context: context,
                        quotations: quotations,
                        importFileCode: fileCode,
                      ),
                    ),
                    AppButton(
                      label: l10n.freightQuotationsPrintPdfBtn,
                      icon: Icons.picture_as_pdf,
                      variant: AppButtonVariant.danger,
                      size: AppButtonSize.small,
                      onPressed: () => FreightQuotationsExportService.printOrSavePdf(
                        context: context,
                        quotations: quotations,
                        importFileCode: fileCode,
                        supplierName: supplierName,
                      ),
                    ),
                    AppButton(
                      label: l10n.freightQuotationsCopyDossierBtn,
                      icon: Icons.copy_all_outlined,
                      variant: AppButtonVariant.secondary,
                      size: AppButtonSize.small,
                      onPressed: () {
                        final text = FreightQuotationsExportService.buildDossierText(
                          context: context,
                          quotations: quotations,
                          importFileCode: fileCode,
                          supplierName: supplierName,
                        );
                        CopyHelper.copy(
                          context,
                          text,
                          customMessage: l10n.freightQuotationsCopyDossierSuccess,
                        );
                      },
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}
