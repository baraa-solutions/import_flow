import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';


import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';

class TariffExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static String buildTariffsExportFileName({
    String extension = 'csv',
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic ? 'التعريفة_الجمركية' : 'Customs_Tariffs',
      extension: extension,
    );
  }

  static String buildTariffPdfFileName(
    CustomsTariffModel tariff, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: tariff.hsCode.replaceAll('.', '_'),
      docType: resolver.isArabic ? 'بطاقة_بند_جمركي' : 'Customs_Tariff',
      extension: 'pdf',
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 5. CUSTOMS TARIFF SCHEDULE & HS CODES (MD-008)
  // ═══════════════════════════════════════════════════════════════════════════

  static Future<void> printOrSaveTariffPdf(
    CustomsTariffModel tariff,
    List<Map<String, dynamic>> agreements,
  ) async {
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
                            'Sorour Logistics ERP — بطاقة بند التعريفة الجمركية',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            'بيان بالضرائب، الرسوم، والاشتراطات الاستيرادية (منصة نافذة)',
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9),
                          ),
                        ],
                      ),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: pw.BoxDecoration(
                          color: tariff.isActive ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
                          borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                        ),
                        child: pw.Text(
                          tariff.isActive ? 'بند مفعّل' : 'بند متوقف',
                          style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9),
                        ),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // HS Code & Description Card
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
                            'بند التعريفة الجمركية: ${tariff.hsCode}',
                            style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 14, color: PdfColor.fromHex('#3498DB')),
                          ),
                          if (tariff.customsCategory != null)
                            pw.Container(
                              padding: const pw.EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                              decoration: pw.BoxDecoration(
                                color: PdfColor.fromHex('#ECF0F1'),
                                borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                              ),
                              child: pw.Text(
                                tariff.categoryLabelArabic ?? tariff.customsCategory!,
                                style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#0F386A')),
                              ),
                            ),
                        ],
                      ),
                      pw.SizedBox(height: 8),
                      pw.Text(
                        'وصف البند: ${tariff.hsDescription}',
                        style: const pw.TextStyle(fontSize: 11, height: 1.4),
                      ),
                      if (tariff.regulatoryAuthority != null) ...[
                        pw.SizedBox(height: 6),
                        pw.Text(
                          'الجهة الرقابية: ${tariff.regulatoryAuthority}',
                          style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#7F8C8D')),
                        ),
                      ],
                    ],
                  ),
                ),
                pw.SizedBox(height: 12),

                // Tax & Duty Rates Table
                pw.Text('نسب الضرائب والرسوم الجمركية المقررة:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 11)),
                pw.SizedBox(height: 6),
                pw.TableHelper.fromTextArray(
                  headers: ['ضريبة الوارد', 'ضريبة القيمة المضافة', 'ضريبة الجدول', 'رسم التنمية', 'رسم الوارد'],
                  data: [
                    [
                      '${tariff.customsDutyRate}%',
                      '${tariff.vatRate}%',
                      '${tariff.scheduleTaxRate}%',
                      '${tariff.developmentFeeRate}%',
                      '${tariff.importFeeRate}%',
                    ]
                  ],
                  headerStyle: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10, color: PdfColors.white),
                  headerDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#0F386A')),
                  cellAlignment: pw.Alignment.center,
                  cellStyle: const pw.TextStyle(fontSize: 10),
                  cellPadding: const pw.EdgeInsets.symmetric(vertical: 6, horizontal: 8),
                ),
                pw.SizedBox(height: 12),

                // Regulatory Requirements
                pw.Text('الاشتراطات المستندية والإفراج الرقابي:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 11)),
                pw.SizedBox(height: 6),
                pw.Container(
                  padding: const pw.EdgeInsets.all(8),
                  decoration: pw.BoxDecoration(
                    color: PdfColor.fromHex('#F8F9FA'),
                    border: pw.Border.all(color: PdfColors.grey300),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.start,
                    children: [
                      pw.Row(
                        children: [
                          pw.Text('• التسجيل المسبق للشحنات: ${tariff.requiresAcid ? "مطلوب" : "غير مطلوب"}', style: const pw.TextStyle(fontSize: 10)),
                          pw.SizedBox(width: 16),
                          pw.Text('• شهادة المنشأ: ${tariff.requiresCoo ? "مطلوبة" : "غير مطلوبة"}', style: const pw.TextStyle(fontSize: 10)),
                          pw.SizedBox(width: 16),
                          pw.Text('• فحص المطابقة: ${tariff.requiresInspection ? "مطلوب" : "غير مطلوب"}', style: const pw.TextStyle(fontSize: 10)),
                        ],
                      ),
                      if (tariff.priorApprovalNote != null && tariff.priorApprovalNote!.isNotEmpty) ...[
                        pw.SizedBox(height: 6),
                        pw.Text('الموافقات المسبقة: ${tariff.priorApprovalNote}', style: const pw.TextStyle(fontSize: 10)),
                      ],
                      if (tariff.notes != null && tariff.notes!.isNotEmpty) ...[
                        pw.SizedBox(height: 4),
                        pw.Text('ملاحظات: ${tariff.notes}', style: const pw.TextStyle(fontSize: 10)),
                      ],
                    ],
                  ),
                ),
                pw.SizedBox(height: 12),

                // Preferential Agreements
                if (agreements.isNotEmpty) ...[
                  pw.Text('الاتفاقيات التفضيلية المتاحة:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 11)),
                  pw.SizedBox(height: 6),
                  pw.TableHelper.fromTextArray(
                    headers: ['اسم الاتفاقية', 'دول المنشأ', 'نسبة التخفيض', 'الشروط والملاحظات'],
                    data: agreements.map((ag) {
                      final red = ag['reduction_percentage'] is num
                          ? (ag['reduction_percentage'] as num).toDouble()
                          : (double.tryParse(ag['reduction_percentage']?.toString() ?? '1') ?? 1.0);
                      final pctStr = '${(red * 100).toStringAsFixed(0)}%';
                      return [
                        ag['agreement_name'] ?? '—',
                        ag['origin_countries'] ?? '—',
                        pctStr,
                        ag['conditions_note'] ?? '—',
                      ];
                    }).toList(),
                    headerStyle: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10, color: PdfColors.white),
                    headerDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#27AE60')),
                    cellAlignment: pw.Alignment.centerLeft,
                    cellStyle: const pw.TextStyle(fontSize: 9),
                    cellPadding: const pw.EdgeInsets.symmetric(vertical: 4, horizontal: 8),
                  ),
                ],
              ],
            ),
          );
        },
      ),
    );

    await Printing.layoutPdf(
      onLayout: (format) async => pdf.save(),
      name: buildTariffPdfFileName(tariff),
    );
  }

  static Future<String?> exportTariffsToExcel(
    BuildContext context,
    List<CustomsTariffModel> tariffs, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final buffer = StringBuffer();
    // UTF-8 BOM
    buffer.write('\uFEFF');
    buffer.writeln('"كود البند الجمركي","وصف البند","التصنيف","ضريبة الوارد %","ضريبة القيمة المضافة %","ضريبة الجدول %","رسم التنمية %","رسم الوارد %","الجهة الرقابية","يتطلب تسجيل مسبق","يتطلب شهادة منشأ","يتطلب فحص نوعي","الحالة","ملاحظات"');

    for (final t in tariffs) {
      buffer.writeln(
        '"${t.hsCode}","${t.hsDescription.replaceAll('"', '""')}","${(t.categoryLabelArabic ?? "").replaceAll('"', '""')}",${t.customsDutyRate},${t.vatRate},${t.scheduleTaxRate},${t.developmentFeeRate},${t.importFeeRate},"${(t.regulatoryAuthority ?? "").replaceAll('"', '""')}",${t.requiresAcid ? "نعم" : "لا"},${t.requiresCoo ? "نعم" : "لا"},${t.requiresInspection ? "نعم" : "لا"},"${t.isActive ? "نشط" : "متوقف"}","${(t.notes ?? "").replaceAll('"', '""')}"',
      );
    }

    final filename = buildTariffsExportFileName(extension: 'csv', lang: lang);
    return FileSaveHelper.saveText(
      context: context,
      textContent: buffer.toString(),
      defaultFileName: filename,
      dialogTitle: 'تصدير جدول التعريفة الجمركية بصيغة Excel / CSV',
      allowedExtensions: ['csv', 'xlsx'],
    );
  }

  static String generateTariffWhatsAppText(
    CustomsTariffModel tariff,
    List<Map<String, dynamic>> agreements,
  ) {
    final b = StringBuffer();
    b.writeln('*Sorour Logistics ERP — بطاقة بند التعريفة الجمركية*');
    b.writeln('🏷️ *كود البند:* ${tariff.hsCode}');
    b.writeln('📝 *الوصف:* ${tariff.hsDescription}');
    if (tariff.customsCategory != null) b.writeln('📂 *التصنيف:* ${tariff.categoryLabelArabic}');
    b.writeln('⚡ *الحالة:* ${tariff.isActive ? "✅ مفعّل" : "❌ متوقف"}');
    b.writeln('\n*📊 نسب الضرائب والرسوم:*');
    b.writeln('• ضريبة الوارد: ${tariff.customsDutyRate}%');
    b.writeln('• ضريبة القيمة المضافة: ${tariff.vatRate}%');
    if (tariff.scheduleTaxRate > 0) b.writeln('• ضريبة الجدول: ${tariff.scheduleTaxRate}%');
    if (tariff.developmentFeeRate > 0) b.writeln('• رسم التنمية: ${tariff.developmentFeeRate}%');
    if (tariff.importFeeRate > 0) b.writeln('• رسم الوارد: ${tariff.importFeeRate}%');
    if (tariff.regulatoryAuthority != null) b.writeln('🏛️ *الجهة الرقابية:* ${tariff.regulatoryAuthority}');
    if (tariff.priorApprovalNote != null && tariff.priorApprovalNote!.isNotEmpty) {
      b.writeln('⚠️ *الموافقات المسبقة:* ${tariff.priorApprovalNote}');
    }
    if (agreements.isNotEmpty) {
      b.writeln('\n*🤝 الاتفاقيات التفضيلية:*');
      for (final ag in agreements) {
        final name = ag['agreement_name'] ?? 'اتفاقية';
        final red = (ag['reduction_percentage'] is num) ? ((ag['reduction_percentage'] as num) * 100).toStringAsFixed(0) : '100';
        b.writeln('• $name (تخفيض $red%)');
      }
    }
    b.writeln('\n_تم الإنشاء عبر Sorour Logistics ERP_');
    return b.toString().trim();
  }

  static String generateTariffEmailSubject(CustomsTariffModel tariff) {
    return 'بيان البند الجمركي والضرائب والرسوم [${tariff.hsCode}]';
  }

  static String generateTariffEmailBody(
    CustomsTariffModel tariff,
    List<Map<String, dynamic>> agreements,
  ) {
    final b = StringBuffer();
    b.writeln('تحية طيبة وبعد،،،\n');
    b.writeln('مرفق لسيادتكم بيان بنسب الضرائب والرسوم والاشتراطات الرقابية لبند التعريفة الجمركية:\n');
    b.writeln('- كود البند: ${tariff.hsCode}');
    b.writeln('- الوصف: ${tariff.hsDescription}');
    if (tariff.customsCategory != null) b.writeln('- التصنيف الجمركي: ${tariff.categoryLabelArabic}');
    b.writeln('- ضريبة الوارد: ${tariff.customsDutyRate}%');
    b.writeln('- ضريبة القيمة المضافة: ${tariff.vatRate}%');
    if (tariff.scheduleTaxRate > 0) b.writeln('- ضريبة الجدول: ${tariff.scheduleTaxRate}%');
    if (tariff.developmentFeeRate > 0) b.writeln('- رسم التنمية: ${tariff.developmentFeeRate}%');
    if (tariff.importFeeRate > 0) b.writeln('- رسم الوارد: ${tariff.importFeeRate}%');
    if (tariff.regulatoryAuthority != null) b.writeln('- الجهة الرقابية المختصة: ${tariff.regulatoryAuthority}');
    if (tariff.priorApprovalNote != null && tariff.priorApprovalNote!.isNotEmpty) {
      b.writeln('- الاشتراطات والموافقات المسبقة: ${tariff.priorApprovalNote}');
    }
    if (agreements.isNotEmpty) {
      b.writeln('\nالاتفاقيات التفضيلية والإعفاءات المتاحة:');
      for (final ag in agreements) {
        final name = ag['agreement_name'] ?? 'اتفاقية';
        final red = (ag['reduction_percentage'] is num) ? ((ag['reduction_percentage'] as num) * 100).toStringAsFixed(0) : '100';
        b.writeln('• $name - نسبة التخفيض: $red% - دول المنشأ: ${ag['origin_countries'] ?? "-"}');
      }
    }
    b.writeln('\nشاكرين حسن تعاونكم،،،');
    b.writeln('إدارة التخليص والعمليات الجمركية');
    b.writeln('Sorour Logistics ERP');
    return b.toString().trim();
  }

}
