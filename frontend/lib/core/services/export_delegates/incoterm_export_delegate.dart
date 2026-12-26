import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';


import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/incoterms/models/incoterm_model.dart';

class IncotermExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static String buildIncotermExportFileName(
    IncotermModel incoterm, {
    String extension = 'csv',
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: incoterm.incotermCode,
      docType: resolver.isArabic ? 'شرط_تجارة' : 'Incoterm',
      extension: extension,
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 4. INCOTERMS RULES & RESPONSIBILITY MATRIX (MD-006)
  // ═══════════════════════════════════════════════════════════════════════════

  static Future<void> printOrSaveIncotermPdf(
    IncotermModel incoterm,
    List<IncotermResponsibilityModel> responsibilities,
  ) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    final termResponsibilities = responsibilities
        .where((r) => r.incotermId == incoterm.incotermId || r.incotermCode == incoterm.incotermCode)
        .toList();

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
                            'Sorour Logistics ERP — بطاقة تعريف شرط التجارة الدولي',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            'معيار الغرفة التجارية الدولية وتوزيع التكاليف والمخاطر',
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9),
                          ),
                        ],
                      ),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: pw.BoxDecoration(
                          color: PdfColor.fromHex('#3498DB'),
                          borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                        ),
                        child: pw.Text(
                          incoterm.incotermCode,
                          style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 11),
                        ),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // Main Info Card
                pw.Container(
                  padding: const pw.EdgeInsets.all(10),
                  decoration: pw.BoxDecoration(
                    border: pw.Border.all(color: PdfColors.grey300),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.start,
                    children: [
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text(
                            incoterm.incotermName,
                            style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 13, color: PdfColor.fromHex('#0F386A')),
                          ),
                          pw.Container(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                            decoration: pw.BoxDecoration(
                              color: incoterm.isActive ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
                              borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                            ),
                            child: pw.Text(
                              incoterm.isActive ? 'مفعّل ونشط' : 'متوقف وغير مفعّل',
                              style: pw.TextStyle(
                                color: PdfColors.white,
                                fontWeight: pw.FontWeight.bold,
                                fontSize: 9,
                              ),
                            ),
                          ),
                        ],
                      ),
                      pw.SizedBox(height: 6),
                      pw.Text('الإصدار المعتمد: ${incoterm.version}', style: const pw.TextStyle(fontSize: 10)),
                      if (incoterm.description != null && incoterm.description!.isNotEmpty) ...[
                        pw.SizedBox(height: 4),
                        pw.Text('نقطة انتقال المخاطر والمسؤولية: ${incoterm.description}', style: const pw.TextStyle(fontSize: 9)),
                      ],
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // Responsibilities Table
                pw.Text(
                  'مصفوفة توزيع بنود التكلفة والمسؤوليات التعاقدية:',
                  style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10, color: PdfColor.fromHex('#0F386A')),
                ),
                pw.SizedBox(height: 6),
                if (termResponsibilities.isEmpty)
                  pw.Container(
                    padding: const pw.EdgeInsets.all(8),
                    decoration: const pw.BoxDecoration(
                      color: PdfColors.grey100,
                      borderRadius: pw.BorderRadius.all(pw.Radius.circular(4)),
                    ),
                    child: pw.Text('لا توجد بنود تكلفة محددة مسجلة لهذا الشرط.', style: const pw.TextStyle(fontSize: 9)),
                  )
                else
                  pw.Table(
                    border: pw.TableBorder.all(color: PdfColors.grey300),
                    children: [
                      pw.TableRow(
                        decoration: pw.BoxDecoration(color: PdfColor.fromHex('#3498DB')),
                        children: [
                          pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('بند التكلفة', style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9))),
                          pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('التصنيف', style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9))),
                          pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('الجهة المسؤولة', style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9))),
                          pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('مدرج بسعر الفاتورة', style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9))),
                          pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text('ملاحظات', style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9))),
                        ],
                      ),
                      ...termResponsibilities.map((r) {
                        String partyLabel;
                        switch (r.responsibleParty) {
                          case 'Importer':
                            partyLabel = 'المشتري (المستورد)';
                            break;
                          case 'Exporter':
                            partyLabel = 'البائع (المورد)';
                            break;
                          default:
                            partyLabel = 'مشترك بين الطرفين';
                        }
                        return pw.TableRow(
                          children: [
                            pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(r.costItemName ?? '—', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 8))),
                            pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(r.costCategory ?? '—', style: const pw.TextStyle(fontSize: 8))),
                            pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(partyLabel, style: const pw.TextStyle(fontSize: 8))),
                            pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(r.includedInIncoterm ? 'نعم (مدرج)' : 'لا (غير مدرج)', style: const pw.TextStyle(fontSize: 8))),
                            pw.Padding(padding: const pw.EdgeInsets.all(5), child: pw.Text(r.notes ?? '—', style: const pw.TextStyle(fontSize: 8))),
                          ],
                        );
                      }),
                    ],
                  ),

                pw.Spacer(),

                // Sign-off
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text('تاريخ الطباعة: ${formatDateSafe(DateTime.now())}', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                    pw.Text('Sorour Logistics ERP Enterprise System', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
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
      name: buildIncotermExportFileName(incoterm, extension: 'pdf'),
    );
  }

  static Future<String?> exportIncotermToExcel(
    BuildContext context,
    IncotermModel incoterm,
    List<IncotermResponsibilityModel> responsibilities, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final buffer = StringBuffer();
    buffer.write('\uFEFF');

    buffer.writeln('Sorour Logistics ERP — بطاقة تعريف وتفاصيل شرط التجارة الدولي');
    buffer.writeln('كود الشرط,${incoterm.incotermCode}');
    buffer.writeln('اسم الشرط الكامل,"${incoterm.incotermName.replaceAll('"', '""')}"');
    buffer.writeln('الإصدار المعتمد,${incoterm.version}');
    buffer.writeln('حالة السجل,${incoterm.isActive ? "نشط ومفعّل" : "غير نشط"}');
    buffer.writeln('نقطة انتقال المخاطر,"${(incoterm.description ?? "-").replaceAll('"', '""')}"');
    buffer.writeln('');

    buffer.writeln('--- مصفوفة توزيع بنود التكلفة والمسؤوليات التعاقدية ---');
    buffer.writeln('بند التكلفة,التصنيف,الجهة المسؤولة,مدرج بسعر الفاتورة,ملاحظات');

    final termResponsibilities = responsibilities
        .where((r) => r.incotermId == incoterm.incotermId || r.incotermCode == incoterm.incotermCode)
        .toList();

    for (final r in termResponsibilities) {
      String party;
      switch (r.responsibleParty) {
        case 'Importer':
          party = 'المشتري (المستورد)';
          break;
        case 'Exporter':
          party = 'البائع (المورد)';
          break;
        default:
          party = 'مشترك';
      }
      buffer.writeln('"${(r.costItemName ?? "-").replaceAll('"', '""')}","${r.costCategory ?? "-"}","$party",${r.includedInIncoterm ? "نعم" : "لا"},"${(r.notes ?? "-").replaceAll('"', '""')}"');
    }

    final filename = buildIncotermExportFileName(incoterm, extension: 'csv', lang: lang);
    return FileSaveHelper.saveText(
      context: context,
      textContent: buffer.toString(),
      defaultFileName: filename,
      dialogTitle: 'حفظ بيانات شرط التجارة بصيغة Excel / CSV',
      allowedExtensions: ['csv', 'xlsx'],
    );
  }

  static String generateIncotermWhatsAppText(
    IncotermModel incoterm,
    List<IncotermResponsibilityModel> responsibilities,
  ) {
    final termResponsibilities = responsibilities
        .where((r) => r.incotermId == incoterm.incotermId || r.incotermCode == incoterm.incotermCode)
        .toList();

    final b = StringBuffer();
    b.writeln('*Sorour Logistics ERP — بطاقة شرط التجارة الدولي*');
    b.writeln('📦 *كود الشرط:* ${incoterm.incotermCode}');
    b.writeln('📝 *الاسم الكامل:* ${incoterm.incotermName}');
    b.writeln('🏛️ *الإصدار:* ${incoterm.version}');
    b.writeln('⚡ *الحالة:* ${incoterm.isActive ? "✅ مفعّل" : "❌ متوقف"}');
    if (incoterm.description != null && incoterm.description!.isNotEmpty) {
      b.writeln('📍 *انتقال المخاطر:* ${incoterm.description}');
    }

    if (termResponsibilities.isNotEmpty) {
      b.writeln('\n*📋 مصفوفة توزيع التكاليف والمسؤوليات:*');
      for (final r in termResponsibilities) {
        String party = r.responsibleParty == 'Importer'
            ? 'المشتري (المستورد)'
            : (r.responsibleParty == 'Exporter' ? 'البائع (المورد)' : 'مشترك');
        String inc = r.includedInIncoterm ? 'مدرج بالسعر' : 'غير مدرج';
        b.writeln('• *${r.costItemName}:* $party ($inc)');
      }
    }

    b.writeln('\n_تم الإنشاء عبر Sorour Logistics ERP_');
    return b.toString().trim();
  }

  static String generateIncotermEmailSubject(IncotermModel incoterm) {
    return 'بيان شرط التجارة ومصفوفة المسؤوليات [${incoterm.incotermCode}] - ${incoterm.incotermName}';
  }

  static String generateIncotermEmailBody(
    IncotermModel incoterm,
    List<IncotermResponsibilityModel> responsibilities,
  ) {
    final termResponsibilities = responsibilities
        .where((r) => r.incotermId == incoterm.incotermId || r.incotermCode == incoterm.incotermCode)
        .toList();

    final b = StringBuffer();
    b.writeln('تحية طيبة وبعد،،،\n');
    b.writeln('مرفق لسيادتكم بيان بمحددات وتفاصيل شرط التجارة الدولي ومصفوفة المسؤوليات المسجلة على النظام:\n');
    b.writeln('- كود الشرط: ${incoterm.incotermCode}');
    b.writeln('- الاسم الكامل: ${incoterm.incotermName}');
    b.writeln('- الإصدار المعتمد: ${incoterm.version}');
    b.writeln('- حالة السجل: ${incoterm.isActive ? "مفعّل ونشط" : "متوقف وغير مفعّل"}');
    if (incoterm.description != null && incoterm.description!.isNotEmpty) {
      b.writeln('- نقطة انتقال المخاطر والمسؤولية: ${incoterm.description}');
    }

    if (termResponsibilities.isNotEmpty) {
      b.writeln('\nمصفوفة توزيع بنود التكلفة والمسؤوليات:');
      for (final r in termResponsibilities) {
        String party = r.responsibleParty == 'Importer'
            ? 'المشتري (المستورد)'
            : (r.responsibleParty == 'Exporter' ? 'البائع (المورد)' : 'مشترك');
        String inc = r.includedInIncoterm ? 'نعم (مدرج بالسعر)' : 'لا (غير مدرج)';
        b.writeln('• ${r.costItemName} (${r.costCategory ?? "-"}): $party — مدرج بالسعر: $inc');
      }
    }

    b.writeln('\nشاكرين حسن تعاونكم،،،');
    b.writeln('فريق العمليات وإدارة الاستيراد');
    b.writeln('Sorour Logistics ERP');
    return b.toString().trim();
  }

}
