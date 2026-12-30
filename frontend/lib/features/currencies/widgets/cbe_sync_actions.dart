import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../providers/currencies_provider.dart';
import 'cbe_sync_preview_dialog.dart';

/// Orchestrates dry-run preview -> confirmation -> commit flows for CBE live
/// sync and CBE Excel import.
class CbeSyncActions {
  const CbeSyncActions._();

  static Future<void> runLiveSync({
    required BuildContext context,
    required WidgetRef ref,
    required void Function(bool loading) setLoading,
  }) async {
    final l10n = context.l10n;
    final syncService = ref.read(cbeRateSyncServiceProvider);
    setLoading(true);
    try {
      final preview = await syncService.syncFromCbe(dryRun: true);
      if (!context.mounted) return;
      setLoading(false);
      final result = await CbeSyncPreviewDialog.show(
        context,
        initialPreview: preview,
        sourceTitle: l10n.cbePreviewLiveTitle,
        onRefreshPreview: () => syncService.syncFromCbe(dryRun: true),
        onCommit: ({required bool confirmOverwriteManual}) =>
            syncService.syncFromCbe(
          dryRun: false,
          confirmOverwriteManual: confirmOverwriteManual,
        ),
      );
      if (!context.mounted || result == null) return;
      ref.invalidate(currenciesProvider);
      final msg = result.syncedCount > 0
          ? l10n.cbeSyncSuccess(result.syncedCount, result.effectiveDate)
          : l10n.cbePreviewSyncNoChangesDone;
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          msg,
          severity:
              result.syncedCount > 0 ? AppSeverity.success : AppSeverity.warning,
        ),
      );
    } catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          l10n.cbeSyncFailed(ApiErrorText.of(l10n, e)),
          severity: AppSeverity.danger,
        ),
      );
    } finally {
      setLoading(false);
    }
  }

  static Future<void> runExcelImport({
    required BuildContext context,
    required WidgetRef ref,
    required void Function(bool loading) setLoading,
    Future<({List<int> bytes, String filename})?> Function()? pickFile,
  }) async {
    final l10n = context.l10n;
    final syncService = ref.read(cbeRateSyncServiceProvider);
    try {
      final ({List<int> bytes, String filename})? chosen;
      if (pickFile != null) {
        chosen = await pickFile();
      } else {
        final picked = await FilePicker.pickFiles(
          type: FileType.custom,
          allowedExtensions: const ['xlsx', 'xls', 'html', 'htm', 'csv'],
          withData: true,
        );
        if (picked == null || picked.files.isEmpty) return;
        final file = picked.files.first;
        final bytes = file.bytes;
        if (bytes == null || bytes.isEmpty) return;
        chosen = (bytes: bytes, filename: file.name);
      }
      if (chosen == null || chosen.bytes.isEmpty) return;
      if (!context.mounted) return;

      final bytes = chosen.bytes;
      final filename = chosen.filename;
      setLoading(true);
      final preview = await syncService.importCbeExcel(
        bytes: bytes,
        filename: filename,
        dryRun: true,
      );
      if (!context.mounted) return;
      setLoading(false);
      final result = await CbeSyncPreviewDialog.show(
        context,
        initialPreview: preview,
        sourceTitle: l10n.cbePreviewExcelTitle,
        filename: filename,
        onRefreshPreview: () => syncService.importCbeExcel(
          bytes: bytes,
          filename: filename,
          dryRun: true,
        ),
        onCommit: ({required bool confirmOverwriteManual}) =>
            syncService.importCbeExcel(
          bytes: bytes,
          filename: filename,
          dryRun: false,
          confirmOverwriteManual: confirmOverwriteManual,
        ),
      );
      if (!context.mounted || result == null) return;
      ref.invalidate(currenciesProvider);
      final msg = result.syncedCount > 0
          ? l10n.cbeExcelImportSuccess(result.syncedCount, result.effectiveDate)
          : l10n.cbePreviewSyncNoChangesDone;
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          msg,
          severity:
              result.syncedCount > 0 ? AppSeverity.success : AppSeverity.warning,
        ),
      );
    } catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          l10n.cbeExcelImportFailed(ApiErrorText.of(l10n, e)),
          severity: AppSeverity.danger,
        ),
      );
    } finally {
      setLoading(false);
    }
  }
}
