import 'package:flutter/material.dart';

import '../../../../core/export/widgets/export_language_dialog.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/services/master_data_export_service.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../models/supplier_model.dart';

class SupplierDetailsActionToolbar extends StatelessWidget {
  final SupplierModel supplier;
  final VoidCallback? onEdit;

  const SupplierDetailsActionToolbar({
    super.key,
    required this.supplier,
    this.onEdit,
  });

  void _showWhatsAppPreviewModal(BuildContext context) {
    final l10n = context.l10n;
    bool isArabic = l10n.isArabic;
    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setModalState) {
          final text = MasterDataExportService.generateSupplierWhatsAppText(supplier, isArabic: isArabic);
          return SelectionArea(
            child: AlertDialog(
              title: Row(
                children: [
                  const Icon(Icons.chat_bubble_outline_rounded, color: AppTheme.emerald),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(l10n.whatsappPreviewTitle, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                  ),
                  SegmentedButton<bool>(
                    segments: const [
                      ButtonSegment<bool>(value: true, label: Text('عربي', style: TextStyle(fontSize: 11))),
                      ButtonSegment<bool>(value: false, label: Text('EN', style: TextStyle(fontSize: 11))),
                    ],
                    selected: {isArabic},
                    onSelectionChanged: (newSelection) {
                      setModalState(() => isArabic = newSelection.first);
                    },
                    style: const ButtonStyle(
                      visualDensity: VisualDensity.compact,
                      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                  ),
                ],
              ),
              content: SizedBox(
                width: 500,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      padding: const EdgeInsetsDirectional.all(12),
                      decoration: BoxDecoration(
                        color: AppTheme.emerald.withValues(alpha: 0.08),
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: AppTheme.emerald.withValues(alpha: 0.3)),
                      ),
                      child: SelectableText(
                        text,
                        style: const TextStyle(fontSize: 12, height: 1.4, fontFamily: 'monospace'),
                      ),
                    ),
                  ],
                ),
              ),
              actions: [
                AppButton(
                  label: l10n.close,
                  variant: AppButtonVariant.secondary,
                  onPressed: () => Navigator.pop(ctx),
                ),
                AppButton(
                  label: l10n.copyWhatsappTextBtn,
                  icon: Icons.copy,
                  variant: AppButtonVariant.success,
                  onPressed: () {
                    Navigator.pop(ctx);
                    CopyHelper.copy(context, text, customMessage: l10n.whatsappCopiedSuccess);
                  },
                ),
              ],
            ),
          );
        },
      ),
    );
  }

  void _showEmailPreviewModal(BuildContext context) {
    final l10n = context.l10n;
    bool isArabic = l10n.isArabic;

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setModalState) {
          final subject = MasterDataExportService.generateSupplierEmailSubject(supplier, isArabic: isArabic);
          final body = MasterDataExportService.generateSupplierEmailBody(supplier, isArabic: isArabic);

          return SelectionArea(
            child: AlertDialog(
              title: Row(
                children: [
                  const Icon(Icons.mail_outline_rounded, color: AppTheme.cobalt),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(l10n.emailPreviewTitle, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                  ),
                  SegmentedButton<bool>(
                    segments: const [
                      ButtonSegment<bool>(value: true, label: Text('عربي', style: TextStyle(fontSize: 11))),
                      ButtonSegment<bool>(value: false, label: Text('EN', style: TextStyle(fontSize: 11))),
                    ],
                    selected: {isArabic},
                    onSelectionChanged: (newSelection) {
                      setModalState(() => isArabic = newSelection.first);
                    },
                    style: const ButtonStyle(
                      visualDensity: VisualDensity.compact,
                      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                  ),
                ],
              ),
              content: SizedBox(
                width: 520,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(l10n.emailSubjectPrefix(subject), style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal)),
                    const SizedBox(height: 8),
                    Container(
                      padding: const EdgeInsetsDirectional.all(12),
                      decoration: BoxDecoration(
                        color: AppTheme.cloudWhite,
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: AppTheme.border),
                      ),
                      child: SelectableText(
                        body,
                        style: const TextStyle(fontSize: 12, height: 1.4),
                      ),
                    ),
                  ],
                ),
              ),
              actions: [
                AppButton(
                  label: l10n.close,
                  variant: AppButtonVariant.secondary,
                  onPressed: () => Navigator.pop(ctx),
                ),
                AppButton(
                  label: l10n.copyEmailTextBtn,
                  icon: Icons.copy,
                  variant: AppButtonVariant.primary,
                  onPressed: () {
                    Navigator.pop(ctx);
                    CopyHelper.copy(context, '${l10n.emailSubjectPrefix(subject)}\n\n$body', customMessage: l10n.emailCopiedSuccess);
                  },
                ),
              ],
            ),
          );
        },
      ),
    );
  }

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
              // 1. Print / Save PDF
              AppButton(
                icon: Icons.print_rounded,
                label: l10n.printSavePdfBtn,
                variant: AppButtonVariant.secondary,
                onPressed: () async {
                  final lang = await ExportLanguageDialog.show(context);
                  if (lang == null) return;
                  await MasterDataExportService.printOrSaveSupplierPdf(supplier, lang: lang);
                },
              ),

              // 2. Export Excel
              AppButton(
                icon: Icons.table_view_rounded,
                label: l10n.downloadExcelBtn,
                variant: AppButtonVariant.success,
                onPressed: () async {
                  final lang = await ExportLanguageDialog.show(context);
                  if (lang == null) return;
                  if (!context.mounted) return;
                  final path = await MasterDataExportService.exportSupplierToExcel(context, supplier, lang: lang);
                  if (context.mounted && path != null) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      AppTheme.snackBar(context, l10n.excelSavedSuccess(path), severity: AppSeverity.success),
                    );
                  }
                },
              ),

              // 3. Export CSV
              AppButton(
                icon: Icons.description_rounded,
                label: l10n.tableExportCsv,
                variant: AppButtonVariant.outline,
                onPressed: () async {
                  final lang = await ExportLanguageDialog.show(context);
                  if (lang == null) return;
                  if (!context.mounted) return;
                  final path = await MasterDataExportService.exportSupplierToCsv(context, supplier, lang: lang);
                  if (context.mounted && path != null) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      AppTheme.snackBar(context, l10n.excelSavedSuccess(path), severity: AppSeverity.success),
                    );
                  }
                },
              ),

              // 4. WhatsApp Share
              AppButton(
                icon: Icons.chat_bubble_outline_rounded,
                label: l10n.whatsappShareBtn,
                variant: AppButtonVariant.outline,
                onPressed: () => _showWhatsAppPreviewModal(context),
              ),

              // 5. Email Share
              AppButton(
                icon: Icons.mail_outline_rounded,
                label: l10n.emailShareBtn,
                variant: AppButtonVariant.outline,
                onPressed: () => _showEmailPreviewModal(context),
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
