import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../import_companies/providers/import_companies_provider.dart';
import '../../../purchase_orders/models/purchase_order_model.dart';
import '../../../purchase_orders/providers/purchase_orders_provider.dart';
import '../../../suppliers/providers/suppliers_provider.dart';
import '../import_file_form_dialog.dart';

/// 🚢 Multi-PO Consistency Picker Widget for [ImportFileFormDialog].
///
/// Features:
/// - Filters purchase orders strictly by selected company and supplier.
/// - Excludes POs that are already fully allocated to other import files.
/// - Allows adding and removing multiple POs with visual badges showing PO, PI, and Amount.
/// - Auto-syncs composite `po_number` and `pi_number` display values.
/// - Auto-inherits company and supplier from the first selected PO when unset.
/// - Surfaced backend validation errors and filter-cleared warnings.
class ImportFilePoPicker extends ConsumerWidget {
  final ImportFileFormDialogState dialog;

  const ImportFilePoPicker({super.key, required this.dialog});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final isDark = Theme.of(context).brightness == Brightness.dark;

    final poState = ref.watch(purchaseOrdersProvider);
    final allPos = poState.purchaseOrders;
    final companies = ref.watch(importCompaniesProvider).valueOrNull ?? [];
    final suppliers = ref.watch(suppliersProvider).valueOrNull ?? [];

    // Filter eligible POs
    final currentFileId = dialog.widget.fileToEdit?.importFileId;
    final eligiblePos = allPos.where((po) {
      if (po.poId == null || !po.isActive) return false;

      // Filter by company if set
      if (dialog.selectedCompanyId != null && po.companyId != dialog.selectedCompanyId) {
        return false;
      }

      // Filter by supplier if set
      if (dialog.selectedSupplierId != null && po.supplierId != dialog.selectedSupplierId) {
        return false;
      }

      // Filter out fully allocated to other files
      final isLinkedToThisFile = (currentFileId != null && po.importFileId == currentFileId) ||
          dialog.selectedPoIds.contains(po.poId);

      if (!isLinkedToThisFile) {
        if (po.importFileId != null) return false;
        if (po.fulfillmentStatus.toUpperCase() == 'FULLY_SHIPPED') return false;
      }

      return true;
    }).toList();

    // Candidates not yet selected
    final availablePos = eligiblePos.where((po) => !dialog.selectedPoIds.contains(po.poId)).toList();

    // Currently selected PO models (preserving selection order)
    final selectedPoModels = dialog.selectedPoIds
        .map((id) => allPos.where((p) => p.poId == id).firstOrNull)
        .whereType<PurchaseOrderModel>()
        .toList();

    return SelectionArea(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // ── Backend Validation Error Banner ────────────────────────────
          if (dialog.poValidationError != null) ...[
            Container(
              margin: const EdgeInsetsDirectional.only(bottom: 12),
              padding: const EdgeInsetsDirectional.all(12),
              decoration: BoxDecoration(
                color: isDark ? const Color(0xFF3B1D1D) : const Color(0xFFFDEDED),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppTheme.crimson.withValues(alpha: 0.6)),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.error_outline_rounded, color: AppTheme.crimson, size: 20),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      dialog.poValidationError!,
                      style: const TextStyle(
                        color: AppTheme.crimson,
                        fontSize: 12.5,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.close_rounded, size: 16, color: AppTheme.crimson),
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(),
                    onPressed: () {
                      dialog.update(() {
                        dialog.poValidationError = null;
                      });
                    },
                  ),
                ],
              ),
            ),
          ],

          // ── Warning Banner for Auto-cleared POs ─────────────────────────
          if (dialog.poClearWarning != null) ...[
            Container(
              margin: const EdgeInsetsDirectional.only(bottom: 12),
              padding: const EdgeInsetsDirectional.all(12),
              decoration: BoxDecoration(
                color: isDark ? const Color(0xFF3D2E14) : const Color(0xFFFFF8E6),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppTheme.orange.withValues(alpha: 0.6)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.warning_amber_rounded, color: AppTheme.orange, size: 20),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      dialog.poClearWarning!,
                      style: const TextStyle(
                        color: AppTheme.orange,
                        fontSize: 12.5,
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.close_rounded, size: 16, color: AppTheme.orange),
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(),
                    onPressed: () {
                      dialog.update(() {
                        dialog.poClearWarning = null;
                      });
                    },
                  ),
                ],
              ),
            ),
          ],

          // ── PO Multi-Select Dropdown Picker ─────────────────────────────
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                flex: 3,
                child: SearchableDropdownField<int?>(
                  value: null,
                  labelText: isArabic
                      ? 'إضافة أمر شراء للشحنة (متعدد)'
                      : 'Add Purchase Order (Multi-select)',
                  searchHintText: isArabic
                      ? 'ابحث برقم أمر الشراء أو الفاتورة...'
                      : 'Search by PO number or PI...',
                  items: availablePos
                      .map((p) => SearchableDropdownItem<int?>(
                            value: p.poId,
                            label: '${p.poNumber} — PI: ${p.proformaInvoiceNumber?.isNotEmpty == true ? p.proformaInvoiceNumber : "—"}',
                            subtitle:
                                'FOB: \$${p.totalAmountFob.toStringAsFixed(2)} | ${isArabic ? "الحالة" : "Status"}: ${p.fulfillmentStatus}',
                            icon: Icons.receipt_long_rounded,
                          ))
                      .toList(),
                  onChanged: (poId) {
                    if (poId == null) return;
                    final po = allPos.firstWhere((p) => p.poId == poId);
                    dialog.update(() {
                      if (!dialog.selectedPoIds.contains(poId)) {
                        dialog.selectedPoIds.add(poId);
                      }

                      // Auto-inherit company if unset
                      if (dialog.selectedCompanyId == null) {
                        dialog.selectedCompanyId = po.companyId;
                        final comp = companies.where((c) => c.companyId == po.companyId).firstOrNull;
                        if (comp != null) {
                          dialog.companyName = comp.importerName;
                        }
                      }

                      // Auto-inherit supplier if unset
                      if (dialog.selectedSupplierId == null) {
                        dialog.selectedSupplierId = po.supplierId;
                        final sup = suppliers.where((s) => s.supplierId == po.supplierId).firstOrNull;
                        if (sup != null) {
                          dialog.supplierName = sup.companyName;
                          final fullAddr = [sup.address, sup.foreignExporterCountry].where((s) => s.isNotEmpty).join(', ');
                          dialog.pickupAddressController.text = fullAddr.isNotEmpty ? fullAddr : sup.address;
                        }
                      }

                      dialog.syncPoControllersFromSelection(allPos);
                      dialog.poValidationError = null;
                      dialog.poClearWarning = null;
                    });
                    dialog.markDirty();
                  },
                ),
              ),
              const SizedBox(width: 12),
              // Auto-filled PO & PI Display fields
              Expanded(
                flex: 2,
                child: TextFormField(
                  controller: dialog.poNoController,
                  readOnly: true,
                  decoration: InputDecoration(
                    labelText: l.purchaseOrder,
                    border: const OutlineInputBorder(),
                    filled: true,
                    fillColor: isDark ? AppTheme.darkCardBackground : Colors.grey.shade100,
                    suffixIcon: IconButton(
                      icon: const Icon(Icons.copy_rounded, size: 16),
                      tooltip: isArabic ? 'نسخ أرقام أوامر الشراء' : 'Copy PO Numbers',
                      onPressed: () => CopyHelper.copy(context, dialog.poNoController.text),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                flex: 2,
                child: TextFormField(
                  controller: dialog.piNoController,
                  readOnly: true,
                  decoration: InputDecoration(
                    labelText: l.poInvoiceLabel,
                    border: const OutlineInputBorder(),
                    filled: true,
                    fillColor: isDark ? AppTheme.darkCardBackground : Colors.grey.shade100,
                    suffixIcon: IconButton(
                      icon: const Icon(Icons.copy_rounded, size: 16),
                      tooltip: isArabic ? 'نسخ أرقام الفواتير' : 'Copy PI Numbers',
                      onPressed: () => CopyHelper.copy(context, dialog.piNoController.text),
                    ),
                  ),
                ),
              ),
            ],
          ),

          // ── Selected POs Chips List ─────────────────────────────────────
          if (selectedPoModels.isNotEmpty) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsetsDirectional.all(10),
              decoration: BoxDecoration(
                color: isDark ? AppTheme.darkCardBackground : Colors.blue.shade50.withValues(alpha: 0.5),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(
                  color: isDark ? AppTheme.darkBorder : Colors.blue.shade200,
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Icon(Icons.link_rounded, color: AppTheme.cobalt, size: 18),
                      const SizedBox(width: 6),
                      Text(
                        '${l.linkedPurchaseOrdersTitle} (${selectedPoModels.length}):',
                        style: const TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.bold,
                          color: AppTheme.cobalt,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: selectedPoModels.map((po) {
                      return Container(
                        padding: const EdgeInsetsDirectional.only(start: 10, end: 4, top: 4, bottom: 4),
                        decoration: BoxDecoration(
                          color: isDark ? const Color(0xFF1E293B) : Colors.white,
                          borderRadius: BorderRadius.circular(6),
                          border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.4)),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              po.poNumber,
                              style: const TextStyle(
                                fontWeight: FontWeight.bold,
                                fontSize: 12.5,
                                color: AppTheme.cobalt,
                              ),
                            ),
                            if (po.proformaInvoiceNumber?.isNotEmpty == true) ...[
                              Text(
                                ' (${po.proformaInvoiceNumber})',
                                style: TextStyle(
                                  fontSize: 11.5,
                                  color: isDark ? Colors.grey.shade400 : Colors.grey.shade700,
                                ),
                              ),
                            ],
                            const SizedBox(width: 4),
                            Container(
                              padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                              decoration: BoxDecoration(
                                color: AppTheme.emerald.withValues(alpha: 0.15),
                                borderRadius: BorderRadius.circular(4),
                              ),
                              child: Text(
                                '\$${po.totalAmountFob.toStringAsFixed(0)}',
                                style: const TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w600,
                                  color: AppTheme.emerald,
                                ),
                              ),
                            ),
                            const SizedBox(width: 4),
                            IconButton(
                              icon: const Icon(Icons.close_rounded, size: 16),
                              padding: EdgeInsets.zero,
                              constraints: const BoxConstraints(),
                              tooltip: isArabic ? 'إزالة أمر الشراء' : 'Remove PO',
                              onPressed: () {
                                dialog.update(() {
                                  dialog.selectedPoIds.remove(po.poId);
                                  dialog.syncPoControllersFromSelection(allPos);
                                  dialog.poValidationError = null;
                                });
                                dialog.markDirty();
                              },
                            ),
                          ],
                        ),
                      );
                    }).toList(),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}
