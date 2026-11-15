import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../models/import_documentation_model.dart';
import '../providers/import_documentation_provider.dart';
import 'acid_expiry_metric_cards.dart';
import 'acid_expiry_table.dart';

/// ACID Expiry Tracker Strip & Lifecycle Monitoring Component
///
/// Features:
/// - Egyptian Customs BP-014 / Rule ACID-001 (14-day expiry warning threshold).
/// - Rule ACID-002 (automatic release suppression when `is_customs_released == true`).
/// - Rule ACID-004: All tables wrapped in [SelectionArea], sanitized copying via [CopyHelper.copy]
///   to strip Bidi Unicode isolates, and pure single-locale representation.
class AcidExpiryTrackerStrip extends ConsumerStatefulWidget {
  final void Function(AcidTrackerItemModel item)? onCloneTrackerItem;
  final VoidCallback? onRefresh;
  final bool isStripOnly;

  const AcidExpiryTrackerStrip({
    super.key,
    this.onCloneTrackerItem,
    this.onRefresh,
    this.isStripOnly = false,
  });

  @override
  ConsumerState<AcidExpiryTrackerStrip> createState() => _AcidExpiryTrackerStripState();
}

class _AcidExpiryTrackerStripState extends ConsumerState<AcidExpiryTrackerStrip> {
  String _searchQuery = '';

  @override
  Widget build(BuildContext context) {
    final trackerSummary = ref.watch(acidTrackerProvider).valueOrNull;
    final trackerItems = trackerSummary?.items ?? [];
    final importFiles = ref.watch(importFilesProvider).valueOrNull ?? [];
    final isDark = Theme.of(context).brightness == Brightness.dark;

    // Filter items based on search query
    final filtered = trackerItems.where((t) {
      if (_searchQuery.isEmpty) return true;
      final q = _searchQuery.toLowerCase();
      return t.acidNumber.toLowerCase().contains(q) ||
          (t.importFileCode != null && t.importFileCode!.toLowerCase().contains(q)) ||
          t.supplierName.toLowerCase().contains(q);
    }).toList();

    // Critical 14-day warning items (Suppressed if customs released per Rule ACID-002)
    final criticalAlertItems = trackerItems.where((t) {
      if (t.isCustomsReleased) return false;
      return t.status == 'Expired' || t.daysRemaining <= 14;
    }).toList();

    return SelectionArea(
      child: LayoutBuilder(
        builder: (context, constraints) {
          final isMobile = constraints.maxWidth < 768;

          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              // 14-Day Expiry Warning Banner (Rule ACID-001 & ACID-002)
              if (criticalAlertItems.isNotEmpty)
                _build14DayWarningBanner(context, criticalAlertItems.length, isDark),

              // KPI Metric Cards Row/Grid
              AcidExpiryMetricCards(
                trackerSummary: trackerSummary,
                trackerItems: trackerItems,
                isMobile: isMobile,
                isDark: isDark,
              ),

              if (!widget.isStripOnly) ...[
                const SizedBox(height: 18),
                // Search Bar & Export Actions Toolbar
                _buildSearchAndActions(context, filtered, importFiles, isMobile, isDark),
                const SizedBox(height: 16),
                // Tracker Table / Empty State
                AcidExpiryTable(
                  filtered: filtered,
                  importFiles: importFiles,
                  constraints: constraints,
                  isMobile: isMobile,
                  isDark: isDark,
                  onCloneTrackerItem: widget.onCloneTrackerItem,
                ),
              ],
            ],
          );
        },
      ),
    );
  }

  /// 14-day expiry critical warning banner
  Widget _build14DayWarningBanner(BuildContext context, int alertCount, bool isDark) {
    final l = context.l10n;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      margin: const EdgeInsets.only(bottom: 16),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.orangeLight : AppTheme.warningBackground,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: isDark ? AppTheme.wcagOrange : AppTheme.orange,
          width: 1.5,
        ),
      ),
      child: Row(
        children: [
          const Icon(Icons.warning_amber_rounded, color: AppTheme.orange, size: 28),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${l.expiringSoonAcidsCard} ($alertCount)',
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: 13.5,
                    color: isDark ? AppTheme.wcagOrange : AppTheme.warningForeground,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  l.acidInfoBanner,
                  style: TextStyle(
                    fontSize: 12,
                    color: isDark ? AppTheme.darkTextSecondary : AppTheme.textPrimary,
                  ),
                ),
              ],
            ),
          ),
          if (widget.onRefresh != null)
            IconButton(
              icon: const Icon(Icons.refresh, size: 20),
              color: isDark ? AppTheme.wcagOrange : AppTheme.charcoal,
              tooltip: l.refresh,
              onPressed: widget.onRefresh,
            ),
        ],
      ),
    );
  }

  /// Search & Actions toolbar
  Widget _buildSearchAndActions(
    BuildContext context,
    List<AcidTrackerItemModel> filtered,
    List<dynamic> importFiles,
    bool isMobile,
    bool isDark,
  ) {
    final l = context.l10n;

    final searchField = TextField(
      key: const Key('acidExpiryTrackerSearchField'),
      style: TextStyle(color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
      decoration: InputDecoration(
        hintText: l.searchExpiryTrackerHint,
        hintStyle: TextStyle(color: isDark ? AppTheme.darkTextSecondary : AppTheme.textMuted),
        prefixIcon: Icon(Icons.search, color: isDark ? AppTheme.darkTextSecondary : AppTheme.textMuted),
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
        filled: true,
        fillColor: isDark ? AppTheme.darkSurface : AppTheme.surface,
        contentPadding: const EdgeInsets.symmetric(vertical: 10, horizontal: 14),
      ),
      onChanged: (val) => setState(() => _searchQuery = val),
    );

    final actionButtons = [
      AppButton(
        key: const Key('acidExpiryCopyBtn'),
        label: l.copyTable,
        onPressed: () => AcidExpiryTable.copyAcidExpiryAsTsv(context, filtered, importFiles),
        variant: AppButtonVariant.secondary,
        size: AppButtonSize.small,
        icon: Icons.copy,
      ),
      AppButton(
        key: const Key('acidExpiryExcelBtn'),
        label: l.exportExcel,
        onPressed: () => AcidExpiryTable.exportAcidExpiryToExcel(context, filtered, importFiles),
        variant: AppButtonVariant.secondary,
        size: AppButtonSize.small,
        icon: Icons.table_chart,
      ),
      AppButton(
        key: const Key('acidExpiryPdfBtn'),
        label: l.exportPdf,
        onPressed: () => AcidExpiryTable.exportAcidExpiryToPdf(context, filtered, importFiles),
        variant: AppButtonVariant.secondary,
        size: AppButtonSize.small,
        icon: Icons.picture_as_pdf,
      ),
    ];

    if (isMobile) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          searchField,
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: actionButtons,
          ),
        ],
      );
    }

    return Row(
      children: [
        Expanded(child: searchField),
        const SizedBox(width: 8),
        ...actionButtons.map((btn) => Padding(
              padding: const EdgeInsetsDirectional.only(start: 8),
              child: btn,
            )),
      ],
    );
  }
}
