import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/cbe_sync_models.dart';

/// Scrollable RTL-friendly preview table displaying per-currency CBE rate diffs
/// with full decimal precision and explicit LTR wrapping for ASCII values.
class CbePreviewRatesTable extends StatelessWidget {
  final List<CbePreviewRateItem> rows;

  const CbePreviewRatesTable({
    super.key,
    required this.rows,
  });

  static const TextStyle _headerStyle = TextStyle(
    fontSize: 12.5,
    fontWeight: FontWeight.bold,
  );

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    if (rows.isEmpty) {
      return AppEmptyState(
        message: l10n.cbePreviewEmptyRows,
        icon: Icons.table_rows_outlined,
      );
    }

    final isDark = AppTheme.isDark(context);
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
              dataRowMinHeight: 48,
              dataRowMaxHeight: double.infinity,
              columnSpacing: 20,
              horizontalMargin: 14,
              columns: [
                DataColumn(
                  label: Text(l10n.cbePreviewColCurrency, style: _headerStyle),
                ),
                DataColumn(
                  label: Text(
                    l10n.cbePreviewColEffectiveDate,
                    style: _headerStyle,
                  ),
                ),
                DataColumn(
                  label: Text(l10n.cbePreviewColOldRate, style: _headerStyle),
                  numeric: true,
                ),
                DataColumn(
                  label: Text(l10n.cbePreviewColNewRate, style: _headerStyle),
                  numeric: true,
                ),
                DataColumn(
                  label: Text(l10n.cbePreviewColStatus, style: _headerStyle),
                ),
              ],
              rows: rows.map((item) => _buildRow(context, l10n, item)).toList(),
            ),
          ),
        ),
      ),
    );
  }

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
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Directionality(
                  textDirection: TextDirection.ltr,
                  child: Text(
                    item.currencyCode,
                    style: const TextStyle(
                      fontWeight: FontWeight.bold,
                      fontSize: 13,
                      color: AppTheme.cobalt,
                    ),
                  ),
                ),
                if (item.currencyName.isNotEmpty)
                  Text(
                    item.currencyName,
                    style: TextStyle(fontSize: 11.5, color: secondaryColor),
                  ),
              ],
            ),
          ),
        ),
        DataCell(
          Directionality(
            textDirection: TextDirection.ltr,
            child: Text(
              item.effectiveDate,
              style: const TextStyle(fontSize: 12.5),
            ),
          ),
        ),
        DataCell(
          Directionality(
            textDirection: TextDirection.ltr,
            child: Text(
              formatCbeRate(item.oldCommercialRate),
              style: TextStyle(
                fontSize: 12.5,
                color: item.oldCommercialRate == null ? secondaryColor : null,
              ),
            ),
          ),
        ),
        DataCell(
          Directionality(
            textDirection: TextDirection.ltr,
            child: Text(
              formatCbeRate(item.newCommercialRate),
              style: const TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.bold,
              ),
            ),
          ),
        ),
        DataCell(
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Column(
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
                    child: Directionality(
                      textDirection: TextDirection.ltr,
                      child: Text(
                        l10n.cbePreviewExistingSourcePrefix(
                          item.existingCreatedBy!,
                        ),
                        style: TextStyle(
                          fontSize: 11,
                          color: secondaryColor,
                        ),
                      ),
                    ),
                  ),
              ],
            ),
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
}
