import 'package:flutter/material.dart';

import '../../../core/helpers/table_copy_helper.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/services/table_export_service.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/app_status_badge.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/enterprise_data_table/enterprise_data_table.dart';
import '../../../core/widgets/row_actions_pill.dart';
import '../models/master_item_model.dart';
import 'item_supplier_mapping_dialog.dart';
import 'master_item_form_dialog.dart';
import 'master_items_filter_bar.dart';

/// Helper for MasterItems table columns and Excel export logic.
/// Enforces the 350-line ceiling on MasterItemsScreen table helpers.
class MasterItemsTableHelper {
  static String _cleanUom(String raw) {
    final stripped = raw.replaceAll(RegExp(r'\s*\([^)]*\)'), '').trim();
    return stripped.isNotEmpty ? stripped : raw.replaceAll(RegExp(r'[()]'), '').trim();
  }

  static String _formatUomPkg(String uom, String pkg) {
    final cleanUom = _cleanUom(uom);
    final cleanPkg = _cleanUom(pkg);
    if (cleanPkg.isEmpty || cleanPkg == cleanUom) {
      return cleanUom;
    }
    return '$cleanUom / $cleanPkg';
  }

  /// Builds localized export headers for Master Items tabular export.
  static List<String> buildExportHeaders({required bool isArabic}) {
    return isArabic
        ? [
            'كود الصنف',
            'الوصف العربي',
            'الوصف الإنجليزي',
            'الفئة',
            'بند التعريفة الجمركية',
            'نسبة الجمارك %',
            'ضريبة القيمة المضافة %',
            'وحدة القياس',
            'نوع التعبئة',
            'الحجم بالمتر المكعب',
            'الوزن القائم بالكجم',
            'الوزن الصافي بالكجم',
            'الحالة',
          ]
        : [
            'Item Code',
            'Arabic Description',
            'English Description',
            'Category',
            'Tariff HS Code',
            'Duty Rate %',
            'VAT Rate %',
            'UOM',
            'Package Type',
            'Volume (CBM)',
            'Gross Weight (KG)',
            'Net Weight (KG)',
            'Status',
          ];
  }

  /// Maps MasterItemModel list into export-safe tabular rows.
  static List<List<dynamic>> buildExportRows(
    List<MasterItemModel> items, {
    required bool isArabic,
  }) {
    return items.map((i) {
      return [
        i.itemCode,
        i.descriptionAr,
        i.descriptionEn ?? '',
        i.productCategory ?? '',
        i.hsCode ?? '',
        i.lastCustomsDutyPct?.toString() ?? '',
        i.lastVatPct?.toString() ?? '',
        _cleanUom(i.defaultUom),
        _cleanUom(i.defaultPkgType),
        i.cbmPerUnit.toString(),
        i.grossWeightKg.toString(),
        i.netWeightKg.toString(),
        i.isActive ? (isArabic ? 'نشط' : 'Active') : (isArabic ? 'معطل' : 'Inactive'),
      ];
    }).toList();
  }

  static Future<void> copyToClipboard(
    BuildContext context,
    List<MasterItemModel> items,
  ) async {
    if (items.isEmpty) {
      AppTheme.snackBar(
        context,
        context.l10n.masterItemsExportNoItems,
        severity: AppSeverity.warning,
      );
      return;
    }
    final isArabic = Directionality.of(context) == TextDirection.rtl;
    final headers = buildExportHeaders(isArabic: isArabic);
    final rows = buildExportRows(items, isArabic: isArabic);
    await TableCopyHelper.copyTable(
      context,
      headers,
      rows,
      customMessage: isArabic
          ? 'تم نسخ بيانات كتالوج الأصناف بنجاح'
          : 'Master items table copied to clipboard',
    );
  }

  static Future<void> exportToExcel(
    BuildContext context,
    List<MasterItemModel> items,
  ) async {
    if (items.isEmpty) {
      AppTheme.snackBar(
        context,
        context.l10n.masterItemsExportNoItems,
        severity: AppSeverity.warning,
      );
      return;
    }

    final isArabic = Directionality.of(context) == TextDirection.rtl;
    final headers = buildExportHeaders(isArabic: isArabic);
    final rows = buildExportRows(items, isArabic: isArabic);

    try {
      await TableExportService.exportTableToExcel(
        context: context,
        headers: headers,
        rows: rows,
        stageName: 'Master_Data_Items_Catalog',
        importFileNameOrCode: isArabic ? 'Master_Items_Catalog' : 'Master_Items_Catalog_EN',
      );
    } catch (e) {
      if (context.mounted) {
        AppTheme.snackBar(
          context,
          'فشل تصدير ملف الإكسل: $e',
          severity: AppSeverity.danger,
        );
      }
    }
  }

  static List<EnterpriseColumn<MasterItemModel>> buildColumns({
    required BuildContext context,
    bool canEdit = true,
    void Function(MasterItemModel item)? onDelete,
  }) {
    return [
      EnterpriseColumn<MasterItemModel>(
        id: 'item_code',
        title: context.l10n.masterItemsColCode,
        width: 160,
        isNumeric: true,
        searchValue: (item) => item.itemCode,
        exportValue: (item) => item.itemCode,
        sortComparator: (a, b) => a.itemCode.compareTo(b.itemCode),
        cellBuilder: (context, item, index) {
          return Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                padding: const EdgeInsets.all(5),
                decoration: BoxDecoration(
                  color: AppTheme.cobalt.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(6),
                ),
                child: const Icon(
                  Icons.inventory_2_outlined,
                  size: 14,
                  color: AppTheme.cobalt,
                ),
              ),
              const SizedBox(width: 8),
              Flexible(
                child: Text(
                  item.itemCode,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: 12.5,
                    fontFamily: 'monospace',
                    color: AppTheme.cobalt,
                  ),
                ),
              ),
            ],
          );
        },
      ),
      EnterpriseColumn<MasterItemModel>(
        id: 'description',
        title: context.l10n.masterItemsColDesc,
        flex: 3,
        searchValue: (item) => '${item.descriptionAr} ${item.descriptionEn ?? ''}',
        exportValue: (item) => item.descriptionAr,
        sortComparator: (a, b) => a.descriptionAr.compareTo(b.descriptionAr),
        cellBuilder: (context, item, index) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Text(
                item.descriptionAr,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
              ),
              if (item.descriptionEn != null && item.descriptionEn!.isNotEmpty)
                Text(
                  item.descriptionEn!,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context)),
                ),
            ],
          );
        },
      ),
      EnterpriseColumn<MasterItemModel>(
        id: 'category',
        title: context.l10n.masterItemsColCategory,
        width: 130,
        searchValue: (item) => item.productCategory ?? '',
        exportValue: (item) => item.productCategory ?? '',
        sortComparator: (a, b) => (a.productCategory ?? '').compareTo(b.productCategory ?? ''),
        cellBuilder: (context, item, index) {
          if (item.productCategory == null || item.productCategory!.isEmpty) {
            return Text('—', style: TextStyle(color: AppTheme.textSecondaryOf(context)));
          }
          return Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
            decoration: BoxDecoration(
              color: AppTheme.charcoal.withValues(alpha: 0.08),
              borderRadius: BorderRadius.circular(6),
            ),
            child: Text(
              getCategoryLabelAr(item.productCategory!),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600),
            ),
          );
        },
      ),
      EnterpriseColumn<MasterItemModel>(
        id: 'tariff',
        title: context.l10n.masterItemsColTariff,
        width: 180,
        searchValue: (item) => item.hsCode ?? '',
        exportValue: (item) => item.hsCode != null
            ? (item.lastCustomsDutyPct != null ? '${item.hsCode} | ${item.lastCustomsDutyPct}%' : item.hsCode!)
            : '',
        cellBuilder: (context, item, index) {
          if (item.hsCode == null || item.hsCode!.isEmpty) {
            return Text('غير محدد', style: TextStyle(color: AppTheme.textSecondaryOf(context), fontSize: 12));
          }
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Text(
                item.hsCode!,
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12, fontFamily: 'monospace'),
              ),
              if (item.lastCustomsDutyPct != null || item.lastVatPct != null)
                Text(
                  'جمارك: ${item.lastCustomsDutyPct ?? 0}% | ق.م: ${item.lastVatPct ?? 0}%',
                  style: const TextStyle(fontSize: 10.5, color: AppTheme.cobalt, fontWeight: FontWeight.w600),
                ),
            ],
          );
        },
      ),
      EnterpriseColumn<MasterItemModel>(
        id: 'uom_pkg',
        title: context.l10n.masterItemsColUomPkg,
        width: 130,
        exportValue: (item) => _formatUomPkg(item.defaultUom, item.defaultPkgType),
        cellBuilder: (context, item, index) {
          return Text(
            _formatUomPkg(item.defaultUom, item.defaultPkgType),
            style: const TextStyle(fontSize: 12),
          );
        },
      ),
      EnterpriseColumn<MasterItemModel>(
        id: 'specs',
        title: context.l10n.masterItemsColSpecs,
        width: 140,
        isNumeric: true,
        exportValue: (item) => '${item.cbmPerUnit} CBM, ${item.grossWeightKg} KG',
        cellBuilder: (context, item, index) {
          final isAr = Directionality.of(context) == TextDirection.rtl;
          return Text(
            isAr
                ? '${item.cbmPerUnit} م³ | ${item.grossWeightKg} كجم'
                : '${item.cbmPerUnit} CBM | ${item.grossWeightKg} KG',
            style: const TextStyle(fontSize: 11.5),
          );
        },
      ),
      EnterpriseColumn<MasterItemModel>(
        id: 'suppliers',
        title: context.l10n.masterItemsColSuppliers,
        width: 130,
        cellBuilder: (context, item, index) {
          return AppButton(
            label: 'الموردين',
            icon: Icons.link_rounded,
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.small,
            onPressed: () => ItemSupplierMappingDialog.show(context, item: item),
          );
        },
      ),
      EnterpriseColumn<MasterItemModel>(
        id: 'status',
        title: context.l10n.masterItemsColStatus,
        width: 100,
        exportValue: (item) => item.isActive ? 'نشط' : 'معطل',
        sortComparator: (a, b) => a.isActive == b.isActive ? 0 : (a.isActive ? -1 : 1),
        cellBuilder: (context, item, index) {
          return AppStatusBadge.fromStatus(
            status: item.isActive ? 'ACTIVE' : 'INACTIVE',
            label: item.isActive ? 'نشط' : 'معطل',
            size: AppStatusBadgeSize.small,
          );
        },
      ),
      EnterpriseColumn<MasterItemModel>(
        id: 'actions',
        title: context.l10n.masterItemsColActions,
        width: 100,
        isLocked: true,
        cellBuilder: (context, item, index) {
          return RowActionsPill(
            onEdit: canEdit ? () => MasterItemFormDialog.show(context, itemToEdit: item) : null,
            onDelete: onDelete != null ? () => onDelete(item) : null,
            editTooltip: 'تعديل بيانات الصنف',
            deleteTooltip: 'تعطيل الصنف من الكتالوج',
          );
        },
      ),
    ];
  }
}
