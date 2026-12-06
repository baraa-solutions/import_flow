import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../multimodal_freight_provider.dart';

/// Card displaying Air Freight particulars: AWB, Airline, Flight, and THC fees.
class AirFreightDetailsCard extends ConsumerStatefulWidget {
  final MultimodalFreightRecord? record;
  final Function(Map<String, dynamic> payload) onSave;

  const AirFreightDetailsCard({
    super.key,
    this.record,
    required this.onSave,
  });

  @override
  ConsumerState<AirFreightDetailsCard> createState() => _AirFreightDetailsCardState();
}

class _AirFreightDetailsCardState extends ConsumerState<AirFreightDetailsCard> {
  late final TextEditingController _awbController;
  late final TextEditingController _airlineController;
  late final TextEditingController _flightController;
  late final TextEditingController _thcController;
  final _formKey = GlobalKey<FormState>();

  @override
  void initState() {
    super.initState();
    _awbController = TextEditingController(text: widget.record?.awbNumber ?? '');
    _airlineController = TextEditingController(text: widget.record?.airlineCode ?? '');
    _flightController = TextEditingController(text: widget.record?.flightNumber ?? '');
    _thcController = TextEditingController(
      text: widget.record != null ? widget.record!.terminalHandlingCharges.toStringAsFixed(2) : '0.00',
    );
  }

  @override
  void dispose() {
    _awbController.dispose();
    _airlineController.dispose();
    _flightController.dispose();
    _thcController.dispose();
    super.dispose();
  }

  void _handleSubmit() {
    if (!_formKey.currentState!.validate()) return;
    widget.onSave({
      'transport_mode': 'AIR',
      'awb_number': _awbController.text.trim().toUpperCase(),
      'airline_code': _airlineController.text.trim().toUpperCase(),
      'flight_number': _flightController.text.trim().toUpperCase(),
      'terminal_handling_charges': double.tryParse(_thcController.text.trim()) ?? 0.0,
    });
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final gap = density.byDensity(16.0, 12.0, 8.0);

    return Card(
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: BorderSide(color: AppTheme.border.withValues(alpha: 0.3)),
      ),
      child: Padding(
        padding: density.cardPadding,
        child: LayoutBuilder(
          builder: (context, constraints) {
            final narrow = constraints.maxWidth < 560;
            return Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Row(
                          children: [
                            Icon(Icons.flight_takeoff, color: AppTheme.cobalt, size: density.headerIconSize),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                l10n.multimodalAirTitle,
                                style: TextStyle(
                                  fontWeight: FontWeight.bold,
                                  fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
                                  color: AppTheme.charcoal,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                      if (widget.record?.awbNumber != null && widget.record!.awbNumber!.isNotEmpty)
                        AppButton(
                          label: l10n.multimodalAirCopyAwb,
                          icon: Icons.copy,
                          size: density.isUltraCompact ? AppButtonSize.small : AppButtonSize.medium,
                          variant: AppButtonVariant.secondary,
                          onPressed: () => CopyHelper.copy(context, widget.record!.awbNumber!),
                        ),
                    ],
                  ),
                  SizedBox(height: gap),
                  if (narrow) ...[
                    TextFormField(
                      controller: _awbController,
                      decoration: InputDecoration(labelText: l10n.multimodalAirAwbLabel),
                      validator: (v) => v == null || v.trim().isEmpty ? l10n.multimodalAirAwbRequired : null,
                    ),
                    SizedBox(height: density.byDensity(12.0, 8.0, 6.0)),
                    TextFormField(
                      controller: _airlineController,
                      decoration: InputDecoration(labelText: l10n.multimodalAirAirlineLabel),
                    ),
                    SizedBox(height: density.byDensity(12.0, 8.0, 6.0)),
                    TextFormField(
                      controller: _flightController,
                      decoration: InputDecoration(labelText: l10n.multimodalAirFlightLabel),
                    ),
                  ] else
                    Row(
                      children: [
                        Expanded(
                          flex: 2,
                          child: TextFormField(
                            controller: _awbController,
                            decoration: InputDecoration(labelText: l10n.multimodalAirAwbLabel),
                            validator: (v) => v == null || v.trim().isEmpty ? l10n.multimodalAirAwbRequired : null,
                          ),
                        ),
                        SizedBox(width: gap),
                        Expanded(
                          child: TextFormField(
                            controller: _airlineController,
                            decoration: InputDecoration(labelText: l10n.multimodalAirAirlineLabel),
                          ),
                        ),
                        SizedBox(width: gap),
                        Expanded(
                          child: TextFormField(
                            controller: _flightController,
                            decoration: InputDecoration(labelText: l10n.multimodalAirFlightLabel),
                          ),
                        ),
                      ],
                    ),
                  SizedBox(height: density.byDensity(12.0, 8.0, 6.0)),
                  TextFormField(
                    controller: _thcController,
                    keyboardType: TextInputType.number,
                    decoration: InputDecoration(labelText: l10n.multimodalAirThcLabel),
                  ),
                  SizedBox(height: density.byDensity(20.0, 14.0, 10.0)),
                  Align(
                    alignment: AlignmentDirectional.centerEnd,
                    child: AppButton(
                      label: l10n.multimodalAirSaveBtn,
                      icon: Icons.check,
                      variant: AppButtonVariant.primary,
                      onPressed: _handleSubmit,
                    ),
                  ),
                ],
              ),
            );
          },
        ),
      ),
    );
  }
}
