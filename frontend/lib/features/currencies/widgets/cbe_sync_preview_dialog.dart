import 'package:dio/dio.dart';
import 'package:flutter/material.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/cbe_sync_models.dart';

/// Preview and confirmation dialog for CBE live sync and Excel import.
///
/// Always opens after a `dry_run=true` call. Cancelling closes without issuing
/// any write request. Manual-rate conflicts require explicit confirmation via
/// an unchecked checkbox before the commit button becomes enabled.
class CbeSyncPreviewDialog extends StatefulWidget {
  final CbeSyncResult initialPreview;
  final String sourceTitle;
  final String? filename;
  final Future<CbeSyncResult> Function() onRefreshPreview;
  final Future<CbeSyncResult> Function({required bool confirmOverwriteManual})
      onCommit;

  const CbeSyncPreviewDialog({
    super.key,
    required this.initialPreview,
    required this.sourceTitle,
    this.filename,
    required this.onRefreshPreview,
    required this.onCommit,
  });

  static Future<CbeSyncResult?> show(
    BuildContext context, {
    required CbeSyncResult initialPreview,
    required String sourceTitle,
    String? filename,
    required Future<CbeSyncResult> Function() onRefreshPreview,
    required Future<CbeSyncResult> Function(
            {required bool confirmOverwriteManual})
        onCommit,
  }) {
    return showDialog<CbeSyncResult>(
      context: context,
      barrierDismissible: false,
      builder: (_) => CbeSyncPreviewDialog(
        initialPreview: initialPreview,
        sourceTitle: sourceTitle,
        filename: filename,
        onRefreshPreview: onRefreshPreview,
        onCommit: onCommit,
      ),
    );
  }

  @override
  State<CbeSyncPreviewDialog> createState() => _CbeSyncPreviewDialogState();
}

class _CbeSyncPreviewDialogState extends State<CbeSyncPreviewDialog> {
  late CbeSyncResult _preview;
  bool _confirmOverwriteManual = false;
  bool _isCommitting = false;
  bool _isRefreshing = false;
  bool _needsRefresh = false;
  String? _errorMessage;

  @override
  void initState() {
    super.initState();
    _preview = widget.initialPreview;
  }

  bool get _hasConflicts => _preview.requiresManualConfirmation;

  bool get _canCommit =>
      !_isCommitting &&
      !_isRefreshing &&
      !_needsRefresh &&
      _preview.actionableCount > 0 &&
      (!_hasConflicts || _confirmOverwriteManual);

  Future<void> _handleRefreshPreview() async {
    final l10n = context.l10n;
    setState(() {
      _isRefreshing = true;
      _errorMessage = null;
    });
    try {
      final fresh = await widget.onRefreshPreview();
      if (!mounted) return;
      setState(() {
        _preview = fresh;
        _confirmOverwriteManual = false;
        _needsRefresh = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _errorMessage = ApiErrorText.of(l10n, e);
      });
    } finally {
      if (mounted) {
        setState(() => _isRefreshing = false);
      }
    }
  }

  Future<void> _handleCommit() async {
    if (!_canCommit) return;
    final l10n = context.l10n;
    setState(() {
      _isCommitting = true;
      _errorMessage = null;
    });
    try {
      final result = await widget.onCommit(
        confirmOverwriteManual: _hasConflicts && _confirmOverwriteManual,
      );
      if (!mounted) return;
      Navigator.of(context).pop(result);
    } catch (e) {
      if (!mounted) return;
      final isConflict =
          e is DioException && e.response?.statusCode == 409;
      setState(() {
        _errorMessage = ApiErrorText.of(l10n, e);
        if (isConflict) {
          _needsRefresh = true;
          _confirmOverwriteManual = false;
        }
      });
    } finally {
      if (mounted) {
        setState(() => _isCommitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isDark = AppTheme.isDark(context);
    final conflictCodes = _preview.manualConflictCodes.isNotEmpty
        ? _preview.manualConflictCodes
        : _preview.preview
            .where((i) => i.isConflict)
            .map((i) => i.currencyCode)
            .toSet()
            .toList();

    return Dialog(
      insetPadding: const EdgeInsets.all(24),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
      ),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 960, maxHeight: 680),
        child: SelectionArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _buildHeader(context, l10n, isDark),
              const Divider(height: 1),
              Flexible(
                child: Padding(
                  padding: const EdgeInsetsDirectional.fromSTEB(16, 12, 16, 12),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _buildSummaryStrip(context, l10n),
                      if (_errorMessage != null) ...[
                        const SizedBox(height: 10),
                        _buildErrorBanner(context, l10n),
                      ],
                      if (_hasConflicts && !_needsRefresh) ...[
                        const SizedBox(height: 10),
                        _buildConflictBanner(context, l10n, conflictCodes),
                      ],
                      if (!_hasConflicts &&
                          _preview.actionableCount == 0 &&
                          _errorMessage == null) ...[
                        const SizedBox(height: 10),
                        _buildInfoBanner(context, l10n.cbePreviewNoChangesNotice),
                      ],
                      const SizedBox(height: 10),
                      Flexible(
                        child: _buildPreviewTable(context, l10n, isDark),
                      ),
                    ],
                  ),
                ),
              ),
              const Divider(height: 1),
              _buildFooter(context, l10n),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildHeader(
    BuildContext context,
    AppLocalizations l10n,
    bool isDark,
  ) {
    final sourceLabel = _preview.source.toUpperCase() == 'CBE_EXCEL'
        ? l10n.cbePreviewSourceExcelLabel
        : l10n.cbePreviewSourceLiveLabel;

    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(16, 12, 12, 12),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkElevatedSurface : AppTheme.charcoal,
        borderRadius: const BorderRadius.vertical(
          top: Radius.circular(AppTheme.radiusMd),
        ),
      ),
      child: Row(
        children: [
          const Icon(Icons.preview_outlined, color: AppTheme.white, size: 22),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  widget.sourceTitle,
                  style: const TextStyle(
                    color: AppTheme.white,
                    fontSize: 16,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 2),
                Wrap(
                  spacing: 8,
                  runSpacing: 4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(
                      l10n.cbePreviewNoWriteNotice,
                      style: TextStyle(
                        color: AppTheme.white.withValues(alpha: 0.85),
                        fontSize: 12,
                      ),
                    ),
                    Text(
                      '• $sourceLabel',
                      style: TextStyle(
                        color: AppTheme.white.withValues(alpha: 0.85),
                        fontSize: 12,
                      ),
                    ),
                    if (_preview.effectiveDate.isNotEmpty)
                      Text(
                        '• ${l10n.cbePreviewEffectiveDateLabel(_preview.effectiveDate)}',
                        style: TextStyle(
                          color: AppTheme.white.withValues(alpha: 0.9),
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    if (widget.filename != null &&
                        widget.filename!.trim().isNotEmpty)
                      Text(
                        '• ${widget.filename!}',
                        style: TextStyle(
                          color: AppTheme.white.withValues(alpha: 0.85),
                          fontSize: 12,
                        ),
                      ),
                  ],
                ),
              ],
            ),
          ),
          IconButton(
            icon: const Icon(Icons.close, color: AppTheme.white),
            tooltip: l10n.cancel,
            onPressed: _isCommitting ? null : () => Navigator.of(context).pop(null),
          ),
        ],
      ),
    );
  }

  Widget _buildSummaryStrip(BuildContext context, AppLocalizations l10n) {
    return Wrap(
      spacing: 8,
      runSpacing: 6,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        AppStatusBadge(
          label: l10n.cbePreviewRateBasisBadge,
          severity: AppSeverity.info,
          size: AppStatusBadgeSize.medium,
        ),
        AppStatusBadge(
          label: l10n.cbePreviewSummaryNew(_preview.insertCount),
          severity: AppSeverity.success,
          size: AppStatusBadgeSize.medium,
        ),
        AppStatusBadge(
          label: l10n.cbePreviewSummaryUpdate(_preview.updateCount),
          severity: AppSeverity.info,
          size: AppStatusBadgeSize.medium,
        ),
        if (_preview.conflictCount > 0)
          AppStatusBadge(
            label: l10n.cbePreviewSummaryConflict(_preview.conflictCount),
            severity: AppSeverity.warning,
            size: AppStatusBadgeSize.medium,
          ),
        AppStatusBadge(
          label: l10n.cbePreviewSummarySkip(_preview.skipCount),
          severity: AppSeverity.info,
          size: AppStatusBadgeSize.medium,
        ),
      ],
    );
  }

  Widget _buildErrorBanner(BuildContext context, AppLocalizations l10n) {
    final bg = AppTheme.severityBackgroundOf(context, AppSeverity.danger);
    final fg = AppTheme.severityForegroundOf(context, AppSeverity.danger);
    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(12, 10, 12, 10),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: fg.withValues(alpha: 0.45)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.error_outline, color: fg, size: 18),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  _errorMessage!,
                  style: TextStyle(color: fg, fontSize: 13, fontWeight: FontWeight.w600),
                ),
                if (_needsRefresh) ...[
                  const SizedBox(height: 4),
                  Text(
                    l10n.cbePreviewStaleConflictHint,
                    style: TextStyle(color: fg, fontSize: 12),
                  ),
                ],
              ],
            ),
          ),
          if (_needsRefresh) ...[
            const SizedBox(width: 8),
            AppButton(
              label: l10n.cbePreviewRefreshBtn,
              variant: AppButtonVariant.secondary,
              size: AppButtonSize.small,
              icon: Icons.refresh,
              isLoading: _isRefreshing,
              onPressed: _isRefreshing ? null : _handleRefreshPreview,
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildConflictBanner(
    BuildContext context,
    AppLocalizations l10n,
    List<String> conflictCodes,
  ) {
    final bg = AppTheme.severityBackgroundOf(context, AppSeverity.warning);
    final fg = AppTheme.severityForegroundOf(context, AppSeverity.warning);
    final codesLabel = conflictCodes.join(', ');
    return Container(
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: fg.withValues(alpha: 0.5)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsetsDirectional.fromSTEB(12, 10, 12, 2),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(Icons.warning_amber_rounded, color: fg, size: 18),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    l10n.cbePreviewManualConflictWarning(
                      conflictCodes.length,
                      codesLabel,
                    ),
                    style: TextStyle(
                      color: fg,
                      fontSize: 12.5,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),
          ),
          Material(
            type: MaterialType.transparency,
            child: CheckboxListTile(
              value: _confirmOverwriteManual,
              onChanged: _isCommitting || _isRefreshing
                  ? null
                  : (v) => setState(() => _confirmOverwriteManual = v ?? false),
              dense: true,
              controlAffinity: ListTileControlAffinity.leading,
              contentPadding: const EdgeInsetsDirectional.fromSTEB(8, 0, 12, 4),
              activeColor: AppTheme.orange,
              title: Text(
                l10n.cbePreviewConfirmOverwriteCheckbox,
                style: TextStyle(
                  color: fg,
                  fontSize: 12.5,
                  fontWeight: FontWeight.bold,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildInfoBanner(BuildContext context, String message) {
    final bg = AppTheme.severityBackgroundOf(context, AppSeverity.info);
    final fg = AppTheme.severityForegroundOf(context, AppSeverity.info);
    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(12, 8, 12, 8),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: fg.withValues(alpha: 0.35)),
      ),
      child: Row(
        children: [
          Icon(Icons.info_outline, color: fg, size: 18),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              message,
              style: TextStyle(color: fg, fontSize: 12.5, fontWeight: FontWeight.w500),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildPreviewTable(
    BuildContext context,
    AppLocalizations l10n,
    bool isDark,
  ) {
    if (_preview.preview.isEmpty) {
      return AppEmptyState(
        message: l10n.cbePreviewEmptyRows,
        icon: Icons.table_rows_outlined,
      );
    }

    final headerBg = isDark
        ? AppTheme.darkElevatedSurface
        : AppTheme.charcoal.withValues(alpha: 0.06);
    final borderColor = isDark ? AppTheme.darkBorder : AppTheme.border;

    return Container(
      decoration: BoxDecoration(
        border: Border.all(color: borderColor),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
      ),
      clipBehavior: Clip.antiAlias,
      child: Scrollbar(
        thumbVisibility: true,
        child: SingleChildScrollView(
          scrollDirection: Axis.vertical,
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: DataTable(
              headingRowColor: WidgetStatePropertyAll(headerBg),
              headingRowHeight: 40,
              dataRowMinHeight: 44,
              dataRowMaxHeight: 58,
              columnSpacing: 20,
              horizontalMargin: 14,
              columns: [
                DataColumn(label: Text(l10n.cbePreviewColCurrency, style: _headerStyle)),
                DataColumn(label: Text(l10n.cbePreviewColEffectiveDate, style: _headerStyle)),
                DataColumn(label: Text(l10n.cbePreviewColOldRate, style: _headerStyle), numeric: true),
                DataColumn(label: Text(l10n.cbePreviewColNewRate, style: _headerStyle), numeric: true),
                DataColumn(label: Text(l10n.cbePreviewColStatus, style: _headerStyle)),
              ],
              rows: _preview.preview.map((item) => _buildRow(context, l10n, item)).toList(),
            ),
          ),
        ),
      ),
    );
  }

  static const TextStyle _headerStyle = TextStyle(
    fontSize: 12.5,
    fontWeight: FontWeight.bold,
  );

  DataRow _buildRow(
    BuildContext context,
    AppLocalizations l10n,
    CbePreviewRateItem item,
  ) {
    final secondaryColor = AppTheme.isDark(context)
        ? AppTheme.darkTextSecondary
        : AppTheme.textSecondaryLight;
    final (badgeLabel, badgeSeverity) = _resolveActionBadge(l10n, item);
    final rowTint = item.isConflict
        ? AppTheme.severityBackgroundOf(context, AppSeverity.warning)
            .withValues(alpha: 0.45)
        : null;

    return DataRow(
      color: rowTint != null ? WidgetStatePropertyAll(rowTint) : null,
      cells: [
        DataCell(
          Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                item.currencyCode,
                style: const TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: 13,
                  color: AppTheme.cobalt,
                ),
              ),
              if (item.currencyName.isNotEmpty)
                Text(
                  item.currencyName,
                  style: TextStyle(
                    fontSize: 11.5,
                    color: secondaryColor,
                  ),
                ),
            ],
          ),
        ),
        DataCell(
          Text(
            item.effectiveDate,
            style: const TextStyle(fontSize: 12.5),
          ),
        ),
        DataCell(
          Text(
            formatCbeRate(item.oldCommercialRate),
            style: TextStyle(
              fontSize: 12.5,
              color: item.oldCommercialRate == null ? secondaryColor : null,
            ),
          ),
        ),
        DataCell(
          Text(
            formatCbeRate(item.newCommercialRate),
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.bold,
            ),
          ),
        ),
        DataCell(
          Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              AppStatusBadge(
                label: badgeLabel,
                severity: badgeSeverity,
                size: AppStatusBadgeSize.small,
              ),
              if (item.existingCreatedBy != null &&
                  item.existingCreatedBy!.trim().isNotEmpty)
                Padding(
                  padding: const EdgeInsetsDirectional.only(top: 2),
                  child: Text(
                    l10n.cbePreviewExistingSourcePrefix(item.existingCreatedBy!),
                    style: TextStyle(
                      fontSize: 11,
                      color: secondaryColor,
                    ),
                  ),
                ),
            ],
          ),
        ),
      ],
    );
  }

  (String, AppSeverity) _resolveActionBadge(
    AppLocalizations l10n,
    CbePreviewRateItem item,
  ) {
    switch (item.action) {
      case 'insert':
        return (l10n.cbePreviewActionInsert, AppSeverity.success);
      case 'update':
        return (l10n.cbePreviewActionUpdate, AppSeverity.info);
      case 'conflict':
        return (l10n.cbePreviewActionConflict, AppSeverity.warning);
      case 'error':
        return (l10n.cbePreviewActionError, AppSeverity.danger);
      case 'skip':
        return item.isUnchangedSkip
            ? (l10n.cbePreviewActionSkip, AppSeverity.info)
            : (l10n.cbePreviewActionSkippedInactive, AppSeverity.info);
      default:
        return (item.action, AppSeverity.info);
    }
  }

  Widget _buildFooter(BuildContext context, AppLocalizations l10n) {
    return Padding(
      padding: const EdgeInsetsDirectional.fromSTEB(16, 10, 16, 12),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.end,
        children: [
          AppButton(
            label: l10n.cbePreviewRefreshBtn,
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.small,
            icon: Icons.refresh,
            isLoading: _isRefreshing,
            onPressed: (_isCommitting || _isRefreshing) ? null : _handleRefreshPreview,
          ),
          const Spacer(),
          AppButton(
            label: l10n.cancel,
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.small,
            onPressed: _isCommitting ? null : () => Navigator.of(context).pop(null),
          ),
          const SizedBox(width: 8),
          AppButton(
            label: l10n.cbePreviewApplyBtn,
            variant: _hasConflicts
                ? AppButtonVariant.danger
                : AppButtonVariant.primary,
            size: AppButtonSize.small,
            icon: Icons.check_circle_outline,
            isLoading: _isCommitting,
            onPressed: _canCommit ? _handleCommit : null,
          ),
        ],
      ),
    );
  }
}
