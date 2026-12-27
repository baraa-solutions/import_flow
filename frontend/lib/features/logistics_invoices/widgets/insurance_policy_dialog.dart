import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/logistics_invoice_models.dart';
import '../providers/logistics_invoices_provider.dart';
import '../repositories/logistics_invoices_repository.dart';
import 'insurance_policy_form_fields.dart';
import 'insurance_premium_summary_strip.dart';

class InsurancePolicyDialog extends ConsumerStatefulWidget {
  final InsurancePolicyModel? initialPolicy;
  final int? defaultShipmentId;
  final String? defaultBlNumber;

  const InsurancePolicyDialog({
    super.key,
    this.initialPolicy,
    this.defaultShipmentId,
    this.defaultBlNumber,
  });

  @override
  ConsumerState<InsurancePolicyDialog> createState() => _InsurancePolicyDialogState();
}

class _InsurancePolicyDialogState extends ConsumerState<InsurancePolicyDialog> {
  final _formKey = GlobalKey<FormState>();

  int? _shipmentId;
  late TextEditingController _blNumberCtrl;
  int? _companyId;
  String _companyName = '';
  late TextEditingController _policyNumberCtrl;
  late TextEditingController _insuredValueCtrl;
  late TextEditingController _premiumRateCtrl;
  late TextEditingController _beneficiaryCtrl;
  late TextEditingController _notesCtrl;
  late TextEditingController _exchangeRateCtrl;

  String _coverageType = 'all_risks';
  String? _currency;
  double? _exchangeRate;
  String? _previewError;
  bool _isLoading = false;
  bool _isGeneratingInvoice = false;

  @override
  void initState() {
    super.initState();
    final p = widget.initialPolicy;

    // A new policy starts blank: no fabricated file, insurer, policy number, value, rate or currency.
    _shipmentId = p?.shipmentId ?? widget.defaultShipmentId;
    _blNumberCtrl = TextEditingController(text: p?.blNumber ?? widget.defaultBlNumber ?? '');
    _companyId = p?.insuranceCompanyId;
    _companyName = p?.insuranceCompanyName ?? '';
    _policyNumberCtrl = TextEditingController(text: p?.policyNumber ?? '');
    _insuredValueCtrl = TextEditingController(text: p?.insuredValueFx.toString() ?? '');
    _premiumRateCtrl = TextEditingController(text: p?.premiumRate.toString() ?? '');
    _beneficiaryCtrl = TextEditingController(text: p?.beneficiary ?? '');
    _notesCtrl = TextEditingController(text: p?.notes ?? '');

    _coverageType = p?.coverageType ?? 'all_risks';
    _currency = p?.insuredValueCurrency;
    _exchangeRate = p?.exchangeRate;
    _exchangeRateCtrl = TextEditingController(text: _exchangeRate?.toString() ?? '');

    if (p == null) {
      _loadPreview();
    }
  }

  @override
  void dispose() {
    _blNumberCtrl.dispose();
    _policyNumberCtrl.dispose();
    _insuredValueCtrl.dispose();
    _premiumRateCtrl.dispose();
    _beneficiaryCtrl.dispose();
    _notesCtrl.dispose();
    _exchangeRateCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadPreview() async {
    final shipmentId = _shipmentId;
    if (shipmentId == null) return;
    try {
      final repo = ref.read(logisticsInvoicesRepositoryProvider);
      final parsedRate = double.tryParse(_premiumRateCtrl.text.trim());
      final preview = parsedRate != null && parsedRate > 0
          ? await repo.getInsurancePreview(
              shipmentId,
              premiumRate: parsedRate,
              coverageType: _coverageType,
            )
          : await repo.getInsurancePreview(shipmentId, coverageType: _coverageType);

      if (!mounted) return;
      setState(() {
        _previewError = null;
        _insuredValueCtrl.text = preview.insuredValueFx.toStringAsFixed(2);
        _currency = preview.currency;
        _exchangeRate = preview.exchangeRate;
        _exchangeRateCtrl.text = preview.exchangeRate.toString();
      });
    } catch (e) {
      if (!mounted) return;
      final errText = ApiErrorText.of(context.l10n, e);
      setState(() => _previewError = errText);
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(
        AppTheme.snackBar(context, errText, severity: AppSeverity.danger),
      );
    }
  }

  bool get _hasValidExchangeRate => _exchangeRate != null && _exchangeRate! > 0;
  double? get _insuredValueFx => double.tryParse(_insuredValueCtrl.text.trim());
  double? get _premiumRate => double.tryParse(_premiumRateCtrl.text.trim());
  double? get _premiumAmountFx =>
      _insuredValueFx != null && _premiumRate != null ? _insuredValueFx! * (_premiumRate! / 100.0) : null;
  double? get _premiumAmountEgp =>
      _hasValidExchangeRate && _premiumAmountFx != null ? _premiumAmountFx! * _exchangeRate! : null;
  double? get _stampDutyEgp => _premiumAmountEgp != null ? _premiumAmountEgp! * 0.001 : null;
  double? get _supervisoryFeeEgp => _premiumAmountEgp != null ? _premiumAmountEgp! * 0.12 : null;
  double? get _netPremiumEgp => _premiumAmountEgp != null
      ? _premiumAmountEgp! + _stampDutyEgp! + _supervisoryFeeEgp!
      : null;

  Future<void> _savePolicy() async {
    final isValid = _formKey.currentState!.validate();
    if (!isValid) return;

    if (!_hasValidExchangeRate) {
      final isArabic = Localizations.localeOf(context).languageCode == 'ar';
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(
        AppTheme.snackBar(
          context,
          isArabic
              ? 'يرجى إدخال سعر صرف صالح أكبر من صفر قبل إصدار الوثيقة.'
              : 'Please enter a valid exchange rate greater than zero before issuing the policy.',
          severity: AppSeverity.warning,
        ),
      );
      return;
    }

    setState(() => _isLoading = true);
    try {
      final repo = ref.read(logisticsInvoicesRepositoryProvider);
      final payload = {
        'shipment_id': _shipmentId,
        'bl_number': _blNumberCtrl.text.trim().isEmpty ? null : _blNumberCtrl.text.trim(),
        'insurance_company_id': _companyId,
        'insurance_company_name': _companyName.trim(),
        'policy_number': _policyNumberCtrl.text.trim(),
        'policy_date': DateTime.now().toIso8601String(),
        'coverage_type': _coverageType,
        'insured_value_fx': _insuredValueFx,
        'insured_value_currency': _currency,
        'premium_rate': _premiumRate,
        'premium_amount_fx': _premiumAmountFx,
        'exchange_rate': _exchangeRate,
        'premium_amount_egp': _premiumAmountEgp,
        'stamp_duty_egp': _stampDutyEgp,
        'supervisory_fee_egp': _supervisoryFeeEgp,
        'net_premium_egp': _netPremiumEgp,
        'beneficiary': _beneficiaryCtrl.text.trim().isEmpty ? null : _beneficiaryCtrl.text.trim(),
        'notes': _notesCtrl.text.trim().isEmpty ? null : _notesCtrl.text.trim(),
      };

      await repo.createInsurancePolicy(payload);
      ref.invalidate(insurancePoliciesListProvider);

      if (mounted) {
        final isArabic = Localizations.localeOf(context).languageCode == 'ar';
        final messenger = ScaffoldMessenger.maybeOf(context);
        final snackBar = AppTheme.snackBar(
          context,
          isArabic
              ? 'تم إصدار وثيقة التأمين البحري بنجاح!'
              : 'Marine insurance policy issued successfully!',
          severity: AppSeverity.success,
        );
        Navigator.pop(context, true);
        messenger?.showSnackBar(snackBar);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.maybeOf(context)?.showSnackBar(
          AppTheme.snackBar(context, ApiErrorText.of(context.l10n, e), severity: AppSeverity.danger),
        );
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  Future<void> _generateInvoice() async {
    if (widget.initialPolicy == null) return;
    setState(() => _isGeneratingInvoice = true);
    try {
      final repo = ref.read(logisticsInvoicesRepositoryProvider);
      await repo.generateInvoiceFromPolicy(widget.initialPolicy!.policyId);
      ref.invalidate(insurancePoliciesListProvider);
      ref.invalidate(logisticsInvoicesListProvider);

      if (mounted) {
        final isArabic = Localizations.localeOf(context).languageCode == 'ar';
        final messenger = ScaffoldMessenger.maybeOf(context);
        final snackBar = AppTheme.snackBar(
          context,
          isArabic ? 'تم توليد الفاتورة من الوثيقة بنجاح!' : 'Invoice generated from policy!',
          severity: AppSeverity.success,
        );
        Navigator.pop(context, true);
        messenger?.showSnackBar(snackBar);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.maybeOf(context)?.showSnackBar(
          AppTheme.snackBar(context, ApiErrorText.of(context.l10n, e), severity: AppSeverity.danger),
        );
      }
    } finally {
      if (mounted) setState(() => _isGeneratingInvoice = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final isEdit = widget.initialPolicy != null;

    return Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusLg)),
      child: SelectionArea(
        child: Container(
          width: 720,
          padding: const EdgeInsetsDirectional.all(20),
          child: Form(
            key: _formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Icon(Icons.shield_outlined, color: AppTheme.cobalt, size: 24),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        isEdit
                            ? (isArabic
                                ? 'وثيقة التأمين البحري: ${widget.initialPolicy!.policyCode}'
                                : 'Marine Policy: ${widget.initialPolicy!.policyCode}')
                            : (isArabic ? 'إصدار وثيقة تأمين بحري جديدة' : 'Issue Marine Insurance Policy'),
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.bold,
                          color: AppTheme.textPrimaryOf(context),
                        ),
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    IconButton(icon: const Icon(Icons.close), onPressed: () => Navigator.pop(context)),
                  ],
                ),
                const Divider(height: 20),
                if (_previewError != null) ...[
                  Container(
                    width: double.infinity,
                    margin: const EdgeInsetsDirectional.only(bottom: 12),
                    padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 8),
                    decoration: BoxDecoration(
                      color: AppTheme.crimsonLight,
                      borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                      border: Border.all(color: AppTheme.crimson.withValues(alpha: 0.4)),
                    ),
                    child: Text(
                      _previewError!,
                      style: TextStyle(
                        fontSize: 12,
                        color: AppTheme.crimsonTextOf(context),
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
                InsurancePolicyFormFields(
                  isArabic: isArabic,
                  isEdit: isEdit,
                  shipmentId: _shipmentId,
                  onShipmentChanged: (id) {
                    setState(() => _shipmentId = id);
                    _loadPreview();
                  },
                  blNumberCtrl: _blNumberCtrl,
                  policyNumberCtrl: _policyNumberCtrl,
                  companyId: _companyId,
                  onCompanyChanged: (id, name) => setState(() {
                    _companyId = id;
                    _companyName = name;
                  }),
                  coverageType: _coverageType,
                  onCoverageTypeChanged: (v) => setState(() => _coverageType = v),
                  insuredValueCtrl: _insuredValueCtrl,
                  currency: _currency,
                  premiumRateCtrl: _premiumRateCtrl,
                  exchangeRateCtrl: _exchangeRateCtrl,
                  onExchangeRateChanged: (r) => setState(() => _exchangeRate = r),
                  onAmountsChanged: () => setState(() {}),
                  beneficiaryCtrl: _beneficiaryCtrl,
                ),
                const SizedBox(height: 12),
                InsurancePremiumSummaryStrip(
                  isArabic: isArabic,
                  currency: _currency,
                  premiumAmountFx: _premiumAmountFx,
                  premiumAmountEgp: _premiumAmountEgp,
                  stampDutyEgp: _stampDutyEgp,
                  supervisoryFeeEgp: _supervisoryFeeEgp,
                  netPremiumEgp: _netPremiumEgp,
                ),
                const SizedBox(height: 16),
                Row(
                  mainAxisAlignment: MainAxisAlignment.end,
                  children: [
                    if (isEdit && !widget.initialPolicy!.invoiceGenerated) ...[
                      AppButton(
                        label: isArabic ? 'توليد فاتورة خدمة' : 'Generate Service Invoice',
                        variant: AppButtonVariant.warning,
                        icon: Icons.receipt_long,
                        isLoading: _isGeneratingInvoice,
                        onPressed: _generateInvoice,
                      ),
                      const SizedBox(width: 8),
                    ],
                    TextButton(
                      onPressed: () => Navigator.pop(context),
                      child: Text(isArabic ? 'إلغاء' : 'Cancel'),
                    ),
                    const SizedBox(width: 8),
                    AppButton(
                      label: isEdit
                          ? (isArabic ? 'تحديث الوثيقة' : 'Update Policy')
                          : (isArabic ? 'إصدار الوثيقة' : 'Issue Policy'),
                      variant: AppButtonVariant.primary,
                      icon: Icons.check,
                      isLoading: _isLoading,
                      onPressed: (_isLoading || _previewError != null) ? null : _savePolicy,
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
