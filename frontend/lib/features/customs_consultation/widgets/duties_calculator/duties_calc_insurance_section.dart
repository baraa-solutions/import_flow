import 'package:flutter/material.dart';

import '../consultation_calc/consultation_calc_insurance_section.dart';

/// Marine insurance valuation parameters container.
class DutiesCalcInsuranceSection extends StatelessWidget {
  final String insuranceOption;
  final ValueChanged<String> onInsuranceOptionChanged;
  final TextEditingController insuranceEgpController;
  final double? deemedInsurancePct;

  const DutiesCalcInsuranceSection({
    super.key,
    required this.insuranceOption,
    required this.onInsuranceOptionChanged,
    required this.insuranceEgpController,
    this.deemedInsurancePct,
  });

  @override
  Widget build(BuildContext context) {
    return ConsultationCalcInsuranceSection(
      insuranceOption: insuranceOption,
      onInsuranceOptionChanged: onInsuranceOptionChanged,
      insuranceEgpController: insuranceEgpController,
      deemedInsurancePct: deemedInsurancePct,
    );
  }
}
