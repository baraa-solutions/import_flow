import 'package:flutter/material.dart';

import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/widgets/widgets.dart';
import 'package:frontend/features/cargo_insurance/models/cargo_insurance_model.dart';
import 'package:frontend/features/customs_clearance/widgets/customs_ui.dart';

class CargoInsuranceMetricsStrip extends StatelessWidget {
  final List<CargoInsuranceModel> certificates;

  const CargoInsuranceMetricsStrip({
    super.key,
    required this.certificates,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final totalCount = certificates.length;
    final issuedCount = certificates.where((c) => c.status == 'ISSUED').length;
    final totalInsuredValue = certificates.fold<double>(0.0, (sum, c) => sum + c.insuredValue);
    final totalPremiumsPaid = certificates.fold<double>(0.0, (sum, c) => sum + c.totalPayablePremium);

    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: CcUi.metrics([
        MetricCardData(
          title: l.insuranceKpiTotalPolicies,
          value: '$totalCount',
          icon: Icons.shield_rounded,
          color: AppTheme.cobalt,
        ),
        MetricCardData(
          title: l.insuranceKpiIssuedValid,
          value: '$issuedCount',
          icon: Icons.check_circle_rounded,
          color: AppTheme.emerald,
        ),
        MetricCardData(
          title: l.insuranceKpiTotalInsured,
          value: '\$${totalInsuredValue.toStringAsFixed(0)}',
          icon: Icons.account_balance_wallet_rounded,
          color: AppTheme.orange,
        ),
        MetricCardData(
          title: l.insuranceKpiTotalPremiums,
          value: '\$${totalPremiumsPaid.toStringAsFixed(0)}',
          icon: Icons.payments_rounded,
          color: AppTheme.charcoal,
        ),
      ]),
    );
  }
}
