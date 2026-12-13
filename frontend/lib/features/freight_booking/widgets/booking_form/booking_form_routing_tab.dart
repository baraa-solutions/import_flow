import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/widgets/widgets.dart';
import '../../../customs_clearance/widgets/cc_dialog_shell.dart';
import '../../models/transshipment_leg_model.dart';
import '../freight_booking_ui.dart';
import 'booking_form_carrier_section.dart';
import 'booking_form_direct_vessel_card.dart';
import 'booking_form_route_switcher.dart';
import 'booking_form_transshipment_legs_card.dart';

/// Routing, schedule, shipping line, and vessel details for the freight booking form.
class BookingFormRoutingTab extends StatelessWidget {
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

  final DateTime? etd;
  final DateTime? eta;
  final String? etaSource;
  final DateTime? atd;
  final ValueChanged<DateTime> onEtdChanged;
  final ValueChanged<DateTime> onEtaChanged;
  final ValueChanged<DateTime> onAtdChanged;
  final VoidCallback onClearAtd;

  final TextEditingController? transitDaysController;
  final ValueChanged<String>? onTransitDaysChanged;
  final TextEditingController freeDemurrageController;
  final TextEditingController expectedWhDaysController;
  final ValueChanged<String>? onExpectedWhDaysChanged;
  final String status;
  final ValueChanged<String> onStatusChanged;

  final TextEditingController vesselNameController;
  final TextEditingController voyageNoController;
  final TextEditingController releaseOrderNoController;

  final bool isDirectRoute;
  final ValueChanged<bool> onRouteTypeChanged;
  final List<TransshipmentLegModel> transshipmentLegs;
  final ValueChanged<List<TransshipmentLegModel>> onTransshipmentLegsChanged;

  const BookingFormRoutingTab({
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
    required this.etd,
    required this.eta,
    this.etaSource,
    required this.atd,
    required this.onEtdChanged,
    required this.onEtaChanged,
    required this.onAtdChanged,
    required this.onClearAtd,
    this.transitDaysController,
    this.onTransitDaysChanged,
    required this.freeDemurrageController,
    required this.expectedWhDaysController,
    this.onExpectedWhDaysChanged,
    required this.status,
    required this.onStatusChanged,
    required this.vesselNameController,
    required this.voyageNoController,
    required this.releaseOrderNoController,
    required this.isDirectRoute,
    required this.onRouteTypeChanged,
    required this.transshipmentLegs,
    required this.onTransshipmentLegsChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context);
    final int whDays = int.tryParse(expectedWhDaysController.text.trim()) ?? 7;

    return SelectionArea(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          BookingFormCarrierSection(
            shippingLineName: shippingLineName,
            shippingLines: shippingLines,
            onShippingLineChanged: onShippingLineChanged,
            freightForwarderName: freightForwarderName,
            freightForwarders: freightForwarders,
            onFreightForwarderChanged: onFreightForwarderChanged,
            polController: polController,
            podController: podController,
            ports: ports,
            onPolChanged: onPolChanged,
            onPodChanged: onPodChanged,
          ),
          const SizedBox(height: 12),
          BookingFormRouteSwitcher(
            isDirectRoute: isDirectRoute,
            isArabic: l.isArabic,
            onRouteTypeChanged: onRouteTypeChanged,
          ),
          const SizedBox(height: 12),
          if (isDirectRoute)
            BookingFormDirectVesselCard(
              etd: etd,
              eta: eta,
              etaSource: etaSource,
              atd: atd,
              onEtdChanged: onEtdChanged,
              onEtaChanged: onEtaChanged,
              onAtdChanged: onAtdChanged,
              onClearAtd: onClearAtd,
              transitDaysController: transitDaysController,
              onTransitDaysChanged: onTransitDaysChanged,
              vesselNameController: vesselNameController,
              voyageNoController: voyageNoController,
              releaseOrderNoController: releaseOrderNoController,
              expectedWhDays: whDays,
            )
          else
            BookingFormTransshipmentLegsCard(
              legs: transshipmentLegs,
              onLegsChanged: onTransshipmentLegsChanged,
              polName: polController.text,
              podName: podController.text,
            ),
          const SizedBox(height: 12),
          CcFormSection(
            title: l.fbkSectionTerms,
            icon: Icons.rule,
            child: CcFieldRow(
              children: [
                CcField(
                  label: l.freightBookingFreeDaysInput,
                  child: TextFormField(
                    controller: freeDemurrageController,
                    keyboardType: TextInputType.number,
                    decoration: ccInputDecoration(prefix: Icons.timelapse_outlined),
                    validator: (v) {
                      if (v == null || v.trim().isEmpty) return null;
                      final n = int.tryParse(v.trim());
                      return (n == null || n < 0) ? l.fbkValidatorFreeDays : null;
                    },
                  ),
                ),
                CcField(
                  label: l.freightBookingWarehouseDaysInput,
                  child: TextFormField(
                    controller: expectedWhDaysController,
                    keyboardType: TextInputType.number,
                    decoration: ccInputDecoration(prefix: Icons.warehouse_outlined),
                    onChanged: onExpectedWhDaysChanged,
                    validator: (v) {
                      if (v == null || v.trim().isEmpty) return l.fbkWarehouseExpectedDaysRequired;
                      final n = int.tryParse(v.trim());
                      if (n == null || n < 0) return l.fbkWarehouseExpectedDaysInvalid;
                      return null;
                    },
                  ),
                ),
                CcField(
                  label: l.freightBookingStatusInputLabel,
                  child: SearchableDropdownField<String>(
                    value: status,
                    labelText: l.freightBookingStatusInputLabel,
                    searchHintText: l.freightBookingFilterStatusHint,
                    hintText: l.fbkSelectHint,
                    decoration: ccInputDecoration(hint: l.fbkSelectHint),
                    items: [
                      SearchableDropdownItem(value: 'Draft', label: l.freightBookingStatusDraft),
                      SearchableDropdownItem(value: 'Booking Requested', label: l.freightBookingStatusRequested),
                      SearchableDropdownItem(value: 'Cancelled', label: l.fbkStatusCancelled),
                      if (!const {'Draft', 'Booking Requested', 'Cancelled'}.contains(status))
                        SearchableDropdownItem(value: status, label: FbkUi.status(l, status).label),
                    ],
                    onChanged: (v) {
                      if (v != null) onStatusChanged(v);
                    },
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
