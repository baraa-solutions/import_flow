import 'package:flutter/material.dart';

import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/widgets/widgets.dart';
import 'package:frontend/features/cargo_insurance/models/cargo_insurance_model.dart';
import 'package:frontend/features/cargo_insurance/services/cargo_insurance_totals_helper.dart';
import 'package:frontend/features/customs_clearance/widgets/customs_ui.dart';

class DeferredArrivalAlertBanner extends StatelessWidget {
  final List<CargoInsuranceModel> arrivalAlertCertificates;
  final ValueChanged<CargoInsuranceModel>? onActivateNow;

  const DeferredArrivalAlertBanner({
    super.key,
    required this.arrivalAlertCertificates,
    this.onActivateNow,
  });

  @override
  Widget build(BuildContext context) {
    if (arrivalAlertCertificates.isEmpty) return const SizedBox.shrink();
    final l = context.l10n;
    final first = arrivalAlertCertificates.first;

    return Padding(
      padding: const EdgeInsetsDirectional.only(start: 16, end: 16, top: 6, bottom: 2),
      child: Container(
        key: const Key('deferredArrivalAlertBanner'),
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 10),
        decoration: BoxDecoration(
          color: AppTheme.severityBackgroundOf(context, AppSeverity.warning),
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(color: AppTheme.orange, width: 1.2),
        ),
        child: Row(
          children: [
            const Icon(Icons.notifications_active_outlined, color: AppTheme.orange, size: 20),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    l.insuranceArrivalAlertBannerTitle(arrivalAlertCertificates.length),
                    style: TextStyle(
                      fontSize: 12.5,
                      fontWeight: FontWeight.bold,
                      color: AppTheme.textPrimaryOf(context),
                    ),
                  ),
                  const SizedBox(height: 2),
                  LtrText(
                    '${first.certificateCode}${first.expectedIssuanceDate != null ? ' (${first.expectedIssuanceDate})' : ''}',
                    style: TextStyle(fontSize: 11.5, color: AppTheme.textSecondaryOf(context)),
                  ),
                ],
              ),
            ),
            if (onActivateNow != null) ...[
              const SizedBox(width: 10),
              CcUi.fit(
                AppButton(
                  key: const Key('arrivalAlertActivateBtn'),
                  label: l.insuranceActivateNowBtn,
                  icon: Icons.verified_rounded,
                  variant: AppButtonVariant.success,
                  size: AppButtonSize.small,
                  onPressed: () => onActivateNow!(first),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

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
    final insuredTotals = InsuranceTotalsHelper.computeInsuredTotals(certificates);
    final premiumTotals = InsuranceTotalsHelper.computePremiumTotals(certificates);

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
          value: InsuranceTotalsHelper.formatPerCurrencyTotals(insuredTotals),
          icon: Icons.account_balance_wallet_rounded,
          color: AppTheme.orange,
        ),
        MetricCardData(
          title: l.insuranceKpiTotalPremiums,
          value: InsuranceTotalsHelper.formatPerCurrencyTotals(premiumTotals),
          icon: Icons.payments_rounded,
          color: AppTheme.charcoal,
        ),
      ]),
    );
  }
}
