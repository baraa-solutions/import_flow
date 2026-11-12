import 'package:flutter/material.dart';

import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/widgets/widgets.dart';

import 'evaluator/acid_compliance_feasibility_banner.dart';
import 'evaluator/postal_savings_breakdown_card.dart';

/// Standalone Postal Parcel Feasibility Simulator (50kg / $2000 standard)
class ShippingScenarioFeasibilitySimulator extends StatefulWidget {
  final bool isDark;
  final bool isArabic;

  const ShippingScenarioFeasibilitySimulator({
    super.key,
    required this.isDark,
    required this.isArabic,
  });

  @override
  State<ShippingScenarioFeasibilitySimulator> createState() =>
      _ShippingScenarioFeasibilitySimulatorState();
}

class _ShippingScenarioFeasibilitySimulatorState
    extends State<ShippingScenarioFeasibilitySimulator> {
  bool _showFeasibilitySimulator = false;
  late final TextEditingController _simWeightController;
  late final TextEditingController _simValueController;

  @override
  void initState() {
    super.initState();
    _simWeightController = TextEditingController(text: '35.0');
    _simValueController = TextEditingController(text: '1200.0');
    _simWeightController.addListener(_onSimValuesChanged);
    _simValueController.addListener(_onSimValuesChanged);
  }

  void _onSimValuesChanged() {
    setState(() {});
  }

  @override
  void dispose() {
    _simWeightController.removeListener(_onSimValuesChanged);
    _simValueController.removeListener(_onSimValuesChanged);
    _simWeightController.dispose();
    _simValueController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final isDark = widget.isDark;
    final isArabic = widget.isArabic;
    final simWeight = double.tryParse(_simWeightController.text.trim()) ?? 0.0;
    final simValue = double.tryParse(_simValueController.text.trim()) ?? 0.0;

    return Container(
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: isDark ? AppTheme.darkBorder : AppTheme.borderOf(context),
        ),
      ),
      padding: const EdgeInsetsDirectional.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(
                Icons.rule_folder_outlined,
                color: AppTheme.cobalt,
                size: 18,
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  isArabic
                      ? 'محاكي الجدوى الجمركية وإعفاء البريد السريع (معيار 50 كجم / 2000 دولار)'
                      : 'ACID Compliance & Courier Exemption Feasibility Simulator',
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.bold,
                    color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                  ),
                ),
              ),
              AppButton(
                label: _showFeasibilitySimulator
                    ? (isArabic ? 'إخفاء المحاكي' : 'Hide Simulator')
                    : (isArabic ? 'فتح المحاكي' : 'Open Simulator'),
                icon: _showFeasibilitySimulator ? Icons.expand_less : Icons.tune,
                variant: AppButtonVariant.secondary,
                size: AppButtonSize.small,
                onPressed: () => setState(() => _showFeasibilitySimulator = !_showFeasibilitySimulator),
              ),
            ],
          ),
          if (_showFeasibilitySimulator) ...[
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: CustomTextField(
                    controller: _simWeightController,
                    label: isArabic ? 'الوزن القائم (كجم)' : 'Gross Weight (kg)',
                    hint: '35.0',
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    textDirection: TextDirection.ltr,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: CustomTextField(
                    controller: _simValueController,
                    label: isArabic ? 'القيمة الجمركية (دولار)' : 'Customs Value (\$ USD)',
                    hint: '1200.0',
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    textDirection: TextDirection.ltr,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            AcidComplianceFeasibilityBanner(
              grossWeightKg: simWeight,
              customsValueUsd: simValue,
            ),
            if (simWeight <= 50.0 && simValue <= 2000.0) ...[
              const SizedBox(height: 12),
              PostalSavingsBreakdownCard(
                grossWeightKg: simWeight,
                customsValueUsd: simValue,
              ),
            ],
          ],
        ],
      ),
    );
  }
}
