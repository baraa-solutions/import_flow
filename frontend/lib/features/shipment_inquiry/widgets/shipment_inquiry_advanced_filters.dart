import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:frontend/core/theme/app_theme.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../providers/shipment_inquiry_provider.dart';

/// Advanced filter section for Shipment Inquiry (Incoterms, POL, POD, Mode, Carrier, Status chips, Date range).
class ShipmentInquiryAdvancedFilters extends ConsumerWidget {
  final TextEditingController hsCodeController;
  final TextEditingController polController;
  final TextEditingController podController;
  final TextEditingController carrierController;
  final VoidCallback onSearch;
  final VoidCallback onReset;

  const ShipmentInquiryAdvancedFilters({
    super.key,
    required this.hsCodeController,
    required this.polController,
    required this.podController,
    required this.carrierController,
    required this.onSearch,
    required this.onReset,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final inquiryState = ref.watch(shipmentInquiryStateProvider);
    final filters = inquiryState.filters;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: 12),
        const Divider(color: Colors.white24, height: 1),
        const SizedBox(height: 12),
        Row(
          children: [
            // Incoterm
            Expanded(
              flex: 2,
              child: SearchableDropdownField<String?>(
                value: filters.incotermCode,
                items: [
                  SearchableDropdownItem(value: null, label: l.inqAllIncoterms),
                  SearchableDropdownItem(value: 'EXW', label: l.inqIncotermExw),
                  SearchableDropdownItem(value: 'FOB', label: l.inqIncotermFob),
                  SearchableDropdownItem(value: 'CFR', label: l.inqIncotermCfr),
                  SearchableDropdownItem(value: 'CIF', label: l.inqIncotermCif),
                  SearchableDropdownItem(value: 'CIP', label: l.inqIncotermCip),
                  SearchableDropdownItem(value: 'DPU', label: l.inqIncotermDpu),
                  SearchableDropdownItem(value: 'DAP', label: l.inqIncotermDap),
                  SearchableDropdownItem(value: 'DDP', label: l.inqIncotermDdp),
                ],
                labelText: l.inqIncoterm,
                decoration: InputDecoration(
                  filled: true,
                  fillColor: Colors.white.withValues(alpha: 0.08),
                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(6)),
                  labelStyle: const TextStyle(color: Colors.white70, fontSize: 11),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                ),
                onChanged: (val) {
                  ref.read(shipmentInquiryStateProvider.notifier).updateFilter(
                        incotermCode: val,
                        clearIncoterm: val == null,
                      );
                  onSearch();
                },
              ),
            ),
            const SizedBox(width: 8),

            // Port of Loading (POL)
            Expanded(
              flex: 2,
              child: TextField(
                controller: polController,
                style: const TextStyle(color: Colors.white, fontSize: 12),
                decoration: InputDecoration(
                  labelText: l.inqPortOfLoading,
                  filled: true,
                  fillColor: Colors.white.withValues(alpha: 0.08),
                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(6)),
                  labelStyle: const TextStyle(color: Colors.white70, fontSize: 11),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                ),
                onSubmitted: (_) => onSearch(),
              ),
            ),
            const SizedBox(width: 8),

            // Port of Discharge (POD)
            Expanded(
              flex: 2,
              child: SearchableDropdownField<String?>(
                value: filters.portOfDischarge,
                items: [
                  SearchableDropdownItem(value: null, label: l.inqPortOfDischarge),
                  const SearchableDropdownItem(value: 'Alexandria', label: 'Alexandria'),
                  const SearchableDropdownItem(value: 'El Dekheila', label: 'El Dekheila'),
                  const SearchableDropdownItem(value: 'Port Said', label: 'Port Said'),
                  const SearchableDropdownItem(value: 'Damietta', label: 'Damietta'),
                  const SearchableDropdownItem(value: 'Sokhna', label: 'Sokhna'),
                  const SearchableDropdownItem(value: 'Cairo Airport', label: 'Cairo Airport'),
                ],
                labelText: l.inqPortOfDischarge,
                decoration: InputDecoration(
                  filled: true,
                  fillColor: Colors.white.withValues(alpha: 0.08),
                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(6)),
                  labelStyle: const TextStyle(color: Colors.white70, fontSize: 11),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                ),
                onChanged: (val) {
                  podController.text = val ?? '';
                  ref.read(shipmentInquiryStateProvider.notifier).updateFilter(
                        portOfDischarge: val,
                        clearPod: val == null,
                      );
                  onSearch();
                },
              ),
            ),
            const SizedBox(width: 8),

            // Shipping Mode
            Expanded(
              flex: 2,
              child: SearchableDropdownField<String?>(
                value: filters.shipmentMode,
                items: [
                  SearchableDropdownItem(value: null, label: l.inqAllModes),
                  SearchableDropdownItem(value: 'Sea FCL', label: l.inqModeSeaFcl),
                  SearchableDropdownItem(value: 'Sea LCL', label: l.inqModeSeaLcl),
                  SearchableDropdownItem(value: 'Air', label: l.inqModeAir),
                  SearchableDropdownItem(value: 'Land', label: l.inqModeLand),
                ],
                labelText: l.inqShippingMode,
                decoration: InputDecoration(
                  filled: true,
                  fillColor: Colors.white.withValues(alpha: 0.08),
                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(6)),
                  labelStyle: const TextStyle(color: Colors.white70, fontSize: 11),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                ),
                onChanged: (val) {
                  ref.read(shipmentInquiryStateProvider.notifier).updateFilter(
                        shipmentMode: val,
                        clearMode: val == null,
                      );
                  onSearch();
                },
              ),
            ),
            const SizedBox(width: 8),

            // Carrier / Shipping Line
            Expanded(
              flex: 2,
              child: SearchableDropdownField<String?>(
                value: filters.carrier,
                items: [
                  SearchableDropdownItem(value: null, label: l.inqCarrier),
                  const SearchableDropdownItem(value: 'MSC', label: 'MSC Line'),
                  const SearchableDropdownItem(value: 'Maersk', label: 'Maersk Line'),
                  const SearchableDropdownItem(value: 'CMA CGM', label: 'CMA CGM'),
                  const SearchableDropdownItem(value: 'Hapag-Lloyd', label: 'Hapag-Lloyd'),
                  const SearchableDropdownItem(value: 'COSCO', label: 'COSCO Shipping'),
                  const SearchableDropdownItem(value: 'ONE', label: 'Ocean Network Express'),
                  const SearchableDropdownItem(value: 'Evergreen', label: 'Evergreen Line'),
                ],
                labelText: l.inqCarrier,
                decoration: InputDecoration(
                  filled: true,
                  fillColor: Colors.white.withValues(alpha: 0.08),
                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(6)),
                  labelStyle: const TextStyle(color: Colors.white70, fontSize: 11),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                ),
                onChanged: (val) {
                  carrierController.text = val ?? '';
                  ref.read(shipmentInquiryStateProvider.notifier).updateFilter(
                        carrier: val,
                        clearCarrier: val == null,
                      );
                  onSearch();
                },
              ),
            ),
            const SizedBox(width: 10),

            // Reset Button
            OutlinedButton.icon(
              icon: const Icon(Icons.restart_alt_rounded, size: 16),
              label: Text(l.inqResetBtn),
              style: OutlinedButton.styleFrom(
                foregroundColor: Colors.white70,
                side: BorderSide(color: Colors.white.withValues(alpha: 0.3)),
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
              ),
              onPressed: onReset,
            ),
            const SizedBox(width: 6),

            // Save Preset Button
            IconButton(
              icon: const Icon(Icons.bookmark_add_outlined, color: Colors.amberAccent, size: 20),
              tooltip: l.inqSaveFilterPreset,
              onPressed: () {
                final searchVal = hsCodeController.text.isNotEmpty
                    ? hsCodeController.text
                    : l.inqFilterPanelTitle;
                ref.read(shipmentInquiryStateProvider.notifier).saveCurrentPreset(
                      '${l.inqSearchPrefix}$searchVal',
                    );
                ScaffoldMessenger.of(context).showSnackBar(
                  AppTheme.snackBar(context, l.inqPresetSaved),
                );
              },
            ),
          ],
        ),
        const SizedBox(height: 10),

        // Date Range & Status Filter Bar (UX-SEARCH-013 Section 2)
        Row(
          children: [
            // Status Multi-select Chips
            Text(
              '${l.inqFilterStatus}: ',
              style: const TextStyle(color: Colors.white70, fontSize: 12, fontWeight: FontWeight.bold),
            ),
            const SizedBox(width: 6),
            ...['Draft', 'Open', 'In Progress', 'Completed', 'Closed'].map((statusKey) {
              final isSelected = filters.statuses.contains(statusKey);
              String label = statusKey;
              if (statusKey == 'Draft') label = l.inqStatusDraft;
              if (statusKey == 'In Progress' || statusKey == 'Open') label = l.inqStatusInProgress;
              if (statusKey == 'Completed') label = l.inqStatusCompleted;
              if (statusKey == 'Closed') label = l.inqStatusClosed;

              return Padding(
                padding: const EdgeInsetsDirectional.only(end: 6),
                child: FilterChip(
                  label: Text(label, style: TextStyle(fontSize: 11, color: isSelected ? Colors.white : Colors.white70)),
                  selected: isSelected,
                  selectedColor: AppTheme.cobalt,
                  backgroundColor: Colors.white.withValues(alpha: 0.08),
                  checkmarkColor: Colors.white,
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                  onSelected: (selected) {
                    final current = List<String>.from(filters.statuses);
                    if (selected) {
                      current.add(statusKey);
                    } else {
                      current.remove(statusKey);
                    }
                    ref.read(shipmentInquiryStateProvider.notifier).updateFilter(statuses: current);
                    onSearch();
                  },
                ),
              );
            }),

            const Spacer(),

            // Date Range Buttons
            OutlinedButton.icon(
              icon: const Icon(Icons.date_range_outlined, size: 14, color: Colors.white70),
              label: Text(
                filters.dateFrom != null
                    ? '${filters.dateFrom!.year}/${filters.dateFrom!.month} → ${filters.dateTo?.year ?? ''}/${filters.dateTo?.month ?? ''}'
                    : l.inqDateRange,
                style: const TextStyle(fontSize: 11, color: Colors.white70),
              ),
              style: OutlinedButton.styleFrom(
                side: BorderSide(color: Colors.white.withValues(alpha: 0.3)),
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              ),
              onPressed: () async {
                final picked = await showDateRangePicker(
                  context: context,
                  firstDate: DateTime(2020),
                  lastDate: DateTime(2035),
                  initialDateRange: filters.dateFrom != null && filters.dateTo != null
                      ? DateTimeRange(start: filters.dateFrom!, end: filters.dateTo!)
                      : DateTimeRange(
                          start: DateTime.now().subtract(const Duration(days: 365)),
                          end: DateTime.now(),
                        ),
                );
                if (picked != null) {
                  ref.read(shipmentInquiryStateProvider.notifier).updateFilter(
                        dateFrom: picked.start,
                        dateTo: picked.end,
                      );
                  onSearch();
                }
              },
            ),
            if (filters.dateFrom != null) ...[
              const SizedBox(width: 4),
              IconButton(
                icon: const Icon(Icons.clear, size: 14, color: Colors.white60),
                tooltip: l.inqResetBtn,
                onPressed: () {
                  ref.read(shipmentInquiryStateProvider.notifier).updateFilter(
                        clearDateFrom: true,
                        clearDateTo: true,
                      );
                  onSearch();
                },
              ),
            ],
          ],
        ),
      ],
    );
  }
}
