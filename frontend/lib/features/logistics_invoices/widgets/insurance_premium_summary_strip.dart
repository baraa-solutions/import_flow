import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';

/// Displays the Egyptian marine insurance calculation breakdown
/// (base premium FX/EGP, 0.1% stamp duty, 12% FRA fee, net payable EGP).
class InsurancePremiumSummaryStrip extends StatelessWidget {
  final bool isArabic;
  final String? currency;
  final double? premiumAmountFx;
  final double? premiumAmountEgp;
  final double? stampDutyEgp;
  final double? supervisoryFeeEgp;
  final double? netPremiumEgp;

  const InsurancePremiumSummaryStrip({
    super.key,
    required this.isArabic,
    required this.currency,
    required this.premiumAmountFx,
    required this.premiumAmountEgp,
    required this.stampDutyEgp,
    required this.supervisoryFeeEgp,
    required this.netPremiumEgp,
  });

  @override
  Widget build(BuildContext context) {
    final naLabel = isArabic ? 'غير متاح' : 'N/A';
    final egpUnit = isArabic ? 'ج.م' : 'EGP';
    final fxText = premiumAmountFx != null && currency != null && currency!.isNotEmpty
        ? '${premiumAmountFx!.toStringAsFixed(2)} $currency'
        : '—';

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.3)),
      ),
      child: Column(
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Expanded(
                child: _MetricItem(
                  label: isArabic ? 'قسط الأساس (أجنبي)' : 'Base Premium (FX)',
                  value: fxText,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: _MetricItem(
                  label: isArabic ? 'قسط الأساس (ج.م)' : 'Base Premium (EGP)',
                  value: premiumAmountEgp != null
                      ? '${premiumAmountEgp!.toStringAsFixed(2)} $egpUnit'
                      : naLabel,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: _MetricItem(
                  label: isArabic ? 'دمغة نسبية (0.1%)' : 'Stamp Duty (0.1%)',
                  value: stampDutyEgp != null
                      ? '${stampDutyEgp!.toStringAsFixed(2)} $egpUnit'
                      : naLabel,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: _MetricItem(
                  label: isArabic ? 'رسوم الرقابة (12%)' : 'FRA Fee (12%)',
                  value: supervisoryFeeEgp != null
                      ? '${supervisoryFeeEgp!.toStringAsFixed(2)} $egpUnit'
                      : naLabel,
                ),
              ),
            ],
          ),
          const Divider(height: 16),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                isArabic ? 'إجمالي قسط التأمين والرسوم المستحقة:' : 'Net Payable Premium:',
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
              ),
              Text(
                netPremiumEgp != null ? '${netPremiumEgp!.toStringAsFixed(2)} $egpUnit' : naLabel,
                style: TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.bold,
                  color: netPremiumEgp != null
                      ? AppTheme.emeraldTextOf(context)
                      : AppTheme.crimsonTextOf(context),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _MetricItem extends StatelessWidget {
  final String label;
  final String value;

  const _MetricItem({
    required this.label,
    required this.value,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: TextStyle(fontSize: 11, color: AppTheme.textMutedOf(context)),
        ),
        const SizedBox(height: 2),
        Text(
          value,
          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
        ),
      ],
    );
  }
}
