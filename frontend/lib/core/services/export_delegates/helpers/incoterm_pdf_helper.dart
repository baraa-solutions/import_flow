import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/incoterms/models/incoterm_model.dart';

class IncotermPdfHelper {
  static String _fmtDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static String partyLabel(String party, {required bool isAr}) {
    switch (party) {
      case 'Importer':
        return isAr ? 'المشتري' : 'Importer';
      case 'Exporter':
        return isAr ? 'البائع' : 'Exporter';
      default:
        return isAr ? 'مشترك' : 'Shared';
    }
  }

  static Future<void> printOrSaveIncotermPdf(
    IncotermModel incoterm,
    List<IncotermResponsibilityModel> responsibilities, {
    required String fileName,
  }) async {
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
        build: (pw.Context context) => pw.Directionality(
          textDirection: pw.TextDirection.rtl,
          child: pw.Column(
            crossAxisAlignment: pw.CrossAxisAlignment.start,
            children: [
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
                        pw.Text('بطاقة تعريف شرط التجارة الدولي', style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold)),
                        pw.Text('معيار الغرفة التجارية الدولية وتوزيع التكاليف والمخاطر', style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9)),
                      ],
                    ),
                    pw.Container(
                      padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                      decoration: pw.BoxDecoration(
                        color: PdfColor.fromHex('#3498DB'),
                        borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                      ),
                      child: pw.Text(incoterm.incotermCode, style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 11)),
                    ),
                  ],
                ),
              ),
              pw.SizedBox(height: 14),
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
                        pw.Text(incoterm.incotermName, style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 13, color: PdfColor.fromHex('#0F386A'))),
                        pw.Container(
                          padding: const pw.EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                          decoration: pw.BoxDecoration(
                            color: incoterm.isActive ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
                            borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                          ),
                          child: pw.Text(
                            incoterm.isActive ? 'مفعّل ونشط' : 'متوقف وغير مفعّل',
                            style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9),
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
              pw.Text('مصفوفة توزيع بنود التكلفة والمسؤوليات التعاقدية:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10, color: PdfColor.fromHex('#0F386A'))),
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
                      children: const ['بند التكلفة', 'التصنيف', 'الجهة المسؤولة', 'مدرج بسعر الفاتورة', 'ملاحظات']
                          .map((h) => _cell(h, bold: true, color: PdfColors.white, fontSize: 9))
                          .toList(),
                    ),
                    ...termResponsibilities.map((r) => pw.TableRow(
                          children: [
                            _cell(r.costItemName ?? '—', bold: true),
                            _cell(r.costCategory ?? '—'),
                            _cell(partyLabel(r.responsibleParty, isAr: true)),
                            _cell(r.includedInIncoterm ? 'نعم' : 'لا'),
                            _cell(r.notes ?? '—'),
                          ],
                        )),
                  ],
                ),
              pw.Spacer(),
              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Text('تاريخ الطباعة: ${_fmtDate(DateTime.now())}', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                  pw.Text('Sorour Logistics ERP', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                ],
              ),
            ],
          ),
        ),
      ),
    );

    await Printing.layoutPdf(onLayout: (format) async => pdf.save(), name: fileName);
  }

  static pw.Widget _cell(String text, {bool bold = false, PdfColor? color, double fontSize = 8}) =>
      pw.Padding(
        padding: const pw.EdgeInsets.all(5),
        child: pw.Text(
          text,
          style: pw.TextStyle(
            color: color,
            fontWeight: bold ? pw.FontWeight.bold : pw.FontWeight.normal,
            fontSize: fontSize,
          ),
        ),
      );
}
