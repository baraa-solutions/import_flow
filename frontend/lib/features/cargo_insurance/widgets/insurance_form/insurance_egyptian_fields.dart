import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../system_parameters/providers/system_parameters_provider.dart';
import 'insurance_form_controllers.dart';

class InsuranceEgyptianFields extends StatelessWidget {
  final InsuranceFormControllers controllers;
  final VoidCallback onLiveCalc;
  final VoidCallback onStateChanged;
  final double? deemedRatePct;

  const InsuranceEgyptianFields({
    super.key,
    required this.controllers,
    required this.onLiveCalc,
    required this.onStateChanged,
    this.deemedRatePct,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isAr = l.isArabic;
    final rateLabel = (deemedRatePct != null && deemedRatePct! > 0)
        ? '${formatDeemedRatePct(deemedRatePct!)}%'
        : null;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Uninsured Toggle Banner
        Container(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 8),
          decoration: BoxDecoration(
            color: controllers.isUninsured
                ? AppTheme.orange.withValues(alpha: 0.1)
                : AppTheme.surfaceAltOf(context),
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            border: Border.all(
              color: controllers.isUninsured ? AppTheme.orange : AppTheme.borderOf(context),
            ),
          ),
          child: Row(
            children: [
              Checkbox(
                value: controllers.isUninsured,
                activeColor: AppTheme.orange,
                onChanged: (val) {
                  controllers.isUninsured = val ?? false;
                  onStateChanged();
                  onLiveCalc();
                },
              ),
              const SizedBox(width: 6),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      isAr
                          ? (rateLabel != null
                              ? 'شحنة بدون وثيقة تأمين فعلية (تأمين حكمي $rateLabel)'
                              : 'شحنة بدون وثيقة تأمين فعلية (تأمين حكمي)')
                          : (rateLabel != null
                              ? 'Uninsured Shipment (Deemed Customs Insurance $rateLabel)'
                              : 'Uninsured Shipment (Deemed Customs Insurance)'),
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.bold,
                        color: controllers.isUninsured ? AppTheme.orange : AppTheme.textPrimaryOf(context),
                      ),
                    ),
                    Text(
                      isAr
                          ? 'تطبيق نسبة التأمين الحكمي الجمركي دون إصدار وثيقة تأمين تجارية'
                          : (rateLabel != null
                              ? 'Applies deemed customs rate ($rateLabel) without issuing commercial policy'
                              : 'Applies deemed customs rate without issuing commercial policy'),
                      style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context)),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 10),

        // Mixed Currency Settlement (Invoice Currency & Freight Currency)
        Row(
          children: [
            Expanded(
              child: SearchableDropdownField<String>(
                value: controllers.currency,
                labelText: l.insuranceFieldCurrency,
                hintText: l.insuranceFieldCurrencyHint,
                isDense: true,
                items: ['USD', 'EUR', 'GBP', 'EGP', 'CNY', 'AED']
                    .map((c) => SearchableDropdownItem(value: c, label: c))
                    .toList(),
                onChanged: (v) {
                  controllers.currency = v ?? 'USD';
                  onStateChanged();
                  onLiveCalc();
                },
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: controllers.exchangeRateCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: isAr ? 'سعر صرف الفاتورة (جم)' : 'Invoice Rate (EGP)',
                  isDense: true,
                ),
                onChanged: (_) => onLiveCalc(),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),

        Row(
          children: [
            Expanded(
              child: SearchableDropdownField<String>(
                value: controllers.freightCurrency ?? controllers.currency,
                labelText: isAr ? 'عملة النولون' : 'Freight Currency',
                isDense: true,
                items: ['USD', 'EUR', 'GBP', 'EGP']
                    .map((c) => SearchableDropdownItem(value: c, label: c))
                    .toList(),
                onChanged: (v) {
                  controllers.freightCurrency = v;
                  onStateChanged();
                  onLiveCalc();
                },
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: controllers.freightExchangeRateCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: isAr ? 'سعر صرف النولون (جم)' : 'Freight Rate (EGP)',
                  isDense: true,
                ),
                onChanged: (_) => onLiveCalc(),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),

        // Custom Net Premium (EGP) or Rate
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: controllers.netPremiumEgpCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: isAr ? 'القسط الصافي المتفق عليه (جم)' : 'Agreed Net Premium (EGP)',
                  isDense: true,
                  hintText: isAr ? 'اختياري: قسط مقطوع' : 'Optional flat net',
                ),
                onChanged: (_) => onLiveCalc(),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: controllers.customPremiumRateCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: isAr ? 'معدل قسط إقرار الوثيقة %' : 'Open Cover Rate %',
                  isDense: true,
                  hintText: 'e.g. 0.00102',
                ),
                onChanged: (_) => onLiveCalc(),
              ),
            ),
          ],
        ),
      ],
    );
  }
}
