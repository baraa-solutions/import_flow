import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/enterprise_data_table/enterprise_data_table.dart';
import '../models/master_item_model.dart';
import 'master_items_table_columns.dart';

/// Master Items Enterprise Data Table Wrapper
/// Decomposed component encapsulating the data table and styling.
class MasterItemsDataTable extends StatelessWidget {
  final List<MasterItemModel> items;
  final bool canEdit;
  final void Function(MasterItemModel item)? onDeleteItem;

  const MasterItemsDataTable({
    super.key,
    required this.items,
    this.canEdit = true,
    this.onDeleteItem,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isArabic = Directionality.of(context) == TextDirection.rtl;

    return Container(
      decoration: BoxDecoration(
        color: AppTheme.surfaceOf(context),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(8),
        child: EnterpriseDataTable<MasterItemModel>(
          storageKey: 'master_items_enterprise_table',
          data: items,
          columns: MasterItemsTableHelper.buildColumns(
            context: context,
            canEdit: canEdit,
            onDelete: onDeleteItem,
          ),
          isLoading: false,
          emptyMessage: l.masterItemNoResults,
          emptyIcon: Icons.inventory_2_outlined,
          enableExport: true,
          exportFileName: isArabic ? 'Master_Items_Catalog.csv' : 'Master_Items_Catalog_EN.csv',
        ),
      ),
    );
  }
}
