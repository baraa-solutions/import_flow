import 'package:flutter/material.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/widgets/app_status_badge.dart';
import 'package:frontend/core/widgets/buttons/app_button.dart';
import 'package:frontend/core/widgets/copyable_data_helper.dart';
import 'package:frontend/features/cargo_insurance/models/cargo_insurance_model.dart';

/// 🎫 Reusable Insurance Policy Card
class InsurancePolicyCard extends StatelessWidget {
  final CargoInsuranceModel? policy;
  final String? policyNumber, certificateCode, insuranceCompanyName;
  final double? insuredValue, cifValue;
  final String? currency, coverageClause, status;
  final VoidCallback? onViewDetails, onPrint;

  const InsurancePolicyCard({
    super.key,
    this.policy,
    this.policyNumber,
    this.certificateCode,
    this.insuranceCompanyName,
    this.insuredValue,
    this.cifValue,
    this.currency,
    this.coverageClause,
    this.status,
    this.onViewDetails,
    this.onPrint,
  });

  String get _policyNumber => policyNumber ?? policy?.policyNumber ?? policy?.certificateCode ?? '—';
  String get _certificateCode => certificateCode ?? policy?.certificateCode ?? '';
  String get _companyName => insuranceCompanyName ?? policy?.insuranceCompanyName ?? '—';
  double get _insuredVal => insuredValue ?? policy?.insuredValue ?? 0.0;
  String get _curr => currency ?? policy?.currency ?? 'USD';
  String get _clause => coverageClause ?? policy?.coverageClause ?? 'ICC_A';
  String get _status => status ?? policy?.status ?? 'ISSUED';

  static String _formatNumber(double val) {
    return val.toStringAsFixed(2).replaceAllMapped(
      RegExp(r'(\d{1,3})(?=(\d{3})+(?!\d))'),
      (Match m) => '${m[1]},',
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isAr = l.isArabic;
    final isIssued = _status == 'ISSUED';

    return SelectionArea(
      child: Container(
        padding: const EdgeInsetsDirectional.all(16),
        decoration: BoxDecoration(
          color: AppTheme.surfaceOf(context),
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(
            color: isIssued ? AppTheme.emerald.withValues(alpha: 0.35) : AppTheme.borderOf(context),
            width: isIssued ? 1.5 : 1.0,
          ),
          boxShadow: [
            BoxShadow(
              color: AppTheme.black.withValues(alpha: 0.04),
              blurRadius: 8,
              offset: const Offset(0, 2),
            ),
          ],
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            // Top: Company & Badge
            Row(
              children: [
                Container(
                  padding: const EdgeInsetsDirectional.all(8),
                  decoration: BoxDecoration(
                    color: (isIssued ? AppTheme.emerald : AppTheme.cobalt).withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                  ),
                  child: Icon(
                    isIssued ? Icons.verified_user_rounded : Icons.shield_outlined,
                    color: isIssued ? AppTheme.emerald : AppTheme.cobalt,
                    size: 20,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        _companyName,
                        style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                      if (_certificateCode.isNotEmpty)
                        Text(
                          _certificateCode,
                          style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context)),
                        ),
                    ],
                  ),
                ),
                AppStatusBadge(
                  label: isIssued ? (isAr ? 'سارية / صادرة' : 'ISSUED') : (isAr ? 'مسودة' : 'DRAFT'),
                  severity: isIssued ? AppSeverity.success : AppSeverity.warning,
                  size: AppStatusBadgeSize.small,
                ),
              ],
            ),
            const SizedBox(height: 14),

            // Policy Number Pill
            Container(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 8),
              decoration: BoxDecoration(
                color: AppTheme.surfaceAltOf(context),
                borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                border: Border.all(color: AppTheme.borderOf(context)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.tag_rounded, size: 16, color: AppTheme.cobalt),
                  const SizedBox(width: 6),
                  Text(
                    isAr ? 'رقم الوثيقة:' : 'Policy No:',
                    style: TextStyle(fontSize: 11.5, color: AppTheme.textSecondaryOf(context), fontWeight: FontWeight.w500),
                  ),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      _policyNumber,
                      style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, fontFamily: 'monospace'),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.copy_rounded, size: 14),
                    splashRadius: 16,
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(minWidth: 24, minHeight: 24),
                    tooltip: isAr ? 'نسخ رقم الوثيقة' : 'Copy Policy Number',
                    onPressed: () => CopyHelper.copy(context, _policyNumber),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),

            // Financial Summary Grid
            Row(
              children: [
                Expanded(
                  child: _buildInfo(
                    context,
                    label: isAr ? 'مبلغ التأمين' : 'Insured Value',
                    value: '${_formatNumber(_insuredVal)} $_curr',
                    icon: Icons.payments_outlined,
                    highlight: true,
                  ),
                ),
                Expanded(
                  child: _buildInfo(
                    context,
                    label: isAr ? 'شرط التغطية' : 'Coverage Clause',
                    value: _clause,
                    icon: Icons.security_rounded,
                  ),
                ),
              ],
            ),

            // Action Buttons
            if (onViewDetails != null || onPrint != null) ...[
              Padding(
                padding: const EdgeInsetsDirectional.symmetric(vertical: 10),
                child: Divider(height: 1, color: AppTheme.borderOf(context)),
              ),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  if (onPrint != null) ...[
                    AppButton(
                      size: AppButtonSize.small,
                      variant: AppButtonVariant.ghost,
                      icon: Icons.print_rounded,
                      label: isAr ? 'طباعة' : 'Print',
                      onPressed: onPrint,
                    ),
                    const SizedBox(width: 8),
                  ],
                  if (onViewDetails != null)
                    AppButton(
                      size: AppButtonSize.small,
                      variant: AppButtonVariant.secondary,
                      icon: Icons.visibility_outlined,
                      label: isAr ? 'عرض الوثيقة' : 'View Policy',
                      onPressed: onViewDetails,
                    ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildInfo(BuildContext context, {required String label, required String value, required IconData icon, bool highlight = false}) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 13, color: AppTheme.textSecondaryOf(context)),
            const SizedBox(width: 4),
            Text(label, style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context), fontWeight: FontWeight.w500)),
          ],
        ),
        const SizedBox(height: 3),
        Text(
          value,
          style: TextStyle(
            fontSize: 12.5,
            fontWeight: highlight ? FontWeight.w700 : FontWeight.w600,
            color: highlight ? AppTheme.cobalt : AppTheme.textPrimaryOf(context),
          ),
        ),
      ],
    );
  }
}
