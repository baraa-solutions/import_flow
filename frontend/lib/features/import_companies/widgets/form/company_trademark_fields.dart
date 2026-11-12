import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';

/// Trademark & ISO Certificates (WIPO, EUIPO, Global Brand, ISO 9001) for ImportCompanyFormDialog
class CompanyTrademarkFields extends StatelessWidget {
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

  final Widget? Function(BuildContext, TextEditingController)? copySuffixBuilder;

  const CompanyTrademarkFields({
    super.key,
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
    this.copySuffixBuilder,
  });

  Widget _buildCertCard({
    required BuildContext context,
    required String title,
    required String activeSubtitle,
    required String inactiveSubtitle,
    required bool isChecked,
    required ValueChanged<bool?> onToggle,
    required TextEditingController regNumCtrl,
    required String regNumLabel,
    required String regNumHint,
    required DateTime? expiryDate,
    required String expiryLabel,
    required ValueChanged<DateTime?> onExpiryChanged,
  }) {
    final copySuffix = copySuffixBuilder?.call(context, regNumCtrl);

    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 12),
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: isChecked ? AppTheme.cobalt.withValues(alpha: 0.03) : AppTheme.cloudWhite,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: isChecked ? AppTheme.cobalt.withValues(alpha: 0.3) : AppTheme.border,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          CheckboxListTile(
            dense: true,
            contentPadding: EdgeInsetsDirectional.zero,
            title: Text(title, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
            subtitle: Text(
              isChecked ? activeSubtitle : inactiveSubtitle,
              style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
            ),
            value: isChecked,
            activeColor: AppTheme.cobalt,
            onChanged: onToggle,
          ),
          if (isChecked) ...[
            const SizedBox(height: 8),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  flex: 3,
                  child: CustomTextField(
                    controller: regNumCtrl,
                    suffixIcon: copySuffix,
                    label: regNumLabel,
                    icon: Icons.numbers,
                    hint: regNumHint,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  flex: 3,
                  child: AppDatePickerField(
                    label: expiryLabel,
                    value: expiryDate,
                    allowClear: true,
                    isRequired: false,
                    onChanged: onExpiryChanged,
                  ),
                ),
                if (expiryDate != null) ...[
                  const SizedBox(width: 8),
                  Padding(
                    padding: const EdgeInsetsDirectional.only(top: 14),
                    child: CertificateExpiryBadge(expiryDate: expiryDate),
                  ),
                ],
              ],
            ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';

    return Container(
      padding: const EdgeInsetsDirectional.all(14),
      decoration: BoxDecoration(
        color: AppTheme.orange.withValues(alpha: 0.04),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.orange.withValues(alpha: 0.3)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.verified_rounded, size: 18, color: AppTheme.orange),
              const SizedBox(width: 8),
              Text(
                isAr ? 'شهادات العلامة التجارية والجودة' : 'Trademark Certificates & ISO',
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.orange),
              ),
            ],
          ),
          const SizedBox(height: 12),

          // 1. WIPO Madrid
          _buildCertCard(
            context: context,
            title: isAr ? 'شهادة وايپو مدريد' : 'WIPO Madrid Monitor Certificate',
            activeSubtitle: isAr ? 'شهادة وايپو مفعلة' : 'WIPO Madrid certificate active',
            inactiveSubtitle: isAr ? 'حدد لتسجيل رقم وتاريخ انتهاء وايپو' : 'Select to enter registration number and expiry date',
            isChecked: hasWipo,
            onToggle: onWipoChanged,
            regNumCtrl: wipoCtrl,
            regNumLabel: isAr ? 'رقم تسجيل وايپو مدريد' : 'WIPO Madrid Registration No.',
            regNumHint: 'e.g. 1234567',
            expiryDate: wipoExpiry,
            expiryLabel: isAr ? 'تاريخ انتهاء وايپو' : 'WIPO Expiry Date',
            onExpiryChanged: onWipoExpiryChanged,
          ),

          // 2. EUIPO
          _buildCertCard(
            context: context,
            title: isAr ? 'شهادة مكتب الاتحاد الأوروبي للملكية الفكرية' : 'EUIPO Certificate',
            activeSubtitle: isAr ? 'شهادة EUIPO مفعلة' : 'EUIPO certificate active',
            inactiveSubtitle: isAr ? 'حدد لتسجيل رقم وتاريخ انتهاء EUIPO' : 'Select to enter registration number and expiry date',
            isChecked: hasEuipo,
            onToggle: onEuipoChanged,
            regNumCtrl: euipoCtrl,
            regNumLabel: isAr ? 'رقم تسجيل EUIPO' : 'EUIPO Registration No.',
            regNumHint: 'e.g. 018123456',
            expiryDate: euipoExpiry,
            expiryLabel: isAr ? 'تاريخ انتهاء EUIPO' : 'EUIPO Expiry Date',
            onExpiryChanged: onEuipoExpiryChanged,
          ),

          // 3. Global Brand
          _buildCertCard(
            context: context,
            title: isAr ? 'قاعدة بيانات العلامات التجارية العالمية' : 'Global Brand Database',
            activeSubtitle: isAr ? 'قاعدة بيانات العلامات مفعلة' : 'Global Brand record active',
            inactiveSubtitle: isAr ? 'حدد لتسجيل رقم وتاريخ انتهاء العلامة' : 'Select to enter brand registration number and expiry date',
            isChecked: hasGlobalBrand,
            onToggle: onGlobalBrandChanged,
            regNumCtrl: globalBrandCtrl,
            regNumLabel: isAr ? 'رقم تسجيل العلامة التجارية' : 'Global Brand Reference No.',
            regNumHint: 'e.g. GB-998877',
            expiryDate: globalBrandExpiry,
            expiryLabel: isAr ? 'تاريخ انتهاء العلامة التجارية' : 'Brand Expiry Date',
            onExpiryChanged: onGlobalBrandExpiryChanged,
          ),

          // 4. ISO 9001
          _buildCertCard(
            context: context,
            title: isAr ? 'شهادة آيزو 9001 لنظم إدارة الجودة' : 'ISO 9001 Certificate',
            activeSubtitle: isAr ? 'شهادة آيزو 9001 مفعلة' : 'ISO 9001 certificate active',
            inactiveSubtitle: isAr ? 'حدد لتسجيل رقم وتاريخ انتهاء آيزو 9001' : 'Select to enter certificate number and expiry date',
            isChecked: hasIso9001,
            onToggle: onIso9001Changed,
            regNumCtrl: iso9001Ctrl,
            regNumLabel: isAr ? 'رقم شهادة آيزو 9001' : 'ISO 9001 Certificate No.',
            regNumHint: 'e.g. ISO-9001-2025-01',
            expiryDate: iso9001Expiry,
            expiryLabel: isAr ? 'تاريخ انتهاء آيزو 9001' : 'ISO 9001 Expiry Date',
            onExpiryChanged: onIso9001ExpiryChanged,
          ),
        ],
      ),
    );
  }
}
