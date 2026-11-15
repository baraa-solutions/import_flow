import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../l10n/air_lcl_l10n.dart';

/// Form section for Air Freight specific details: flight number, airline code,
/// MAWB, HAWB, airport terminal name, and chargeable weight.
class AirFreightDetailsSection extends StatelessWidget {
  final TextEditingController flightNumberController;
  final TextEditingController airlineCodeController;
  final TextEditingController mawbController;
  final TextEditingController hawbController;
  final TextEditingController airportTerminalController;
  final TextEditingController chargeableWeightController;

  const AirFreightDetailsSection({
    super.key,
    required this.flightNumberController,
    required this.airlineCodeController,
    required this.mawbController,
    required this.hawbController,
    required this.airportTerminalController,
    required this.chargeableWeightController,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Container(
      decoration: AppTheme.cardDecorationOf(context),
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.flight, color: AppTheme.cobalt, size: 20),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  l.airFreightSectionTitle,
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: CustomTextField(
                  controller: flightNumberController,
                  label: l.flightNumberLabel,
                  hint: l.flightNumberHint,
                  icon: Icons.flight_land,
                  textDirection: TextDirection.ltr,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: CustomTextField(
                  controller: airlineCodeController,
                  label: l.airlineCodeLabel,
                  hint: l.airlineCodeHint,
                  icon: Icons.airplanemode_active,
                  textDirection: TextDirection.ltr,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: CustomTextField(
                  controller: mawbController,
                  label: l.masterAirWaybillLabel,
                  hint: l.masterAirWaybillHint,
                  icon: Icons.receipt_long,
                  textDirection: TextDirection.ltr,
                  suffixIcon: mawbController.text.trim().isNotEmpty
                      ? IconButton(
                          icon: const Icon(Icons.copy, size: 16),
                          onPressed: () => CopyHelper.copy(context, mawbController.text.trim()),
                        )
                      : null,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: CustomTextField(
                  controller: hawbController,
                  label: l.houseAirWaybillLabel,
                  hint: l.houseAirWaybillHint,
                  icon: Icons.receipt,
                  textDirection: TextDirection.ltr,
                  suffixIcon: hawbController.text.trim().isNotEmpty
                      ? IconButton(
                          icon: const Icon(Icons.copy, size: 16),
                          onPressed: () => CopyHelper.copy(context, hawbController.text.trim()),
                        )
                      : null,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                flex: 2,
                child: CustomTextField(
                  controller: airportTerminalController,
                  label: l.airportTerminalNameLabel,
                  hint: l.airportTerminalNameHint,
                  icon: Icons.warehouse,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                flex: 1,
                child: CustomTextField(
                  controller: chargeableWeightController,
                  label: l.chargeableWeightResult,
                  hint: '0.00',
                  icon: Icons.scale,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  textDirection: TextDirection.ltr,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
