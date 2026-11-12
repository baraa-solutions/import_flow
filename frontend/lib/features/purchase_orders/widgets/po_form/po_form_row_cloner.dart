import '../../models/purchase_order_model.dart';
import '../../../../core/widgets/table_row_clone_helper.dart';

/// Helper to clone PO Line Items and Packing List rows with standardized copy suffixes.
class PoFormRowCloner {
  static POLineItemModel cloneLineItem(POLineItemModel original) {
    const copySuffix = TableRowCloneHelper.copySuffix;
    return original.copyWith(
      clearId: true,
      itemCode: original.itemCode != null && original.itemCode!.trim().isNotEmpty
          ? '${original.itemCode}${TableRowCloneHelper.copyCodeSuffix}'
          : null,
      mainDescription: original.mainDescription != null && original.mainDescription!.trim().isNotEmpty
          ? '${original.mainDescription}$copySuffix'
          : null,
      descriptionAr: '${original.descriptionAr}$copySuffix',
      descriptionEn: original.descriptionEn != null ? '${original.descriptionEn}$copySuffix' : null,
    );
  }

  static PackingListItemModel clonePackingItem(PackingListItemModel original) {
    const copySuffix = TableRowCloneHelper.copySuffix;
    return original.copyWith(
      clearId: true,
      itemCode: '${original.itemCode}${TableRowCloneHelper.copyCodeSuffix}',
      mainDescription: original.mainDescription != null && original.mainDescription!.trim().isNotEmpty
          ? '${original.mainDescription}$copySuffix'
          : null,
      description: original.description != null && original.description!.trim().isNotEmpty
          ? '${original.description}$copySuffix'
          : null,
    );
  }
}
