import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../currencies/providers/currencies_provider.dart';
import '../../customs_clearance/widgets/cc_dialog_shell.dart';
import '../../external_service_providers/providers/partners_provider.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../models/cargo_insurance_model.dart';
import '../providers/cargo_insurance_provider.dart';
import 'deferred_cif_summary_card.dart';

/// Unified modal dialog for post-arrival deferred cargo insurance:
/// - Defer mode (`isActivate == false`): schedules expected issuance date, insurer, premium, reason, CIF summary.
/// - Activate mode (`isActivate == true`): converts `DEFERRED` -> `ISSUED` with insurer, premium, currency & FX rate.
class InsuranceDeferActivateDialog extends ConsumerStatefulWidget {
  final CargoInsuranceModel? certificate;
  final int? initialImportFileId;
  final bool isActivate;

  const InsuranceDeferActivateDialog({
    super.key,
    this.certificate,
    this.initialImportFileId,
    required this.isActivate,
  });

  static Future<bool> show(
    BuildContext context, {
    CargoInsuranceModel? certificate,
    int? initialImportFileId,
    bool isActivate = false,
  }) async {
    final res = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (_) => InsuranceDeferActivateDialog(
        certificate: certificate,
        initialImportFileId: initialImportFileId,
        isActivate: isActivate,
      ),
    );
    return res == true;
  }

  @override
  ConsumerState<InsuranceDeferActivateDialog> createState() => _InsuranceDeferActivateDialogState();
}

class _InsuranceDeferActivateDialogState extends ConsumerState<InsuranceDeferActivateDialog> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _insurerNameCtrl;
  late final TextEditingController _policyNumberCtrl;
  late final TextEditingController _reasonCtrl;
  late final TextEditingController _premiumAmountCtrl;
  late final TextEditingController _exchangeRateCtrl;
  late final TextEditingController _remarksCtrl;

  int? _importFileId;
  int? _insurerId;
  String _currency = 'USD';
  DateTime? _expectedDate;
  DateTime? _issuedDate;

  bool _isSubmitting = false;
  bool _isLoadingCif = false;
  ShipmentCifSummaryModel? _cifSummary;
  Object? _cifError;
  Object? _submitError;

  @override
  void initState() {
    super.initState();
    final c = widget.certificate;
    _importFileId = c?.importFileId ?? widget.initialImportFileId;
    _insurerId = c?.insuranceCompanyId;
    _currency = (c?.currency ?? 'USD').toUpperCase();
    _insurerNameCtrl = TextEditingController(text: c?.insuranceCompanyName ?? '');
    _policyNumberCtrl = TextEditingController(text: c?.policyNumber ?? '');
    _reasonCtrl = TextEditingController(text: c?.deferralReason ?? '');
    final premText = (c != null && c.totalPayablePremium > 0) ? c.totalPayablePremium.toStringAsFixed(2) : '';
    final fxText = (c?.exchangeRate != null && c!.exchangeRate! > 0) ? c.exchangeRate!.toStringAsFixed(4) : '';
    _premiumAmountCtrl = TextEditingController(text: premText);
    _exchangeRateCtrl = TextEditingController(text: fxText);
    _remarksCtrl = TextEditingController(text: c?.remarks ?? '');
    _expectedDate = DateTime.tryParse(c?.expectedIssuanceDate ?? '') ?? DateTime.now().add(const Duration(days: 7));
    _issuedDate = DateTime.now();

    if (_importFileId != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _loadCifSummary());
    }
  }

  @override
  void dispose() {
    _insurerNameCtrl.dispose();
    _policyNumberCtrl.dispose();
    _reasonCtrl.dispose();
    _premiumAmountCtrl.dispose();
    _exchangeRateCtrl.dispose();
    _remarksCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadCifSummary() async {
    final fileId = _importFileId;
    if (fileId == null) return;
    setState(() {
      _isLoadingCif = true;
      _cifError = null;
    });
    try {
      final cif = await ref
          .read(cargoInsuranceProvider.notifier)
          .fetchShipmentCifSummary(fileId, targetCurrency: _currency);
      if (!mounted) return;
      setState(() {
        _cifSummary = cif;
        _isLoadingCif = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _cifError = e;
        _isLoadingCif = false;
      });
    }
  }

  Future<void> _submit() async {
    if (_isSubmitting) return;
    final l = context.l10n;
    final valid = _formKey.currentState!.validate();
    if (!widget.isActivate && _importFileId == null) {
      setState(() => _submitError = l.insuranceImportFileRequiredValidation);
      return;
    }
    if (!valid) return;
    if (!widget.isActivate && _expectedDate == null) {
      setState(() => _submitError = l.insuranceExpectedDateRequiredValidation);
      return;
    }

    setState(() {
      _isSubmitting = true;
      _submitError = null;
    });

    try {
      final notifier = ref.read(cargoInsuranceProvider.notifier);
      final prem = double.tryParse(_premiumAmountCtrl.text.trim());
      final fx = double.tryParse(_exchangeRateCtrl.text.trim());
      if (widget.isActivate) {
        final cert = widget.certificate!;
        final payload = <String, dynamic>{
          if (_insurerId != null) 'insurance_company_id': _insurerId,
          'insurance_company_name': _insurerNameCtrl.text.trim(),
          if (_policyNumberCtrl.text.trim().isNotEmpty) 'policy_number': _policyNumberCtrl.text.trim(),
          'currency': _currency,
          if (prem != null) 'premium_amount': prem,
          if (fx != null && fx > 0) 'exchange_rate': fx,
          if (_issuedDate != null) 'issued_date': _issuedDate!.toIso8601String().substring(0, 10),
          if (_remarksCtrl.text.trim().isNotEmpty) 'remarks': _remarksCtrl.text.trim(),
        };
        await notifier.activateDeferredCertificate(cert.certificateId, payload);
      } else {
        final payload = <String, dynamic>{
          'import_file_id': _importFileId,
          if (widget.certificate != null) 'certificate_id': widget.certificate!.certificateId,
          'expected_issuance_date': _expectedDate!.toIso8601String().substring(0, 10),
          if (_insurerId != null) 'insurance_company_id': _insurerId,
          'insurance_company_name': _insurerNameCtrl.text.trim(),
          'currency': _currency,
          if (prem != null) 'premium_amount': prem,
          if (fx != null && fx > 0) 'exchange_rate': fx,
          if (_reasonCtrl.text.trim().isNotEmpty) 'deferral_reason': _reasonCtrl.text.trim(),
          if (_remarksCtrl.text.trim().isNotEmpty) 'remarks': _remarksCtrl.text.trim(),
        };
        await notifier.deferCertificate(payload, certificateId: widget.certificate?.certificateId);
      }
      if (!mounted) return;
      Navigator.of(context).pop(true);
      final msg = widget.isActivate ? l.insuranceActivateSuccessMsg : l.insuranceDeferSuccessMsg;
      ScaffoldMessenger.of(context).showSnackBar(AppTheme.snackBar(context, msg, severity: AppSeverity.success));
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isSubmitting = false;
        _submitError = e;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final importFiles = ref.watch(importFilesProvider).valueOrNull ?? [];
    final partners = ref.watch(partnersProvider).valueOrNull ?? [];
    final currencies = ref.watch(currenciesProvider).valueOrNull ?? [];
    final currencyCodes = (currencies.isNotEmpty
            ? currencies.map((c) => c.currencyCode.toUpperCase()).toSet()
            : <String>{'USD', 'EUR', 'GBP', 'EGP', 'CNY'})
        ..add(_currency);

    final cert = widget.certificate;

    return Form(
      key: _formKey,
      child: SelectionArea(
        child: CcStageDialogShell(
          title: widget.isActivate ? l.insuranceActivateDialogTitle : l.insuranceDeferDialogTitle,
          icon: widget.isActivate ? Icons.verified_rounded : Icons.schedule_send_rounded,
          accent: widget.isActivate ? AppTheme.emerald : AppTheme.orange,
          maxWidth: 680,
          chips: [
            if (cert != null) CcHeaderChip(Icons.shield_rounded, cert.certificateCode, ltr: true),
            if (cert != null && cert.hasPendingArrivalAlert)
              CcHeaderChip(Icons.notifications_active_outlined, l.insuranceArrivalAlertBadge),
          ],
          confirmKey: Key(widget.isActivate ? 'confirmActivateDeferredInsuranceBtn' : 'confirmDeferInsuranceBtn'),
          confirmLabel: widget.isActivate ? l.insuranceActivateBtn : l.insuranceDeferBtn,
          confirmVariant: widget.isActivate ? AppButtonVariant.success : AppButtonVariant.primary,
          isSubmitting: _isSubmitting,
          onConfirm: _submit,
          body: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (!widget.isActivate && cert == null) ...[
                SearchableDropdownField<int>(
                  key: const Key('deferredImportFileDropdown'),
                  labelText: l.importFile,
                  value: _importFileId,
                  isRequired: true,
                  validator: (v) => v == null ? l.insuranceImportFileRequiredValidation : null,
                  items: importFiles
                      .map((f) => SearchableDropdownItem<int>(value: f.importFileId, label: '${f.importFileCode} — ${f.companyName}'))
                      .toList(),
                  onChanged: (id) {
                    setState(() {
                      _importFileId = id;
                      if (_submitError == l.insuranceImportFileRequiredValidation) _submitError = null;
                    });
                    _loadCifSummary();
                  },
                ),
                const SizedBox(height: 12),
              ],
              DeferredCifSummaryCard(
                certificate: cert,
                cifSummary: _cifSummary,
                currency: _currency,
                isLoading: _isLoadingCif,
                error: _cifError,
              ),
              const SizedBox(height: 12),
              if (partners.isNotEmpty) ...[
                SearchableDropdownField<int>(
                  key: const Key('deferredInsurerDropdown'),
                  labelText: l.insuranceColInsuranceCo,
                  value: _insurerId,
                  items: partners
                      .where((p) => p.providerId != null)
                      .map((p) => SearchableDropdownItem<int>(value: p.providerId!, label: p.partnerName))
                      .toList(),
                  onChanged: (id) {
                    final match = partners.where((p) => p.providerId == id).firstOrNull;
                    setState(() {
                      _insurerId = id;
                      if (match != null) _insurerNameCtrl.text = match.partnerName;
                    });
                  },
                ),
                const SizedBox(height: 10),
              ],
              CustomTextField(
                key: const Key('deferredInsurerNameField'),
                controller: _insurerNameCtrl,
                label: l.insuranceColInsuranceCo,
                icon: Icons.business_outlined,
                isRequired: true,
                validator: (v) => (v == null || v.trim().isEmpty) ? l.insuranceCompanyRequiredValidation : null,
              ),
              const SizedBox(height: 10),
              if (widget.isActivate) ...[
                CustomTextField(
                  key: const Key('activatePolicyNumberField'),
                  controller: _policyNumberCtrl,
                  label: l.insurancePreviewPolicyNoLabel,
                  icon: Icons.confirmation_number_outlined,
                  textDirection: TextDirection.ltr,
                ),
                const SizedBox(height: 10),
              ],
              Row(
                children: [
                  Expanded(
                    child: SearchableDropdownField<String>(
                      key: const Key('deferredCurrencyDropdown'),
                      labelText: l.transferCurrencyLabel,
                      value: _currency,
                      isRequired: true,
                      items: currencyCodes.map((c) => SearchableDropdownItem<String>(value: c, label: c)).toList(),
                      onChanged: (val) {
                        if (val == null) return;
                        final changed = cert != null && val != cert.currency.toUpperCase();
                        setState(() {
                          _currency = val;
                          if (changed) _exchangeRateCtrl.clear();
                        });
                        _loadCifSummary();
                      },
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: CustomTextField(
                      key: const Key('deferredPremiumField'),
                      controller: _premiumAmountCtrl,
                      label: l.insurancePremiumAmountFcLabel(_currency),
                      icon: Icons.payments_outlined,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      textDirection: TextDirection.ltr,
                      isRequired: true,
                      validator: (v) => (double.tryParse((v ?? '').trim()) ?? 0) <= 0 ? l.insurancePremiumRequiredValidation : null,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: CustomTextField(
                      key: const Key('deferredFxRateField'),
                      controller: _exchangeRateCtrl,
                      label: l.insuranceExchangeRateLabel,
                      hint: l.insuranceExchangeRateHint,
                      icon: Icons.currency_exchange_outlined,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      textDirection: TextDirection.ltr,
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: widget.isActivate
                        ? AppDatePickerField(key: const Key('activateIssuedDateField'), label: l.insuranceColIssueDate, value: _issuedDate, onChanged: (d) => setState(() => _issuedDate = d))
                        : AppDatePickerField(key: const Key('deferredExpectedDateField'), label: l.insuranceExpectedIssuanceDateLabel, value: _expectedDate, isRequired: true, onChanged: (d) => setState(() => _expectedDate = d)),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              CustomTextField(
                key: Key(widget.isActivate ? 'activateRemarksField' : 'deferredReasonField'),
                controller: widget.isActivate ? _remarksCtrl : _reasonCtrl,
                label: widget.isActivate ? l.bankNotesLabel : l.insuranceDeferralReasonLabel,
                hint: widget.isActivate ? null : l.insuranceDeferralReasonHint,
                icon: Icons.notes_outlined,
                maxLines: 2,
              ),
              if (_submitError != null) ...[
                const SizedBox(height: 12),
                Container(
                  key: const Key('deferredInsuranceErrorBanner'),
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: AppTheme.severityBackgroundOf(context, AppSeverity.danger),
                    borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                    border: Border.all(color: AppTheme.crimson),
                  ),
                  child: Row(
                    children: [
                      const Icon(Icons.error_outline, color: AppTheme.crimson, size: 18),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          _submitError is String ? _submitError! as String : ApiErrorText.of(l, _submitError),
                          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppTheme.crimson),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
