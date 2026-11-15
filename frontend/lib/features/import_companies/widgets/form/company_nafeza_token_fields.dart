import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';

/// Nafeza secure token and its expiry date section for ImportCompanyFormDialog
class CompanyNafezaTokenFields extends StatelessWidget {
  final TextEditingController nafezaTokenCtrl;
  final bool obscureToken;
  final VoidCallback onToggleObscure;
  final DateTime? nafezaTokenExpiry;
  final ValueChanged<DateTime?> onNafezaTokenExpiryChanged;
  final Widget? copySuffix;
  final String? hint;

  const CompanyNafezaTokenFields({
    super.key,
    required this.nafezaTokenCtrl,
    required this.obscureToken,
    required this.onToggleObscure,
    this.nafezaTokenExpiry,
    required this.onNafezaTokenExpiryChanged,
    this.copySuffix,
    this.hint,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.cobalt.withValues(alpha: 0.04),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.vpn_key_rounded, size: 16, color: AppTheme.cobalt),
              const SizedBox(width: 6),
              Text(
                l10n.importCompaniesNafezaTokenSection,
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.cobalt),
              ),
            ],
          ),
          const SizedBox(height: 12),
          CustomTextField(
            controller: nafezaTokenCtrl,
            label: l10n.importCompaniesNafezaTokenLabel,
            icon: Icons.lock_outline_rounded,
            obscureText: obscureToken,
            hint: hint ?? 'NFZ-TK-xxxxxxxx',
            suffixIcon: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                IconButton(
                  icon: Icon(
                    obscureToken ? Icons.visibility_off : Icons.visibility,
                    size: 16,
                    color: AppTheme.textSecondary,
                  ),
                  tooltip: obscureToken
                      ? l10n.importCompaniesShowTokenTooltip
                      : l10n.importCompaniesHideTokenTooltip,
                  onPressed: onToggleObscure,
                ),
                if (copySuffix != null) copySuffix!,
              ],
            ),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: AppDatePickerField(
                  label: isAr ? 'تاريخ انتهاء رمز نافذة' : 'Nafeza Token Expiry Date',
                  value: nafezaTokenExpiry,
                  allowClear: true,
                  isRequired: false,
                  onChanged: onNafezaTokenExpiryChanged,
                ),
              ),
              if (nafezaTokenExpiry != null) ...[
                const SizedBox(width: 12),
                CertificateExpiryBadge(expiryDate: nafezaTokenExpiry),
              ],
            ],
          ),
        ],
      ),
    );
  }
}
