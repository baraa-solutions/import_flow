import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../customs_tariff/models/customs_tariff_model.dart';
import '../services/customs_declaration46_calculator.dart';
import 'form46_actual_column_card.dart';
import 'form46_column_cards.dart';

/// Three-column comparison panel for Form 46:
/// - Column A: Study-Time Estimate (Read-only, calm container)
/// - Column B: Revised Estimate (Inputs for 4-5 variables with instant recalculation)
/// - Column C: Nafeza Actual (Organised actual fields with Smart Nafeza extraction)
class Form46ThreeColumnPanel extends StatelessWidget {
  const Form46ThreeColumnPanel({
    super.key,
    required this.studyFigures,
    required this.appliedTariff,
    // Column B controllers & callbacks
    required this.revisedFxRateCtrl,
    required this.approvedFreightCtrl,
    required this.actualInsuranceCtrl,
    required this.dischargeExpensesCtrl,
    required this.newCustomsFeesCtrl,
    required this.revisedCifCtrl,
    required this.revisedDutyCtrl,
    required this.revisedVatCtrl,
    required this.revisedOtherFeesCtrl,
    required this.revisedTotalDutiesCtrl,
    required this.onRevisedVariableChanged,
    this.revisedIsLocalEstimate = false,
    this.revisedFxRateNote,
    // Column C controllers & callbacks
    required this.actualCifCtrl,
    required this.actualDutyCtrl,
    required this.actualVatCtrl,
    required this.actualOtherFeesCtrl,
    required this.actualTotalDutiesCtrl,
    required this.nafezaClaimNoCtrl,
    required this.nafezaClaimDateCtrl,
    required this.onActualComponentChanged,
    required this.onNafezaDataExtracted,
  });

  final Form46Figures? studyFigures;
  final CustomsTariffModel? appliedTariff;

  // Column B controllers
  final TextEditingController revisedFxRateCtrl;
  final TextEditingController approvedFreightCtrl;
  final TextEditingController actualInsuranceCtrl;
  final TextEditingController dischargeExpensesCtrl;
  final TextEditingController newCustomsFeesCtrl;
  final TextEditingController revisedCifCtrl;
  final TextEditingController revisedDutyCtrl;
  final TextEditingController revisedVatCtrl;
  final TextEditingController revisedOtherFeesCtrl;
  final TextEditingController revisedTotalDutiesCtrl;
  final VoidCallback onRevisedVariableChanged;
  final bool revisedIsLocalEstimate;
  final String? revisedFxRateNote;

  // Column C controllers
  final TextEditingController actualCifCtrl;
  final TextEditingController actualDutyCtrl;
  final TextEditingController actualVatCtrl;
  final TextEditingController actualOtherFeesCtrl;
  final TextEditingController actualTotalDutiesCtrl;
  final TextEditingController nafezaClaimNoCtrl;
  final TextEditingController nafezaClaimDateCtrl;
  final VoidCallback onActualComponentChanged;
  final ValueChanged<Map<String, dynamic>> onNafezaDataExtracted;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final colA = Form46StudyColumnCard(
      studyFigures: studyFigures,
      appliedTariff: appliedTariff,
    );
    final colB = Form46RevisedColumnCard(
      revisedFxRateCtrl: revisedFxRateCtrl,
      approvedFreightCtrl: approvedFreightCtrl,
      actualInsuranceCtrl: actualInsuranceCtrl,
      dischargeExpensesCtrl: dischargeExpensesCtrl,
      newCustomsFeesCtrl: newCustomsFeesCtrl,
      revisedCifCtrl: revisedCifCtrl,
      revisedDutyCtrl: revisedDutyCtrl,
      revisedVatCtrl: revisedVatCtrl,
      revisedOtherFeesCtrl: revisedOtherFeesCtrl,
      revisedTotalDutiesCtrl: revisedTotalDutiesCtrl,
      onRevisedVariableChanged: onRevisedVariableChanged,
      revisedIsLocalEstimate: revisedIsLocalEstimate,
      revisedFxRateNote: revisedFxRateNote,
    );
    final colC = Form46ActualColumnCard(
      actualCifCtrl: actualCifCtrl,
      actualDutyCtrl: actualDutyCtrl,
      actualVatCtrl: actualVatCtrl,
      actualOtherFeesCtrl: actualOtherFeesCtrl,
      actualTotalDutiesCtrl: actualTotalDutiesCtrl,
      nafezaClaimNoCtrl: nafezaClaimNoCtrl,
      nafezaClaimDateCtrl: nafezaClaimDateCtrl,
      onActualComponentChanged: onActualComponentChanged,
      onNafezaDataExtracted: onNafezaDataExtracted,
    );

    return SelectionArea(
      child: Container(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: Theme.of(context).dividerColor.withValues(alpha: 0.3),
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              decoration: BoxDecoration(
                color: AppTheme.cobalt.withValues(alpha: 0.08),
                borderRadius: const BorderRadius.vertical(top: Radius.circular(11)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.table_chart_outlined, color: AppTheme.cobalt, size: 20),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      l.form46ThreeColumnComparisonTitle,
                      style: const TextStyle(
                        fontWeight: FontWeight.bold,
                        fontSize: 15,
                        color: AppTheme.cobalt,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.all(16),
              child: LayoutBuilder(
                builder: (context, constraints) {
                  if (constraints.maxWidth >= 960) {
                    return Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(child: colA),
                        const SizedBox(width: 16),
                        Expanded(child: colB),
                        const SizedBox(width: 16),
                        Expanded(child: colC),
                      ],
                    );
                  }
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      colA,
                      const SizedBox(height: 20),
                      colB,
                      const SizedBox(height: 20),
                      colC,
                    ],
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}
