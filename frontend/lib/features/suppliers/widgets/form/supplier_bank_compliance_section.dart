import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import 'supplier_form_controllers.dart';

class SupplierBankComplianceSection extends StatelessWidget {
  final SupplierFormControllers controllers;
  final ValueChanged<VoidCallback> onStateChanged;

  const SupplierBankComplianceSection({
    super.key,
    required this.controllers,
    required this.onStateChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Beneficiary Bank & SWIFT Information
        Container(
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
                  const Icon(Icons.account_balance, size: 16, color: AppTheme.charcoal),
                  const SizedBox(width: 6),
                  Text(
                    l10n.beneficiaryBankDetailsHeader,
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              CustomTextField(
                controller: controllers.bankNameCtrl,
                suffixIcon: controllers.buildCopySuffix(context, controllers.bankNameCtrl),
                label: l10n.beneficiaryBankNameLabel,
                icon: Icons.business,
                hint: l10n.beneficiaryBankNameHint,
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: CustomTextField(
                      controller: controllers.swiftCodeCtrl,
                      textDirection: TextDirection.ltr,
                      suffixIcon: controllers.buildCopySuffix(context, controllers.swiftCodeCtrl),
                      label: l10n.beneficiarySwiftCodeLabel,
                      icon: Icons.code,
                      hint: l10n.beneficiarySwiftCodeHint,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: CustomTextField(
                      controller: controllers.accountNumberCtrl,
                      suffixIcon: controllers.buildCopySuffix(context, controllers.accountNumberCtrl),
                      label: l10n.beneficiaryAccountNumberLabel,
                      icon: Icons.numbers,
                      hint: l10n.beneficiaryAccountNumberHint,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              CustomTextField(
                controller: controllers.ibanCtrl,
                textDirection: TextDirection.ltr,
                suffixIcon: controllers.buildCopySuffix(context, controllers.ibanCtrl),
                label: l10n.beneficiaryIbanLabel,
                icon: Icons.credit_card,
                hint: l10n.beneficiaryIbanHint,
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),

        // Compliance Flags & Expiry Dates Section
        Container(
          padding: const EdgeInsetsDirectional.all(12),
          decoration: BoxDecoration(
            color: AppTheme.cloudWhite,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: AppTheme.border),
          ),
          child: Material(
            type: MaterialType.transparency,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
              Text(
                l10n.complianceAndCertsHeader,
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal),
              ),
              const SizedBox(height: 8),

              // 1. ISO Certified
              CheckboxListTile(
                dense: true,
                contentPadding: EdgeInsetsDirectional.zero,
                title: Text(l10n.isoCertifiedCheck, style: const TextStyle(fontWeight: FontWeight.w600)),
                subtitle: Text(
                  controllers.hasIso
                      ? (isAr ? 'شهادة الآيزو مفعلة' : 'ISO certificate enabled')
                      : (isAr ? 'حدد لتفعيل شهادة الآيزو وتاريخ انتهائها' : 'Select to activate ISO and expiry date'),
                  style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
                ),
                value: controllers.hasIso,
                activeColor: AppTheme.cobalt,
                onChanged: (val) {
                  onStateChanged(() {
                    controllers.hasIso = val ?? false;
                  });
                },
              ),
              if (controllers.hasIso) ...[
                Padding(
                  padding: const EdgeInsetsDirectional.only(start: 12, end: 12, bottom: 8),
                  child: Row(
                    children: [
                      Expanded(
                        child: AppDatePickerField(
                          label: isAr ? 'تاريخ انتهاء شهادة الآيزو' : 'ISO Expiry Date',
                          value: controllers.isoExpiry,
                          allowClear: true,
                          isRequired: false,
                          onChanged: (d) => onStateChanged(() {
                            controllers.hasIso = true;
                            controllers.isoExpiry = d;
                          }),
                        ),
                      ),
                      if (controllers.isoExpiry != null) ...[
                        const SizedBox(width: 12),
                        CertificateExpiryBadge(expiryDate: controllers.isoExpiry),
                      ],
                    ],
                  ),
                ),
              ],

              const Divider(height: 16),

              // 2. Decree 43 / GOEIC
              CheckboxListTile(
                dense: true,
                contentPadding: EdgeInsetsDirectional.zero,
                title: Text(l10n.decree43Check, style: const TextStyle(fontWeight: FontWeight.w600)),
                subtitle: Text(
                  controllers.registeredDecree43
                      ? (isAr ? 'قيد قرار 43 مفعل' : 'Decree 43 registration enabled')
                      : (isAr ? 'حدد لتفعيل قيد قرار 43 وتاريخ انتهائه' : 'Select to activate Decree 43 and expiry date'),
                  style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
                ),
                value: controllers.registeredDecree43,
                activeColor: AppTheme.cobalt,
                onChanged: (val) {
                  onStateChanged(() {
                    controllers.registeredDecree43 = val ?? false;
                  });
                },
              ),
              if (controllers.registeredDecree43) ...[
                Padding(
                  padding: const EdgeInsetsDirectional.only(start: 12, end: 12, bottom: 8),
                  child: Row(
                    children: [
                      Expanded(
                        child: AppDatePickerField(
                          label: isAr ? 'تاريخ انتهاء قيد قرار 43' : 'Decree 43 Expiry Date',
                          value: controllers.decree43Expiry,
                          allowClear: true,
                          isRequired: false,
                          onChanged: (d) => onStateChanged(() {
                            controllers.registeredDecree43 = true;
                            controllers.decree43Expiry = d;
                          }),
                        ),
                      ),
                      if (controllers.decree43Expiry != null) ...[
                        const SizedBox(width: 12),
                        CertificateExpiryBadge(expiryDate: controllers.decree43Expiry),
                      ],
                    ],
                  ),
                ),
              ],

              const Divider(height: 16),

              // 3. White List Registered Exporter
              CheckboxListTile(
                dense: true,
                contentPadding: EdgeInsetsDirectional.zero,
                title: Text(l10n.whiteListCheck, style: const TextStyle(fontWeight: FontWeight.w600)),
                subtitle: Text(
                  controllers.whiteListRegistered
                      ? (isAr ? 'القائمة البيضاء مفعلة' : 'White List registration enabled')
                      : (isAr ? 'حدد لتفعيل القائمة البيضاء وتاريخ انتهائها' : 'Select to activate White List and expiry date'),
                  style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
                ),
                value: controllers.whiteListRegistered,
                activeColor: AppTheme.emerald,
                onChanged: (val) {
                  onStateChanged(() {
                    final next = val ?? false;
                    controllers.whiteListRegistered = next;
                    if (!next) {
                      controllers.whiteListExpiry = null;
                      controllers.whiteListController.clear();
                    }
                  });
                },
              ),
              if (controllers.whiteListRegistered) ...[
                Padding(
                  padding: const EdgeInsetsDirectional.only(start: 12, end: 12, bottom: 8),
                  child: Row(
                    children: [
                      Expanded(
                        child: AppDatePickerField(
                          label: isAr ? 'تاريخ انتهاء القائمة البيضاء' : 'White List Expiry Date',
                          value: controllers.whiteListExpiry,
                          allowClear: true,
                          isRequired: false,
                          onChanged: (d) => onStateChanged(() {
                            controllers.whiteListRegistered = true;
                            controllers.whiteListExpiry = d;
                          }),
                        ),
                      ),
                      if (controllers.whiteListExpiry != null) ...[
                        const SizedBox(width: 12),
                        CertificateExpiryBadge(expiryDate: controllers.whiteListExpiry),
                      ],
                    ],
                  ),
                ),
                WhiteListDynamicFieldsSection(
                  controller: controllers.whiteListController,
                  onStateChanged: onStateChanged,
                ),
              ],
            ],
          ),
        ),
        ),
      ],
    );
  }
}
