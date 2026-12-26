import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';

class CompanyMessageHelper {
  static String _formatDate(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

  static String generateImporterWhatsAppText(
    ImportCompanyModel comp, {
    bool isArabic = true,
  }) {
    if (!isArabic) {
      return '''
*Sorour Logistics ERP — Importer Company Profile*
• *Company Name:* ${comp.importerName}
• *Address:* ${comp.address}
• *Country:* ${comp.country.isNotEmpty ? comp.country : "Egypt"}
• *Phone:* ${comp.phone ?? "-"} | *Mobile:* ${comp.mobileNumber ?? "-"}
• *Email:* ${comp.primaryEmail ?? comp.email ?? "-"} | *Secondary:* ${comp.secondaryEmail ?? "-"}
• *Website:* ${comp.website ?? "-"}

*Official Licenses & Registrations:*
• *Importer Card:* ${comp.importerId} (Expires: ${_formatDate(comp.importerIdExpiry)})
• *VAT / Tax ID:* ${comp.vatId} (Expires: ${_formatDate(comp.vatIdExpiry)})
• *Commercial Register:* ${comp.registrationNumber} (Expires: ${_formatDate(comp.registrationExpiry)})
• *Status:* ${comp.isActive ? "Active" : "Inactive"}

*Trademark & Quality Certificates:*
• *WIPO Madrid:* ${comp.hasWipo ? (comp.wipoNumber ?? "Yes") : "No"} | *EUIPO:* ${comp.hasEuipo ? (comp.euipoNumber ?? "Yes") : "No"}
• *Global Brand:* ${comp.hasGlobalBrand ? (comp.globalBrandNumber ?? "Yes") : "No"} | *ISO 9001:* ${comp.hasIso9001 ? (comp.iso9001Number ?? "Yes") : "No"}
${comp.notes != null && comp.notes!.isNotEmpty ? "• *Notes:* ${comp.notes}\n" : ""}_Generated via Sorour Logistics ERP_
'''
          .trim();
    }
    return '''
*Sorour Logistics ERP — بطاقة الشركة المستوردة*
• *اسم الشركة:* ${comp.importerName}
• *العنوان:* ${comp.address}
• *الدولة:* ${comp.country.isNotEmpty ? comp.country : "مصر"}
• *الهاتف:* ${comp.phone ?? "-"} | *المحمول:* ${comp.mobileNumber ?? "-"}
• *البريد الإلكتروني:* ${comp.primaryEmail ?? comp.email ?? "-"} | *البريد الثانوي:* ${comp.secondaryEmail ?? "-"}
• *الموقع الإلكتروني:* ${comp.website ?? "-"}

*بيانات القيد والتراخيص:*
• *البطاقة الاستيرادية:* ${comp.importerId} (انتهاء: ${_formatDate(comp.importerIdExpiry)})
• *البطاقة الضريبية:* ${comp.vatId} (انتهاء: ${_formatDate(comp.vatIdExpiry)})
• *السجل التجاري:* ${comp.registrationNumber} (انتهاء: ${_formatDate(comp.registrationExpiry)})
• *الحالة:* ${comp.isActive ? "نشط" : "غير نشط"}

*شهادات العلامات التجارية والجودة:*
• *WIPO Madrid:* ${comp.hasWipo ? (comp.wipoNumber ?? "مسجل") : "غير مسجل"} | *EUIPO:* ${comp.hasEuipo ? (comp.euipoNumber ?? "مسجل") : "غير مسجل"}
• *Global Brand:* ${comp.hasGlobalBrand ? (comp.globalBrandNumber ?? "مسجل") : "غير مسجل"} | *ISO 9001:* ${comp.hasIso9001 ? (comp.iso9001Number ?? "معتمد") : "غير معتمد"}
${comp.notes != null && comp.notes!.isNotEmpty ? "• *ملاحظات:* ${comp.notes}\n" : ""}_تم الإنشاء عبر Sorour Logistics ERP_
'''
        .trim();
  }

  static String generateImporterEmailSubject(
    ImportCompanyModel comp, {
    bool isArabic = true,
  }) {
    return isArabic
        ? 'بيانات الشركة المستوردة [${comp.importerId}] - ${comp.importerName}'
        : 'Importer Company Profile [${comp.importerId}] - ${comp.importerName}';
  }

  static String generateImporterEmailBody(
    ImportCompanyModel comp, {
    bool isArabic = true,
  }) {
    if (!isArabic) {
      return '''
Dear Partner,

Please find below the official registration and license profile for the importer company registered in our system:

- Company Name: ${comp.importerName}
- Country: ${comp.country.isNotEmpty ? comp.country : "Egypt"}
- Address: ${comp.address}
- Phone: ${comp.phone ?? "-"}
- Email: ${comp.email ?? "-"}

Official Registrations & Licenses:
- Importer Card ID: ${comp.importerId} (Expiry Date: ${_formatDate(comp.importerIdExpiry)})
- VAT / Tax ID: ${comp.vatId} (Expiry Date: ${_formatDate(comp.vatIdExpiry)})
- Commercial Register: ${comp.registrationNumber} (Expiry Date: ${_formatDate(comp.registrationExpiry)})
- Status: ${comp.isActive ? "Active" : "Inactive"}

${comp.notes != null && comp.notes!.isNotEmpty ? "Notes: ${comp.notes}\n" : ""}
Best regards,
Import Operations & Customs Clearance Team
Sorour Logistics ERP
'''
          .trim();
    }
    return '''
تحية طيبة وبعد،،،

مرفق لسيادتكم بيان ببيانات الشركة المستوردة والتراخيص الرقابية المسجلة على النظام:

- اسم الشركة: ${comp.importerName}
- الدولة: ${comp.country.isNotEmpty ? comp.country : "مصر"}
- العنوان: ${comp.address}
- الهاتف: ${comp.phone ?? "-"}
- البريد الإلكتروني: ${comp.email ?? "-"}

بيانات التسجيل والقيد:
- رقم البطاقة الاستيرادية: ${comp.importerId} (تاريخ الانتهاء: ${_formatDate(comp.importerIdExpiry)})
- رقم البطاقة الضريبية: ${comp.vatId} (تاريخ الانتهاء: ${_formatDate(comp.vatIdExpiry)})
- رقم السجل التجاري: ${comp.registrationNumber} (تاريخ الانتهاء: ${_formatDate(comp.registrationExpiry)})
- حالة السجل: ${comp.isActive ? "نشط ومفعّل" : "غير مفعّل"}

${comp.notes != null && comp.notes!.isNotEmpty ? "ملاحظات: ${comp.notes}\n" : ""}
شاكرين حسن تعاونكم،،،
فريق العمليات وإدارة الاستيراد
Sorour Logistics ERP
'''
        .trim();
  }
}
