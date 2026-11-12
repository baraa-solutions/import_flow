import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../models/cbm_calculator_model.dart';
import 'rows/cbm_row_computed_badge_cell.dart';
import 'rows/cbm_row_dimension_inputs_cell.dart';
import 'rows/cbm_row_type_selector_cell.dart';

/// Single interactive row in CbmItemsTable orchestrating modular cells.
class CbmTableItemRow extends StatelessWidget {
  final int index;
  final int? activeSessionId;
  final CBMItemModel item;
  final String shipmentMode;
  final int totalItemsCount;
  final void Function(CBMItemModel updatedItem) onItemUpdated;
  final VoidCallback onClone;
  final VoidCallback onDelete;

  const CbmTableItemRow({
    super.key,
    required this.index,
    required this.activeSessionId,
    required this.item,
    required this.shipmentMode,
    required this.totalItemsCount,
    required this.onItemUpdated,
    required this.onClone,
    required this.onDelete,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return SelectionArea(
      child: Row(
        key: ValueKey('row_${index}_${activeSessionId}_${item.itemId}'),
        children: [
          Container(
            padding: const EdgeInsetsDirectional.all(8),
            decoration: BoxDecoration(
              color: AppTheme.cobalt.withValues(alpha: 0.1),
              borderRadius: BorderRadius.circular(6),
            ),
            child: Text(
              '#${index + 1}',
              style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt),
            ),
          ),
          const SizedBox(width: 8),
          CbmRowTypeSelectorCell(
            index: index,
            activeSessionId: activeSessionId,
            item: item,
            onItemUpdated: onItemUpdated,
          ),
          const SizedBox(width: 8),
          CbmRowDimensionInputsCell(
            index: index,
            activeSessionId: activeSessionId,
            item: item,
            shipmentMode: shipmentMode,
            onItemUpdated: onItemUpdated,
          ),
          const SizedBox(width: 14),
          CbmRowComputedBadgeCell(
            item: item,
            shipmentMode: shipmentMode,
          ),
          IconButton(
            icon: const Icon(Icons.copy_rounded, color: AppTheme.cobalt),
            tooltip: l.cloneQuickItemTooltip,
            onPressed: onClone,
          ),
          if (totalItemsCount > 1)
            IconButton(
              icon: const Icon(Icons.delete_outline, color: AppTheme.crimson),
              tooltip: l.deleteRowTooltip,
              onPressed: onDelete,
            ),
        ],
      ),
    );
  }
}
