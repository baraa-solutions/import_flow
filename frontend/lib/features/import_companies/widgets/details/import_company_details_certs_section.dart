import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../models/import_company_model.dart';

class ImportCompanyDetailsCertsSection extends StatelessWidget {
  final ImportCompanyModel company;

  const ImportCompanyDetailsCertsSection({super.key, required this.company});

  Widget _buildSectionHeader(IconData icon, String title) {
    return Row(
      children: [
        Icon(icon, size: 18, color: AppTheme.cobalt),
        const SizedBox(width: 8),
        SelectableText(
          title,
          style: const TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.bold,
            color: AppTheme.charcoal,
          ),
        ),
      ],
    );
  }

  Widget _buildSimpleInfoRow(
    BuildContext context,
    IconData icon,
    String label,
    String value, {
    DateTime? expiryDate,
    int? daysToRenew,
  }) {
    final l10n = context.l10n;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 18, color: AppTheme.charcoal),
        const SizedBox(width: 8),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SelectableText(label, style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary)),
              const SizedBox(height: 1),
              Row(
                children: [
                  Expanded(
                    child: SelectableText(
                      value,
                      style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: AppTheme.charcoal),
                    ),
                  ),
                  if (value != '-' && value != 'غير مسجل' && value != 'Not Registered')
                    Tooltip(
                      message: '${l10n.importCompaniesCopyFieldTooltip}: $label',
                      child: InkWell(
                        onTap: () => CopyHelper.copy(context, value),
                        child: const Icon(Icons.copy, size: 13, color: AppTheme.textSecondary),
                      ),
                    ),
                ],
              ),
              if (expiryDate != null) ...[
                const SizedBox(height: 4),
                CertificateExpiryBadge(
                  expiryDate: expiryDate,
                  daysToRenew: daysToRenew,
                  compact: true,
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildComplianceTag(String label, bool isCompliant, IconData icon, {DateTime? expiryDate, int? daysToRenew}) {
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: (isCompliant ? AppTheme.emerald : AppTheme.textSecondary).withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(4),
        border: Border.all(color: (isCompliant ? AppTheme.emerald : AppTheme.textSecondary).withValues(alpha: 0.4)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 13, color: isCompliant ? AppTheme.emerald : AppTheme.textSecondary),
          const SizedBox(width: 4),
          Text(
            label,
            style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.bold,
              color: isCompliant ? AppTheme.emerald : AppTheme.textSecondary,
            ),
          ),
          if (isCompliant && expiryDate != null) ...[
            const SizedBox(width: 6),
            CertificateExpiryBadge(
              expiryDate: expiryDate,
              daysToRenew: daysToRenew,
              compact: true,
            ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isArabic = l10n.isArabic;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Compliance Section
        _buildSectionHeader(Icons.policy_outlined, l10n.complianceAndCertsHeader),
        const SizedBox(height: 10),
        Container(
          width: double.infinity,
          padding: const EdgeInsetsDirectional.all(12),
          decoration: BoxDecoration(
            color: AppTheme.cloudWhite,
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: AppTheme.border),
          ),
          child: Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              _buildComplianceTag(
                l10n.isoCertifiedTag,
                company.hasIso,
                Icons.verified_outlined,
                expiryDate: company.isoExpiry,
                daysToRenew: company.daysUntilIsoExpiry,
              ),
              _buildComplianceTag(
                l10n.decree43Tag,
                company.registeredDecree43,
                Icons.policy_outlined,
                expiryDate: company.decree43Expiry,
                daysToRenew: company.daysUntilDecree43Expiry,
              ),
              _buildComplianceTag(
                l10n.whiteListTag,
                company.whiteListRegistered,
                Icons.shield_outlined,
                expiryDate: company.whiteListExpiry,
                daysToRenew: company.daysUntilWhiteListExpiry,
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),

        // Section: Trademark & Quality Certificates
        _buildSectionHeader(Icons.verified_rounded, l10n.importCompaniesCertificatesSection),
        const SizedBox(height: 10),
        Container(
          padding: const EdgeInsetsDirectional.all(14),
          decoration: BoxDecoration(
            color: AppTheme.orange.withValues(alpha: 0.04),
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: AppTheme.orange.withValues(alpha: 0.3)),
          ),
          child: Column(
            children: [
              Row(
                children: [
                  Expanded(
                    child: _buildSimpleInfoRow(
                      context,
                      Icons.verified_outlined,
                      'WIPO Madrid Monitor',
                      company.hasWipo
                          ? (company.wipoNumber != null && company.wipoNumber!.isNotEmpty
                              ? (isArabic ? 'مسجل (#${company.wipoNumber})' : 'Registered (#${company.wipoNumber})')
                              : (isArabic ? 'نعم (مسجل)' : 'Yes (Registered)'))
                          : (isArabic ? 'غير مسجل' : 'Not Registered'),
                      expiryDate: company.hasWipo ? company.wipoExpiry : null,
                      daysToRenew: company.daysUntilWipoExpiry,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: _buildSimpleInfoRow(
                      context,
                      Icons.verified_outlined,
                      isArabic ? 'مكتب الملكية الفكرية الأوروبي (EUIPO)' : 'EUIPO',
                      company.hasEuipo
                          ? (company.euipoNumber != null && company.euipoNumber!.isNotEmpty
                              ? (isArabic ? 'مسجل (#${company.euipoNumber})' : 'Registered (#${company.euipoNumber})')
                              : (isArabic ? 'نعم (مسجل)' : 'Yes (Registered)'))
                          : (isArabic ? 'غير مسجل' : 'Not Registered'),
                      expiryDate: company.hasEuipo ? company.euipoExpiry : null,
                      daysToRenew: company.daysUntilEuipoExpiry,
                    ),
                  ),
                ],
              ),
              const Divider(height: 14),
              Row(
                children: [
                  Expanded(
                    child: _buildSimpleInfoRow(
                      context,
                      Icons.public,
                      'Global Brand Database',
                      company.hasGlobalBrand
                          ? (company.globalBrandNumber != null && company.globalBrandNumber!.isNotEmpty
                              ? (isArabic ? 'مسجل (#${company.globalBrandNumber})' : 'Registered (#${company.globalBrandNumber})')
                              : (isArabic ? 'نعم (مسجل)' : 'Yes (Registered)'))
                          : (isArabic ? 'غير مسجل' : 'Not Registered'),
                      expiryDate: company.hasGlobalBrand ? company.globalBrandExpiry : null,
                      daysToRenew: company.daysUntilGlobalBrandExpiry,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: _buildSimpleInfoRow(
                      context,
                      Icons.workspace_premium_outlined,
                      isArabic ? 'شهادة آيزو 9001' : 'ISO 9001 Certificate',
                      company.hasIso9001
                          ? (company.iso9001Number != null && company.iso9001Number!.isNotEmpty
                              ? (isArabic ? 'معتمد (#${company.iso9001Number})' : 'Certified (#${company.iso9001Number})')
                              : (isArabic ? 'نعم (معتمد)' : 'Yes (Certified)'))
                          : (isArabic ? 'غير معتمد' : 'Not Certified'),
                      expiryDate: company.hasIso9001 ? company.iso9001Expiry : null,
                      daysToRenew: company.daysUntilIso9001Expiry,
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ],
    );
  }
}
