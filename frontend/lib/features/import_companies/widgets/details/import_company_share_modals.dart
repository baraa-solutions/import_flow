import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/services/master_data_export_service.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../models/import_company_model.dart';

/// Modal dialogs for sharing Import Company dossiers via WhatsApp and Email
class ImportCompanyShareModals {
  static void showWhatsApp(BuildContext context, ImportCompanyModel company) {
    final l10n = context.l10n;
    bool isArabic = l10n.isArabic;

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setModalState) {
          final text = MasterDataExportService.generateImporterWhatsAppText(company, isArabic: isArabic);
          return SelectionArea(
            child: AlertDialog(
              title: Row(
                children: [
                  const Icon(Icons.chat_bubble_outline_rounded, color: AppTheme.emerald),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      l10n.whatsappPreviewTitle,
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                    ),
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

  static void showEmail(BuildContext context, ImportCompanyModel company) {
    final l10n = context.l10n;
    bool isArabic = l10n.isArabic;

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setModalState) {
          final subject = MasterDataExportService.generateImporterEmailSubject(company, isArabic: isArabic);
          final body = MasterDataExportService.generateImporterEmailBody(company, isArabic: isArabic);

          return SelectionArea(
            child: AlertDialog(
              title: Row(
                children: [
                  const Icon(Icons.mail_outline_rounded, color: AppTheme.cobalt),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      l10n.emailPreviewTitle,
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                    ),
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
                    Text(
                      l10n.emailSubjectPrefix(subject),
                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal),
                    ),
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
                    CopyHelper.copy(
                      context,
                      '${l10n.emailSubjectPrefix(subject)}\n\n$body',
                      customMessage: l10n.emailCopiedSuccess,
                    );
                  },
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}
