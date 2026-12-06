import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../../system_parameters/providers/system_parameters_provider.dart';

/// Marine insurance valuation section.
class ConsultationCalcInsuranceSection extends StatelessWidget {
  final String insuranceOption;
  final ValueChanged<String> onInsuranceOptionChanged;
  final TextEditingController insuranceEgpController;
  final double? deemedInsurancePct;

  const ConsultationCalcInsuranceSection({
    super.key,
    required this.insuranceOption,
    required this.onInsuranceOptionChanged,
    required this.insuranceEgpController,
    this.deemedInsurancePct,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final egpLabel = l.financialSettlementCurrencyEgp;
    final isCustom = insuranceOption == 'Custom' || insuranceOption == 'actual';
    final selectedOption = isCustom ? 'Custom' : 'Deemed';
    final deemedRateText = (deemedInsurancePct != null && deemedInsurancePct! > 0)
        ? '${formatDeemedRatePct(deemedInsurancePct!)}%'
        : null;
    final deemedSegmentLabel = deemedRateText != null
        ? (l.isArabic ? 'حكمي ($deemedRateText)' : 'Deemed ($deemedRateText)')
        : (l.isArabic ? 'التأمين الحكمي (القياسي)' : 'Deemed (Standard)');
    final helperOption =
        deemedRateText ?? (l.isArabic ? 'نسبة النظام' : 'System Rate');

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: isDark
            ? AppTheme.orange.withValues(alpha: 0.12)
            : AppTheme.orangeLight.withValues(alpha: 0.4),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: isDark
              ? AppTheme.orange.withValues(alpha: 0.3)
              : AppTheme.orange,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.security, color: AppTheme.orange, size: 18),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  l.estimatedCustomsInsuranceRateLabel,
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: 13,
                    color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 16,
            runSpacing: 10,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              SegmentedButton<String>(
                segments: [
                  ButtonSegment(
                    value: 'Deemed',
                    label: Text(deemedSegmentLabel),
                  ),
                  ButtonSegment(
                    value: 'Custom',
                    label: Text(l.customInsuranceRate),
                  ),
                ],
                selected: {selectedOption},
                onSelectionChanged: (set) => onInsuranceOptionChanged(set.first),
                style: const ButtonStyle(
                  visualDensity: VisualDensity.compact,
                  tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                ),
              ),
              SizedBox(
                width: 320,
                child: TextFormField(
                  controller: insuranceEgpController,
                  readOnly: !isCustom,
                  keyboardType: TextInputType.number,
                  decoration: InputDecoration(
                    labelText: '${l.insuranceEgpLabel} ($egpLabel)',
                    hintText: !isCustom ? l.calculatedUponCalculation : null,
                    border: const OutlineInputBorder(),
                    filled: !isCustom,
                    fillColor: !isCustom
                        ? (isDark
                            ? AppTheme.darkElevatedSurface
                            : AppTheme.charcoalSurface)
                        : null,
                    helperText: !isCustom
                        ? l.autoCalculatedCandFInsuranceHelper(helperOption)
                        : null,
                    suffixIcon: IconButton(
                      icon: const Icon(Icons.copy, size: 16),
                      tooltip: l.copyTooltip,
                      onPressed: () {
                        if (insuranceEgpController.text.isNotEmpty) {
                          CopyHelper.copy(context, insuranceEgpController.text);
                        }
                      },
                    ),
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
