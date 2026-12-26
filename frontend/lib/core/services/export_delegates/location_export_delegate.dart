import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';


import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/transport_locations/models/transport_location_model.dart';

class LocationExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static String buildLocationsExportFileName({
    String extension = 'csv',
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic ? 'دليل_الموانئ_والمنافذ' : 'Transport_Locations',
      extension: extension,
    );
  }

  static String buildLocationPdfFileName(
    TransportLocationModel location, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: location.unLocode,
      docType: resolver.isArabic ? 'بطاقة_ميناء' : 'Location_Profile',
      extension: 'pdf',
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 6. PORTS & TRANSPORT LOCATIONS (الموانئ والمنافذ الجمركية)
  // ═══════════════════════════════════════════════════════════════════════════

  static Future<void> printOrSaveLocationPdf(TransportLocationModel location) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    pdf.addPage(
      pw.Page(
        pageFormat: PdfPageFormat.a4,
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        build: (pw.Context context) {
          return pw.Directionality(
            textDirection: pw.TextDirection.rtl,
            child: pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                // Header Banner
                pw.Container(
                  padding: const pw.EdgeInsets.all(12),
                  decoration: pw.BoxDecoration(
                    color: PdfColor.fromHex('#0F386A'),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                  ),
                  child: pw.Row(
                    mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                    children: [
                      pw.Column(
                        crossAxisAlignment: pw.CrossAxisAlignment.start,
                        children: [
                          pw.Text(
                            'Sorour Logistics ERP — بطاقة بيانات المنفذ والميناء',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            'دليل الموانئ والمواقع اللوجستية والمنافذ الجمركية المعتمدة',
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9),
                          ),
                        ],
                      ),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: pw.BoxDecoration(
                          color: location.isActive ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
                          borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                        ),
                        child: pw.Text(
                          location.isActive ? 'مفعّل (Active)' : 'متوقف (Inactive)',
                          style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9),
                        ),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // Main Details Card
                pw.Container(
                  padding: const pw.EdgeInsets.all(12),
                  decoration: pw.BoxDecoration(
                    border: pw.Border.all(color: PdfColors.grey300),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.start,
                    children: [
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text(
                            location.locationName,
                            style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 14, color: PdfColor.fromHex('#0F386A')),
                          ),
                          pw.Container(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                            decoration: pw.BoxDecoration(
                              color: PdfColor.fromHex('#3498DB'),
                              borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                            ),
                            child: pw.Text(
                              location.unLocode,
                              style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 11),
                            ),
                          ),
                        ],
                      ),
                      pw.SizedBox(height: 10),
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('نوع المنفذ: ${location.locationType}', style: const pw.TextStyle(fontSize: 10))),
                          pw.Expanded(child: pw.Text('الدولة: ${location.country}', style: const pw.TextStyle(fontSize: 10))),
                          pw.Expanded(child: pw.Text('المدينة: ${location.city}', style: const pw.TextStyle(fontSize: 10))),
                        ],
                      ),
                      if (location.notes != null && location.notes!.isNotEmpty) ...[
                        pw.SizedBox(height: 8),
                        pw.Text('ملاحظات وتفاصيل إضافية:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10)),
                        pw.SizedBox(height: 2),
                        pw.Text(location.notes!, style: const pw.TextStyle(fontSize: 9, color: PdfColors.grey700)),
                      ],
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // Footer
                pw.Spacer(),
                pw.Divider(color: PdfColors.grey300),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text('تم استخراج هذه الوثيقة من نظام Sorour Logistics ERP', style: const pw.TextStyle(color: PdfColors.grey600, fontSize: 8)),
                    pw.Text('تاريخ الطباعة: ${formatDateSafe(DateTime.now())}', style: const pw.TextStyle(color: PdfColors.grey600, fontSize: 8)),
                  ],
                ),
              ],
            ),
          );
        },
      ),
    );

    await Printing.layoutPdf(
      onLayout: (format) async => pdf.save(),
      name: buildLocationPdfFileName(location),
    );
  }

  static Future<String?> exportLocationsToExcel(
    BuildContext context,
    List<TransportLocationModel> locations, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final buffer = StringBuffer();
    // UTF-8 BOM for Arabic support
    buffer.write('\uFEFF');

    // Headers in plain CSV format
    buffer.writeln(
      'UN/LOCODE,Location Name,Type,Country,City,Status,Notes',
    );

    for (final loc in locations) {
      final code = '"${loc.unLocode.replaceAll('"', '""')}"';
      final name = '"${loc.locationName.replaceAll('"', '""')}"';
      final type = '"${loc.locationType.replaceAll('"', '""')}"';
      final country = '"${loc.country.replaceAll('"', '""')}"';
      final city = '"${loc.city.replaceAll('"', '""')}"';
      final status = loc.isActive ? 'Active' : 'Inactive';
      final notes = '"${(loc.notes ?? '').replaceAll('"', '""')}"';

      buffer.writeln('$code,$name,$type,$country,$city,$status,$notes');
    }

    final filename = buildLocationsExportFileName(extension: 'csv', lang: lang);
    return FileSaveHelper.saveText(
      context: context,
      textContent: buffer.toString(),
      defaultFileName: filename,
      dialogTitle: 'تصدير دليل الموانئ والمنافذ بصيغة Excel / CSV',
      allowedExtensions: ['csv', 'xlsx'],
    );
  }

  static String generateLocationWhatsAppText(TransportLocationModel location) {
    final b = StringBuffer();
    b.writeln('*Sorour Logistics ERP — بطاقة بيانات المنفذ أو الميناء*');
    b.writeln('📍 *كود المنفذ الدولي:* ${location.unLocode}');
    b.writeln('🏛️ *اسم المنفذ:* ${location.locationName}');
    b.writeln('🚢 *النوع:* ${location.locationType}');
    b.writeln('🌍 *الدولة:* ${location.country}');
    b.writeln('🏙️ *المدينة:* ${location.city}');
    b.writeln('⚡ *الحالة:* ${location.isActive ? "✅ مفعّل" : "❌ متوقف"}');
    if (location.notes != null && location.notes!.isNotEmpty) {
      b.writeln('📝 *ملاحظات:* ${location.notes}');
    }
    b.writeln('\n_تم الإنشاء عبر Sorour Logistics ERP_');
    return b.toString().trim();
  }

  static String generateLocationEmailSubject(TransportLocationModel location) {
    return 'بيان المنفذ والميناء [${location.unLocode}] - ${location.locationName}';
  }

  static String generateLocationEmailBody(TransportLocationModel location) {
    final b = StringBuffer();
    b.writeln('تحية طيبة وبعد،،،\n');
    b.writeln('مرفق لسيادتكم بيان المنفذ والميناء اللوجستي المعتمد:\n');
    b.writeln('- كود المنفذ الدولي: ${location.unLocode}');
    b.writeln('- اسم المنفذ: ${location.locationName}');
    b.writeln('- نوع المنفذ: ${location.locationType}');
    b.writeln('- الدولة: ${location.country}');
    b.writeln('- المدينة: ${location.city}');
    b.writeln('- الحالة: ${location.isActive ? "مفعّل" : "غير مفعّل"}');
    if (location.notes != null && location.notes!.isNotEmpty) {
      b.writeln('- ملاحظات وتفاصيل إضافية: ${location.notes}');
    }
    b.writeln('\nشاكرين حسن تعاونكم،،،');
    b.writeln('إدارة النقل والشحن والعمليات اللوجستية');
    b.writeln('Sorour Logistics ERP');
    return b.toString().trim();
  }

}
