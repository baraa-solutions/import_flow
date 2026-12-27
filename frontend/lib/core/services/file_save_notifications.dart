import 'dart:io' as io;

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../localization/app_localizations.dart';
import '../localization/app_localizations_ar.dart';
import '../theme/app_theme.dart';

/// Notification and MIME helpers extracted from [FileSaveHelper].
///
/// Uses [AppTheme.snackBar] exclusively (no raw `SnackBar` widgets).
class FileSaveNotifications {
  static AppLocalizations _l10n(BuildContext? context) =>
      context != null ? context.l10n : const AppLocalizationsAr();

  static String defaultDialogTitle(BuildContext? context, String cleanExt) {
    final l = _l10n(context);
    if (cleanExt.isNotEmpty) {
      return l.fileSaveDialogTitle(cleanExt);
    }
    return l.fileSaveDialogTitleGeneric;
  }

  static void showFallbackNotice(BuildContext context) {
    ScaffoldMessenger.of(context).showSnackBar(
      AppTheme.snackBar(
        context,
        context.l10n.fileSaveBrowserFallbackNotice,
        severity: AppSeverity.warning,
      ),
    );
  }

  static void showSavedNotification({
    required BuildContext context,
    required String finalPath,
    required String fallbackFileName,
    required int byteLength,
    required void Function(String path) onOpenFolder,
  }) {
    final fileNameOnly = finalPath.contains('/') || finalPath.contains(r'\')
        ? finalPath.split(RegExp(r'[\\/]')).last
        : fallbackFileName;
    final fileSizeKb = (byteLength / 1024).toStringAsFixed(1);
    final l = context.l10n;
    final message = l.fileSaveSuccessWithSize(fileNameOnly, fileSizeKb);
    final action = (!kIsWeb && io.Platform.isWindows)
        ? SnackBarAction(
            label: l.fileSaveOpenFolderAction,
            textColor: AppTheme.cloudWhite,
            onPressed: () => onOpenFolder(finalPath),
          )
        : null;

    final messenger = ScaffoldMessenger.of(context);
    messenger.hideCurrentSnackBar();
    messenger.showSnackBar(
      AppTheme.snackBar(
        context,
        message,
        severity: AppSeverity.success,
        action: action,
        duration: const Duration(seconds: 5),
      ),
    );
  }

  static void showSaveError(BuildContext context, Object error) {
    ScaffoldMessenger.of(context).showSnackBar(
      AppTheme.snackBar(
        context,
        context.l10n.fileSaveError(error.toString()),
        severity: AppSeverity.danger,
      ),
    );
  }

  static String mimeTypeForExt(String ext) {
    final clean = ext.replaceAll('.', '').trim().toLowerCase();
    switch (clean) {
      case 'xlsx':
        return 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
      case 'xls':
        return 'application/vnd.ms-excel';
      case 'pdf':
        return 'application/pdf';
      case 'csv':
        return 'text/csv';
      case 'zip':
        return 'application/zip';
      case 'png':
        return 'image/png';
      case 'jpg':
      case 'jpeg':
        return 'image/jpeg';
      default:
        return 'application/octet-stream';
    }
  }
}
