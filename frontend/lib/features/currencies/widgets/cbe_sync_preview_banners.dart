import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/cbe_sync_models.dart';

/// Compact summary chips showing action counts for a CBE preview payload.
class CbePreviewSummaryStrip extends StatelessWidget {
  final CbeSyncResult preview;

  const CbePreviewSummaryStrip({
    super.key,
    required this.preview,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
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
          label: l10n.cbePreviewSummaryNew(preview.insertCount),
          severity: AppSeverity.success,
          size: AppStatusBadgeSize.medium,
        ),
        AppStatusBadge(
          label: l10n.cbePreviewSummaryUpdate(preview.updateCount),
          severity: AppSeverity.info,
          size: AppStatusBadgeSize.medium,
        ),
        if (preview.conflictCount > 0)
          AppStatusBadge(
            label: l10n.cbePreviewSummaryConflict(preview.conflictCount),
            severity: AppSeverity.warning,
            size: AppStatusBadgeSize.medium,
          ),
        AppStatusBadge(
          label: l10n.cbePreviewSummarySkip(preview.skipCount),
          severity: AppSeverity.info,
          size: AppStatusBadgeSize.medium,
        ),
      ],
    );
  }
}

/// Error banner displayed when preview refresh or commit fails.
class CbePreviewErrorBanner extends StatelessWidget {
  final String message;
  final bool showStaleHint;

  const CbePreviewErrorBanner({
    super.key,
    required this.message,
    required this.showStaleHint,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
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
                  message,
                  style: TextStyle(
                    color: fg,
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                if (showStaleHint) ...[
                  const SizedBox(height: 4),
                  Text(
                    l10n.cbePreviewStaleConflictHint,
                    style: TextStyle(color: fg, fontSize: 12),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Warning banner requiring explicit unchecked-by-default confirmation before
/// overwriting manually entered exchange rates.
class CbePreviewConflictBanner extends StatelessWidget {
  final List<String> conflictCodes;
  final bool confirmed;
  final bool disabled;
  final ValueChanged<bool> onChanged;

  const CbePreviewConflictBanner({
    super.key,
    required this.conflictCodes,
    required this.confirmed,
    required this.disabled,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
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
              value: confirmed,
              onChanged: disabled ? null : (v) => onChanged(v ?? false),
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
}

/// Informational banner for non-blocking preview notices (e.g. no changes).
class CbePreviewInfoBanner extends StatelessWidget {
  final String message;

  const CbePreviewInfoBanner({
    super.key,
    required this.message,
  });

  @override
  Widget build(BuildContext context) {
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
              style: TextStyle(
                color: fg,
                fontSize: 12.5,
                fontWeight: FontWeight.w500,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
