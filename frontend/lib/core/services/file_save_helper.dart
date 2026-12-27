import 'dart:convert';
import 'dart:io' as io;

import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../utils/bidi_text.dart';
import 'file_save_notifications.dart';
import 'web_file_saver.dart';

/// Central unified file save service for Sorour Logistics ERP.
///
/// All file exports and downloads (XLSX, PDF, PNG, CSV, TSV) must route
/// through [exportAndSaveFile] so users always get a native "Save As" dialog:
/// - Desktop: [FilePicker.saveFile] with `lockParentWindow: true`, written once.
/// - Chromium Web: File System Access API (`window.showSaveFilePicker`).
///   Cancel (`AbortError`) returns `null` without triggering a fallback download.
/// - Unsupported Web browsers: falls back to `<a download>` with a notice toast.
class FileSaveHelper {
  /// Sanitizes string to be valid across Windows, Linux, macOS, and Web filesystems.
  static String sanitizeFileName(String name) {
    var sanitized = name.replaceAll(RegExp(r'[\\/:*?"<>|]'), '-');
    sanitized = sanitized.replaceAll(RegExp(r'\s+'), ' ');
    sanitized = sanitized.replaceAll(RegExp(r'-+'), '-');
    sanitized = sanitized.trim();
    return sanitized.isEmpty ? 'Export' : sanitized;
  }

  /// Builds a unified file name following the project standard:
  /// `[Stage Name] - [Import File Name or Code].[extension]`
  static String buildExportFileName({
    required String stageName,
    required String importFileNameOrCode,
    required String extension,
  }) {
    final cleanStage = sanitizeFileName(stageName);
    final cleanFile = sanitizeFileName(importFileNameOrCode);
    final cleanExt = _cleanExt(extension);
    return '$cleanStage - $cleanFile.$cleanExt';
  }

  /// Encodes text as UTF-8, stripping bidi isolates and any leading BOMs first,
  /// then prepending exactly one UTF-8 BOM iff [addUtf8Bom] is `true`.
  @visibleForTesting
  static List<int> encodeTextWithSingleBom(
    String textContent, {
    bool addUtf8Bom = true,
  }) =>
      _encodeTextWithSingleBom(textContent, addUtf8Bom: addUtf8Bom);

  static List<int> _encodeTextWithSingleBom(
    String textContent, {
    bool addUtf8Bom = true,
  }) {
    var clean = stripBidiIsolates(textContent);
    while (clean.startsWith('\uFEFF')) {
      clean = clean.substring(1);
    }
    return utf8.encode(addUtf8Bom ? '\uFEFF$clean' : clean);
  }

  static String _cleanExt(String ext) =>
      ext.replaceAll('.', '').trim().toLowerCase();

  static String _inferExtension(
    String fileName,
    List<String>? allowedExtensions,
  ) {
    if (allowedExtensions != null && allowedExtensions.isNotEmpty) {
      return _cleanExt(allowedExtensions.first);
    }
    final dot = fileName.lastIndexOf('.');
    if (dot >= 0 && dot < fileName.length - 1) {
      return _cleanExt(fileName.substring(dot + 1));
    }
    return '';
  }

  static List<String> _normalizeExtensions(
    String cleanExt,
    List<String>? allowedExtensions,
  ) {
    if (allowedExtensions != null && allowedExtensions.isNotEmpty) {
      return allowedExtensions
          .map(_cleanExt)
          .where((e) => e.isNotEmpty)
          .toList(growable: false);
    }
    return cleanExt.isNotEmpty ? <String>[cleanExt] : const <String>[];
  }

  /// Single unified export and save entry point for bytes, text, or lazy fetches.
  ///
  /// Exactly one of [bytes], [textContent], or [fetchBytes] should be provided.
  /// When [fetchBytes] is provided on Chromium Web, the Save As picker opens
  /// immediately inside the click gesture before awaiting [fetchBytes].
  static Future<String?> exportAndSaveFile({
    required BuildContext? context,
    List<int>? bytes,
    String? textContent,
    Future<List<int>> Function()? fetchBytes,
    String? stageName,
    String? importFileNameOrCode,
    required String extension,
    String? defaultFileName,
    List<String>? allowedExtensions,
    bool addUtf8Bom = true,
    String? customDialogTitle,
    bool showNotification = true,
  }) async {
    final sourceCount = (bytes != null ? 1 : 0) +
        (textContent != null ? 1 : 0) +
        (fetchBytes != null ? 1 : 0);
    if (sourceCount != 1) {
      throw ArgumentError(
        'Provide exactly one of bytes, textContent, or fetchBytes.',
      );
    }

    final cleanExt = _cleanExt(extension);
    final resolvedExtensions = _normalizeExtensions(cleanExt, allowedExtensions);
    final rawFileName =
        (defaultFileName != null && defaultFileName.trim().isNotEmpty)
            ? defaultFileName
            : buildExportFileName(
                stageName: stageName ?? 'Export',
                importFileNameOrCode: importFileNameOrCode ?? 'File',
                extension: cleanExt.isNotEmpty ? cleanExt : 'bin',
              );
    final sanitizedDefaultName = sanitizeFileName(rawFileName);
    final dialogTitle = customDialogTitle ??
        FileSaveNotifications.defaultDialogTitle(context, cleanExt);

    List<int> resolveImmediateBytes() =>
        bytes ?? _encodeTextWithSingleBom(textContent!, addUtf8Bom: addUtf8Bom);

    try {
      String? finalPath;
      int byteLength;

      if (kIsWeb) {
        if (WebFileSaver.isSupported) {
          if (fetchBytes != null) {
            final fileHandle = await WebFileSaver.openFilePicker(
              fileName: sanitizedDefaultName,
              allowedExtensions: resolvedExtensions,
            );
            if (fileHandle == null) return null;
            final fetched = await fetchBytes();
            final savedName = await WebFileSaver.writeToFileHandle(
              fileHandle: fileHandle,
              bytes: fetched,
              mimeType: FileSaveNotifications.mimeTypeForExt(cleanExt),
            );
            if (savedName == null) {
              throw StateError('Failed to write file handle');
            }
            finalPath =
                savedName.isNotEmpty ? savedName : sanitizedDefaultName;
            byteLength = fetched.length;
          } else {
            final immediateBytes = resolveImmediateBytes();
            final savedName = await WebFileSaver.saveFileWithPicker(
              bytes: immediateBytes,
              fileName: sanitizedDefaultName,
              allowedExtensions: resolvedExtensions,
            );
            // User cancelled Save As dialog: do NOT fall back to <a download>.
            if (savedName == null) return null;
            finalPath = savedName;
            byteLength = immediateBytes.length;
          }
        } else {
          final fallbackBytes = fetchBytes != null
              ? await fetchBytes()
              : resolveImmediateBytes();
          WebFileSaver.triggerFallbackDownload(
            bytes: fallbackBytes,
            fileName: sanitizedDefaultName,
          );
          finalPath = sanitizedDefaultName;
          byteLength = fallbackBytes.length;
          if (context != null && context.mounted) {
            FileSaveNotifications.showFallbackNotice(context);
          }
        }
      } else {
        // Desktop FFI plugins accept bytes: null so Dart writes exactly once at
        // the extension-normalized path. MethodChannelFilePicker (Android/iOS
        // and Flutter widget tests) throws ArgumentError unless bytes is passed.
        final immediateBytes =
            fetchBytes == null ? resolveImmediateBytes() : null;
        List<int>? cachedBytes;
        String? savePath;
        var pluginWroteFile = false;

        try {
          savePath = await FilePicker.saveFile(
            dialogTitle: dialogTitle,
            fileName: sanitizedDefaultName,
            type: resolvedExtensions.isNotEmpty ? FileType.custom : FileType.any,
            allowedExtensions:
                resolvedExtensions.isNotEmpty ? resolvedExtensions : null,
            lockParentWindow: true,
          );
        } on ArgumentError {
          cachedBytes = immediateBytes ?? await fetchBytes!();
          savePath = await FilePicker.saveFile(
            dialogTitle: dialogTitle,
            fileName: sanitizedDefaultName,
            type: resolvedExtensions.isNotEmpty ? FileType.custom : FileType.any,
            allowedExtensions:
                resolvedExtensions.isNotEmpty ? resolvedExtensions : null,
            bytes: Uint8List.fromList(cachedBytes),
            lockParentWindow: true,
          );
          pluginWroteFile = io.Platform.isAndroid || io.Platform.isIOS;
        }
        if (savePath == null || savePath.trim().isEmpty) return null;

        var desktopPath = savePath.trim();
        if (resolvedExtensions.isNotEmpty) {
          final hasValidExt = resolvedExtensions.any(
            (ext) => desktopPath.toLowerCase().endsWith('.$ext'),
          );
          if (!hasValidExt) {
            desktopPath = '$desktopPath.${resolvedExtensions.first}';
          }
        }

        final desktopBytes = cachedBytes ??
            (fetchBytes != null ? await fetchBytes() : immediateBytes!);
        if (!pluginWroteFile) {
          await io.File(desktopPath).writeAsBytes(desktopBytes);
        }
        finalPath = desktopPath;
        byteLength = desktopBytes.length;
      }

      if (showNotification && context != null && context.mounted) {
        FileSaveNotifications.showSavedNotification(
          context: context,
          finalPath: finalPath,
          fallbackFileName: sanitizedDefaultName,
          byteLength: byteLength,
          onOpenFolder: openContainingFolder,
        );
      }
      return finalPath;
    } catch (e) {
      if (context != null && context.mounted) {
        FileSaveNotifications.showSaveError(context, e);
      }
      return null;
    }
  }

  /// Thin wrapper forwarding to [exportAndSaveFile] with a lazy [fetchBytes] callback.
  static Future<String?> exportWithPickerAndFetch({
    required BuildContext? context,
    required String stageName,
    required String importFileNameOrCode,
    required String extension,
    required Future<List<int>> Function() fetchBytes,
    String? customDialogTitle,
    bool showNotification = true,
  }) =>
      exportAndSaveFile(
        context: context,
        fetchBytes: fetchBytes,
        stageName: stageName,
        importFileNameOrCode: importFileNameOrCode,
        extension: extension,
        customDialogTitle: customDialogTitle,
        showNotification: showNotification,
      );

  /// Thin wrapper forwarding to [exportAndSaveFile] for in-memory binary bytes.
  static Future<String?> saveBytes({
    required BuildContext? context,
    required List<int> bytes,
    required String defaultFileName,
    required String dialogTitle,
    List<String>? allowedExtensions,
    bool showNotification = true,
  }) =>
      exportAndSaveFile(
        context: context,
        bytes: bytes,
        defaultFileName: defaultFileName,
        extension: _inferExtension(defaultFileName, allowedExtensions),
        customDialogTitle: dialogTitle,
        allowedExtensions: allowedExtensions,
        showNotification: showNotification,
      );

  /// Thin wrapper forwarding to [exportAndSaveFile] for text or CSV content.
  static Future<String?> saveText({
    required BuildContext? context,
    required String textContent,
    required String defaultFileName,
    required String dialogTitle,
    List<String>? allowedExtensions,
    bool addUtf8Bom = true,
    bool showNotification = true,
  }) {
    final exts = allowedExtensions ?? const ['csv', 'txt'];
    return exportAndSaveFile(
      context: context,
      textContent: textContent,
      defaultFileName: defaultFileName,
      extension: _inferExtension(defaultFileName, exts),
      customDialogTitle: dialogTitle,
      allowedExtensions: exts,
      addUtf8Bom: addUtf8Bom,
      showNotification: showNotification,
    );
  }

  /// Opens the folder containing the saved file and selects it on Desktop.
  static void openContainingFolder(String filePath) {
    if (kIsWeb) return;
    try {
      if (io.Platform.isWindows) {
        io.Process.run('explorer.exe', ['/select,', filePath]);
      } else if (io.Platform.isMacOS) {
        io.Process.run('open', ['-R', filePath]);
      } else if (io.Platform.isLinux) {
        io.Process.run('xdg-open', [io.File(filePath).parent.path]);
      }
    } catch (_) {}
  }
}
