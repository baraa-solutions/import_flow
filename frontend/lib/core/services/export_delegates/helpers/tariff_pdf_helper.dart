import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';

import 'export_delegate_helpers.dart';

class TariffPdfHelper {
  static Future<void> printOrSaveTariffPdf(
    CustomsTariffModel tariff,
    List<Map<String, dynamic>> agreements, {
    required String fileName,
  }) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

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
                        pw.Text('بطاقة بند التعريفة الجمركية', style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold)),
                        pw.Text('بيان بالضرائب والرسوم والاشتراطات الاستيرادية', style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9)),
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
                        pw.Text('بند التعريفة الجمركية: ${tariff.hsCode}', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 14, color: PdfColor.fromHex('#3498DB'))),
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
                    pw.Text('وصف البند: ${tariff.hsDescription}', style: const pw.TextStyle(fontSize: 11, height: 1.4)),
                    if (tariff.regulatoryAuthority != null) ...[
                      pw.SizedBox(height: 6),
                      pw.Text('الجهة الرقابية: ${tariff.regulatoryAuthority}', style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#7F8C8D'))),
                    ],
                  ],
                ),
              ),
              pw.SizedBox(height: 12),
              pw.Text('نسب الضرائب والرسوم الجمركية المقررة:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 11)),
              pw.SizedBox(height: 6),
              pw.TableHelper.fromTextArray(
                headers: const ['ضريبة الوارد', 'ضريبة القيمة المضافة', 'ضريبة الجدول', 'رسم التنمية', 'رسم الوارد'],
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
              if (agreements.isNotEmpty) ...[
                pw.Text('الاتفاقيات التفضيلية المتاحة:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 11)),
                pw.SizedBox(height: 6),
                pw.TableHelper.fromTextArray(
                  headers: const ['اسم الاتفاقية', 'دول المنشأ', 'نسبة التخفيض', 'الشروط والملاحظات'],
                  data: agreements.map((ag) => [
                        ag['agreement_name'] ?? '—',
                        ag['origin_countries'] ?? '—',
                        ExportDelegateHelpers.formatReductionPercent(ag['reduction_percentage']),
                        ag['conditions_note'] ?? '—',
                      ]).toList(),
                  headerStyle: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10, color: PdfColors.white),
                  headerDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#27AE60')),
                  cellAlignment: pw.Alignment.centerLeft,
                  cellStyle: const pw.TextStyle(fontSize: 9),
                  cellPadding: const pw.EdgeInsets.symmetric(vertical: 4, horizontal: 8),
                ),
              ],
            ],
          ),
        ),
      ),
    );

    await Printing.layoutPdf(onLayout: (format) async => pdf.save(), name: fileName);
  }
}
