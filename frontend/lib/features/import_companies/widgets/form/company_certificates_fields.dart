import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../models/import_company_model.dart';

/// Nafeza token and international certificates section for ImportCompanyFormDialog
class CompanyCertificatesFields extends StatelessWidget {
  final ImportCompanyModel? companyToEdit;
  final TextEditingController nafezaTokenCtrl;
  final bool obscureToken;
  final VoidCallback onToggleObscure;

  final DateTime? nafezaTokenExpiry;
  final ValueChanged<DateTime?> onNafezaTokenExpiryChanged;

  final bool hasWipo;
  final TextEditingController wipoCtrl;
  final DateTime? wipoExpiry;
  final ValueChanged<bool?> onWipoChanged;
  final ValueChanged<DateTime?> onWipoExpiryChanged;

  final bool hasEuipo;
  final TextEditingController euipoCtrl;
  final DateTime? euipoExpiry;
  final ValueChanged<bool?> onEuipoChanged;
  final ValueChanged<DateTime?> onEuipoExpiryChanged;

  final bool hasGlobalBrand;
  final TextEditingController globalBrandCtrl;
  final DateTime? globalBrandExpiry;
  final ValueChanged<bool?> onGlobalBrandChanged;
  final ValueChanged<DateTime?> onGlobalBrandExpiryChanged;

  final bool hasIso9001;
  final TextEditingController iso9001Ctrl;
  final DateTime? iso9001Expiry;
  final ValueChanged<bool?> onIso9001Changed;
  final ValueChanged<DateTime?> onIso9001ExpiryChanged;

  const CompanyCertificatesFields({
    super.key,
    required this.companyToEdit,
    required this.nafezaTokenCtrl,
    required this.obscureToken,
    required this.onToggleObscure,
    this.nafezaTokenExpiry,
    required this.onNafezaTokenExpiryChanged,
    required this.hasWipo,
    required this.wipoCtrl,
    this.wipoExpiry,
    required this.onWipoChanged,
    required this.onWipoExpiryChanged,
    required this.hasEuipo,
    required this.euipoCtrl,
    this.euipoExpiry,
    required this.onEuipoChanged,
    required this.onEuipoExpiryChanged,
    required this.hasGlobalBrand,
    required this.globalBrandCtrl,
    this.globalBrandExpiry,
    required this.onGlobalBrandChanged,
    required this.onGlobalBrandExpiryChanged,
    required this.hasIso9001,
    required this.iso9001Ctrl,
    this.iso9001Expiry,
    required this.onIso9001Changed,
    required this.onIso9001ExpiryChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Section: Nafeza Token & Expiry
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: Colors.blueGrey.shade50.withValues(alpha: 0.5),
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: Colors.blueGrey.shade200),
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
              const SizedBox(height: 8),
              CustomTextField(
                controller: nafezaTokenCtrl,
                label: l10n.importCompaniesNafezaTokenLabel,
                icon: Icons.lock_outline,
                obscureText: obscureToken,
                hint: (companyToEdit?.hasNafezaToken == true)
                    ? (companyToEdit?.maskedNafezaToken ?? '****')
                    : 'NFZ-TK-xxxxxxxx',
                suffixIcon: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    IconButton(
                      icon: Icon(
                        obscureToken ? Icons.visibility_off : Icons.visibility,
                        size: 16,
                        color: Colors.grey,
                      ),
                      tooltip: obscureToken
                          ? l10n.importCompaniesShowTokenTooltip
                          : l10n.importCompaniesHideTokenTooltip,
                      onPressed: onToggleObscure,
                    ),
                    IconButton(
                      icon: const Icon(Icons.copy_rounded, size: 16, color: Colors.grey),
                      tooltip: l10n.importCompaniesCopyFieldTooltip,
                      onPressed: () => CopyHelper.copy(
                        context,
                        nafezaTokenCtrl.text.isNotEmpty
                            ? nafezaTokenCtrl.text
                            : (companyToEdit?.maskedNafezaToken ?? ''),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: AppDatePickerField(
                      label: isAr ? 'تاريخ انتهاء رمز نافذة (Nafeza Token)' : 'Nafeza Token Expiry Date',
                      value: nafezaTokenExpiry,
                      allowClear: true,
                      isRequired: false,
                      onChanged: onNafezaTokenExpiryChanged,
                    ),
                  ),
                  if (nafezaTokenExpiry != null) ...[
                    const SizedBox(width: 10),
                    CertificateExpiryBadge(expiryDate: nafezaTokenExpiry),
                  ],
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),

        // Section: International Certificates & ISO
        Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: Colors.amber.shade50.withValues(alpha: 0.4),
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: Colors.amber.shade300),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(Icons.verified_rounded, size: 18, color: Colors.amber.shade900),
                  const SizedBox(width: 8),
                  Text(
                    l10n.importCompaniesCertificatesSection,
                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.amber.shade900),
                  ),
                ],
              ),
              const SizedBox(height: 10),

              // 1. WIPO
              CheckboxListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(l10n.importCompaniesWipoTitle),
                value: hasWipo,
                activeColor: AppTheme.cobalt,
                onChanged: onWipoChanged,
              ),
              if (hasWipo) ...[
                Padding(
                  padding: const EdgeInsets.only(bottom: 8.0),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: CustomTextField(
                              controller: wipoCtrl,
                              label: l10n.importCompaniesWipoRegLabel,
                              icon: Icons.numbers,
                              hint: 'e.g. 1234567',
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: AppDatePickerField(
                              label: isAr ? 'تاريخ انتهاء WIPO' : 'WIPO Expiry Date',
                              value: wipoExpiry,
                              allowClear: true,
                              isRequired: false,
                              onChanged: onWipoExpiryChanged,
                            ),
                          ),
                        ],
                      ),
                      if (wipoExpiry != null) ...[
                        const SizedBox(height: 6),
                        CertificateExpiryBadge(expiryDate: wipoExpiry),
                      ],
                    ],
                  ),
                ),
              ],

              // 2. EUIPO
              CheckboxListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(l10n.importCompaniesEuipoTitle),
                value: hasEuipo,
                activeColor: AppTheme.cobalt,
                onChanged: onEuipoChanged,
              ),
              if (hasEuipo) ...[
                Padding(
                  padding: const EdgeInsets.only(bottom: 8.0),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: CustomTextField(
                              controller: euipoCtrl,
                              label: l10n.importCompaniesEuipoRegLabel,
                              icon: Icons.numbers,
                              hint: 'e.g. 018345678',
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: AppDatePickerField(
                              label: isAr ? 'تاريخ انتهاء EUIPO' : 'EUIPO Expiry Date',
                              value: euipoExpiry,
                              allowClear: true,
                              isRequired: false,
                              onChanged: onEuipoExpiryChanged,
                            ),
                          ),
                        ],
                      ),
                      if (euipoExpiry != null) ...[
                        const SizedBox(height: 6),
                        CertificateExpiryBadge(expiryDate: euipoExpiry),
                      ],
                    ],
                  ),
                ),
              ],

              // 3. Global Brand Database
              CheckboxListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(isAr ? 'قاعدة بيانات العلامات العالمية' : 'Global Brand Database'),
                value: hasGlobalBrand,
                activeColor: AppTheme.cobalt,
                onChanged: onGlobalBrandChanged,
              ),
              if (hasGlobalBrand) ...[
                Padding(
                  padding: const EdgeInsets.only(bottom: 8.0),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: CustomTextField(
                              controller: globalBrandCtrl,
                              label: isAr
                                  ? 'معرف العلامة في قاعدة بيانات العلامات العالمية'
                                  : 'Global Brand DB Identifier',
                              icon: Icons.numbers,
                              hint: 'e.g. GBD-987654',
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: AppDatePickerField(
                              label: isAr ? 'تاريخ انتهاء العلامة العالمية' : 'Global Brand Expiry Date',
                              value: globalBrandExpiry,
                              allowClear: true,
                              isRequired: false,
                              onChanged: onGlobalBrandExpiryChanged,
                            ),
                          ),
                        ],
                      ),
                      if (globalBrandExpiry != null) ...[
                        const SizedBox(height: 6),
                        CertificateExpiryBadge(expiryDate: globalBrandExpiry),
                      ],
                    ],
                  ),
                ),
              ],

              // 4. ISO 9001
              CheckboxListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(isAr ? 'شهادة نظام إدارة الجودة (ISO 9001)' : 'ISO 9001 Certificate'),
                value: hasIso9001,
                activeColor: AppTheme.cobalt,
                onChanged: onIso9001Changed,
              ),
              if (hasIso9001) ...[
                Padding(
                  padding: const EdgeInsets.only(bottom: 8.0),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: CustomTextField(
                              controller: iso9001Ctrl,
                              label: isAr ? 'رقم شهادة ISO 9001' : 'ISO 9001 Certificate No.',
                              icon: Icons.verified_user_outlined,
                              hint: 'e.g. ISO-9001-2015-XYZ',
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: AppDatePickerField(
                              label: isAr ? 'تاريخ انتهاء شهادة ISO 9001' : 'ISO 9001 Expiry Date',
                              value: iso9001Expiry,
                              allowClear: true,
                              isRequired: false,
                              onChanged: onIso9001ExpiryChanged,
                            ),
                          ),
                        ],
                      ),
                      if (iso9001Expiry != null) ...[
                        const SizedBox(height: 6),
                        CertificateExpiryBadge(expiryDate: iso9001Expiry),
                      ],
                    ],
                  ),
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }
}
