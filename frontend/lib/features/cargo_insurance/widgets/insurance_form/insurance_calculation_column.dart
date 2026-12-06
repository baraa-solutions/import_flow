import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../system_parameters/providers/system_parameters_provider.dart';
import '../../models/cargo_insurance_model.dart';
import 'insurance_form_controllers.dart';

class InsuranceCalculationColumn extends StatelessWidget {
  final InsuranceFormControllers controllers;
  final InsuranceCalculationResultModel? calculationPreview;
  final String? calcError;

  const InsuranceCalculationColumn({
    super.key,
    required this.controllers,
    this.calculationPreview,
    this.calcError,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isAr = l.isArabic;
    final currency = controllers.currency;

    return Container(
      padding: const EdgeInsetsDirectional.all(16),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusLg),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            l.insuranceSecBreakdownTitle,
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.textPrimaryOf(context)),
          ),
          const SizedBox(height: 12),

          if (calcError != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(calcError!, style: const TextStyle(color: AppTheme.crimson, fontSize: 12)),
            ),
          if (calculationPreview != null) ...[
            if (calculationPreview!.isUninsured) ...[
              Builder(
                builder: (context) {
                  final deemedPct = calculationPreview!.deemedInsuranceRate > 0
                      ? '${formatDeemedRatePct(calculationPreview!.deemedInsuranceRate * 100)}%'
                      : null;
                  return Container(
                    margin: const EdgeInsetsDirectional.only(bottom: 12),
                    padding: const EdgeInsetsDirectional.all(12),
                    decoration: BoxDecoration(
                      color: AppTheme.orange.withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: AppTheme.orange),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            const Icon(Icons.info_outline, color: AppTheme.orange, size: 18),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                isAr
                                    ? (deemedPct != null
                                        ? 'شحنة بدون وثيقة تأمين تجارية (تأمين حكمي $deemedPct)'
                                        : 'شحنة بدون وثيقة تأمين تجارية (تأمين حكمي)')
                                    : (deemedPct != null
                                        ? 'Uninsured Shipment (Deemed Customs Insurance $deemedPct)'
                                        : 'Uninsured Shipment (Deemed Customs Insurance)'),
                                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12.5, color: AppTheme.orange),
                              ),
                            ),
                          ],
                        ),
                        const Divider(height: 14),
                        _buildBreakdownRow(
                          isAr ? 'قيمة C&F بالجنيه:' : 'C&F Base (EGP):',
                          '${calculationPreview!.cifValueEgp.toStringAsFixed(2)} جم',
                        ),
                        const SizedBox(height: 4),
                        _buildBreakdownRow(
                          isAr ? 'نسبة التأمين الحكمي:' : 'Deemed Rate:',
                          deemedPct ?? (isAr ? 'حسب إعدادات النظام' : 'Per System Settings'),
                        ),
                        const SizedBox(height: 4),
                        _buildBreakdownRow(
                          isAr ? 'مبلغ التأمين الحكمي الجمركي:' : 'Deemed Insurance (EGP):',
                          '${calculationPreview!.deemedInsuranceAmountEgp.toStringAsFixed(2)} جم',
                          isBold: true,
                          valueColor: AppTheme.orange,
                        ),
                        const Divider(height: 12),
                        _buildBreakdownRow(
                          isAr ? 'القسط المسدد لشركة التأمين:' : 'Payable to Insurer:',
                          '0.00 جم',
                          isBold: true,
                          valueColor: AppTheme.emerald,
                        ),
                      ],
                    ),
                  );
                },
              ),
            ] else
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: AppTheme.surfaceOf(context),
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: AppTheme.borderOf(context)),
                  boxShadow: [
                    BoxShadow(color: AppTheme.black.withValues(alpha: 0.04), blurRadius: 4, offset: const Offset(0, 2)),
                  ],
                ),
                child: Column(
                  children: [
                    _buildBreakdownRow(
                      l.insuranceBreakdownCifBase,
                      '${calculationPreview!.cifValue.toStringAsFixed(2)} $currency',
                      isBold: false,
                    ),
                    const Divider(height: 10),
                    _buildBreakdownRow(
                      l.insuranceBreakdownInsuredValue,
                      '${calculationPreview!.insuredValue.toStringAsFixed(2)} $currency',
                      isBold: true,
                      valueColor: AppTheme.cobalt,
                    ),
                    const Divider(height: 10),
                    _buildBreakdownRow(
                      l.insuranceBreakdownBasePremium((calculationPreview!.baseRate * 100).toStringAsFixed(2)),
                      '${calculationPreview!.basePremium.toStringAsFixed(2)} $currency',
                      isBold: false,
                    ),
                    if (controllers.includeWarAndStrikes) ...[
                      const SizedBox(height: 4),
                      _buildBreakdownRow(
                        l.insuranceBreakdownWarStrikes,
                        '+ ${calculationPreview!.warStrikesPremium.toStringAsFixed(2)} $currency',
                        isBold: false,
                        valueColor: AppTheme.orange,
                      ),
                    ],
                    const Divider(height: 10),

                    // Egyptian Statutory Settlement (Delta Blueprint)
                    Container(
                      padding: const EdgeInsetsDirectional.all(8),
                      decoration: BoxDecoration(
                        color: AppTheme.surfaceAltOf(context),
                        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            isAr ? '🏛️ التسوية بالجنيه (نموذج الدلتا للتأمين):' : '🏛️ EGP Settlement (Delta Model):',
                            style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                          ),
                          const SizedBox(height: 4),
                          _buildBreakdownRow(
                            isAr ? 'المبلغ التأميني بالجنيه:' : 'Insured EGP:',
                            '${calculationPreview!.insuredValueEgp.toStringAsFixed(2)} جم',
                            fontSize: 11.5,
                          ),
                          _buildBreakdownRow(
                            isAr ? 'القسط الصافي بالجنيه:' : 'Net Premium EGP:',
                            '${calculationPreview!.netPremiumEgp.toStringAsFixed(2)} جم',
                            fontSize: 11.5,
                          ),
                          _buildBreakdownRow(
                            isAr ? 'الدمغة النسبية (~5.5%):' : 'Stamp Duty (~5.5%):',
                            '+ ${calculationPreview!.stampDutyEgp.toStringAsFixed(2)} جم',
                            fontSize: 11,
                          ),
                          _buildBreakdownRow(
                            isAr ? 'الضريبة النوعية:' : 'Specific Tax:',
                            '+ ${calculationPreview!.specificTaxEgp.toStringAsFixed(2)} جم',
                            fontSize: 11,
                          ),
                          _buildBreakdownRow(
                            isAr ? 'رسوم إشراف ورقابة (0.9%):' : 'Supervisory Fee (0.9%):',
                            '+ ${calculationPreview!.supervisoryFeesEgp.toStringAsFixed(2)} جم',
                            fontSize: 11,
                          ),
                          _buildBreakdownRow(
                            isAr ? 'مصاريف إصدار الوثيقة:' : 'Issuance Fee:',
                            '+ ${calculationPreview!.issuanceFeeEgp.toStringAsFixed(2)} جم',
                            fontSize: 11,
                          ),
                        ],
                      ),
                    ),

                    const Divider(height: 14, thickness: 1.5),
                    _buildBreakdownRow(
                      isAr ? 'إجمالي القسط المسدد بالجنيه:' : 'Total Payable (EGP):',
                      '${calculationPreview!.totalPremiumEgp.toStringAsFixed(2)} جم',
                      isBold: true,
                      valueColor: AppTheme.emerald,
                      fontSize: 13.5,
                    ),
                  ],
                ),
              ),
          ],
          const SizedBox(height: 16),

          // Cargo Specifications
          Text(
            l.insuranceSecCargoSpecs,
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: AppTheme.textPrimaryOf(context)),
          ),
          const SizedBox(height: 6),
          TextFormField(
            controller: controllers.goodsDescCtrl,
            maxLines: 2,
            decoration: InputDecoration(
              labelText: l.insuranceFieldGoodsDesc,
              hintText: l.insuranceFieldGoodsDescHint,
            ),
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: TextFormField(
                  controller: controllers.packageCountCtrl,
                  keyboardType: TextInputType.number,
                  decoration: InputDecoration(
                    labelText: l.insuranceFieldPackagesCount,
                    isDense: true,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: TextFormField(
                  controller: controllers.grossWeightCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(
                    labelText: l.insuranceFieldGrossWeight,
                    isDense: true,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
        ],
      ),
    );
  }

  Widget _buildBreakdownRow(
    String label,
    String value, {
    bool isBold = false,
    Color? valueColor,
    double fontSize = 12,
  }) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Expanded(
          child: Text(
            label,
            style: TextStyle(
              fontSize: fontSize,
              fontWeight: isBold ? FontWeight.bold : FontWeight.normal,
            ),
          ),
        ),
        const SizedBox(width: 8),
        Text(
          value,
          style: TextStyle(
            fontSize: fontSize,
            fontWeight: isBold ? FontWeight.bold : FontWeight.w600,
            color: valueColor,
          ),
        ),
      ],
    );
  }
}
