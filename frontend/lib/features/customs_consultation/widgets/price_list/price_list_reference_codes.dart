import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/widgets/widgets.dart';
import '../../providers/customs_consultation_provider.dart';
import 'price_list_match_helper.dart';

class PriceListReferenceItemDefaults {
  final String category;
  final String unit;
  final String defaultNameAr;
  final String? defaultNameEn;

  const PriceListReferenceItemDefaults({
    required this.category,
    required this.unit,
    required this.defaultNameAr,
    this.defaultNameEn,
  });
}

class PriceListReferenceCodes {
  static (String code, String category, String unit) inferInitialSelection(String? name, String? initialCat) {
    final lower = (name ?? '').toLowerCase();
    if (lower.contains('نقل') || lower.contains('شاحن') || lower.contains('سيارة') || lower.contains('تريلا')) {
      return ('INL-CUSTOM-TRK', 'Inland Transport', 'per_truck');
    } else if (lower.contains('أتعاب') || lower.contains('اتعاب') || lower.contains('تخليص')) {
      return ('CLR-CUSTOM-FEE', 'Clearance Fees', 'per_shipment');
    } else if (lower.contains('أرضيات') || lower.contains('ارضيات') || lower.contains('حراسة') || lower.contains('غرامات') || lower.contains('تأخير')) {
      return ('OTHER-STORAGE', 'Other Fees', 'per_day');
    } else if (lower.contains('عمال') || lower.contains('كلارك') || lower.contains('تعتيق')) {
      return ('OTHER-LABOR', 'Port & Handling', 'fixed');
    } else if (lower.contains('موانئ') || lower.contains('ابوقير') || lower.contains('محطة') || lower.contains('تفريغ') || lower.contains('ساحة')) {
      return ('PORT-CUSTOM-EXP', 'Port & Handling', 'per_container');
    } else if (lower.contains('موافقة') || lower.contains('إجراء') || lower.contains('فحص') || lower.contains('زراعة') || lower.contains('واردات')) {
      return ('PROC-CUSTOM-DOC', 'Procedures & Approvals', 'fixed');
    } else if (lower.contains('عمول') || lower.contains('نثريات') || lower.contains('إكرام')) {
      return ('OTHER-COMMISSION', 'Other Fees', 'fixed');
    }
    return ('OTHER-CLIENT-PAID', initialCat ?? 'Other Fees', 'fixed');
  }

  static PriceListReferenceItemDefaults? getDefaultsForCode(String code) {
    switch (code) {
      case 'OTHER-CLIENT-PAID':
        return const PriceListReferenceItemDefaults(
          category: 'Other Fees',
          unit: 'fixed',
          defaultNameAr: 'مصاريف مؤداة بمعرفة العميل',
          defaultNameEn: 'Client-Paid Expenses',
        );
      case 'OTHER-FEES':
        return const PriceListReferenceItemDefaults(
          category: 'Other Fees',
          unit: 'fixed',
          defaultNameAr: 'مصاريف ورسوم إضافية',
        );
      case 'OTHER-STORAGE':
        return const PriceListReferenceItemDefaults(
          category: 'Other Fees',
          unit: 'per_day',
          defaultNameAr: 'أرضيات وحراسات وتخزين',
        );
      case 'OTHER-LABOR':
        return const PriceListReferenceItemDefaults(
          category: 'Port & Handling',
          unit: 'fixed',
          defaultNameAr: 'عمالة وتعتيق وكلارك',
        );
      case 'OTHER-COMMISSION':
        return const PriceListReferenceItemDefaults(
          category: 'Other Fees',
          unit: 'fixed',
          defaultNameAr: 'عمولات ونثريات وإكراميات',
        );
      case 'CLR-CUSTOM-FEE':
        return const PriceListReferenceItemDefaults(
          category: 'Clearance Fees',
          unit: 'per_shipment',
          defaultNameAr: 'أتعاب تخليص إضافية استثنائية',
        );
      case 'INL-CUSTOM-TRK':
        return const PriceListReferenceItemDefaults(
          category: 'Inland Transport',
          unit: 'per_truck',
          defaultNameAr: 'نقل داخلي وشاحنة إضافية',
        );
      case 'PROC-CUSTOM-DOC':
        return const PriceListReferenceItemDefaults(
          category: 'Procedures & Approvals',
          unit: 'fixed',
          defaultNameAr: 'إجراءات وموافقات رقابية إضافية',
        );
      case 'PORT-CUSTOM-EXP':
        return const PriceListReferenceItemDefaults(
          category: 'Port & Handling',
          unit: 'per_container',
          defaultNameAr: 'مصاريف موانئ ومحطات إضافية',
        );
      default:
        return null;
    }
  }

  static List<SearchableDropdownItem<String>> buildReferenceCodeItems({
    required BuildContext context,
    required List<ExpenseCatalogItemModel> catalogItems,
    required bool isAr,
  }) {
    final l = context.l10n;
    return <SearchableDropdownItem<String>>[
      SearchableDropdownItem(
        value: 'OTHER-CLIENT-PAID',
        label: 'OTHER-CLIENT-PAID — ${l.ccClientPaidExpenses}',
        subtitle: '${getCategoryLabel("Other Fees", context)} | ${getUnitLabel("fixed", context)}',
        icon: Icons.person_pin_outlined,
      ),
      SearchableDropdownItem(
        value: 'OTHER-FEES',
        label: 'OTHER-FEES — ${l.ccGeneralOtherFees}',
        subtitle: '${getCategoryLabel("Other Fees", context)} | ${getUnitLabel("fixed", context)}',
        icon: Icons.attach_money_rounded,
      ),
      SearchableDropdownItem(
        value: 'OTHER-STORAGE',
        label: 'OTHER-STORAGE — ${l.ccStorageDemurrage}',
        subtitle: '${getCategoryLabel("Other Fees", context)} | ${getUnitLabel("per_day", context)}',
        icon: Icons.warehouse_rounded,
      ),
      SearchableDropdownItem(
        value: 'OTHER-LABOR',
        label: 'OTHER-LABOR — ${l.ccLaborHandling}',
        subtitle: '${getCategoryLabel("Port & Handling", context)} | ${getUnitLabel("fixed", context)}',
        icon: Icons.handyman_rounded,
      ),
      SearchableDropdownItem(
        value: 'OTHER-COMMISSION',
        label: 'OTHER-COMMISSION — ${l.ccCommissionsTips}',
        subtitle: '${getCategoryLabel("Other Fees", context)} | ${getUnitLabel("fixed", context)}',
        icon: Icons.local_activity_rounded,
      ),
      SearchableDropdownItem(
        value: 'CLR-CUSTOM-FEE',
        label: 'CLR-CUSTOM-FEE — ${l.ccExceptionalClearanceFee}',
        subtitle: '${getCategoryLabel("Clearance Fees", context)} | ${getUnitLabel("per_shipment", context)}',
        icon: Icons.receipt_long_rounded,
      ),
      SearchableDropdownItem(
        value: 'INL-CUSTOM-TRK',
        label: 'INL-CUSTOM-TRK — ${l.ccInlandTransportCustom}',
        subtitle: '${getCategoryLabel("Inland Transport", context)} | ${getUnitLabel("per_truck", context)}',
        icon: Icons.local_shipping_rounded,
      ),
      SearchableDropdownItem(
        value: 'PROC-CUSTOM-DOC',
        label: 'PROC-CUSTOM-DOC — ${l.ccAdditionalApprovals}',
        subtitle: '${getCategoryLabel("Procedures & Approvals", context)} | ${getUnitLabel("fixed", context)}',
        icon: Icons.verified_user_rounded,
      ),
      SearchableDropdownItem(
        value: 'PORT-CUSTOM-EXP',
        label: 'PORT-CUSTOM-EXP — ${l.ccPortTerminalExpenses}',
        subtitle: '${getCategoryLabel("Port & Handling", context)} | ${getUnitLabel("per_container", context)}',
        icon: Icons.anchor_rounded,
      ),
      ...catalogItems.map((ci) => SearchableDropdownItem<String>(
            value: ci.code,
            label: '${ci.code} — ${isAr ? ci.canonicalNameAr : (ci.canonicalNameEn?.isNotEmpty == true ? ci.canonicalNameEn! : ci.canonicalNameAr)}',
            subtitle: '${getCategoryLabel(ci.category, context)} | ${getUnitLabel(ci.unitType, context)}',
            icon: Icons.qr_code_rounded,
          )),
      SearchableDropdownItem(
        value: 'CUSTOM',
        label: l.ccNewCustomReferenceCode,
        subtitle: l.ccEnterCustomCodeManually,
        icon: Icons.edit_note_rounded,
      ),
    ];
  }
}
