import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:frontend/core/theme/app_theme.dart';
import '../providers/shipment_inquiry_provider.dart';
import 'shipment_inquiry_advanced_filters.dart';
import 'shipment_inquiry_primary_row.dart';

/// Filter panel container for Shipment Inquiry.
/// Assembles the primary search row and the collapsible advanced filters row.
class ShipmentInquiryFilterPanel extends ConsumerStatefulWidget {
  final VoidCallback onSearch;
  final VoidCallback onExportPrint;

  const ShipmentInquiryFilterPanel({
    super.key,
    required this.onSearch,
    required this.onExportPrint,
  });

  @override
  ConsumerState<ShipmentInquiryFilterPanel> createState() =>
      _ShipmentInquiryFilterPanelState();
}

class _ShipmentInquiryFilterPanelState
    extends ConsumerState<ShipmentInquiryFilterPanel> {
  late final TextEditingController _hsCodeController;
  late final TextEditingController _polController;
  late final TextEditingController _podController;
  late final TextEditingController _carrierController;

  @override
  void initState() {
    super.initState();
    final filters = ref.read(shipmentInquiryStateProvider).filters;
    _hsCodeController = TextEditingController(text: filters.hsCodeOrProduct);
    _polController = TextEditingController(text: filters.portOfLoading ?? '');
    _podController = TextEditingController(text: filters.portOfDischarge ?? '');
    _carrierController = TextEditingController(text: filters.carrier ?? '');
  }

  @override
  void dispose() {
    _hsCodeController.dispose();
    _polController.dispose();
    _podController.dispose();
    _carrierController.dispose();
    super.dispose();
  }

  void _triggerSearch() {
    ref.read(shipmentInquiryStateProvider.notifier).updateFilter(
          hsCodeOrProduct: _hsCodeController.text.trim(),
          portOfLoading: _polController.text.trim(),
          portOfDischarge: _podController.text.trim(),
          carrier: _carrierController.text.trim(),
        );
    widget.onSearch();
  }

  void _handleReset() {
    _hsCodeController.clear();
    _polController.clear();
    _podController.clear();
    _carrierController.clear();
    ref.read(shipmentInquiryStateProvider.notifier).resetFilters();
    widget.onSearch();
  }

  @override
  Widget build(BuildContext context) {
    final inquiryState = ref.watch(shipmentInquiryStateProvider);
    final isExpanded = inquiryState.isAdvancedExpanded;

    return Container(
      decoration: BoxDecoration(
        color: AppTheme.charcoal,
        borderRadius: BorderRadius.circular(10),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.12),
            blurRadius: 6,
            offset: const Offset(0, 3),
          ),
        ],
      ),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // ─── Primary Row ──────────────────────────────────────────────
          ShipmentInquiryPrimaryRow(
            hsCodeController: _hsCodeController,
            onSearch: _triggerSearch,
            onExportPrint: widget.onExportPrint,
            onToggleAdvanced: () {
              ref.read(shipmentInquiryStateProvider.notifier).toggleAdvancedExpanded();
            },
            isExpanded: isExpanded,
          ),

          // ─── Advanced Filters Row (Expandable) ─────────────────────────
          if (isExpanded)
            ShipmentInquiryAdvancedFilters(
              hsCodeController: _hsCodeController,
              polController: _polController,
              podController: _podController,
              carrierController: _carrierController,
              onSearch: _triggerSearch,
              onReset: _handleReset,
            ),
        ],
      ),
    );
  }
}
