import 'package:frontend/features/external_service_providers/models/partner_model.dart';

class PartnerMessageHelper {
  static String generatePartnerWhatsAppText(
    PartnerModel p, {
    bool isArabic = true,
  }) {
    if (!isArabic) {
      return '''
*Sorour Logistics ERP — Partner & Service Provider Profile*
• *Partner Code:* ${p.partnerCode}
• *Partner Name:* ${p.partnerName}
• *Classification:* ${p.partnerType}
• *Country:* ${p.country}
${p.swiftCode != null && p.swiftCode!.isNotEmpty ? "• *SWIFT:* ${p.swiftCode}\n" : ""}${p.scacCode != null && p.scacCode!.isNotEmpty ? "• *SCAC Code:* ${p.scacCode}\n" : ""}${p.clearanceLicenseNumber != null && p.clearanceLicenseNumber!.isNotEmpty ? "• *Clearance License:* ${p.clearanceLicenseNumber}\n" : ""}${p.defaultFreeDays != null ? "• *Default Free Days:* ${p.defaultFreeDays} days\n" : ""}*Contact Details:*
• *Contact Person:* ${p.contactPerson ?? "-"}
• *Phone:* ${p.phone ?? p.mobile ?? "-"}
• *Email:* ${p.email ?? "-"}
• *Payment Terms:* ${p.paymentType} (Limit: ${p.creditLimit} EGP)
• *Status:* ${p.isActive ? "Active" : "Inactive"}
_Generated via Sorour Logistics ERP_
'''
          .trim();
    }
    return '''
*Sorour Logistics ERP — بطاقة الشريك ومقدم الخدمات*
• *كود الشريك:* ${p.partnerCode}
• *اسم الشريك:* ${p.partnerName}
• *التصنيف:* ${p.partnerType}
• *الدولة:* ${p.country}
${p.swiftCode != null && p.swiftCode!.isNotEmpty ? "• *السويفت:* ${p.swiftCode}\n" : ""}${p.scacCode != null && p.scacCode!.isNotEmpty ? "• *كود الناقل:* ${p.scacCode}\n" : ""}${p.clearanceLicenseNumber != null && p.clearanceLicenseNumber!.isNotEmpty ? "• *رخصة التخليص:* ${p.clearanceLicenseNumber}\n" : ""}${p.defaultFreeDays != null ? "• *أيام السماح الافتراضية:* ${p.defaultFreeDays} يوم\n" : ""}*بيانات التواصل:*
• *المسؤول:* ${p.contactPerson ?? "-"}
• *الهاتف:* ${p.phone ?? p.mobile ?? "-"}
• *البريد الإلكتروني:* ${p.email ?? "-"}
• *نوع السداد:* ${p.paymentType} (الحد: ${p.creditLimit} ج.م)
• *الحالة:* ${p.isActive ? "نشط" : "غير نشط"}
_تم الإنشاء عبر Sorour Logistics ERP_
'''
        .trim();
  }

  static String generatePartnerEmailSubject(
    PartnerModel p, {
    bool isArabic = true,
  }) {
    return isArabic
        ? 'بيانات الشريك أو البنك [${p.partnerCode}] - ${p.partnerName}'
        : 'Partner & Service Provider Profile [${p.partnerCode}] - ${p.partnerName}';
  }

  static String generatePartnerEmailBody(
    PartnerModel p, {
    bool isArabic = true,
  }) {
    if (!isArabic) {
      return '''
Dear Partner,

Please find below the official service provider profile registered in our system:

- Partner Code: ${p.partnerCode}
- Partner Name: ${p.partnerName}
- Category / Type: ${p.partnerType}
- Country: ${p.country}
- Address: ${p.address ?? "-"}

Codes & Regulatory Licenses:
- SWIFT Code: ${p.swiftCode ?? "-"}
- SCAC Carrier Code: ${p.scacCode ?? "-"}
- Clearance License: ${p.clearanceLicenseNumber ?? "-"}
- Default Free Days: ${p.defaultFreeDays ?? "-"}
- Commercial Register: ${p.commercialRegister ?? "-"}
- Tax ID: ${p.taxId ?? "-"}

Contact & Financial Terms:
- Contact Person: ${p.contactPerson ?? "-"}
- Phone: ${p.phone ?? p.mobile ?? "-"}
- Email: ${p.email ?? "-"}
- Payment Type: ${p.paymentType} (Credit Limit: ${p.creditLimit} EGP)

${p.notes != null && p.notes!.isNotEmpty ? "Notes: ${p.notes}\n" : ""}
Best regards,
Import Operations & Procurement Team
Sorour Logistics ERP
'''
          .trim();
    }
    return '''
تحية طيبة وبعد،،،

مرفق لسيادتكم بطاقة تعريف وبيانات الشريك ومقدم الخدمة المسجل على النظام:

- كود الشريك: ${p.partnerCode}
- اسم الشريك: ${p.partnerName}
- التصنيف: ${p.partnerType}
- الدولة: ${p.country}
- العنوان: ${p.address ?? "-"}

الأكواد والتراخيص:
- كود السويفت: ${p.swiftCode ?? "-"}
- كود الخط الملاحي: ${p.scacCode ?? "-"}
- ترخيص التخليص: ${p.clearanceLicenseNumber ?? "-"}
- أيام السماح الافتراضية: ${p.defaultFreeDays ?? "-"}
- السجل التجاري: ${p.commercialRegister ?? "-"}
- البطاقة الضريبية: ${p.taxId ?? "-"}

بيانات التواصل والائتمان:
- مسؤول الحساب: ${p.contactPerson ?? "-"}
- الهاتف: ${p.phone ?? p.mobile ?? "-"}
- البريد الإلكتروني: ${p.email ?? "-"}
- نوع السداد: ${p.paymentType} (الحد الائتماني: ${p.creditLimit} ج.م)

${p.notes != null && p.notes!.isNotEmpty ? "ملاحظات: ${p.notes}\n" : ""}
شاكرين حسن تعاونكم،،،
فريق العمليات وإدارة الاستيراد
Sorour Logistics ERP
'''
        .trim();
  }
}
