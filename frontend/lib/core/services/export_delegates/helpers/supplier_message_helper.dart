import 'package:frontend/features/suppliers/models/supplier_model.dart';

class SupplierMessageHelper {
  static String generateSupplierWhatsAppText(
    SupplierModel sup, {
    bool isArabic = true,
  }) {
    if (!isArabic) {
      return '''
*Sorour Logistics ERP — Foreign Supplier Profile*
• *Supplier Code:* ${sup.supplierCode}
• *Company Name:* ${sup.companyName}
• *Country:* ${sup.foreignExporterCountry} (${sup.foreignExporterCountryCode.toUpperCase()})
• *Type:* ${sup.supplierType} (${sup.registrationType})
• *Foreign Exporter ID:* ${sup.foreignExporterId}
${sup.cargoxPlatformId != null && sup.cargoxPlatformId!.isNotEmpty ? "• *CargoX ID:* ${sup.cargoxPlatformId}\n" : ""}*Banking & Transfer Details:*
• *Bank:* ${sup.bankName ?? "-"}
• *SWIFT:* ${sup.swiftCode ?? "-"}
• *Account / IBAN:* ${sup.iban ?? sup.accountNumber ?? "-"}

*Contact:*
• *Phone:* ${sup.phone ?? "-"} | *Mobile:* ${sup.mobile ?? "-"}
• *Email:* ${sup.email ?? "-"} | *Secondary:* ${sup.secondaryEmail ?? "-"}
${sup.website != null && sup.website!.isNotEmpty ? "• *Website:* ${sup.website}\n" : ""}${sup.brands != null && sup.brands!.isNotEmpty ? "• *Brands:* ${sup.brands}\n" : ""}
*Trademark & Quality Certificates:*
• *WIPO Madrid:* ${sup.hasWipo ? (sup.wipoNumber ?? "Yes") : "No"} | *EUIPO:* ${sup.hasEuipo ? (sup.euipoNumber ?? "Yes") : "No"}
• *Global Brand:* ${sup.hasGlobalBrand ? (sup.globalBrandNumber ?? "Yes") : "No"} | *ISO 9001:* ${sup.hasIso9001 ? (sup.iso9001Number ?? "Yes") : "No"}
_Generated via Sorour Logistics ERP_
'''
          .trim();
    }
    return '''
*Sorour Logistics ERP — بطاقة المورد الأجنبي*
• *كود المورد:* ${sup.supplierCode}
• *اسم الشركة:* ${sup.companyName}
• *الدولة:* ${sup.foreignExporterCountry} (${sup.foreignExporterCountryCode.toUpperCase()})
• *النوع:* ${sup.supplierType} (${sup.registrationType})
• *معرف المصدر:* ${sup.foreignExporterId}
${sup.cargoxPlatformId != null && sup.cargoxPlatformId!.isNotEmpty ? "• *معرف CargoX:* ${sup.cargoxPlatformId}\n" : ""}*بيانات البنك والتحويل:*
• *البنك:* ${sup.bankName ?? "-"}
• *SWIFT:* ${sup.swiftCode ?? "-"}
• *IBAN:* ${sup.iban ?? sup.accountNumber ?? "-"}

*التواصل:*
• *الهاتف:* ${sup.phone ?? "-"} | *المحمول:* ${sup.mobile ?? "-"}
• *البريد الإلكتروني:* ${sup.email ?? "-"} | *البريد الثانوي:* ${sup.secondaryEmail ?? "-"}
${sup.website != null && sup.website!.isNotEmpty ? "• *الموقع:* ${sup.website}\n" : ""}${sup.brands != null && sup.brands!.isNotEmpty ? "• *العلامات التجارية:* ${sup.brands}\n" : ""}
*شهادات العلامات التجارية والجودة:*
• *WIPO Madrid:* ${sup.hasWipo ? (sup.wipoNumber ?? "مسجل") : "غير مسجل"} | *EUIPO:* ${sup.hasEuipo ? (sup.euipoNumber ?? "مسجل") : "غير مسجل"}
• *Global Brand:* ${sup.hasGlobalBrand ? (sup.globalBrandNumber ?? "مسجل") : "غير مسجل"} | *ISO 9001:* ${sup.hasIso9001 ? (sup.iso9001Number ?? "معتمد") : "غير معتمد"}
_تم الإنشاء عبر Sorour Logistics ERP_
'''
        .trim();
  }

  static String generateSupplierEmailSubject(
    SupplierModel sup, {
    bool isArabic = true,
  }) {
    return isArabic
        ? 'بيانات المورد الأجنبي [${sup.supplierCode}] - ${sup.companyName}'
        : 'Foreign Supplier Profile [${sup.supplierCode}] - ${sup.companyName}';
  }

  static String generateSupplierEmailBody(
    SupplierModel sup, {
    bool isArabic = true,
  }) {
    if (!isArabic) {
      return '''
Dear Partner,

Please find below the foreign exporter profile and banking details registered in our system:

- Supplier Code: ${sup.supplierCode}
- Company Name: ${sup.companyName}
- Country: ${sup.foreignExporterCountry} (${sup.foreignExporterCountryCode.toUpperCase()})
- Supplier Type: ${sup.supplierType} (${sup.registrationType})
- Address: ${sup.address}

Nafeza & CargoX Registration:
- Foreign Exporter ID: ${sup.foreignExporterId}
- CargoX ID: ${sup.cargoxPlatformId ?? "Not Registered"}
- Decree 43: ${sup.registeredDecree43 ? "Yes" : "No"} | White List: ${sup.whiteListRegistered ? "Yes" : "No"} | ISO: ${sup.hasIso ? "Yes" : "No"}

Banking & Remittance Details:
- Bank Name: ${sup.bankName ?? "-"}
- SWIFT Code: ${sup.swiftCode ?? "-"}
- Account Number: ${sup.accountNumber ?? "-"}
- IBAN: ${sup.iban ?? "-"}

Contact Information:
- Phone: ${sup.phone ?? sup.mobile ?? "-"}
- Email: ${sup.email ?? "-"}
- Website: ${sup.website ?? "-"}

${sup.notes != null && sup.notes!.isNotEmpty ? "Notes: ${sup.notes}\n" : ""}
Best regards,
Import Operations & Procurement Team
Sorour Logistics ERP
'''
          .trim();
    }
    return '''
تحية طيبة وبعد،،،

مرفق لسيادتكم بطاقة تعريف وبيانات المورد الأجنبي المسجلة على النظام:

- كود المورد: ${sup.supplierCode}
- اسم الشركة: ${sup.companyName}
- الدولة: ${sup.foreignExporterCountry} (${sup.foreignExporterCountryCode})
- نوع المورد: ${sup.supplierType} (${sup.registrationType})
- العنوان: ${sup.address}

بيانات نافذة وكارجو إكس:
- معرف المصدر الأجنبي: ${sup.foreignExporterId}
- معرف CargoX: ${sup.cargoxPlatformId ?? "غير مسجل"}

بيانات البنك والتحويلات المالية:
- اسم البنك: ${sup.bankName ?? "-"}
- كود السويفت: ${sup.swiftCode ?? "-"}
- رقم الحساب / IBAN: ${sup.iban ?? sup.accountNumber ?? "-"}

بيانات الاتصال:
- الهاتف: ${sup.phone ?? sup.mobile ?? "-"}
- البريد الإلكتروني: ${sup.email ?? "-"}
- الموقع الإلكتروني: ${sup.website ?? "-"}

${sup.notes != null && sup.notes!.isNotEmpty ? "ملاحظات: ${sup.notes}\n" : ""}
شاكرين حسن تعاونكم،،،
فريق العمليات وإدارة الاستيراد
Sorour Logistics ERP
'''
        .trim();
  }
}
