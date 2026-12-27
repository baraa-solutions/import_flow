import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../models/import_company_model.dart';
import 'import_company_details_certs_section.dart';

class ImportCompanyDetailsSections extends StatelessWidget {
  final ImportCompanyModel company;

  const ImportCompanyDetailsSections({
    super.key,
    required this.company,
  });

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

  Widget _buildDetailRow({
    required BuildContext context,
    required IconData icon,
    required String label,
    required String? value,
    DateTime? expiryDate,
    required int daysRemaining,
  }) {
    final l10n = context.l10n;
    final displayValue = value != null && value.isNotEmpty ? value : '—';
    return Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Icon(icon, size: 20, color: AppTheme.charcoal),
        const SizedBox(width: 10),
        Expanded(
          flex: 4,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SelectableText(label, style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary)),
              const SizedBox(height: 2),
              Row(
                children: [
                  Flexible(
                    child: SelectableText(
                      displayValue,
                      style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: AppTheme.charcoal),
                    ),
                  ),
                  if (displayValue != '—') ...[
                    const SizedBox(width: 6),
                    Tooltip(
                      message: '${l10n.importCompaniesCopyFieldTooltip}: $label',
                      child: InkWell(
                        onTap: () => CopyHelper.copy(context, displayValue),
                        child: const Icon(Icons.copy, size: 14, color: AppTheme.textSecondary),
                      ),
                    ),
                  ],
                ],
              ),
            ],
          ),
        ),
        if (expiryDate != null)
          CertificateExpiryBadge(
            expiryDate: expiryDate,
            daysToRenew: daysRemaining,
          ),
      ],
    );
  }

  Widget _buildSimpleInfoRow(BuildContext context, IconData icon, String label, String value, {DateTime? expiryDate, int? daysToRenew}) {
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

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isArabic = l10n.isArabic;

    return SingleChildScrollView(
      padding: const EdgeInsetsDirectional.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Section 1: Official Identifiers & Registrations
          _buildSectionHeader(Icons.verified_user_rounded, l10n.officialRegistrationsHeader),
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsetsDirectional.all(14),
            decoration: BoxDecoration(
              color: AppTheme.cloudWhite,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: AppTheme.border),
            ),
            child: Column(
              children: [
                _buildDetailRow(
                  context: context,
                  icon: Icons.badge_outlined,
                  label: l10n.importerCardIdRowLabel,
                  value: company.importerId,
                  expiryDate: company.importerIdExpiry,
                  daysRemaining: company.daysUntilImporterIdExpiry,
                ),
                const Divider(height: 16),
                _buildDetailRow(
                  context: context,
                  icon: Icons.receipt_long_outlined,
                  label: l10n.vatTaxIdRowLabel,
                  value: company.vatId,
                  expiryDate: company.vatIdExpiry,
                  daysRemaining: company.daysUntilVatExpiry,
                ),
                const Divider(height: 16),
                _buildDetailRow(
                  context: context,
                  icon: Icons.account_balance_outlined,
                  label: l10n.commercialRegRowLabel,
                  value: company.registrationNumber,
                  expiryDate: company.registrationExpiry,
                  daysRemaining: company.daysUntilRegExpiry,
                ),
              ],
            ),
          ),
          const SizedBox(height: 18),

          // Section 2: Address & Contact Details
          _buildSectionHeader(Icons.location_on_outlined, l10n.locationAndContactHeader),
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsetsDirectional.all(14),
            decoration: BoxDecoration(
              color: AppTheme.cloudWhite,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: AppTheme.border),
            ),
            child: Column(
              children: [
                _buildSimpleInfoRow(
                  context,
                  Icons.public,
                  l10n.countryRowLabel,
                  company.country.isNotEmpty ? company.country : l10n.egyptCountryFallback,
                ),
                const Divider(height: 14),
                _buildSimpleInfoRow(context, Icons.home_outlined, l10n.addressRowLabel, company.address),
                const Divider(height: 14),
                Row(
                  children: [
                    Expanded(
                      child: _buildSimpleInfoRow(
                        context,
                        Icons.phone_outlined,
                        l10n.phoneRowLabel,
                        company.phone ?? '-',
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _buildSimpleInfoRow(
                        context,
                        Icons.smartphone,
                        l10n.importCompaniesMobileLabel,
                        company.mobileNumber ?? '-',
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
                        Icons.email_outlined,
                        isArabic ? 'البريد الأساسي' : 'Primary Email',
                        company.primaryEmail ?? company.email ?? '-',
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _buildSimpleInfoRow(
                        context,
                        Icons.mark_email_read_outlined,
                        isArabic ? 'البريد الثانوي' : 'Secondary Email',
                        company.secondaryEmail ?? '-',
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
                        Icons.language,
                        l10n.importCompaniesWebsiteLabel,
                        company.website ?? '-',
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _buildSimpleInfoRow(
                        context,
                        Icons.vpn_key_rounded,
                        l10n.importCompaniesNafezaTokenLabel,
                        company.maskedNafezaToken ?? (company.hasNafezaToken ? '****' : '-'),
                        expiryDate: company.nafezaTokenExpiry,
                        daysToRenew: company.daysUntilNafezaTokenExpiry,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 18),

          // Section 3: Compliance, Trademarks & Quality Certificates
          ImportCompanyDetailsCertsSection(company: company),

          if (company.notes != null && company.notes!.isNotEmpty) ...[
            const SizedBox(height: 18),
            _buildSectionHeader(Icons.notes_rounded, l10n.administrativeNotesHeader),
            const SizedBox(height: 10),
            Container(
              width: double.infinity,
              padding: const EdgeInsetsDirectional.all(12),
              decoration: BoxDecoration(
                color: AppTheme.orange.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppTheme.orange.withValues(alpha: 0.25)),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: SelectableText(
                      company.notes!,
                      style: const TextStyle(fontSize: 13, color: AppTheme.orange),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Tooltip(
                    message: l10n.importCompaniesCopyFieldTooltip,
                    child: InkWell(
                      onTap: () => CopyHelper.copy(context, company.notes!),
                      child: const Icon(Icons.copy_rounded, size: 14, color: AppTheme.orange),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}
