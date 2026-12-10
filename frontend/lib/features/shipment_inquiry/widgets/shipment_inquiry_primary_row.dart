import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:frontend/core/theme/app_theme.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../../import_companies/providers/import_companies_provider.dart';
import '../../suppliers/providers/suppliers_provider.dart';
import '../providers/shipment_inquiry_provider.dart';

/// Primary search and filter row for Shipment Inquiry (Supplier, Importer, HS Code, Search & Export buttons).
class ShipmentInquiryPrimaryRow extends ConsumerWidget {
  final TextEditingController hsCodeController;
  final VoidCallback onSearch;
  final VoidCallback onExportPrint;
  final VoidCallback onToggleAdvanced;
  final bool isExpanded;

  const ShipmentInquiryPrimaryRow({
    super.key,
    required this.hsCodeController,
    required this.onSearch,
    required this.onExportPrint,
    required this.onToggleAdvanced,
    required this.isExpanded,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final inquiryState = ref.watch(shipmentInquiryStateProvider);
    final filters = inquiryState.filters;

    final suppliersAsync = ref.watch(suppliersProvider);
    final companiesAsync = ref.watch(importCompaniesProvider);

    return Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        // Supplier Dropdown
        Expanded(
          flex: 3,
          child: suppliersAsync.maybeWhen(
            data: (suppliers) {
              final items = [
                SearchableDropdownItem<int?>(
                  value: null,
                  label: l.inqAllSuppliers,
                ),
                ...suppliers.map((s) => SearchableDropdownItem<int?>(
                      value: s.supplierId,
                      label: s.country.isNotEmpty
                          ? '${s.companyName} (${s.country})'
                          : s.companyName,
                    )),
              ];

              return SearchableDropdownField<int?>(
                value: filters.supplierId,
                items: items,
                labelText: l.inqSupplier,
                hintText: l.inqAllSuppliers,
                decoration: InputDecoration(
                  filled: true,
                  fillColor: Colors.white.withValues(alpha: 0.08),
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(6),
                    borderSide: BorderSide(color: Colors.white.withValues(alpha: 0.2)),
                  ),
                  enabledBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(6),
                    borderSide: BorderSide(color: Colors.white.withValues(alpha: 0.2)),
                  ),
                  labelStyle: const TextStyle(color: Colors.white70, fontSize: 12),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                ),
                onChanged: (val) {
                  ref.read(shipmentInquiryStateProvider.notifier).updateFilter(
                        supplierId: val,
                        clearSupplier: val == null,
                      );
                },
              );
            },
            orElse: () => const SizedBox.shrink(),
          ),
        ),
        const SizedBox(width: 12),

        // Importer Dropdown
        Expanded(
          flex: 3,
          child: companiesAsync.maybeWhen(
            data: (companies) {
              final items = [
                SearchableDropdownItem<int?>(
                  value: null,
                  label: l.inqAllImporters,
                ),
                ...companies.map((c) => SearchableDropdownItem<int?>(
                      value: c.companyId,
                      label: c.importerName,
                    )),
              ];

              return SearchableDropdownField<int?>(
                value: filters.companyId,
                items: items,
                labelText: l.inqImporter,
                hintText: l.inqAllImporters,
                decoration: InputDecoration(
                  filled: true,
                  fillColor: Colors.white.withValues(alpha: 0.08),
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(6),
                    borderSide: BorderSide(color: Colors.white.withValues(alpha: 0.2)),
                  ),
                  enabledBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(6),
                    borderSide: BorderSide(color: Colors.white.withValues(alpha: 0.2)),
                  ),
                  labelStyle: const TextStyle(color: Colors.white70, fontSize: 12),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                ),
                onChanged: (val) {
                  ref.read(shipmentInquiryStateProvider.notifier).updateFilter(
                        companyId: val,
                        clearCompany: val == null,
                      );
                },
              );
            },
            orElse: () => const SizedBox.shrink(),
          ),
        ),
        const SizedBox(width: 12),

        // HS Code / Product Search
        Expanded(
          flex: 4,
          child: TextField(
            controller: hsCodeController,
            textDirection: TextDirection.ltr,
            style: const TextStyle(color: Colors.white, fontSize: 13),
            decoration: InputDecoration(
              labelText: l.inqHsCodeOrProduct,
              hintText: l.inqHsCodeHint,
              hintStyle: TextStyle(color: Colors.white.withValues(alpha: 0.3), fontSize: 11),
              labelStyle: const TextStyle(color: Colors.white70, fontSize: 12),
              filled: true,
              fillColor: Colors.white.withValues(alpha: 0.08),
              prefixIcon: const Icon(Icons.manage_search_outlined, color: Colors.white60, size: 18),
              suffixIcon: hsCodeController.text.isNotEmpty
                  ? Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        IconButton(
                          icon: const Icon(Icons.copy_rounded, color: Colors.white70, size: 16),
                          tooltip: l.inqCopyCodeTooltip,
                          onPressed: () => CopyHelper.copy(context, hsCodeController.text),
                        ),
                        IconButton(
                          icon: const Icon(Icons.clear, color: Colors.white54, size: 16),
                          onPressed: () {
                            hsCodeController.clear();
                            onSearch();
                          },
                        ),
                      ],
                    )
                  : null,
              border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(6),
                borderSide: BorderSide(color: Colors.white.withValues(alpha: 0.2)),
              ),
              enabledBorder: OutlineInputBorder(
                borderRadius: BorderRadius.circular(6),
                borderSide: BorderSide(color: Colors.white.withValues(alpha: 0.2)),
              ),
              contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            ),
            onSubmitted: (_) => onSearch(),
          ),
        ),
        const SizedBox(width: 12),

        // Search Button (Pill shaped per mockup)
        ElevatedButton.icon(
          icon: const Icon(Icons.search, size: 18),
          label: Text(
            l.inqSearchBtn,
            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
          ),
          style: ElevatedButton.styleFrom(
            backgroundColor: AppTheme.cobalt,
            foregroundColor: Colors.white,
            padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 14),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
          ),
          onPressed: onSearch,
        ),
        const SizedBox(width: 10),

        // Export / Print Report Button (Pill shaped per mockup)
        ElevatedButton.icon(
          icon: const Icon(Icons.print_outlined, size: 18),
          label: Text(
            l.inqExportPrintBtn,
            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
          ),
          style: ElevatedButton.styleFrom(
            backgroundColor: Colors.white.withValues(alpha: 0.18),
            foregroundColor: Colors.white,
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
          ),
          onPressed: onExportPrint,
        ),
        const SizedBox(width: 8),

        // Advanced Filters Toggle Button
        IconButton(
          icon: Icon(
            isExpanded ? Icons.keyboard_arrow_up : Icons.tune_rounded,
            color: isExpanded ? AppTheme.cobalt : Colors.white70,
          ),
          tooltip: isExpanded ? l.inqHideAdvancedFilters : l.inqAdvancedFilters,
          onPressed: onToggleAdvanced,
        ),
      ],
    );
  }
}
