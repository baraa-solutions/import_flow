import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/custom_text_field.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../trade_agreements_provider.dart';

/// New Origin Certificate Registration Dialog
/// Decomposed from TradeAgreementsScreen to strictly enforce the 400-line limit.
class NewOriginCertificateDialog extends ConsumerStatefulWidget {
  final int? importFileId;

  const NewOriginCertificateDialog({super.key, this.importFileId});

  static Future<bool?> show(BuildContext context, {int? importFileId}) {
    return showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => SelectionArea(
        child: NewOriginCertificateDialog(importFileId: importFileId),
      ),
    );
  }

  @override
  ConsumerState<NewOriginCertificateDialog> createState() => _NewOriginCertificateDialogState();
}

class _NewOriginCertificateDialogState extends ConsumerState<NewOriginCertificateDialog> {
  final _formKey = GlobalKey<FormState>();
  final _certNoController = TextEditingController();
  final _countryController = TextEditingController();
  final _authorityController = TextEditingController();
  final _escrowAmtController = TextEditingController();
  final _escrowReceiptController = TextEditingController();

  String _agreement = 'EUR1';
  String _certType = 'EUR.1';
  String _originCriterion = 'WHOLLY_OBTAINED';
  bool _escrowReq = false;
  bool _isSubmitting = false;

  @override
  void dispose() {
    _certNoController.dispose();
    _countryController.dispose();
    _authorityController.dispose();
    _escrowAmtController.dispose();
    _escrowReceiptController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;

    setState(() => _isSubmitting = true);
    final amt = double.tryParse(_escrowAmtController.text.trim()) ?? 0.0;
    final now = DateTime.now();

    try {
      final success = await ref.read(tradeAgreementsProvider.notifier).createVerification({
        'import_file_id': widget.importFileId ?? 1,
        'agreement_name': _agreement,
        'certificate_type': _certType,
        'rules_of_origin_criterion': _originCriterion,
        'certificate_number': _certNoController.text.trim(),
        'issuing_country': _countryController.text.trim(),
        'issuing_authority': _authorityController.text.trim(),
        'issuing_date': now.toIso8601String().substring(0, 10),
        'validity_months': 4,
        'provisional_escrow_required': _escrowReq,
        'provisional_escrow_amount': amt,
        'provisional_escrow_receipt': _escrowReceiptController.text.trim(),
        'provisional_escrow_deadline': now.add(const Duration(days: 90)).toIso8601String().substring(0, 10),
      });

      if (mounted) {
        setState(() => _isSubmitting = false);
        if (success) Navigator.of(context).pop(true);
      }
    } catch (_) {
      if (mounted) setState(() => _isSubmitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final isArabic = l10n.isArabic;
    final screenSize = MediaQuery.sizeOf(context);
    final maxDialogWidth = math.min(520.0, screenSize.width * 0.9);
    final gap = density.byDensity(12.0, 10.0, 8.0);

    final agreementItems = [
      SearchableDropdownItem(value: 'EUR1', label: l10n.tradeAgreementEur1),
      SearchableDropdownItem(value: 'GAFTA', label: l10n.tradeAgreementGafta),
      SearchableDropdownItem(value: 'AGADIR', label: l10n.tradeAgreementAgadir),
      SearchableDropdownItem(value: 'COMESA', label: l10n.tradeAgreementComesa),
      SearchableDropdownItem(value: 'TURKEY', label: l10n.tradeAgreementTurkey),
      SearchableDropdownItem(value: 'MERCOSUR', label: l10n.tradeAgreementMercosur),
    ];

    final originCriteriaItems = [
      SearchableDropdownItem(value: 'WHOLLY_OBTAINED', label: l10n.tradeOriginWhollyObtained),
      SearchableDropdownItem(value: 'SUFFICIENT_PROCESSING', label: l10n.tradeOriginSufficientWorking),
    ];

    final certTypeItems = [
      // TODO(E-L10N): tradeCertTypeEur1
      SearchableDropdownItem(value: 'EUR.1', label: isArabic ? 'شهادة حركة البضائع يورو 1' : 'Movement Certificate EUR.1'),
      // TODO(E-L10N): tradeCertTypeEurMed
      SearchableDropdownItem(value: 'EUR_MED', label: isArabic ? 'شهادة حركة يورو متوسطية' : 'Movement Certificate EUR-MED'),
      // TODO(E-L10N): tradeCertTypeFormA
      SearchableDropdownItem(value: 'FORM_A', label: isArabic ? 'شهادة منشأ نموذج أ كوميسا' : 'Certificate of Origin Form A COMESA'),
      // TODO(E-L10N): tradeCertTypeArabLeague
      SearchableDropdownItem(value: 'ARAB_LEAGUE', label: isArabic ? 'شهادة المنشأ العربية الموحدة' : 'Arab League Certificate of Origin'),
      // TODO(E-L10N): tradeCertTypeStandard
      SearchableDropdownItem(value: 'CERTIFICATE_OF_ORIGIN', label: isArabic ? 'شهادة منشأ عامة معتمدة' : 'Standard Certificate of Origin'),
    ];

    return AlertDialog(
      title: Row(
        children: [
          const Icon(Icons.verified_user_rounded, color: AppTheme.cobalt, size: 22),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              // TODO(E-L10N): tradeAgreementsNewDialogTitle
              isArabic ? 'تسجيل شهادة منشأ تفضيلية جديدة' : 'Register New Origin Certificate',
              style: TextStyle(
                fontWeight: FontWeight.bold,
                fontSize: DisplayDensityMode.clampFontSize(16),
              ),
            ),
          ),
        ],
      ),
      content: ConstrainedBox(
        constraints: BoxConstraints(
          maxWidth: maxDialogWidth,
          maxHeight: screenSize.height * 0.72,
        ),
        child: SizedBox(
          width: maxDialogWidth,
          child: Form(
            key: _formKey,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  SearchableDropdownField<String>(
                    // TODO(E-L10N): tradeAgreementsFieldAgreement
                    labelText: isArabic ? 'الاتفاقية التفضيلية' : 'Preferential Agreement',
                    value: _agreement,
                    items: agreementItems,
                    onChanged: (v) => v != null ? setState(() => _agreement = v) : null,
                  ),
                  SizedBox(height: gap),
                  SearchableDropdownField<String>(
                    // TODO(E-L10N): tradeAgreementsFieldOriginCriterion
                    labelText: isArabic ? 'معيار قواعد المنشأ' : 'Origin Criterion',
                    value: _originCriterion,
                    items: originCriteriaItems,
                    onChanged: (v) => v != null ? setState(() => _originCriterion = v) : null,
                  ),
                  SizedBox(height: gap),
                  SearchableDropdownField<String>(
                    // TODO(E-L10N): tradeAgreementsFieldCertFormType
                    labelText: isArabic ? 'نموذج شهادة المنشأ' : 'Certificate Form Type',
                    value: _certType,
                    items: certTypeItems,
                    onChanged: (v) => v != null ? setState(() => _certType = v) : null,
                  ),
                  SizedBox(height: gap),
                  CustomTextField(
                    controller: _certNoController,
                    // TODO(E-L10N): tradeAgreementsFieldCertNumber
                    label: isArabic ? 'رقم شهادة المنشأ' : 'Certificate Number',
                    // TODO(E-L10N): tradeAgreementsFieldCertNumberHint
                    hint: isArabic ? 'أدخل الرقم المسجل على الشهادة...' : 'Enter certificate number...',
                    icon: Icons.tag,
                    // TODO(E-L10N): tradeAgreementsFieldCertNumberRequired
                    validator: (val) => (val == null || val.trim().isEmpty) ? (isArabic ? 'رقم الشهادة مطلوب' : 'Certificate number is required') : null,
                  ),
                  SizedBox(height: gap),
                  CustomTextField(
                    controller: _countryController,
                    // TODO(E-L10N): tradeAgreementsFieldIssuingCountry
                    label: isArabic ? 'دولة الإصدار والمنشأ' : 'Issuing Country',
                    // TODO(E-L10N): tradeAgreementsFieldIssuingCountryHint
                    hint: isArabic ? 'مثال: ألمانيا، إيطاليا، السعودية...' : 'e.g. Germany, Italy, KSA...',
                    icon: Icons.public,
                    // TODO(E-L10N): tradeAgreementsFieldIssuingCountryRequired
                    validator: (val) => (val == null || val.trim().isEmpty) ? (isArabic ? 'دولة الإصدار مطلوبة' : 'Issuing country is required') : null,
                  ),
                  SizedBox(height: gap),
                  CustomTextField(
                    controller: _authorityController,
                    // TODO(E-L10N): tradeAgreementsFieldIssuingAuthority
                    label: isArabic ? 'الجهة الرسمية المصدرة' : 'Issuing Authority / Chamber',
                    // TODO(E-L10N): tradeAgreementsFieldIssuingAuthorityHint
                    hint: isArabic ? 'مثال: الغرفة التجارية، مصلحة الجمارك...' : 'e.g. Chamber of Commerce...',
                    icon: Icons.account_balance_outlined,
                    // TODO(E-L10N): tradeAgreementsFieldIssuingAuthorityRequired
                    validator: (val) => (val == null || val.trim().isEmpty) ? (isArabic ? 'الجهة المصدرة مطلوبة' : 'Issuing authority is required') : null,
                  ),
                  SizedBox(height: gap),
                  Container(
                    padding: density.cardPadding,
                    decoration: BoxDecoration(
                      color: _escrowReq ? AppTheme.orange.withValues(alpha: 0.08) : AppTheme.surfaceAltOf(context),
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(
                        color: _escrowReq ? AppTheme.orange.withValues(alpha: 0.4) : AppTheme.borderOf(context),
                      ),
                    ),
                    child: Material(
                      type: MaterialType.transparency,
                      child: Column(
                        children: [
                          SwitchListTile(
                            contentPadding: EdgeInsets.zero,
                            title: Text(
                              // TODO(E-L10N): tradeAgreementsEscrowSwitchTitle
                              isArabic ? 'طلب أمانة جمركية مؤقتة لتأخر أصل الشهادة' : 'Provisional Customs Escrow Required',
                              style: TextStyle(
                                fontSize: DisplayDensityMode.clampFontSize(13),
                                fontWeight: FontWeight.w600,
                                color: _escrowReq ? AppTheme.orange : null,
                              ),
                            ),
                            subtitle: Text(
                              // TODO(E-L10N): tradeAgreementsEscrowSwitchSub
                              isArabic
                                  ? 'يتم تفعيل هذا الخيار في حال الإفراج بصورة الشهادة وسداد أمانة لحين ورود الأصل'
                                  : 'Enable if clearing with a copy and depositing cash escrow until original arrives',
                              style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(11)),
                            ),
                            value: _escrowReq,
                            onChanged: (v) => setState(() => _escrowReq = v),
                          ),
                          if (_escrowReq) ...[
                            const SizedBox(height: 10),
                            CustomTextField(
                              controller: _escrowAmtController,
                              // TODO(E-L10N): tradeAgreementsFieldEscrowAmount
                              label: isArabic ? 'قيمة الأمانة النقدية (ج.م)' : 'Escrow Amount (EGP)',
                              hint: '0.00',
                              keyboardType: const TextInputType.numberWithOptions(decimal: true),
                              icon: Icons.attach_money,
                              // TODO(E-L10N): tradeAgreementsFieldEscrowAmountRequired
                              validator: (val) => (_escrowReq && (val == null || val.trim().isEmpty))
                                  ? (isArabic ? 'يرجى تحديد مبلغ الأمانة' : 'Escrow amount is required')
                                  : null,
                            ),
                            const SizedBox(height: 10),
                            CustomTextField(
                              controller: _escrowReceiptController,
                              // TODO(E-L10N): tradeAgreementsFieldEscrowReceipt
                              label: isArabic ? 'رقم قسيمة سداد الأمانة' : 'Escrow Payment Receipt No.',
                              // TODO(E-L10N): tradeAgreementsFieldEscrowReceiptHint
                              hint: isArabic ? 'رقم الإيصال الجمركي...' : 'Customs receipt number...',
                              icon: Icons.receipt_long,
                            ),
                          ],
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
      actions: [
        AppButton(
          label: l10n.cancel,
          variant: AppButtonVariant.secondary,
          size: AppButtonSize.medium,
          onPressed: () => Navigator.of(context).pop(false),
        ),
        AppButton(
          // TODO(E-L10N): tradeAgreementsSaveAndRegisterBtn
          label: isArabic ? 'حفظ وتثبيت' : 'Save & Register',
          icon: Icons.check_circle_outline,
          variant: AppButtonVariant.primary,
          size: AppButtonSize.medium,
          isLoading: _isSubmitting,
          onPressed: _submit,
        ),
      ],
    );
  }
}
