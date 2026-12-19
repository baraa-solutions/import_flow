import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../customs_tariff/models/customs_tariff_model.dart';
import '../../services/customs_declaration46_calculator.dart';
import '../form46_variance_bar.dart';
import 'declaration46_calculation_helper.dart';
import 'declaration46_form_controllers.dart';
import 'declaration46_form_service.dart';

class Declaration46SaveDelegate {
  static Future<void> selectSubmissionDate({
    required BuildContext context,
    required DateTime currentDate,
    required ValueChanged<DateTime> onDatePicked,
  }) async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: currentDate,
      firstDate: now.subtract(const Duration(days: 365)),
      lastDate: now.add(const Duration(days: 30)),
    );
    if (picked != null) {
      onDatePicked(picked);
    }
  }

  static Future<bool> saveDeclaration46({
    required BuildContext context,
    required WidgetRef ref,
    required AppLocalizations l,
    required GlobalKey<FormState> formKey,
    required Declaration46FormControllers controllers,
    required int? selectedImportFileId,
    required String? selectedOffice,
    required String? selectedChannel,
    required DateTime declarationDate,
    required List<CustomsTariffModel> matchedTariffs,
    required Form46Figures? studyFigures,
    bool revisedIsLocalEstimate = false,
    String? existingActualDutySource,
  }) async {
    if (!formKey.currentState!.validate()) return false;
    if (selectedOffice == null || selectedChannel == null) return false;
    if (selectedImportFileId == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(context, l.customsDeclSelectFileWarning, severity: AppSeverity.danger),
      );
      return false;
    }

    final rawStudy = double.tryParse(controllers.totalDutyAndTaxesCtrl.text);
    final double? studyTot = (rawStudy != null && rawStudy > 0) ? rawStudy : null;
    final rawActualText = controllers.actualTotalDutiesCtrl.text.trim();
    final rawActual = rawActualText.isNotEmpty ? double.tryParse(rawActualText) : null;
    final actualDutyParsed = controllers.actualDutyCtrl.text.trim().isNotEmpty
        ? double.tryParse(controllers.actualDutyCtrl.text.trim())
        : null;
    final actualVatParsed = controllers.actualVatCtrl.text.trim().isNotEmpty
        ? double.tryParse(controllers.actualVatCtrl.text.trim())
        : null;
    final actualOtherParsed = controllers.actualOtherFeesCtrl.text.trim().isNotEmpty
        ? double.tryParse(controllers.actualOtherFeesCtrl.text.trim())
        : null;
    final hasExplicitActualInput = rawActual != null ||
        actualDutyParsed != null ||
        actualVatParsed != null ||
        actualOtherParsed != null;
    final double? actualTot = (rawActual != null && rawActual >= 0)
        ? rawActual
        : (hasExplicitActualInput
            ? ((actualDutyParsed ?? 0.0) + (actualVatParsed ?? 0.0) + (actualOtherParsed ?? 0.0))
            : null);
    final rawRevisedText = controllers.revisedTotalDutiesCtrl.text.trim();
    final rawRevised = rawRevisedText.isNotEmpty ? double.tryParse(rawRevisedText) : null;
    final double? revisedTot = (rawRevised != null && rawRevised > 0) ? rawRevised : null;

    // Never fall back to Column A when both Column B (Revised) and Column C (Actual) are empty.
    if (revisedTot == null && actualTot == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          l.isArabic
              ? 'يرجى إدخال قيم التقدير المعدل (العمود B) أو الفعلي من نافذة (العمود C) قبل الحفظ — لا يمكن الحفظ من عمود الدراسة فقط.'
              : 'Please enter Revised Estimate (Column B) or Nafeza Actual (Column C) values before saving.',
          severity: AppSeverity.warning,
        ),
      );
      return false;
    }

    final over10 = Declaration46CalculationHelper.isVarianceOver10(
      studyTot: studyTot,
      revisedTot: revisedTot,
      actualTot: actualTot,
    );
    if (over10 && controllers.dutyVarianceReasonCtrl.text.trim().isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(context, l.form46VarianceReasonRequired, severity: AppSeverity.danger),
      );
      return false;
    }

    final hasCustomActual = actualTot != null;

    // Never allow a local estimate draft to replace already verified Nafeza actuals.
    if (existingActualDutySource == 'NAFEZA_ACTUAL' && !hasCustomActual && revisedIsLocalEstimate) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          l.isArabic
              ? 'لا يمكن استبدال القيم الجمركية الفعلية المعتمدة بتقدير محلي جديد.'
              : 'Cannot replace verified actual customs duties with a local fallback estimate.',
          severity: AppSeverity.danger,
        ),
      );
      return false;
    }

    // Alert user explicitly before persisting locally computed revised figures.
    if (revisedIsLocalEstimate && !hasCustomActual) {
      final proceed = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          key: const Key('form46LocalEstimateSaveWarningDialog'),
          title: Text(l.isArabic ? 'تنبيه: تقدير محلي' : 'Warning: Local Estimate'),
          content: Text(
            l.isArabic
                ? 'تم احتساب القيم المعدلة بالعمود B عبر التقدير المحلي (لغياب سجل التعريفة أو تعذر الاتصال بالمحرك) ولا تشمل رسوم نافذة الثابتة ما لم تُدخل يدويًا. هل تريد المتابعة بالحفظ؟'
                : 'Column B revised values were calculated locally (engine/tariff unavailable) and may omit Nafeza fixed fees unless entered manually. Save anyway?',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: Text(l.cancel),
            ),
            ElevatedButton(
              onPressed: () => Navigator.of(ctx).pop(true),
              child: Text(l.save),
            ),
          ],
        ),
      );
      if (proceed != true || !context.mounted) return false;
    }

    final comparedTot = hasCustomActual ? actualTot : revisedTot;
    final varResult = Form46VarianceResult.compute(studyTot, comparedTot);

    return CustomsDeclaration46FormService.saveDeclaration46(
      context: context,
      ref: ref,
      l: l,
      importFileId: selectedImportFileId,
      declaration46No: controllers.declaration46NoCtrl.text,
      declarationDate: declarationDate,
      customsOffice: selectedOffice,
      channelType: selectedChannel,
      tariffItemsCount: matchedTariffs.length,
      notes: controllers.notesCtrl.text,
      customsExchangeRate: double.tryParse(controllers.revisedFxRateCtrl.text) ?? studyFigures?.exchangeRate,
      revisedExchangeRate: double.tryParse(controllers.revisedFxRateCtrl.text),
      revisedFreightEgp: double.tryParse(controllers.approvedFreightCtrl.text),
      revisedInsuranceEgp: double.tryParse(controllers.actualInsuranceCtrl.text),
      revisedUnloadingEgp: double.tryParse(controllers.dischargeExpensesCtrl.text),
      revisedExtraFeesEgp: double.tryParse(controllers.newCustomsFeesCtrl.text),
      revisedCifEgp: double.tryParse(controllers.revisedCifCtrl.text),
      revisedImportDutyEgp: double.tryParse(controllers.revisedDutyCtrl.text),
      revisedVatEgp: double.tryParse(controllers.revisedVatCtrl.text),
      revisedTotalDutiesEgp: revisedTot,
      revisedIsLocalEstimate: !hasCustomActual && revisedIsLocalEstimate,
      estimateSource: hasCustomActual
          ? null
          : (revisedIsLocalEstimate ? 'LOCAL_ESTIMATE' : 'ENGINE_ESTIMATE'),
      importDutyAmount: hasCustomActual ? (actualDutyParsed ?? 0.0) : null,
      vatAmount: hasCustomActual ? (actualVatParsed ?? 0.0) : null,
      totalDutyPayable: hasCustomActual ? actualTot : null,
      estimatedDutyTotal: studyTot,
      actualDutyTotal: hasCustomActual ? actualTot : null,
      dutyVarianceAmount: varResult.diffAmount,
      dutyVariancePercentage: varResult.diffPercentage,
      dutyVarianceReason: controllers.dutyVarianceReasonCtrl.text.trim().isNotEmpty ? controllers.dutyVarianceReasonCtrl.text.trim() : null,
      nafezaClaimNumber: hasCustomActual && controllers.nafezaClaimNoCtrl.text.trim().isNotEmpty
          ? controllers.nafezaClaimNoCtrl.text.trim()
          : null,
      nafezaClaimDate: hasCustomActual ? DateTime.tryParse(controllers.nafezaClaimDateCtrl.text.trim()) : null,
    );
  }
}
