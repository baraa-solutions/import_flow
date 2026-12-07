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
      SearchableDropdownItem(value: 'EUR.1', label: l10n.tradeCertTypeEur1),
      SearchableDropdownItem(value: 'EUR_MED', label: l10n.tradeCertTypeEurMed),
      SearchableDropdownItem(value: 'FORM_A', label: l10n.tradeCertTypeFormA),
      SearchableDropdownItem(value: 'ARAB_LEAGUE', label: l10n.tradeCertTypeArabLeague),
      SearchableDropdownItem(value: 'CERTIFICATE_OF_ORIGIN', label: l10n.tradeCertTypeStandard),
    ];

    return AlertDialog(
      title: Row(
        children: [
          const Icon(Icons.verified_user_rounded, color: AppTheme.cobalt, size: 22),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              l10n.tradeAgreementsNewDialogTitle,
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
                    labelText: l10n.tradeAgreementsFieldAgreement,
                    value: _agreement,
                    items: agreementItems,
                    onChanged: (v) => v != null ? setState(() => _agreement = v) : null,
                  ),
                  SizedBox(height: gap),
                  SearchableDropdownField<String>(
                    labelText: l10n.tradeAgreementsFieldOriginCriterion,
                    value: _originCriterion,
                    items: originCriteriaItems,
                    onChanged: (v) => v != null ? setState(() => _originCriterion = v) : null,
                  ),
                  SizedBox(height: gap),
                  SearchableDropdownField<String>(
                    labelText: l10n.tradeAgreementsFieldCertFormType,
                    value: _certType,
                    items: certTypeItems,
                    onChanged: (v) => v != null ? setState(() => _certType = v) : null,
                  ),
                  SizedBox(height: gap),
                  CustomTextField(
                    controller: _certNoController,
                    label: l10n.tradeAgreementsFieldCertNumber,
                    hint: l10n.tradeAgreementsFieldCertNumberHint,
                    icon: Icons.tag,
                    validator: (val) => (val == null || val.trim().isEmpty)
                        ? l10n.tradeAgreementsFieldCertNumberRequired
                        : null,
                  ),
                  SizedBox(height: gap),
                  CustomTextField(
                    controller: _countryController,
                    label: l10n.tradeAgreementsFieldIssuingCountry,
                    hint: l10n.tradeAgreementsFieldIssuingCountryHint,
                    icon: Icons.public,
                    validator: (val) => (val == null || val.trim().isEmpty)
                        ? l10n.tradeAgreementsFieldIssuingCountryRequired
                        : null,
                  ),
                  SizedBox(height: gap),
                  CustomTextField(
                    controller: _authorityController,
                    label: l10n.tradeAgreementsFieldIssuingAuthority,
                    hint: l10n.tradeAgreementsFieldIssuingAuthorityHint,
                    icon: Icons.account_balance_outlined,
                    validator: (val) => (val == null || val.trim().isEmpty)
                        ? l10n.tradeAgreementsFieldIssuingAuthorityRequired
                        : null,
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
                              l10n.tradeAgreementsEscrowSwitchTitle,
                              style: TextStyle(
                                fontSize: DisplayDensityMode.clampFontSize(13),
                                fontWeight: FontWeight.w600,
                                color: _escrowReq ? AppTheme.orange : null,
                              ),
                            ),
                            subtitle: Text(
                              l10n.tradeAgreementsEscrowSwitchSub,
                              style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(11)),
                            ),
                            value: _escrowReq,
                            onChanged: (v) => setState(() => _escrowReq = v),
                          ),
                          if (_escrowReq) ...[
                            const SizedBox(height: 10),
                            CustomTextField(
                              controller: _escrowAmtController,
                              label: l10n.tradeAgreementsFieldEscrowAmount,
                              hint: '0.00',
                              keyboardType: const TextInputType.numberWithOptions(decimal: true),
                              icon: Icons.attach_money,
                              validator: (val) => (_escrowReq && (val == null || val.trim().isEmpty))
                                  ? l10n.tradeAgreementsFieldEscrowAmountRequired
                                  : null,
                            ),
                            const SizedBox(height: 10),
                            CustomTextField(
                              controller: _escrowReceiptController,
                              label: l10n.tradeAgreementsFieldEscrowReceipt,
                              hint: l10n.tradeAgreementsFieldEscrowReceiptHint,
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
          label: l10n.tradeAgreementsSaveAndRegisterBtn,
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
