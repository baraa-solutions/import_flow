import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/api_error_text.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../models/import_documentation_model.dart';
import '../../providers/import_documentation_provider.dart';
import '../document_version_history_dialog.dart';

/// Displays ShipmentDocumentItems for an ImportFile with quick version badge
/// and access to [DocumentVersionHistoryDialog] (upload / history / rollback).
class ArchiveAttachmentsVersionsCard extends ConsumerStatefulWidget {
  final int importFileId;

  const ArchiveAttachmentsVersionsCard({
    super.key,
    required this.importFileId,
  });

  @override
  ConsumerState<ArchiveAttachmentsVersionsCard> createState() =>
      _ArchiveAttachmentsVersionsCardState();
}

class _ArchiveAttachmentsVersionsCardState
    extends ConsumerState<ArchiveAttachmentsVersionsCard> {
  Future<void> _openCreateDocumentDialog() async {
    final l10n = context.l10n;
    final nameCtrl = TextEditingController();
    final numCtrl = TextEditingController();
    final notesCtrl = TextEditingController();

    final created = await showDialog<bool>(
      context: context,
      builder: (ctx) => AppDialogLayout(
        title: l10n.docAttachmentsAddBtn,
        icon: Icons.note_add_outlined,
        iconColor: AppTheme.cobalt,
        maxWidth: 480,
        actions: [
          AppButton(
            label: l10n.cancel,
            variant: AppButtonVariant.ghost,
            onPressed: () => Navigator.of(ctx).pop(false),
          ),
          AppButton(
            label: l10n.save,
            variant: AppButtonVariant.primary,
            onPressed: () async {
              if (nameCtrl.text.trim().isEmpty ||
                  numCtrl.text.trim().isEmpty) {
                return;
              }
              try {
                await ref
                    .read(shipmentDocumentsProvider.notifier)
                    .createShipmentDocument({
                  'import_file_id': widget.importFileId,
                  'doc_name': nameCtrl.text.trim(),
                  'doc_number': numCtrl.text.trim(),
                  if (notesCtrl.text.trim().isNotEmpty)
                    'notes': notesCtrl.text.trim(),
                });
                if (ctx.mounted) Navigator.of(ctx).pop(true);
              } catch (e) {
                if (ctx.mounted) {
                  AppTheme.snackBar(
                    ctx,
                    ApiErrorText.of(l10n, e),
                    severity: AppSeverity.danger,
                  );
                }
              }
            },
          ),
        ],
        child: SelectionArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              CustomTextField(
                controller: nameCtrl,
                label: l10n.docNameLabel,
              ),
              const SizedBox(height: 12),
              CustomTextField(
                controller: numCtrl,
                label: l10n.docNumberLabel,
              ),
              const SizedBox(height: 12),
              CustomTextField(
                controller: notesCtrl,
                label: l10n.docNotesLabel,
              ),
            ],
          ),
        ),
      ),
    );
    nameCtrl.dispose();
    numCtrl.dispose();
    notesCtrl.dispose();

    if (created == true && mounted) {
      AppTheme.snackBar(
        context,
        l10n.savedSuccessfully,
        severity: AppSeverity.success,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final docsAsync = ref.watch(shipmentDocumentsProvider);

    return Card(
      elevation: 2,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: Padding(
        padding: const EdgeInsetsDirectional.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Row(
                  children: [
                    const Icon(Icons.layers_outlined, color: AppTheme.cobalt),
                    const SizedBox(width: 8),
                    Text(
                      l10n.docAttachmentsVersionsTitle,
                      style: const TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.bold,
                        color: AppTheme.charcoal,
                      ),
                    ),
                  ],
                ),
                AppButton(
                  label: l10n.docAttachmentsAddBtn,
                  icon: Icons.add,
                  variant: AppButtonVariant.primary,
                  size: AppButtonSize.small,
                  onPressed: _openCreateDocumentDialog,
                ),
              ],
            ),
            const SizedBox(height: 12),
            docsAsync.when(
              loading: () => const AppLoadingState.section(),
              error: (err, _) => AppErrorState(
                error: err,
                onRetry: () => ref
                    .read(shipmentDocumentsProvider.notifier)
                    .fetchShipmentDocuments(),
              ),
              data: (allDocs) {
                final List<ShipmentDocumentModel> docs = allDocs
                    .where((d) => d.importFileId == widget.importFileId)
                    .toList();
                if (docs.isEmpty) {
                  return AppEmptyState(
                    icon: Icons.folder_open_outlined,
                    message: l10n.docAttachmentsNoDocs,
                  );
                }
                return Column(
                  children: [
                    for (final doc in docs)
                      Container(
                        margin: const EdgeInsets.only(bottom: 8),
                        padding: const EdgeInsetsDirectional.symmetric(
                          horizontal: 12,
                          vertical: 10,
                        ),
                        decoration: AppTheme.cardDecorationOf(context),
                        child: Row(
                          children: [
                            const Icon(
                              Icons.description_outlined,
                              color: AppTheme.cobalt,
                              size: 20,
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Wrap(
                                    spacing: 8,
                                    runSpacing: 4,
                                    crossAxisAlignment:
                                        WrapCrossAlignment.center,
                                    children: [
                                      Text(
                                        doc.docName,
                                        style: const TextStyle(
                                          fontWeight: FontWeight.bold,
                                          fontSize: 13,
                                        ),
                                      ),
                                      Text(
                                        doc.docNumber,
                                        style: TextStyle(
                                          fontSize: 12,
                                          color:
                                              AppTheme.textSecondaryOf(context),
                                        ),
                                      ),
                                      if (doc.currentVersionNumber != null)
                                        AppStatusBadge(
                                          label:
                                              'v${doc.currentVersionNumber} (${doc.versionsCount})',
                                          severity: AppSeverity.info,
                                          size: AppStatusBadgeSize.small,
                                        ),
                                    ],
                                  ),
                                  if (doc.currentFileName != null)
                                    Padding(
                                      padding: const EdgeInsets.only(top: 3),
                                      child: Text(
                                        doc.currentFileName!,
                                        style: TextStyle(
                                          fontSize: 11,
                                          color: AppTheme.textMutedOf(context),
                                        ),
                                      ),
                                    ),
                                ],
                              ),
                            ),
                            const SizedBox(width: 8),
                            AppButton(
                              label: l10n.docVersionHistoryBtn,
                              icon: Icons.history_rounded,
                              variant: AppButtonVariant.outline,
                              size: AppButtonSize.small,
                              onPressed: () =>
                                  DocumentVersionHistoryDialog.show(context, doc),
                            ),
                          ],
                        ),
                      ),
                  ],
                );
              },
            ),
          ],
        ),
      ),
    );
  }
}
