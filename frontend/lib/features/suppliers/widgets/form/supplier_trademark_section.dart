import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import 'supplier_form_controllers.dart';

class SupplierTrademarkSection extends StatelessWidget {
  final SupplierFormControllers controllers;
  final ValueChanged<VoidCallback> onStateChanged;

  const SupplierTrademarkSection({
    super.key,
    required this.controllers,
    required this.onStateChanged,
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
                    suffixIcon: controllers.buildCopySuffix(context, regNumCtrl),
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
            isChecked: controllers.hasWipo,
            onToggle: (v) => onStateChanged(() => controllers.hasWipo = v ?? false),
            regNumCtrl: controllers.wipoCtrl,
            regNumLabel: isAr ? 'رقم تسجيل وايپو مدريد' : 'WIPO Madrid Registration No.',
            regNumHint: 'e.g. 1234567',
            expiryDate: controllers.wipoExpiry,
            expiryLabel: isAr ? 'تاريخ انتهاء وايپو' : 'WIPO Expiry Date',
            onExpiryChanged: (d) => onStateChanged(() {
              controllers.hasWipo = true;
              controllers.wipoExpiry = d;
            }),
          ),

          // 2. EUIPO
          _buildCertCard(
            context: context,
            title: isAr ? 'شهادة مكتب الاتحاد الأوروبي للملكية الفكرية' : 'EUIPO Certificate',
            activeSubtitle: isAr ? 'شهادة EUIPO مفعلة' : 'EUIPO certificate active',
            inactiveSubtitle: isAr ? 'حدد لتسجيل رقم وتاريخ انتهاء EUIPO' : 'Select to enter registration number and expiry date',
            isChecked: controllers.hasEuipo,
            onToggle: (v) => onStateChanged(() => controllers.hasEuipo = v ?? false),
            regNumCtrl: controllers.euipoCtrl,
            regNumLabel: isAr ? 'رقم تسجيل EUIPO' : 'EUIPO Registration No.',
            regNumHint: 'e.g. 018123456',
            expiryDate: controllers.euipoExpiry,
            expiryLabel: isAr ? 'تاريخ انتهاء EUIPO' : 'EUIPO Expiry Date',
            onExpiryChanged: (d) => onStateChanged(() {
              controllers.hasEuipo = true;
              controllers.euipoExpiry = d;
            }),
          ),

          // 3. Global Brand Database
          _buildCertCard(
            context: context,
            title: isAr ? 'قاعدة بيانات العلامات التجارية العالمية' : 'Global Brand Database',
            activeSubtitle: isAr ? 'قاعدة بيانات العلامات مفعلة' : 'Global Brand record active',
            inactiveSubtitle: isAr ? 'حدد لتسجيل رقم وتاريخ انتهاء العلامة' : 'Select to enter brand registration number and expiry date',
            isChecked: controllers.hasGlobalBrand,
            onToggle: (v) => onStateChanged(() => controllers.hasGlobalBrand = v ?? false),
            regNumCtrl: controllers.globalBrandCtrl,
            regNumLabel: isAr ? 'رقم تسجيل العلامة التجارية' : 'Global Brand Reference No.',
            regNumHint: 'e.g. GB-998877',
            expiryDate: controllers.globalBrandExpiry,
            expiryLabel: isAr ? 'تاريخ انتهاء العلامة التجارية' : 'Brand Expiry Date',
            onExpiryChanged: (d) => onStateChanged(() {
              controllers.hasGlobalBrand = true;
              controllers.globalBrandExpiry = d;
            }),
          ),

          // 4. ISO 9001
          _buildCertCard(
            context: context,
            title: isAr ? 'شهادة آيزو 9001 لنظم إدارة الجودة' : 'ISO 9001 Certificate',
            activeSubtitle: isAr ? 'شهادة آيزو 9001 مفعلة' : 'ISO 9001 certificate active',
            inactiveSubtitle: isAr ? 'حدد لتسجيل رقم وتاريخ انتهاء آيزو 9001' : 'Select to enter certificate number and expiry date',
            isChecked: controllers.hasIso9001,
            onToggle: (v) => onStateChanged(() => controllers.hasIso9001 = v ?? false),
            regNumCtrl: controllers.iso9001Ctrl,
            regNumLabel: isAr ? 'رقم شهادة آيزو 9001' : 'ISO 9001 Certificate No.',
            regNumHint: 'e.g. ISO-9001-2025-01',
            expiryDate: controllers.iso9001Expiry,
            expiryLabel: isAr ? 'تاريخ انتهاء آيزو 9001' : 'ISO 9001 Expiry Date',
            onExpiryChanged: (d) => onStateChanged(() {
              controllers.hasIso9001 = true;
              controllers.iso9001Expiry = d;
            }),
          ),
        ],
      ),
    );
  }
}
