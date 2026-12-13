import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';

/// Compliance flags & expiry dates section for ImportCompanyFormDialog
class CompanyComplianceFields extends StatelessWidget {
  final bool hasIso;
  final DateTime? isoExpiry;
  final ValueChanged<bool?> onIsoChanged;
  final ValueChanged<DateTime?> onIsoExpiryChanged;

  final bool registeredDecree43;
  final DateTime? decree43Expiry;
  final ValueChanged<bool?> onDecree43Changed;
  final ValueChanged<DateTime?> onDecree43ExpiryChanged;

  final bool whiteListRegistered;
  final DateTime? whiteListExpiry;
  final ValueChanged<bool?> onWhiteListChanged;
  final ValueChanged<DateTime?> onWhiteListExpiryChanged;
  final WhiteListDynamicFieldsController? whiteListController;
  final ValueChanged<VoidCallback>? onStateChanged;

  const CompanyComplianceFields({
    super.key,
    required this.hasIso,
    this.isoExpiry,
    required this.onIsoChanged,
    required this.onIsoExpiryChanged,
    required this.registeredDecree43,
    this.decree43Expiry,
    required this.onDecree43Changed,
    required this.onDecree43ExpiryChanged,
    required this.whiteListRegistered,
    this.whiteListExpiry,
    required this.onWhiteListChanged,
    required this.onWhiteListExpiryChanged,
    this.whiteListController,
    this.onStateChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';

    return Container(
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
          Row(
            children: [
              const Icon(Icons.verified_outlined, size: 16, color: AppTheme.charcoal),
              const SizedBox(width: 6),
              Text(
                l10n.complianceAndCertsHeader,
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal),
              ),
            ],
          ),
          const SizedBox(height: 8),

          // 1. ISO Certified
          CheckboxListTile(
            dense: true,
            contentPadding: EdgeInsetsDirectional.zero,
            title: Text(l10n.isoCertifiedCheck, style: const TextStyle(fontWeight: FontWeight.w600)),
            subtitle: Text(
              hasIso
                  ? (isAr ? 'شهادة الآيزو مفعلة' : 'ISO certificate enabled')
                  : (isAr ? 'حدد لتفعيل شهادة الآيزو وتاريخ انتهائها' : 'Select to activate ISO and expiry date'),
              style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
            ),
            value: hasIso,
            activeColor: AppTheme.cobalt,
            onChanged: onIsoChanged,
          ),
          if (hasIso) ...[
            Padding(
              padding: const EdgeInsetsDirectional.only(start: 12, end: 12, bottom: 8),
              child: Row(
                children: [
                  Expanded(
                    child: AppDatePickerField(
                      label: isAr ? 'تاريخ انتهاء شهادة الآيزو' : 'ISO Expiry Date',
                      value: isoExpiry,
                      allowClear: true,
                      isRequired: false,
                      onChanged: onIsoExpiryChanged,
                    ),
                  ),
                  if (isoExpiry != null) ...[
                    const SizedBox(width: 12),
                    CertificateExpiryBadge(expiryDate: isoExpiry),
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
              registeredDecree43
                  ? (isAr ? 'قيد قرار 43 مفعل' : 'Decree 43 registration enabled')
                  : (isAr ? 'حدد لتفعيل قيد قرار 43 وتاريخ انتهائه' : 'Select to activate Decree 43 and expiry date'),
              style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
            ),
            value: registeredDecree43,
            activeColor: AppTheme.cobalt,
            onChanged: onDecree43Changed,
          ),
          if (registeredDecree43) ...[
            Padding(
              padding: const EdgeInsetsDirectional.only(start: 12, end: 12, bottom: 8),
              child: Row(
                children: [
                  Expanded(
                    child: AppDatePickerField(
                      label: isAr ? 'تاريخ انتهاء قيد قرار 43' : 'Decree 43 Expiry Date',
                      value: decree43Expiry,
                      allowClear: true,
                      isRequired: false,
                      onChanged: onDecree43ExpiryChanged,
                    ),
                  ),
                  if (decree43Expiry != null) ...[
                    const SizedBox(width: 12),
                    CertificateExpiryBadge(expiryDate: decree43Expiry),
                  ],
                ],
              ),
            ),
          ],

          const Divider(height: 16),

          // 3. White List
          CheckboxListTile(
            dense: true,
            contentPadding: EdgeInsetsDirectional.zero,
            title: Text(l10n.whiteListCheck, style: const TextStyle(fontWeight: FontWeight.w600)),
            subtitle: Text(
              whiteListRegistered
                  ? (isAr ? 'القائمة البيضاء مفعلة' : 'White List registration enabled')
                  : (isAr ? 'حدد لتفعيل القائمة البيضاء وتاريخ انتهائها' : 'Select to activate White List and expiry date'),
              style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
            ),
            value: whiteListRegistered,
            activeColor: AppTheme.emerald,
            onChanged: onWhiteListChanged,
          ),
          if (whiteListRegistered) ...[
            Padding(
              padding: const EdgeInsetsDirectional.only(start: 12, end: 12, bottom: 8),
              child: Row(
                children: [
                  Expanded(
                    child: AppDatePickerField(
                      label: isAr ? 'تاريخ انتهاء القائمة البيضاء' : 'White List Expiry Date',
                      value: whiteListExpiry,
                      allowClear: true,
                      isRequired: false,
                      onChanged: onWhiteListExpiryChanged,
                    ),
                  ),
                  if (whiteListExpiry != null) ...[
                    const SizedBox(width: 12),
                    CertificateExpiryBadge(expiryDate: whiteListExpiry),
                  ],
                ],
              ),
            ),
            if (whiteListController != null && onStateChanged != null)
              WhiteListDynamicFieldsSection(
                controller: whiteListController!,
                onStateChanged: onStateChanged!,
              ),
          ],
        ],
      ),
      ),
    );
  }
}
