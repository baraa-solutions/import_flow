import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../cbm_calculator/widgets/air_freight_calculator_widget.dart';
import '../../customs_clearance/widgets/cc_dialog_shell.dart';
import '../l10n/air_lcl_l10n.dart';
import '../models/freight_booking_model.dart';
import '../providers/freight_booking_provider.dart';
import 'air_lcl/air_freight_details_section.dart';
import 'air_lcl/lcl_stripping_details_section.dart';
import 'freight_booking_ui.dart';

/// Modal dialog for recording Air Freight flight & waybill details,
/// or Ocean LCL CFS consolidation terminal and stripping fees.
class AirLclDetailsDialog extends ConsumerStatefulWidget {
  final ShipmentBookingModel booking;

  const AirLclDetailsDialog({super.key, required this.booking});

  @override
  ConsumerState<AirLclDetailsDialog> createState() => _AirLclDetailsDialogState();
}

class _AirLclDetailsDialogState extends ConsumerState<AirLclDetailsDialog> {
  final _formKey = GlobalKey<FormState>();

  late String _selectedTransportMode;
  late final TextEditingController _flightNumberController;
  late final TextEditingController _airlineCodeController;
  late final TextEditingController _mawbController;
  late final TextEditingController _hawbController;
  late final TextEditingController _airportTerminalController;
  late final TextEditingController _chargeableWeightController;
  late final TextEditingController _cfsTerminalController;
  late final TextEditingController _strippingFeesController;

  bool _isSubmitting = false;

  @override
  void initState() {
    super.initState();
    final b = widget.booking;

    _selectedTransportMode = b.transportMode.isNotEmpty
        ? b.transportMode
        : (b.isAirFreight ? 'AIR_FREIGHT' : (b.isSeaLcl ? 'SEA_LCL' : 'SEA_FCL'));

    _flightNumberController = TextEditingController(text: b.flightNumber ?? '');
    _airlineCodeController = TextEditingController(text: b.airlineCode ?? '');
    _mawbController = TextEditingController(text: b.masterAirWaybill ?? '');
    _hawbController = TextEditingController(text: b.houseAirWaybill ?? '');
    _airportTerminalController = TextEditingController(text: b.airportTerminalName ?? '');
    _chargeableWeightController = TextEditingController(
      text: (b.chargeableWeightKg != null && b.chargeableWeightKg! > 0)
          ? b.chargeableWeightKg!.toStringAsFixed(2)
          : '',
    );
    _cfsTerminalController = TextEditingController(text: b.cfsTerminalName ?? '');
    _strippingFeesController = TextEditingController(
      text: (b.strippingFeesEgp != null && b.strippingFeesEgp! > 0)
          ? b.strippingFeesEgp!.toStringAsFixed(2)
          : '',
    );
  }

  @override
  void dispose() {
    _flightNumberController.dispose();
    _airlineCodeController.dispose();
    _mawbController.dispose();
    _hawbController.dispose();
    _airportTerminalController.dispose();
    _chargeableWeightController.dispose();
    _cfsTerminalController.dispose();
    _strippingFeesController.dispose();
    super.dispose();
  }

  String? _val(TextEditingController c) => c.text.trim().isEmpty ? null : c.text.trim();

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    final l = context.l10n;
    setState(() => _isSubmitting = true);

    try {
      final payload = <String, dynamic>{
        'transport_mode': _selectedTransportMode,
        'flight_number': _val(_flightNumberController),
        'airline_code': _val(_airlineCodeController),
        'master_air_waybill': _val(_mawbController),
        'house_air_waybill': _val(_hawbController),
        'airport_terminal_name': _val(_airportTerminalController),
        'cfs_terminal_name': _val(_cfsTerminalController),
        'stripping_fees_egp': double.tryParse(_strippingFeesController.text.trim()) ?? 0.0,
        'chargeable_weight_kg': double.tryParse(_chargeableWeightController.text.trim()) ?? 0.0,
      };

      await ref.read(freightBookingProvider.notifier).updateBooking(widget.booking.bookingId, payload);
      if (mounted) {
        Navigator.pop(context, true);
        FbkUi.snack(context, l.saveSuccessSnack, severity: AppSeverity.success);
      }
    } catch (e) {
      if (mounted) {
        FbkUi.snack(context, '${l.saveErrorSnack}: ${ApiErrorText.of(l, e)}', severity: AppSeverity.danger);
      }
    } finally {
      if (mounted) setState(() => _isSubmitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final b = widget.booking;

    return SelectionArea(
      child: CcStageDialogShell(
        title: l.airLclDialogTitle,
        icon: _selectedTransportMode == 'AIR_FREIGHT'
            ? Icons.flight_takeoff
            : (_selectedTransportMode == 'SEA_LCL' ? Icons.conveyor_belt : Icons.directions_boat),
        accent: _selectedTransportMode == 'AIR_FREIGHT' ? AppTheme.cobalt : AppTheme.flatEmerald,
        maxWidth: 860,
        chips: [
          CcHeaderChip(Icons.tag, b.bookingCode, ltr: true),
          if (b.bookingConfirmationNo != null)
            CcHeaderChip(Icons.confirmation_number, b.bookingConfirmationNo!, ltr: true),
        ],
        confirmLabel: l.saveDetailsBtn,
        confirmIcon: Icons.save_rounded,
        confirmVariant: AppButtonVariant.primary,
        isSubmitting: _isSubmitting,
        onConfirm: _submit,
        body: Form(
          key: _formKey,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _buildTransportModeSelector(l),
              const SizedBox(height: 16),
              if (_selectedTransportMode == 'AIR_FREIGHT') ...[
                AirFreightDetailsSection(
                  flightNumberController: _flightNumberController,
                  airlineCodeController: _airlineCodeController,
                  mawbController: _mawbController,
                  hawbController: _hawbController,
                  airportTerminalController: _airportTerminalController,
                  chargeableWeightController: _chargeableWeightController,
                ),
                const SizedBox(height: 16),
                AirFreightCalculatorWidget(
                  initialGrossWeightKg: double.tryParse(_chargeableWeightController.text.trim()),
                  onWeightApplied: (weight) {
                    setState(() => _chargeableWeightController.text = weight.toStringAsFixed(2));
                  },
                ),
              ] else if (_selectedTransportMode == 'SEA_LCL') ...[
                LclStrippingDetailsSection(
                  cfsTerminalController: _cfsTerminalController,
                  strippingFeesController: _strippingFeesController,
                ),
              ] else ...[
                _buildSeaFclNotice(l),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildTransportModeSelector(AppLocalizations l) {
    return Container(
      decoration: AppTheme.cardDecorationOf(context),
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.alt_route, size: 18, color: AppTheme.cobalt),
              const SizedBox(width: 8),
              Text(l.transportModeLabel, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
            ],
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 10,
            runSpacing: 8,
            children: [
              _modeButton('SEA_FCL', l.transportModeSeaFcl, Icons.directions_boat),
              _modeButton('SEA_LCL', l.transportModeSeaLcl, Icons.conveyor_belt),
              _modeButton('AIR_FREIGHT', l.transportModeAirFreight, Icons.flight_takeoff),
            ],
          ),
        ],
      ),
    );
  }

  Widget _modeButton(String code, String label, IconData icon) {
    final isSelected = _selectedTransportMode == code;
    return InkWell(
      onTap: () => setState(() => _selectedTransportMode = code),
      borderRadius: BorderRadius.circular(6),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
        decoration: BoxDecoration(
          color: isSelected ? AppTheme.cobalt.withValues(alpha: 0.1) : AppTheme.surfaceAlt,
          borderRadius: BorderRadius.circular(6),
          border: Border.all(
            color: isSelected ? AppTheme.cobalt : AppTheme.borderOf(context),
            width: isSelected ? 1.5 : 1.0,
          ),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 16, color: isSelected ? AppTheme.cobalt : AppTheme.textSecondaryOf(context)),
            const SizedBox(width: 8),
            Text(
              label,
              style: TextStyle(
                fontSize: 13,
                fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
                color: isSelected ? AppTheme.cobalt : AppTheme.flatCharcoal,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSeaFclNotice(AppLocalizations l) {
    return Container(
      decoration: AppTheme.cardDecorationOf(context),
      padding: const EdgeInsets.all(16),
      child: Row(
        children: [
          const Icon(Icons.check_circle_outline, color: AppTheme.cobalt, size: 22),
          const SizedBox(width: 10),
          Expanded(child: Text(l.transportModeSeaFcl, style: const TextStyle(fontSize: 13, color: AppTheme.flatCharcoal))),
        ],
      ),
    );
  }
}
