import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/constants/api_constants.dart';
import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../providers/warehouse_receiving_provider.dart';

/// 📋 Phase 9 Dialog for filing a Cargo Insurance Damage Claim (Warehouse Receiving & Discrepancies)
class DamageClaimDialog extends StatefulWidget {
  final int? receivingId, importFileId;
  final String? initialGrnCode, initialPolicyNumber, initialProtocolNumber;
  final String? insuranceCompany;
  final double? maxClaimLimitEgp;
  final double? initialClaimAmount;
  final String? initialCurrency, initialDamageNotes, initialSurveyor;
  final Future<void> Function(Map<String, dynamic> claimData)? onClaimSubmitted;

  const DamageClaimDialog({
    super.key,
    this.receivingId,
    this.importFileId,
    this.initialGrnCode,
    this.initialPolicyNumber,
    this.initialProtocolNumber,
    this.insuranceCompany,
    this.maxClaimLimitEgp,
    this.initialClaimAmount,
    this.initialCurrency,
    this.initialDamageNotes,
    this.initialSurveyor,
    this.onClaimSubmitted,
  });

  /// Static launcher with Gate Check: validates policy before opening
  static Future<void> show({
    required BuildContext context,
    required WidgetRef ref,
    required int importFileId,
    int? receivingId,
    String? grnCode,
    String? protocolNumber,
    double? estimatedDamage,
    String? damageNotes,
  }) async {
    final l = context.l10n;
    final isAr = l.isArabic;
    final dio = ref.read(dioProvider);

    try {
      final res = await dio.get(
        '${ApiConstants.baseUrl}/cargo-insurance/validate-damage-claim-eligibility/$importFileId',
      );
      final data = res.data as Map<String, dynamic>;
      final isEligible = data['eligible'] == true;

      if (!context.mounted) return;

      if (!isEligible) {
        final reason = data['rejection_reason'] as String? ??
            (isAr
                ? '⚠️ لا يمكن تقديم مطالبة تعويض لشركة التأمين: ملف الشحنة غير مرتبط بوثيقة تأمين سارية ومُصدرة (Uninsured Shipment).'
                : 'Cannot file damage claim: Shipment has no active issued insurance policy.');

        showDialog(
          context: context,
          builder: (ctx) => AlertDialog(
            title: Row(
              children: [
                const Icon(Icons.warning_amber_rounded, color: AppTheme.crimson, size: 22),
                const SizedBox(width: 8),
                Text(isAr ? 'بوابة التحقق التأميني' : 'Insurance Gate Check'),
              ],
            ),
            content: Text(reason),
            actions: [
              AppButton(
                label: isAr ? 'حسناً' : 'OK',
                variant: AppButtonVariant.secondary,
                onPressed: () => Navigator.of(ctx).pop(),
              ),
            ],
          ),
        );
        return;
      }

      final policyNo = data['policy_number'] as String?;
      final company = data['insurance_company'] as String?;
      final maxLimit = (data['max_claim_limit_egp'] as num?)?.toDouble();

      showDialog(
        context: context,
        builder: (ctx) => DamageClaimDialog(
          receivingId: receivingId,
          importFileId: importFileId,
          initialGrnCode: grnCode,
          initialPolicyNumber: policyNo,
          insuranceCompany: company,
          maxClaimLimitEgp: maxLimit,
          initialProtocolNumber: protocolNumber,
          initialClaimAmount: estimatedDamage,
          initialDamageNotes: damageNotes,
          onClaimSubmitted: (payload) async {
            if (receivingId != null) {
              await ref.read(warehouseReceivingProvider.notifier).reportDiscrepancy(receivingId, payload);
            }
          },
        ),
      );
    } catch (e) {
      if (context.mounted) {
        AppTheme.snackBar(context, ApiErrorText.of(l, e), severity: AppSeverity.danger);
      }
    }
  }

  @override
  State<DamageClaimDialog> createState() => _DamageClaimDialogState();
}

class _DamageClaimDialogState extends State<DamageClaimDialog> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _grnCtrl, _policyCtrl, _protocolCtrl, _amountCtrl, _surveyorCtrl, _notesCtrl;
  late String _currency;
  bool _isSubmitting = false;

  @override
  void initState() {
    super.initState();
    _grnCtrl = TextEditingController(text: widget.initialGrnCode ?? '');
    _policyCtrl = TextEditingController(text: widget.initialPolicyNumber ?? '');
    _protocolCtrl = TextEditingController(text: widget.initialProtocolNumber ?? '');
    _amountCtrl = TextEditingController(text: widget.initialClaimAmount?.toStringAsFixed(2) ?? '');
    _surveyorCtrl = TextEditingController(text: widget.initialSurveyor ?? '');
    _notesCtrl = TextEditingController(text: widget.initialDamageNotes ?? '');
    _currency = widget.initialCurrency ?? 'EGP';
  }

  @override
  void dispose() {
    for (final c in [_grnCtrl, _policyCtrl, _protocolCtrl, _amountCtrl, _surveyorCtrl, _notesCtrl]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _isSubmitting = true);
    final nav = Navigator.of(context), messenger = ScaffoldMessenger.of(context);
    final isAr = context.l10n.isArabic, l10n = context.l10n;

    final payload = {
      'receiving_id': widget.receivingId,
      'import_file_id': widget.importFileId,
      'discrepancy_type': 'Damage',
      'grn_code': _grnCtrl.text.trim(),
      'insurance_claim_ref': _policyCtrl.text.trim(),
      'inspection_protocol_number': _protocolCtrl.text.trim(),
      'surveyor_agency': _surveyorCtrl.text.trim(),
      'claim_amount_estimated': double.tryParse(_amountCtrl.text.trim()) ?? 0.0,
      'claim_currency': _currency,
      'discrepancy_notes': _notesCtrl.text.trim(),
      'insurance_claim_filed': true,
      'filed_at': DateTime.now().toIso8601String(),
    };

    try {
      if (widget.onClaimSubmitted != null) await widget.onClaimSubmitted!(payload);
      if (!mounted) return;
      nav.pop(payload);
      messenger.showSnackBar(AppTheme.snackBar(
        context,
        isAr ? 'تم تسجيل المطالبة التأمينية بنجاح' : 'Damage claim submitted successfully',
        severity: AppSeverity.success,
      ));
    } catch (e) {
      if (!mounted) return;
      messenger.showSnackBar(AppTheme.snackBar(context, ApiErrorText.of(l10n, e), severity: AppSeverity.danger));
    } finally {
      if (mounted) setState(() => _isSubmitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isAr = context.l10n.isArabic;
    final width = (MediaQuery.sizeOf(context).width - 32).clamp(320.0, 580.0);

    return SelectionArea(
      child: AlertDialog(
        backgroundColor: AppTheme.surfaceOf(context),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusMd)),
        titlePadding: const EdgeInsetsDirectional.fromSTEB(20, 18, 16, 8),
        title: Row(
          children: [
            Container(
              padding: const EdgeInsetsDirectional.all(8),
              decoration: BoxDecoration(
                color: AppTheme.crimson.withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(AppTheme.radiusMd),
              ),
              child: const Icon(Icons.assignment_late_outlined, color: AppTheme.crimson, size: 22),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    isAr ? 'تسجيل مطالبة تعويض تأميني (توالف)' : 'Cargo Damage Insurance Claim',
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                  ),
                  Text(
                    isAr ? 'توثيق هوالك البضاعة ومحضر المعاينة' : 'Document goods damage & survey report',
                    style: TextStyle(fontSize: 11.5, color: AppTheme.textSecondaryOf(context)),
                  ),
                ],
              ),
            ),
            IconButton(
              icon: const Icon(Icons.close, size: 18),
              splashRadius: 18,
              onPressed: () => Navigator.of(context).pop(),
            ),
          ],
        ),
        content: SizedBox(
          width: width,
          child: Form(
            key: _formKey,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (widget.insuranceCompany != null || widget.maxClaimLimitEgp != null)
                    Container(
                      margin: const EdgeInsetsDirectional.only(bottom: 12),
                      padding: const EdgeInsetsDirectional.all(10),
                      decoration: BoxDecoration(
                        color: AppTheme.cobalt.withValues(alpha: 0.08),
                        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                        border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.3)),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.verified_user_outlined, color: AppTheme.cobalt, size: 18),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              '${widget.insuranceCompany ?? ""} | '
                              '${isAr ? "الحد الأقصى للتغطية:" : "Max Limit:"} '
                              '${widget.maxClaimLimitEgp != null ? "${widget.maxClaimLimitEgp!.toStringAsFixed(2)} جم" : "غير محدد"}',
                              style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                            ),
                          ),
                        ],
                      ),
                    ),
                  Row(
                    children: [
                      Expanded(child: _buildField(_grnCtrl, isAr ? 'إذن الاستلام' : 'GRN Reference', isAr, req: true)),
                      const SizedBox(width: 12),
                      Expanded(child: _buildField(_policyCtrl, isAr ? 'وثيقة التأمين' : 'Policy Number', isAr, req: true, readOnly: true)),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(child: _buildField(_protocolCtrl, isAr ? 'محضر المعاينة' : 'Survey Protocol', isAr, req: true)),
                      const SizedBox(width: 12),
                      Expanded(child: _buildField(_surveyorCtrl, isAr ? 'خبير المعاينة' : 'Surveyor Agency', isAr)),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        flex: 2,
                        child: _buildField(
                          _amountCtrl,
                          isAr ? 'قيمة التلف التقديرية' : 'Estimated Damage',
                          isAr,
                          req: true,
                          num: true,
                          maxLimit: widget.maxClaimLimitEgp,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: SearchableDropdownField<String>(
                          labelText: isAr ? 'العملة' : 'Currency',
                          value: _currency,
                          items: ['EGP', 'USD', 'EUR'].map((c) => SearchableDropdownItem(value: c, label: c)).toList(),
                          onChanged: (val) => val != null ? setState(() => _currency = val) : null,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _notesCtrl,
                    maxLines: 3,
                    decoration: InputDecoration(
                      labelText: isAr ? 'بيان الأضرار والملاحظات' : 'Damage Description & Notes',
                      border: const OutlineInputBorder(),
                      contentPadding: const EdgeInsets.all(12),
                    ),
                    validator: (v) => (v == null || v.trim().isEmpty)
                        ? (isAr ? 'يجب إدخال بيان الأضرار' : 'Description is required')
                        : null,
                  ),
                ],
              ),
            ),
          ),
        ),
        actionsPadding: const EdgeInsetsDirectional.fromSTEB(20, 8, 20, 16),
        actions: [
          AppButton(
            label: isAr ? 'إلغاء' : 'Cancel',
            variant: AppButtonVariant.secondary,
            onPressed: _isSubmitting ? null : () => Navigator.of(context).pop(),
          ),
          AppButton(
            label: isAr ? 'تسجيل المطالبة' : 'Submit Claim',
            variant: AppButtonVariant.danger,
            icon: Icons.assignment_late_outlined,
            isLoading: _isSubmitting,
            onPressed: _isSubmitting ? null : _submit,
          ),
        ],
      ),
    );
  }

  Widget _buildField(
    TextEditingController ctrl,
    String label,
    bool isAr, {
    bool req = false,
    bool num = false,
    bool readOnly = false,
    double? maxLimit,
  }) {
    return TextFormField(
      controller: ctrl,
      readOnly: readOnly,
      keyboardType: num ? const TextInputType.numberWithOptions(decimal: true) : null,
      decoration: InputDecoration(
        labelText: label,
        border: const OutlineInputBorder(),
        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
        suffixIcon: IconButton(
          icon: const Icon(Icons.copy_rounded, size: 14),
          splashRadius: 16,
          tooltip: isAr ? 'نسخ' : 'Copy',
          onPressed: () => CopyHelper.copy(context, ctrl.text),
        ),
      ),
      validator: (v) {
        if (!req) return null;
        if (v == null || v.trim().isEmpty) return isAr ? 'هذا الحقل مطلوب' : 'Field is required';
        if (num) {
          final val = double.tryParse(v.trim());
          if (val == null || val <= 0) {
            return isAr ? 'أدخل قيمة صحيحة' : 'Enter valid number';
          }
          if (maxLimit != null && maxLimit > 0 && val > maxLimit) {
            return isAr
                ? 'يتجاوز الحد الأقصى للتأمين (${maxLimit.toStringAsFixed(2)})'
                : 'Exceeds maximum insured limit (${maxLimit.toStringAsFixed(2)})';
          }
        }
        return null;
      },
    );
  }
}
