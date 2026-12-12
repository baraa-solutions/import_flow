import 'dart:typed_data';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/helpers/file_picker_helper.dart';
import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/services/file_save_helper.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/import_documentation_model.dart';
import '../providers/import_documentation_provider.dart';

/// Lazy modal dialog displaying full binary version history for a [ShipmentDocumentModel],
/// with upload new version, download any version, and rollback/restore without deleting history.
class DocumentVersionHistoryDialog extends ConsumerStatefulWidget {
  final ShipmentDocumentModel document;

  const DocumentVersionHistoryDialog({
    super.key,
    required this.document,
  });

  static Future<void> show(BuildContext context, ShipmentDocumentModel document) {
    return showDialog<void>(
      context: context,
      builder: (_) => DocumentVersionHistoryDialog(document: document),
    );
  }

  @override
  ConsumerState<DocumentVersionHistoryDialog> createState() =>
      _DocumentVersionHistoryDialogState();
}

class _DocumentVersionHistoryDialogState
    extends ConsumerState<DocumentVersionHistoryDialog> {
  final TextEditingController _notesController = TextEditingController();
  bool _isUploading = false;
  int? _busyVersionId;

  @override
  void dispose() {
    _notesController.dispose();
    super.dispose();
  }

  Future<void> _uploadNewVersion() async {
    final l10n = context.l10n;
    final picked = await FilePicker.pickFiles(
      type: FileType.custom,
      allowedExtensions: const [
        'pdf', 'docx', 'doc', 'xlsx', 'xls', 'txt', 'png', 'jpg', 'jpeg', 'tiff', 'bmp', 'webp',
      ],
      withData: true,
    );
    if (picked == null || picked.files.isEmpty) return;

    final file = FilePickerHelper.withBytes(picked.files.first);
    final bytes = file.bytes;
    if (bytes == null || bytes.isEmpty) return;

    setState(() => _isUploading = true);
    try {
      await ref.read(shipmentDocumentsProvider.notifier).uploadDocumentVersion(
            docId: widget.document.documentId,
            filename: file.name,
            bytes: bytes,
            notes: _notesController.text,
          );
      _notesController.clear();
      if (mounted) {
        AppTheme.snackBar(
          context,
          l10n.docVersionUploadSuccess,
          severity: AppSeverity.success,
        );
      }
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          ApiErrorText.of(l10n, e),
          severity: AppSeverity.danger,
        );
      }
    } finally {
      if (mounted) setState(() => _isUploading = false);
    }
  }

  Future<void> _downloadVersion(DocumentVersionModel ver) async {
    final l10n = context.l10n;
    setState(() => _busyVersionId = ver.versionId);
    try {
      final raw = await ref
          .read(shipmentDocumentsProvider.notifier)
          .downloadDocumentVersionBytes(widget.document.documentId, ver.versionId);
      if (!mounted) return;
      await FileSaveHelper.saveBytes(
        context: context,
        bytes: Uint8List.fromList(raw),
        defaultFileName: 'v${ver.versionNumber}_${ver.fileName}',
        dialogTitle: l10n.docVersionDownloadBtn,
      );
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          ApiErrorText.of(l10n, e),
          severity: AppSeverity.danger,
        );
      }
    } finally {
      if (mounted) setState(() => _busyVersionId = null);
    }
  }

  Future<void> _rollbackToVersion(DocumentVersionModel ver) async {
    final l10n = context.l10n;
    final confirmed = await AppConfirmDialog.show(
      context,
      title: l10n.docVersionRollbackConfirmTitle,
      message: l10n.docVersionRollbackConfirmMsg,
      confirmLabel: l10n.docVersionRollbackBtn,
      confirmVariant: AppButtonVariant.warning,
      icon: Icons.history_rounded,
    );
    if (!confirmed) return;

    setState(() => _busyVersionId = ver.versionId);
    try {
      await ref.read(shipmentDocumentsProvider.notifier).rollbackDocumentVersion(
            docId: widget.document.documentId,
            versionId: ver.versionId,
          );
      if (mounted) {
        AppTheme.snackBar(
          context,
          l10n.docVersionRollbackSuccess,
          severity: AppSeverity.success,
        );
      }
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          ApiErrorText.of(l10n, e),
          severity: AppSeverity.danger,
        );
      }
    } finally {
      if (mounted) setState(() => _busyVersionId = null);
    }
  }

  String _formatSize(int bytes) {
    if (bytes >= 1024 * 1024) {
      return '${(bytes / (1024 * 1024)).toStringAsFixed(2)} MB';
    }
    if (bytes >= 1024) {
      return '${(bytes / 1024).toStringAsFixed(1)} KB';
    }
    return '$bytes B';
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final versionsAsync =
        ref.watch(documentVersionsProvider(widget.document.documentId));

    return AppDialogLayout(
      title: l10n.docVersionHistoryTitle,
      subtitle: '${widget.document.docName} — ${widget.document.docNumber}',
      icon: Icons.history_edu_outlined,
      iconColor: AppTheme.cobalt,
      maxWidth: 780,
      maxHeight: 620,
      actions: [
        AppButton(
          label: l10n.close,
          variant: AppButtonVariant.ghost,
          onPressed: () => Navigator.of(context).pop(),
        ),
      ],
      child: SelectionArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Expanded(
                  child: CustomTextField(
                    controller: _notesController,
                    label: l10n.docNotesLabel,
                  ),
                ),
                const SizedBox(width: 12),
                AppButton(
                  label: l10n.docUploadNewVersionBtn,
                  icon: Icons.upload_file_outlined,
                  variant: AppButtonVariant.primary,
                  isLoading: _isUploading,
                  onPressed: _isUploading ? null : _uploadNewVersion,
                ),
              ],
            ),
            const SizedBox(height: 16),
            Flexible(
              child: versionsAsync.when(
                loading: () => const AppLoadingState.section(),
                error: (err, _) => AppErrorState(
                  error: err,
                  onRetry: () => ref.invalidate(
                    documentVersionsProvider(widget.document.documentId),
                  ),
                ),
                data: (versions) {
                  if (versions.isEmpty) {
                    return AppEmptyState(
                      icon: Icons.insert_drive_file_outlined,
                      message: l10n.docVersionNoVersions,
                    );
                  }
                  return ListView.separated(
                    shrinkWrap: true,
                    itemCount: versions.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 8),
                    itemBuilder: (context, index) {
                      final ver = versions[index];
                      final isBusy = _busyVersionId == ver.versionId;
                      final uploadedAtShort = ver.uploadedAt.length >= 16
                          ? ver.uploadedAt.substring(0, 16).replaceFirst('T', ' ')
                          : ver.uploadedAt;
                      return Container(
                        padding: const EdgeInsetsDirectional.all(12),
                        decoration: AppTheme.cardDecorationOf(context).copyWith(
                          border: Border.all(
                            color: ver.isCurrent
                                ? AppTheme.emerald
                                : AppTheme.borderOf(context),
                            width: ver.isCurrent ? 1.5 : 1.0,
                          ),
                        ),
                        child: Row(
                          children: [
                            Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 10,
                                vertical: 6,
                              ),
                              decoration: BoxDecoration(
                                color: (ver.isCurrent
                                        ? AppTheme.emerald
                                        : AppTheme.cobalt)
                                    .withValues(alpha: 0.12),
                                borderRadius: BorderRadius.circular(6),
                              ),
                              child: Text(
                                'v${ver.versionNumber}',
                                style: TextStyle(
                                  fontWeight: FontWeight.bold,
                                  color: ver.isCurrent
                                      ? AppTheme.emerald
                                      : AppTheme.cobalt,
                                ),
                              ),
                            ),
                            const SizedBox(width: 12),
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
                                        ver.fileName,
                                        style: const TextStyle(
                                          fontWeight: FontWeight.bold,
                                          fontSize: 13,
                                        ),
                                      ),
                                      if (ver.isCurrent)
                                        AppStatusBadge(
                                          label: l10n.docVersionCurrentBadge,
                                          severity: AppSeverity.success,
                                          size: AppStatusBadgeSize.small,
                                        ),
                                      Text(
                                        _formatSize(ver.fileSizeBytes),
                                        style: TextStyle(
                                          fontSize: 11,
                                          color: AppTheme.textSecondaryOf(context),
                                        ),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    '${l10n.docVersionUploadedBy}: ${ver.uploadedBy ?? "-"}  •  ${l10n.docVersionUploadedAt}: $uploadedAtShort',
                                    style: TextStyle(
                                      fontSize: 11,
                                      color: AppTheme.textSecondaryOf(context),
                                    ),
                                  ),
                                  if (ver.notes != null &&
                                      ver.notes!.trim().isNotEmpty) ...[
                                    const SizedBox(height: 3),
                                    Text(
                                      ver.notes!,
                                      style: TextStyle(
                                        fontSize: 11,
                                        color: AppTheme.textMutedOf(context),
                                      ),
                                    ),
                                  ],
                                ],
                              ),
                            ),
                            const SizedBox(width: 8),
                            AppButton(
                              label: l10n.docVersionDownloadBtn,
                              icon: Icons.download_outlined,
                              variant: AppButtonVariant.outline,
                              size: AppButtonSize.small,
                              isLoading: isBusy,
                              onPressed:
                                  isBusy ? null : () => _downloadVersion(ver),
                            ),
                            if (!ver.isCurrent) ...[
                              const SizedBox(width: 6),
                              AppButton(
                                label: l10n.docVersionRollbackBtn,
                                icon: Icons.restore_rounded,
                                variant: AppButtonVariant.warning,
                                size: AppButtonSize.small,
                                isLoading: isBusy,
                                onPressed: isBusy
                                    ? null
                                    : () => _rollbackToVersion(ver),
                              ),
                            ],
                          ],
                        ),
                      );
                    },
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}
