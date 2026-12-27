import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../customs_tariff/models/customs_tariff_model.dart';
import '../services/customs_declaration46_calculator.dart';
import 'form46_column_primitives.dart';
import 'idoc_ui_b.dart';

/// Column A: Study-Time Estimate (Read-only, calm container).
class Form46StudyColumnCard extends StatelessWidget {
  const Form46StudyColumnCard({
    super.key,
    required this.studyFigures,
    required this.appliedTariff,
  });

  final Form46Figures? studyFigures;
  final CustomsTariffModel? appliedTariff;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = AppTheme.isDark(context);
    final sf = studyFigures;
    final tariff = appliedTariff;

    final dutyRateText = sf?.dutyRate != null
        ? '${sf!.dutyRate!.toStringAsFixed(1)}%'
        : (tariff != null ? '${tariff.customsDutyRate}%' : '—');
    final vatRateText = sf?.vatRate != null
        ? '${sf!.vatRate!.toStringAsFixed(1)}%'
        : (tariff != null ? '${tariff.vatRate}%' : '—');

    return Container(
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkInputBackground : AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: Theme.of(context).dividerColor.withValues(alpha: 0.3)),
      ),
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Form46ColumnHeader(
            icon: Icons.history_edu_outlined,
            iconColor: AppTheme.charcoal,
            badgeColor: AppTheme.charcoal.withValues(alpha: 0.15),
            badgeText: l.form46ColumnABadge,
            title: l.form46ColStudyEstimate,
            subtitle: l.form46ColStudyEstimateSub,
          ),
          const SizedBox(height: 14),
          Form46ReadOnlyRow(
            label: l.customsDeclFxRateLabel,
            value: sf?.exchangeRate != null
                ? '${sf!.exchangeRate!.toStringAsFixed(4)} ${l.egpCurrency}'
                : l.idocBMissing,
          ),
          Form46ReadOnlyRow(
            label: l.customsDeclFobForeignLabel,
            value: sf?.fobForeign != null ? IdocBFormat.money(sf!.fobForeign!) : l.idocBMissing,
          ),
          Form46ReadOnlyRow(
            label: l.customsDeclCifValueLabel,
            value: sf?.cifEgp != null ? '${IdocBFormat.money(sf!.cifEgp!)} ${l.egpCurrency}' : l.idocBMissing,
          ),
          Form46ReadOnlyRow(
            label: '${l.customsDeclImportDutyLabel} ($dutyRateText)',
            value: sf?.importDutyEgp != null
                ? '${IdocBFormat.money(sf!.importDutyEgp!)} ${l.egpCurrency}'
                : l.idocBMissing,
          ),
          Form46ReadOnlyRow(
            label: '${l.customsDeclVatLabel} ($vatRateText)',
            value: sf?.vatEgp != null ? '${IdocBFormat.money(sf!.vatEgp!)} ${l.egpCurrency}' : l.idocBMissing,
          ),
          Form46ReadOnlyRow(
            label: l.customsDeclDevFeeLabel,
            value: sf?.otherFeesEgp != null
                ? '${IdocBFormat.money(sf!.otherFeesEgp!)} ${l.egpCurrency}'
                : l.idocBMissing,
          ),
          const Divider(height: 20),
          Form46ReadOnlyTotalRow(
            label: l.customsDeclTotalDutiesLabel,
            value: sf?.totalDutiesEgp != null
                ? '${IdocBFormat.money(sf!.totalDutiesEgp!)} ${l.egpCurrency}'
                : l.idocBMissing,
            color: AppTheme.charcoal,
          ),
        ],
      ),
    );
  }
}

/// Column B: Revised Estimate (Operational inputs with instant recalculation).
class Form46RevisedColumnCard extends StatelessWidget {
  const Form46RevisedColumnCard({
    super.key,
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
  });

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

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = AppTheme.isDark(context);

    return Container(
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkInputBackground : AppTheme.surfaceOf(context),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: AppTheme.cobalt.withValues(alpha: 0.35),
          width: 1.2,
        ),
      ),
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Form46ColumnHeader(
            icon: Icons.calculate_outlined,
            iconColor: AppTheme.cobalt,
            badgeColor: AppTheme.cobalt.withValues(alpha: 0.12),
            badgeText: l.form46ColumnBBadge,
            title: l.form46ColRevisedEstimate,
            subtitle: l.form46ColRevisedEstimateSub,
            extraBadge: revisedIsLocalEstimate
                ? Container(
                    key: const Key('form46LocalEstimateBadge'),
                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                    decoration: BoxDecoration(
                      color: AppTheme.severityBackgroundOf(context, AppSeverity.warning),
                      borderRadius: BorderRadius.circular(4),
                      border: Border.all(
                        color: AppTheme.severityForegroundOf(context, AppSeverity.warning)
                            .withValues(alpha: 0.5),
                      ),
                    ),
                    child: Text(
                      l.form46LocalEstimateBadge,
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.bold,
                        color: AppTheme.severityForegroundOf(context, AppSeverity.warning),
                      ),
                    ),
                  )
                : null,
          ),
          const SizedBox(height: 12),
          Form46ColumnInputField(
            fieldKey: const Key('form46RevisedFxRateField'),
            label: l.form46VarExchangeRate,
            controller: revisedFxRateCtrl,
            onChanged: (_) => onRevisedVariableChanged(),
            suffix: l.egpCurrency,
            icon: Icons.currency_exchange,
          ),
          if (revisedFxRateNote != null && revisedFxRateNote!.trim().isNotEmpty) ...[
            const SizedBox(height: 4),
            Padding(
              padding: const EdgeInsetsDirectional.only(start: 4),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.info_outline_rounded, size: 13, color: AppTheme.textMutedOf(context)),
                  const SizedBox(width: 4),
                  Expanded(
                    child: Text(
                      revisedFxRateNote!,
                      key: const Key('form46RevisedFxRateNote'),
                      style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context)),
                    ),
                  ),
                ],
              ),
            ),
          ],
          const SizedBox(height: 8),
          Form46ColumnInputField(
            label: l.form46VarApprovedFreight,
            controller: approvedFreightCtrl,
            onChanged: (_) => onRevisedVariableChanged(),
            suffix: l.egpCurrency,
            icon: Icons.directions_boat_outlined,
          ),
          const SizedBox(height: 8),
          Form46ColumnInputField(
            label: l.form46VarActualInsurance,
            controller: actualInsuranceCtrl,
            onChanged: (_) => onRevisedVariableChanged(),
            suffix: l.egpCurrency,
            icon: Icons.shield_outlined,
          ),
          const SizedBox(height: 8),
          Form46ColumnInputField(
            label: l.form46VarDischargeDemurrage,
            controller: dischargeExpensesCtrl,
            onChanged: (_) => onRevisedVariableChanged(),
            suffix: l.egpCurrency,
            icon: Icons.local_shipping_outlined,
          ),
          const SizedBox(height: 8),
          Form46ColumnInputField(
            label: l.form46VarNewFees,
            controller: newCustomsFeesCtrl,
            onChanged: (_) => onRevisedVariableChanged(),
            suffix: l.egpCurrency,
            icon: Icons.add_circle_outline,
          ),
          const SizedBox(height: 12),
          Form46ReadOnlyRow(
            label: l.customsDeclCifValueLabel,
            value: revisedCifCtrl.text.isNotEmpty ? '${revisedCifCtrl.text} ${l.egpCurrency}' : l.idocBMissing,
          ),
          Form46ReadOnlyRow(
            label: l.customsDeclImportDutyLabel,
            value: revisedDutyCtrl.text.isNotEmpty ? '${revisedDutyCtrl.text} ${l.egpCurrency}' : l.idocBMissing,
          ),
          Form46ReadOnlyRow(
            label: l.customsDeclVatLabel,
            value: revisedVatCtrl.text.isNotEmpty ? '${revisedVatCtrl.text} ${l.egpCurrency}' : l.idocBMissing,
          ),
          Form46ReadOnlyRow(
            label: l.customsDeclDevFeeLabel,
            value: revisedOtherFeesCtrl.text.isNotEmpty
                ? '${revisedOtherFeesCtrl.text} ${l.egpCurrency}'
                : l.idocBMissing,
          ),
          const Divider(height: 20),
          Form46ReadOnlyTotalRow(
            label: l.customsDeclTotalDutiesLabel,
            value: revisedTotalDutiesCtrl.text.isNotEmpty
                ? '${revisedTotalDutiesCtrl.text} ${l.egpCurrency}'
                : l.idocBMissing,
            color: AppTheme.cobalt,
          ),
        ],
      ),
    );
  }
}
