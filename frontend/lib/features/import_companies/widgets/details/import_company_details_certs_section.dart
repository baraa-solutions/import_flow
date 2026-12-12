import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../models/import_company_model.dart';
import 'goeic_registration_tracker_drawer.dart';
import 'goeic_status_pills_header.dart';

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
          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: AppTheme.charcoal),
        ),
      ],
    );
  }

  Widget _buildInfoRow(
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
                  if (value != '-' && value != 'غير مسجل' && value != 'Not Registered' && value != 'غير معتمد')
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
                CertificateExpiryBadge(expiryDate: expiryDate, daysToRenew: daysToRenew, compact: true),
              ],
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildEffectiveDecree43Card(BuildContext context) {
    final isArabic = context.l10n.isArabic;
    final effectiveExpiry = company.effectiveDecree43Expiry;
    final controllingCert = company.effectiveDecree43ControllingCertificate;
    final daysRemaining = company.effectiveDecree43DaysRemaining;
    final isProgress = company.decree43Status == 'IN_PROGRESS' || company.whiteListStatus == 'IN_PROGRESS';

    return Container(
      width: double.infinity,
      padding: const EdgeInsetsDirectional.all(14),
      decoration: BoxDecoration(
        color: AppTheme.cobalt.withValues(alpha: 0.05),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.35), width: 1.2),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.policy_rounded, color: AppTheme.cobalt, size: 20),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  isArabic ? 'صلاحية القيد الفعلية بالقرار 43 (Effective Decree 43 Expiry)' : 'Effective Decree 43 Expiry',
                  style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                ),
              ),
              if (effectiveExpiry != null)
                CertificateExpiryBadge(expiryDate: effectiveExpiry, daysToRenew: daysRemaining, compact: true),
            ],
          ),
          const SizedBox(height: 8),
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 6),
            decoration: BoxDecoration(
              color: AppTheme.white,
              borderRadius: BorderRadius.circular(6),
              border: Border.all(color: AppTheme.border),
            ),
            child: Row(
              children: [
                const Icon(Icons.link_rounded, size: 16, color: AppTheme.charcoal),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    '${isArabic ? "الشهادة المتحكمة في سريان القيد:" : "Controlling Certificate:"} $controllingCert',
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppTheme.charcoal),
                  ),
                ),
              ],
            ),
          ),
          if (effectiveExpiry != null) ...[
            const SizedBox(height: 6),
            Text(
              isArabic
                  ? 'تاريخ السريان الفعلي: ${effectiveExpiry.toIso8601String().split('T')[0]} (تنتهي الصلاحية بانتهاء الشهادة المتحكمة)'
                  : 'Effective Expiry Date: ${effectiveExpiry.toIso8601String().split('T')[0]} (Expires with controlling certificate)',
              style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
            ),
          ],
          if (isProgress) ...[
            const SizedBox(height: 10),
            AppButton(
              label: isArabic ? 'متابعة مسار التسجيل (GOEIC Tracker)' : 'Open GOEIC Registration Tracker',
              icon: Icons.timeline_rounded,
              variant: AppButtonVariant.primary,
              onPressed: () => GoeicRegistrationTrackerDrawer.show(context, company: company),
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
        // 1. GOEIC Status Pills Header
        GoeicStatusPillsHeader(
          company: company,
          onPillTap: (type) => GoeicRegistrationTrackerDrawer.show(
            context,
            company: company,
            initialType: type == 'white_list' ? GoeicTrackerType.whiteList : GoeicTrackerType.decree43,
          ),
        ),
        if (company.whiteListRegistered)
          WhiteListDetailsSummary(
            distributionCenters: company.whiteListDistributionCenters,
            registeredIndustries: company.whiteListRegisteredIndustries,
          ),
        const SizedBox(height: 16),

        // 2. Effective Decree 43 Expiry Card
        _buildSectionHeader(Icons.verified_user_outlined, isArabic ? 'امتثال القرار 43 لسنة 2016' : 'Decree 43 Compliance'),
        const SizedBox(height: 8),
        _buildEffectiveDecree43Card(context),
        const SizedBox(height: 16),

        // 3. Unified ISO 9001 Certificate Card
        _buildSectionHeader(Icons.workspace_premium_outlined, isArabic ? 'شهادة نظام إدارة الجودة الموحدة' : 'Unified Quality Management System'),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsetsDirectional.all(12),
          decoration: BoxDecoration(
            color: AppTheme.cloudWhite,
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: AppTheme.border),
          ),
          child: _buildInfoRow(
            context,
            Icons.workspace_premium_rounded,
            isArabic ? 'شهادة الأيزو المعتمدة (ISO 9001)' : 'Certified ISO 9001',
            company.hasIso
                ? (company.iso9001Number != null && company.iso9001Number!.isNotEmpty
                    ? (isArabic ? 'معتمد (#${company.iso9001Number})' : 'Certified (#${company.iso9001Number})')
                    : (isArabic ? 'نعم (معتمد)' : 'Yes (Certified)'))
                : (isArabic ? 'غير معتمد' : 'Not Certified'),
            expiryDate: company.hasIso ? company.isoExpiry : null,
            daysToRenew: company.daysUntilIsoExpiry,
          ),
        ),
        const SizedBox(height: 16),

        // 4. Trademarks & IP (WIPO, EUIPO, Global Brand)
        _buildSectionHeader(Icons.public, isArabic ? 'الملكية الفكرية والعلامات التجارية' : 'Intellectual Property & Trademarks'),
        const SizedBox(height: 8),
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
                    child: _buildInfoRow(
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
                    child: _buildInfoRow(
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
              _buildInfoRow(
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
            ],
          ),
        ),
      ],
    );
  }
}
