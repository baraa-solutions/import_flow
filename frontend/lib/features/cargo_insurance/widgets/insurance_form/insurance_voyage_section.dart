import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/widgets/searchable_dropdown_field.dart';
import 'insurance_form_controllers.dart';

class InsuranceVoyageSection extends StatelessWidget {
  final InsuranceFormControllers controllers;
  final VoidCallback onStateChanged;

  const InsuranceVoyageSection({
    super.key,
    required this.controllers,
    required this.onStateChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Transport Mode & Carrier
        Row(
          children: [
            Expanded(
              flex: 2,
              child: SearchableDropdownField<String>(
                value: controllers.transportMode,
                labelText: l.insuranceFieldTransportMode,
                hintText: l.insuranceFieldTransportModeHint,
                items: [
                  SearchableDropdownItem(
                    value: 'OCEAN',
                    label: l.insuranceTransportModeOcean,
                  ),
                  SearchableDropdownItem(
                    value: 'AIR',
                    label: l.insuranceTransportModeAir,
                  ),
                  SearchableDropdownItem(
                    value: 'ROAD',
                    label: l.insuranceTransportModeRoad,
                  ),
                ],
                onChanged: (v) {
                  controllers.transportMode = v ?? 'OCEAN';
                  onStateChanged();
                },
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              flex: 3,
              child: TextFormField(
                controller: controllers.carrierCtrl,
                decoration: InputDecoration(
                  labelText: l.insuranceFieldCarrier,
                  prefixIcon: const Icon(Icons.directions_boat_filled_rounded, size: 18),
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),

        // Vessel & Voyage & Tracking
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: controllers.vesselFlightCtrl,
                decoration: InputDecoration(
                  labelText: l.insuranceFieldVesselFlight,
                  isDense: true,
                ),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: controllers.voyageNoCtrl,
                decoration: InputDecoration(
                  labelText: l.freightBookingVoyageNoInput,
                  isDense: true,
                ),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: controllers.trackingRefCtrl,
                decoration: InputDecoration(
                  labelText: l.insuranceFieldBlTracking,
                  isDense: true,
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),

        // Ports
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: controllers.polCtrl,
                decoration: InputDecoration(
                  labelText: l.insuranceFieldPol,
                  prefixIcon: const Icon(Icons.flight_takeoff_rounded, size: 16),
                  isDense: true,
                ),
                validator: (v) => v == null || v.trim().isEmpty
                    ? (l.isArabic ? 'ميناء الشحن مطلوب' : 'POL is required')
                    : null,
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: controllers.podCtrl,
                decoration: InputDecoration(
                  labelText: l.insuranceFieldPod,
                  prefixIcon: const Icon(Icons.flight_land_rounded, size: 16),
                  isDense: true,
                ),
                validator: (v) => v == null || v.trim().isEmpty
                    ? (l.isArabic ? 'ميناء الوصول مطلوب' : 'POD is required')
                    : null,
              ),
            ),
          ],
        ),
      ],
    );
  }
}
