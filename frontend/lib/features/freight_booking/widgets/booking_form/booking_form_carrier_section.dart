import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/widgets/widgets.dart';
import '../../../customs_clearance/widgets/cc_dialog_shell.dart';

/// Form section for shipping line, freight forwarder, and ports (POL/POD).
class BookingFormCarrierSection extends StatelessWidget {
  final String? shippingLineName;
  final List<dynamic> shippingLines;
  final void Function(String name, int? id) onShippingLineChanged;

  final String? freightForwarderName;
  final List<dynamic> freightForwarders;
  final void Function(String name, int? id) onFreightForwarderChanged;

  final TextEditingController polController;
  final TextEditingController podController;
  final List<dynamic> ports;
  final void Function(String name, int? id) onPolChanged;
  final void Function(String name, int? id) onPodChanged;

  const BookingFormCarrierSection({
    super.key,
    required this.shippingLineName,
    required this.shippingLines,
    required this.onShippingLineChanged,
    required this.freightForwarderName,
    required this.freightForwarders,
    required this.onFreightForwarderChanged,
    required this.polController,
    required this.podController,
    required this.ports,
    required this.onPolChanged,
    required this.onPodChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context);
    final portItems = [
      for (final p in ports)
        SearchableDropdownItem<String>(
          value: p.locationName,
          label: p.locationName,
          subtitle: p.locationType,
        ),
    ];
    final polValue = polController.text.trim().isEmpty ? null : polController.text;
    final podValue = podController.text.trim().isEmpty ? null : podController.text;

    return CcFormSection(
      title: l.fbkSectionCarrierRoute,
      icon: Icons.alt_route,
      child: Column(
        children: [
          CcFieldRow(
            children: [
              CcField(
                label: l.freightBookingShippingLineLabel,
                child: SearchableDropdownField<String>(
                  value: shippingLineName,
                  labelText: l.freightBookingShippingLineLabel,
                  searchHintText: l.freightBookingShippingLineHint,
                  hintText: l.fbkSelectHint,
                  decoration: ccInputDecoration(hint: l.fbkSelectHint),
                  validator: (_) => (shippingLineName?.trim().isNotEmpty ?? false)
                      ? null
                      : l.fbkValidatorShippingLine,
                  items: [
                    for (final s in shippingLines)
                      SearchableDropdownItem<String>(
                        value: s.partnerName,
                        label: s.partnerName,
                        subtitle: s.partnerType,
                      ),
                  ],
                  onChanged: (val) {
                    if (val != null) {
                      final m = shippingLines.where((s) => s.partnerName == val).firstOrNull;
                      onShippingLineChanged(val, m?.providerId);
                    }
                  },
                ),
              ),
              CcField(
                label: l.freightBookingForwarderLabel,
                child: SearchableDropdownField<String>(
                  value: freightForwarderName,
                  labelText: l.freightBookingForwarderLabel,
                  searchHintText: l.freightBookingForwarderHint,
                  hintText: l.fbkSelectHint,
                  decoration: ccInputDecoration(hint: l.fbkSelectHint),
                  items: [
                    for (final f in freightForwarders)
                      SearchableDropdownItem<String>(
                        value: f.partnerName,
                        label: f.partnerName,
                        subtitle: f.partnerType,
                      ),
                  ],
                  onChanged: (val) {
                    if (val != null) {
                      final m = freightForwarders.where((f) => f.partnerName == val).firstOrNull;
                      onFreightForwarderChanged(val, m?.providerId);
                    }
                  },
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          CcFieldRow(
            children: [
              CcField(
                label: l.freightBookingPolLabel,
                child: SearchableDropdownField<String>(
                  value: polValue,
                  labelText: l.freightBookingPolLabel,
                  searchHintText: l.freightBookingPolHint,
                  hintText: l.fbkSelectHint,
                  decoration: ccInputDecoration(hint: l.fbkSelectHint),
                  validator: (_) => polController.text.trim().isNotEmpty ? null : l.fbkValidatorPol,
                  items: portItems,
                  onChanged: (val) {
                    if (val != null) {
                      final m = ports.where((p) => p.locationName == val).firstOrNull;
                      onPolChanged(val, m?.locationId);
                    }
                  },
                ),
              ),
              CcField(
                label: l.freightBookingPodLabel,
                child: SearchableDropdownField<String>(
                  value: podValue,
                  labelText: l.freightBookingPodLabel,
                  searchHintText: l.freightBookingPodHint,
                  hintText: l.fbkSelectHint,
                  decoration: ccInputDecoration(hint: l.fbkSelectHint),
                  validator: (_) => podController.text.trim().isNotEmpty ? null : l.fbkValidatorPod,
                  items: portItems,
                  onChanged: (val) {
                    if (val != null) {
                      final m = ports.where((p) => p.locationName == val).firstOrNull;
                      onPodChanged(val, m?.locationId);
                    }
                  },
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
