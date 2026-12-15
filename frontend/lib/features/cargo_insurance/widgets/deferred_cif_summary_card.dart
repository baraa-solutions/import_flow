import 'package:flutter/material.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../customs_clearance/widgets/customs_ui.dart';
import '../models/cargo_insurance_model.dart';

class DeferredCifSummaryCard extends StatelessWidget {
  final CargoInsuranceModel? certificate;
  final ShipmentCifSummaryModel? cifSummary;
  final String currency;
  final bool isLoading;
  final Object? error;

  const DeferredCifSummaryCard({
    super.key,
    required this.certificate,
    required this.cifSummary,
    required this.currency,
    required this.isLoading,
    this.error,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final cifEgp = cifSummary?.cifValueEgp ?? certificate?.cifValueEgp;
    final cifTarget = cifSummary?.cifValueTarget ?? certificate?.cifValue;
    final targetCcy = cifSummary?.targetCurrency ?? currency;
    final pct = certificate?.cifPremiumRatePct;

    return Container(
      key: const Key('deferredCifSummaryCard'),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.calculate_outlined, size: 16, color: AppTheme.cobalt),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  l.insuranceCifSummaryTitle,
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.bold,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                ),
              ),
              if (isLoading)
                const SizedBox(
                  width: 14,
                  height: 14,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
            ],
          ),
          const SizedBox(height: 8),
          if (error != null)
            Text(
              ApiErrorText.of(l, error),
              style: const TextStyle(fontSize: 11.5, color: AppTheme.orange),
            ),
          if (cifSummary != null) ...[
            Wrap(
              spacing: 14,
              runSpacing: 6,
              children: [
                Text(
                  '${l.insuranceInvoiceBreakdownLabel} ${CcFormat.money(cifSummary!.invoiceValueFc)} ${cifSummary!.invoiceCurrency}',
                  style: TextStyle(fontSize: 11.5, color: AppTheme.textSecondaryOf(context)),
                ),
                Text(
                  '${l.insuranceFreightBreakdownLabel} ${CcFormat.money(cifSummary!.freightCostFc)} ${cifSummary!.freightCurrency}',
                  style: TextStyle(fontSize: 11.5, color: AppTheme.textSecondaryOf(context)),
                ),
              ],
            ),
            const SizedBox(height: 6),
          ],
          Wrap(
            spacing: 16,
            runSpacing: 6,
            children: [
              if (cifEgp != null && cifEgp > 0)
                LtrText(
                  '${l.insuranceCifValueEgpLabel} ${CcFormat.money(cifEgp)} EGP',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                ),
              if (cifTarget != null && cifTarget > 0)
                LtrText(
                  '${l.insuranceCifValueTargetLabel(targetCcy)} ${CcFormat.money(cifTarget)} $targetCcy',
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: AppTheme.cobalt,
                  ),
                ),
              if (pct != null && pct > 0)
                AppStatusBadge(
                  label: '${l.insuranceCifPremiumPctLabel} ${pct.toStringAsFixed(3)}%',
                  severity: AppSeverity.info,
                  size: AppStatusBadgeSize.small,
                ),
            ],
          ),
        ],
      ),
    );
  }
}
