import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../constants/api_constants.dart';
import '../helpers/file_picker_helper.dart';
import '../localization/app_localizations.dart';
import '../network/api_client.dart';
import '../theme/app_theme.dart';
import 'buttons/app_button.dart';
import 'extraction_progress_dialog.dart';
import 'smart_upload_models.dart';
import 'smart_upload_preview_dialog.dart';
import 'states/app_loading_state.dart';

export 'smart_upload_models.dart';
export 'smart_upload_preview_dialog.dart';

// ─────────────────────────────────────────────────────────────────────────────
// SmartUploadButton Widget
// ─────────────────────────────────────────────────────────────────────────────

/// A reusable upload button that:
/// 1. Opens FilePicker for PDF / Excel / Word
/// 2. Uploads to /api/v1/smart-upload/parse/{module}
/// 3. Shows a preview dialog with extracted fields
/// 4. Calls [onDataExtracted] with confirmed fields
class SmartUploadButton extends ConsumerStatefulWidget {
  final SmartUploadModule module;
  final String? label;
  final void Function(SmartUploadResult result)? onDataExtracted;
  final bool compact;

  const SmartUploadButton({
    super.key,
    required this.module,
    this.label,
    this.onDataExtracted,
    this.compact = false,
  });

  @override
  ConsumerState<SmartUploadButton> createState() => _SmartUploadButtonState();
}

class _SmartUploadButtonState extends ConsumerState<SmartUploadButton> {
  /// AI extraction can be slow: keep the historical 180s send/receive window.
  static final Options _aiExtractionOptions = Options(
    sendTimeout: const Duration(seconds: 180),
    receiveTimeout: const Duration(seconds: 180),
  );

  bool _isLoading = false;
  double _progressPercent = 0.0;
  String _progressLabel = '';

  Future<void> _handleUpload() async {
    final l = context.l10n;

    // 1 — Pick file(s) (supports selecting Commercial Invoice + Packing List together)
    final result = await FilePicker.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf', 'docx', 'doc', 'xlsx', 'xls', 'txt', 'csv'],
      allowMultiple: true,
      withData: true,
    );

    if (result == null || result.files.isEmpty || !mounted) return;

    final validFiles = FilePickerHelper.resolveFilesWithBytes(result.files);
    if (validFiles.isEmpty) {
      _showError(l.smartUploadReadFilesError);
      return;
    }

    final firstFile = validFiles.first;
    final totalBytes = validFiles.fold<int>(0, (sum, f) => sum + f.size);
    final fileSizeFormatted = totalBytes > 1024 * 1024
        ? '${(totalBytes / (1024 * 1024)).toStringAsFixed(2)} MB'
        : '${(totalBytes / 1024).toStringAsFixed(1)} KB';
    final fileDisplayName = validFiles.length == 1
        ? firstFile.name
        : l.smartUploadBundledFiles(validFiles.length, firstFile.name);

    final progressCtrl = ExtractionProgressController();
    progressCtrl.update(
      percent: 0.10,
      status: l.smartUploadPreparingFile,
      stepLabel: l.smartUploadStep1Label,
      currentStep: 1,
    );

    setState(() {
      _isLoading = true;
      _progressPercent = 0.10;
      _progressLabel = l.smartUploadPreparingPercent(10);
    });

    final cancelToken = CancelToken();

    // Show full extraction progress dialog with cancel support
    ExtractionProgressDialog.show(
      context: context,
      title: l.smartUploadExtractingTitle(widget.module.label(context)),
      fileName: fileDisplayName,
      fileSize: fileSizeFormatted,
      controller: progressCtrl,
      onCancel: () {
        cancelToken.cancel(l.smartUploadCancelledByUser);
      },
    );

    // Start auto-advance progress immediately
    progressCtrl.startAutoAdvance(
      targetPercent: 0.92,
      duration: const Duration(seconds: 4),
    );

    try {
      // 2 — Upload & parse (single or multi-file) with live percentage tracking
      final SmartUploadResult uploadResult;
      if (validFiles.length == 1) {
        uploadResult = await _uploadAndParseSingle(
          validFiles.first.name,
          validFiles.first.bytes!,
          progressCtrl,
          cancelToken: cancelToken,
        );
      } else {
        uploadResult = await _uploadAndParseMulti(
          validFiles,
          cancelToken: cancelToken,
        );
      }

      progressCtrl.complete();
      if (mounted) {
        setState(() {
          _progressPercent = 1.0;
          _progressLabel = l.smartUploadCompletePercent;
          _isLoading = false;
        });
      }

      // Brief delay to show 100% completion state
      await Future.delayed(const Duration(milliseconds: 400));

      if (mounted) {
        Navigator.of(context, rootNavigator: true).pop();
      }

      if (!mounted) return;

      // 3 — Show preview dialog
      await showDialog<void>(
        context: context,
        barrierDismissible: false,
        builder: (ctx) => SmartUploadPreviewDialog(
          result: uploadResult,
          onConfirm: (confirmedResult) {
            Navigator.of(ctx).pop();
            widget.onDataExtracted?.call(confirmedResult);
          },
          onCancel: () => Navigator.of(ctx).pop(),
        ),
      );
    } catch (e) {
      if (mounted) {
        Navigator.of(context, rootNavigator: true).pop();
        setState(() {
          _isLoading = false;
          _progressPercent = 0.0;
          _progressLabel = '';
        });
      }
      if (!mounted) return;
      if (e is DioException && CancelToken.isCancel(e)) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            context.l10n.smartUploadCancelledNotice,
            severity: AppSeverity.info,
            duration: const Duration(seconds: 2),
          ),
        );
      } else {
        _showError(
          context.l10n.smartUploadExtractionFailedError(_friendlyError(e)),
        );
      }
    }
  }

  Future<SmartUploadResult> _uploadAndParseSingle(
    String filename,
    Uint8List bytes,
    ExtractionProgressController progressCtrl, {
    CancelToken? cancelToken,
  }) async {
    final dio = ref.read(uploadDioProvider);
    final endpoint =
        '${ApiConstants.baseUrl}/smart-upload/parse/${widget.module.apiValue}';

    final formData = FormData.fromMap({
      'file': MultipartFile.fromBytes(bytes, filename: filename),
      'save_session': 'true',
    });

    final response = await dio.post(
      endpoint,
      data: formData,
      cancelToken: cancelToken,
      options: _aiExtractionOptions,
      onSendProgress: (sent, total) {
        if (total > 0 && mounted) {
          final l = context.l10n;
          final uploadRatio = sent / total;
          final currentP = 0.15 + (uploadRatio * 0.35);
          final pctInt = (currentP * 100).round();

          progressCtrl.update(
            percent: currentP,
            status: l.smartUploadUploadingPercent(pctInt),
            stepLabel: l.smartUploadStep2Label,
            currentStep: 2,
          );

          setState(() {
            _progressPercent = currentP;
            _progressLabel = l.smartUploadUploadingShort(pctInt);
          });

          if (uploadRatio >= 0.99) {
            progressCtrl.startAutoAdvance(
              targetPercent: 0.92,
              duration: const Duration(seconds: 5),
            );
          }
        }
      },
    );
    return SmartUploadResult.fromJson(response.data as Map<String, dynamic>);
  }

  Future<SmartUploadResult> _uploadAndParseMulti(
    List<PlatformFile> files, {
    CancelToken? cancelToken,
  }) async {
    final dio = ref.read(uploadDioProvider);
    final endpoint =
        '${ApiConstants.baseUrl}/smart-upload/parse-multi/${widget.module.apiValue}';

    final multiFiles = files
        .map((f) => MultipartFile.fromBytes(f.bytes!, filename: f.name))
        .toList();

    final formData = FormData.fromMap({
      'files': multiFiles,
      'save_session': 'true',
    });

    final response = await dio.post(
      endpoint,
      data: formData,
      cancelToken: cancelToken,
      options: _aiExtractionOptions,
      onSendProgress: (sent, total) {
        if (total > 0 && mounted) {
          final l = context.l10n;
          final uploadRatio = sent / total;
          final nextPercent = 0.05 + (uploadRatio * 0.55);
          setState(() {
            _progressPercent = nextPercent;
            _progressLabel = nextPercent < 0.6
                ? l.smartUploadUploadingMultiPercent(
                    files.length,
                    (nextPercent * 100).round(),
                  )
                : l.smartUploadMatchingMultiPercent;
          });
        }
      },
    );
    return SmartUploadResult.fromJson(response.data as Map<String, dynamic>);
  }

  void _showError(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      AppTheme.snackBar(
        context,
        message,
        severity: AppSeverity.danger,
        duration: const Duration(seconds: 4),
      ),
    );
  }

  String _friendlyError(Object e) {
    if (e is DioException) {
      final data = e.response?.data;
      if (data is Map && data['detail'] != null) {
        return data['detail'].toString();
      }
      final statusCode = e.response?.statusCode?.toString() ?? '—';
      return context.l10n.smartUploadServerError(statusCode);
    }
    return e.toString();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final percentInt = (_progressPercent * 100).round().clamp(0, 100);
    final cobaltText = AppTheme.cobaltTextOf(context);

    if (widget.compact) {
      return Tooltip(
        message: _isLoading
            ? _progressLabel
            : l.smartUploadTooltip(widget.module.label(context)),
        child: _isLoading
            ? Container(
                padding: const EdgeInsetsDirectional.symmetric(
                  horizontal: 8,
                  vertical: 4,
                ),
                decoration: BoxDecoration(
                  color: AppTheme.severityBackgroundOf(context, AppSeverity.info),
                  borderRadius: BorderRadius.circular(AppTheme.radiusLg),
                  border: Border.all(color: AppTheme.cobaltBorder, width: 1.2),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const AppLoadingState.inline(),
                    const SizedBox(width: 6),
                    Text(
                      '$percentInt%',
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.bold,
                        color: cobaltText,
                      ),
                    ),
                  ],
                ),
              )
            : IconButton(
                icon: Icon(Icons.upload_file_rounded, color: cobaltText),
                onPressed: _handleUpload,
              ),
      );
    }

    final displayLabel = _isLoading
        ? (_progressLabel.isNotEmpty
            ? _progressLabel
            : l.smartUploadExtractingPercent(percentInt))
        : (widget.label ?? l.smartUploadDefaultLabel);

    return AppButton(
      label: _isLoading ? '$displayLabel ($percentInt%)' : displayLabel,
      variant: AppButtonVariant.saveDraft,
      size: AppButtonSize.medium,
      icon: Icons.upload_file_rounded,
      isLoading: _isLoading,
      onPressed: _isLoading ? null : _handleUpload,
    );
  }
}
