import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/action_toolbar.dart';
import '../models/master_item_model.dart';
import '../providers/master_items_provider.dart';
import 'master_items_filter_bar.dart';
import 'master_items_table_columns.dart';

/// Master Items Catalog Action Toolbar
/// Decomposed component providing search, category filtering, refresh, and Excel export.
class MasterItemsToolbar extends ConsumerWidget {
  final TextEditingController searchController;
  final List<MasterItemModel> items;

  const MasterItemsToolbar({
    super.key,
    required this.searchController,
    required this.items,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l = context.l10n;
    final isArabic = Directionality.of(context) == TextDirection.rtl;

    return ActionToolbar(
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
