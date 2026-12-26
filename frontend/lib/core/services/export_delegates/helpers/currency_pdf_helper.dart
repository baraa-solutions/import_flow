import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';

class CurrencyPdfHelper {
  static String _fmtDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static Future<void> printOrSaveCurrencyPdf(
    CurrencyModel currency, {
    required String fileName,
  }) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    final commText = currency.isBaseCurrency
        ? '1.0000 جنيه'
        : (currency.latestCommercialRate != null
            ? '${currency.latestCommercialRate!.toStringAsFixed(4)} جنيه'
            : '—');
    final custText = currency.isBaseCurrency
        ? '1.0000 جنيه'
        : (currency.latestCustomsRate != null
            ? '${currency.latestCustomsRate!.toStringAsFixed(4)} جنيه'
            : '—');

    pdf.addPage(
      pw.Page(
        pageFormat: PdfPageFormat.a4,
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        build: (pw.Context context) => pw.Directionality(
          textDirection: pw.TextDirection.rtl,
          child: pw.Column(
            crossAxisAlignment: pw.CrossAxisAlignment.start,
            children: [
              _headerBanner(currency),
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
                        pw.Text(
                          currency.currencyName,
                          style: pw.TextStyle(
                            fontWeight: pw.FontWeight.bold,
                            fontSize: 14,
                            color: PdfColor.fromHex('#0F386A'),
                          ),
                        ),
                        pw.Container(
                          padding: const pw.EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: pw.BoxDecoration(
                            color: currency.isBaseCurrency
                                ? PdfColor.fromHex('#27AE60')
                                : PdfColor.fromHex('#3498DB'),
                            borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                          ),
                          child: pw.Text(
                            '${currency.currencyCode} (${currency.currencySymbol})',
                            style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 11),
                          ),
                        ),
                      ],
                    ),
                    pw.SizedBox(height: 10),
                    pw.Row(
                      children: [
                        pw.Expanded(child: pw.Text('عملة الأساس: ${currency.isBaseCurrency ? "نعم" : "لا"}', style: const pw.TextStyle(fontSize: 10))),
                        pw.Expanded(child: pw.Text('الكسور العشرية: ${currency.decimalPlaces}', style: const pw.TextStyle(fontSize: 10))),
                        pw.Expanded(child: pw.Text('كود العملة: ${currency.currencyCode}', style: const pw.TextStyle(fontSize: 10))),
                      ],
                    ),
                  ],
                ),
              ),
              pw.SizedBox(height: 14),
              pw.Container(
                padding: const pw.EdgeInsets.all(12),
                decoration: pw.BoxDecoration(
                  color: PdfColor.fromHex('#F8F9F9'),
                  border: pw.Border.all(color: PdfColors.grey300),
                  borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                ),
                child: pw.Column(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    pw.Text('أسعار الصرف الحالية المعتمدة:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 11, color: PdfColor.fromHex('#0F386A'))),
                    pw.SizedBox(height: 8),
                    pw.Row(
                      children: [
                        _rateColumn('سعر البنك التجاري:', commText, PdfColor.fromHex('#3498DB')),
                        _rateColumn('سعر الصرف الجمركي الرسمي:', custText, PdfColor.fromHex('#E67E22')),
                        if (!currency.isBaseCurrency &&
                            currency.latestCommercialRate != null &&
                            currency.latestCustomsRate != null)
                          _rateColumn(
                            'الفارق بين السعرين:',
                            '${(currency.latestCommercialRate! - currency.latestCustomsRate!).toStringAsFixed(4)} جنيه',
                            PdfColor.fromHex('#27AE60'),
                          ),
                      ],
                    ),
                  ],
                ),
              ),
              pw.SizedBox(height: 14),
              if (currency.exchangeRates != null && currency.exchangeRates!.isNotEmpty) ...[
                pw.Text('السجل التاريخي لأسعار الصرف السابقة:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 11, color: PdfColor.fromHex('#0F386A'))),
                pw.SizedBox(height: 6),
                pw.TableHelper.fromTextArray(
                  headers: const ['تاريخ السريان', 'سعر البنك التجاري', 'سعر الجمارك الرسمي', 'الفارق', 'المصدر'],
                  data: currency.exchangeRates!.take(10).map((r) {
                    final diff = r.commercialRate - r.customsRate;
                    return [
                      _fmtDate(r.effectiveDate),
                      '${r.commercialRate.toStringAsFixed(4)} جنيه',
                      '${r.customsRate.toStringAsFixed(4)} جنيه',
                      '${diff >= 0 ? "+" : ""}${diff.toStringAsFixed(4)}',
                      r.createdBy ?? 'النظام',
                    ];
                  }).toList(),
                  headerStyle: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9, color: PdfColors.white),
                  headerDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#0F386A')),
                  cellAlignment: pw.Alignment.centerLeft,
                  cellStyle: const pw.TextStyle(fontSize: 8),
                  cellPadding: const pw.EdgeInsets.symmetric(vertical: 4, horizontal: 8),
                ),
              ],
              pw.Spacer(),
              pw.Divider(color: PdfColors.grey300),
              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Text('تم استخراج هذه الوثيقة من نظام Sorour Logistics ERP', style: const pw.TextStyle(color: PdfColors.grey600, fontSize: 8)),
                  pw.Text('تاريخ الطباعة: ${_fmtDate(DateTime.now())}', style: const pw.TextStyle(color: PdfColors.grey600, fontSize: 8)),
                ],
              ),
            ],
          ),
        ),
      ),
    );

    await Printing.layoutPdf(onLayout: (format) async => pdf.save(), name: fileName);
  }

  static pw.Widget _headerBanner(CurrencyModel currency) => pw.Container(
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
                pw.Text('بطاقة تعريف العملة وأسعار الصرف', style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold)),
                pw.Text('دليل العملات الرسمية وأسعار البنوك والجمارك', style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9)),
              ],
            ),
            pw.Container(
              padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: pw.BoxDecoration(
                color: currency.isActive ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
                borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
              ),
              child: pw.Text(
                currency.isActive ? 'مفعّلة' : 'متوقفة',
                style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 9),
              ),
            ),
          ],
        ),
      );

  static pw.Widget _rateColumn(String label, String value, PdfColor color) => pw.Expanded(
        child: pw.Column(
          crossAxisAlignment: pw.CrossAxisAlignment.start,
          children: [
            pw.Text(label, style: const pw.TextStyle(fontSize: 9, color: PdfColors.grey700)),
            pw.Text(value, style: pw.TextStyle(fontSize: 12, fontWeight: pw.FontWeight.bold, color: color)),
          ],
        ),
      );
}
