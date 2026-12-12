import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/helpers/master_data_action_helper.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/action_toolbar.dart';
import '../models/master_item_model.dart';
import '../providers/master_items_provider.dart';
import 'master_items_filter_bar.dart';
import 'master_items_table_columns.dart';

/// Master Items Catalog Action Toolbar
/// Decomposed component providing search, category filtering, refresh, and export actions.
class MasterItemsToolbar extends ConsumerWidget {
  final TextEditingController searchController;
  final List<MasterItemModel> items;

  const MasterItemsToolbar({
    super.key,
    required this.searchController,
    required this.items,
  });

  List<PopupMenuEntry<String>> _buildMoreActionItems(BuildContext context) {
    final l = context.l10n;
    final isArabic = Directionality.of(context) == TextDirection.rtl;
    return [
      PopupMenuItem(
        value: 'export_csv',
        child: Row(
          children: [
            const Icon(Icons.description_outlined, color: AppTheme.cobalt, size: 16),
            const SizedBox(width: 8),
            Text(isArabic ? 'تصدير ملف (CSV)' : 'Export CSV', style: const TextStyle(fontSize: 12.5)),
          ],
        ),
      ),
      PopupMenuItem(
        value: 'export_excel',
        child: Row(
          children: [
            const Icon(Icons.table_view_rounded, color: AppTheme.wcagEmerald, size: 16),
            const SizedBox(width: 8),
            Text(l.exportExcel, style: const TextStyle(fontSize: 12.5)),
          ],
        ),
      ),
      PopupMenuItem(
        value: 'export_pdf',
        child: Row(
          children: [
            const Icon(Icons.picture_as_pdf_outlined, color: AppTheme.crimson, size: 16),
            const SizedBox(width: 8),
            Text(l.exportPdf, style: const TextStyle(fontSize: 12.5)),
          ],
        ),
      ),
      if (items.isNotEmpty)
        PopupMenuItem(
          value: 'copy_tsv',
          child: Row(
            children: [
              const Icon(Icons.copy_rounded, color: AppTheme.cobalt, size: 16),
              const SizedBox(width: 8),
              Text(
                isArabic ? 'نسخ جدول البيانات' : 'Copy Table (TSV)',
                style: const TextStyle(fontSize: 12.5),
              ),
            ],
          ),
        ),
    ];
  }

  Future<void> _handleMoreAction(
    BuildContext context,
    WidgetRef ref,
    String actionValue,
  ) async {
    if (actionValue == 'copy_tsv') {
      await MasterItemsTableHelper.copyToClipboard(context, items);
      return;
    }
    await MasterDataActionHelper.handleStandardAction(
      context: context,
      ref: ref,
      actionValue: actionValue,
      moduleEndpoint: 'master-items',
      entityNameAr: 'كتالوج الأصناف',
      entityNameEn: 'Master Items Catalog',
      entityFilePrefix: 'Master_Items_Catalog',
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l = context.l10n;
    final isArabic = Directionality.of(context) == TextDirection.rtl;

    return ActionToolbar(
      moreActionItems: _buildMoreActionItems(context),
      onMoreActionSelected: (val) => _handleMoreAction(context, ref, val),
      searchController: searchController,
      searchHint: l.masterItemSearchHint,
      onSearchChanged: (val) {
        ref.read(masterItemsProvider.notifier).setSearchQuery(val);
      },
      filters: const [
        MasterItemsCategoryFilter(width: 170),
      ],
      quickDataActions: [
        IconButton(
          icon: Icon(Icons.refresh, size: density.buttonIconSize + 2),
          tooltip: isArabic ? 'تحديث فوري' : 'Live Refresh',
          padding: EdgeInsets.zero,
          constraints: BoxConstraints(
            minWidth: density.buttonHeight,
            minHeight: density.buttonHeight,
          ),
          onPressed: () => ref.read(masterItemsProvider.notifier).refresh(),
        ),
        IconButton(
          icon: Icon(
            Icons.table_chart,
            size: density.buttonIconSize + 2,
            color: AppTheme.emerald,
          ),
          tooltip: isArabic ? 'تصدير إكسل' : 'Export Excel',
          padding: EdgeInsets.zero,
          constraints: BoxConstraints(
            minWidth: density.buttonHeight,
            minHeight: density.buttonHeight,
          ),
          onPressed: () {
            MasterItemsTableHelper.exportToExcel(context, items);
          },
        ),
      ],
    );
  }
}
