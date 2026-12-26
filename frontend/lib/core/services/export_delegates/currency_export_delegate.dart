import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';


import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';

class CurrencyExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static String buildCurrenciesExportFileName({
    String extension = 'csv',
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic ? 'العملات_وأسعار_الصرف' : 'Currencies',
      extension: extension,
    );
  }

  static String buildCurrencyPdfFileName(
    CurrencyModel currency, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: currency.currencyCode,
      docType: resolver.isArabic ? 'بطاقة_عملة' : 'Currency_Profile',
      extension: 'pdf',
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 7. CURRENCIES & EXCHANGE RATES (العملات وأسعار الصرف)
  // ═══════════════════════════════════════════════════════════════════════════

  static Future<void> printOrSaveCurrencyPdf(CurrencyModel currency) async {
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
                            'Sorour Logistics ERP — بطاقة تعريف العملة وأسعار الصرف',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            'دليل العملات الرسمية، أسعار البنوك التجارية وأسعار الصرف الجمركية',
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9),
                          ),
                        ],
                      ),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: pw.BoxDecoration(
                          color: currency.isActive ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#C0392B'),
                          borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                        ),
                        child: pw.Text(
                          currency.isActive ? 'مفعّلة (Active)' : 'متوقفة (Inactive)',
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
                            currency.currencyName,
                            style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 14, color: PdfColor.fromHex('#0F386A')),
                          ),
                          pw.Container(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                            decoration: pw.BoxDecoration(
                              color: (currency.isBaseCurrency ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#3498DB')),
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
                          pw.Expanded(
                            child: pw.Text(
                              'عملة الأساس: ${currency.isBaseCurrency ? "نعم (الجنيه المصري)" : "لا"}',
                              style: const pw.TextStyle(fontSize: 10),
                            ),
                          ),
                          pw.Expanded(
                            child: pw.Text(
                              'الكسور العشرية: ${currency.decimalPlaces}',
                              style: const pw.TextStyle(fontSize: 10),
                            ),
                          ),
                          pw.Expanded(
                            child: pw.Text(
                              'كود العملة القياسي: ${currency.currencyCode}',
                              style: const pw.TextStyle(fontSize: 10),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // Rates Summary Card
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
                      pw.Text(
                        'أسعار الصرف الحالية المعتمدة:',
                        style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 11, color: PdfColor.fromHex('#0F386A')),
                      ),
                      pw.SizedBox(height: 8),
                      pw.Row(
                        children: [
                          pw.Expanded(
                            child: pw.Column(
                              crossAxisAlignment: pw.CrossAxisAlignment.start,
                              children: [
                                pw.Text('سعر البنك التجاري:', style: const pw.TextStyle(fontSize: 9, color: PdfColors.grey700)),
                                pw.Text(
                                  currency.isBaseCurrency
                                      ? '1.0000 جنيه (أساس)'
                                      : (currency.latestCommercialRate != null
                                          ? '${currency.latestCommercialRate!.toStringAsFixed(4)} جنيه'
                                          : 'غير محدد'),
                                  style: pw.TextStyle(fontSize: 12, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#3498DB')),
                                ),
                              ],
                            ),
                          ),
                          pw.Expanded(
                            child: pw.Column(
                              crossAxisAlignment: pw.CrossAxisAlignment.start,
                              children: [
                                pw.Text('سعر الصرف الجمركي الرسمي:', style: const pw.TextStyle(fontSize: 9, color: PdfColors.grey700)),
                                pw.Text(
                                  currency.isBaseCurrency
                                      ? '1.0000 جنيه (أساس)'
                                      : (currency.latestCustomsRate != null
                                          ? '${currency.latestCustomsRate!.toStringAsFixed(4)} جنيه'
                                          : 'غير محدد'),
                                  style: pw.TextStyle(fontSize: 12, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#E67E22')),
                                ),
                              ],
                            ),
                          ),
                          if (!currency.isBaseCurrency && currency.latestCommercialRate != null && currency.latestCustomsRate != null)
                            pw.Expanded(
                              child: pw.Column(
                                crossAxisAlignment: pw.CrossAxisAlignment.start,
                                children: [
                                  pw.Text('الفارق بين السعرين:', style: const pw.TextStyle(fontSize: 9, color: PdfColors.grey700)),
                                  pw.Text(
                                    '${(currency.latestCommercialRate! - currency.latestCustomsRate!).toStringAsFixed(4)} جنيه',
                                    style: pw.TextStyle(fontSize: 12, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#27AE60')),
                                  ),
                                ],
                              ),
                            ),
                        ],
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // Rates Timeline Table (if available)
                if (currency.exchangeRates != null && currency.exchangeRates!.isNotEmpty) ...[
                  pw.Text(
                    'السجل التاريخي لأسعار الصرف السابقة:',
                    style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 11, color: PdfColor.fromHex('#0F386A')),
                  ),
                  pw.SizedBox(height: 6),
                  pw.TableHelper.fromTextArray(
                    headers: ['تاريخ السريان', 'سعر البنك التجاري', 'سعر الجمارك الرسمي', 'الفارق', 'المصدر'],
                    data: currency.exchangeRates!.take(10).map((r) {
                      final diff = r.commercialRate - r.customsRate;
                      return [
                        formatDateSafe(r.effectiveDate),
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
      name: buildCurrencyPdfFileName(currency),
    );
  }

  static Future<String?> exportCurrenciesToExcel(
    BuildContext context,
    List<CurrencyModel> currencies, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final buffer = StringBuffer();
    // UTF-8 BOM for Arabic support
    buffer.write('\uFEFF');

    // Headers in plain CSV format
    buffer.writeln(
      'ISO Code,Currency Name,Symbol,Base Currency,Commercial Rate (EGP),Customs Rate (EGP),Decimal Places,Status',
    );

    for (final c in currencies) {
      final code = '"${c.currencyCode.replaceAll('"', '""')}"';
      final name = '"${c.currencyName.replaceAll('"', '""')}"';
      final symbol = '"${c.currencySymbol.replaceAll('"', '""')}"';
      final isBase = c.isBaseCurrency ? 'Yes' : 'No';
      final commRate = c.isBaseCurrency ? '1.0000' : (c.latestCommercialRate?.toStringAsFixed(4) ?? '');
      final custRate = c.isBaseCurrency ? '1.0000' : (c.latestCustomsRate?.toStringAsFixed(4) ?? '');
      final decimals = c.decimalPlaces.toString();
      final status = c.isActive ? 'Active' : 'Inactive';

      buffer.writeln('$code,$name,$symbol,$isBase,$commRate,$custRate,$decimals,$status');
    }

    final filename = buildCurrenciesExportFileName(extension: 'csv', lang: lang);
    return FileSaveHelper.saveText(
      context: context,
      textContent: buffer.toString(),
      defaultFileName: filename,
      dialogTitle: 'تصدير جدول العملات وأسعار الصرف بصيغة Excel / CSV',
      allowedExtensions: ['csv', 'xlsx'],
    );
  }

  static String generateCurrencyWhatsAppText(CurrencyModel currency) {
    final b = StringBuffer();
    b.writeln('*Sorour Logistics ERP — بيان العملة وأسعار الصرف*');
    b.writeln('💱 *كود العملة:* ${currency.currencyCode} (${currency.currencySymbol})');
    b.writeln('🏷️ *الاسم:* ${currency.currencyName}');
    b.writeln('🏦 *سعر البنك التجاري:* ${currency.isBaseCurrency ? "1.0000 جنيه" : (currency.latestCommercialRate != null ? "${currency.latestCommercialRate!.toStringAsFixed(4)} جنيه" : "غير محدد")}');
    b.writeln('🏛️ *سعر الصرف الجمركي:* ${currency.isBaseCurrency ? "1.0000 جنيه" : (currency.latestCustomsRate != null ? "${currency.latestCustomsRate!.toStringAsFixed(4)} جنيه" : "غير محدد")}');
    if (!currency.isBaseCurrency && currency.latestCommercialRate != null && currency.latestCustomsRate != null) {
      final spread = (currency.latestCommercialRate! - currency.latestCustomsRate!).toStringAsFixed(4);
      b.writeln('📊 *الفارق بين السعرين:* $spread جنيه');
    }
    b.writeln('⚡ *الحالة:* ${currency.isActive ? "✅ مفعّلة" : "❌ متوقفة"}');
    b.writeln('\n_تم الإنشاء عبر Sorour Logistics ERP_');
    return b.toString().trim();
  }

  static String generateCurrencyEmailSubject(CurrencyModel currency) {
    return 'بيان أسعار صرف عملة [${currency.currencyCode}] - ${currency.currencyName}';
  }

  static String generateCurrencyEmailBody(CurrencyModel currency) {
    final b = StringBuffer();
    b.writeln('تحية طيبة وبعد،،،\n');
    b.writeln('مرفق لسيادتكم بيان أسعار الصرف الرسمية لعملة (${currency.currencyName}):\n');
    b.writeln('- كود العملة القياسي: ${currency.currencyCode}');
    b.writeln('- رمز العملة: ${currency.currencySymbol}');
    b.writeln('- سعر البنك التجاري: ${currency.isBaseCurrency ? "1.0000 جنيه" : (currency.latestCommercialRate != null ? "${currency.latestCommercialRate!.toStringAsFixed(4)} جنيه" : "غير محدد")}');
    b.writeln('- سعر الصرف الجمركي الرسمي: ${currency.isBaseCurrency ? "1.0000 جنيه" : (currency.latestCustomsRate != null ? "${currency.latestCustomsRate!.toStringAsFixed(4)} جنيه" : "غير محدد")}');
    if (!currency.isBaseCurrency && currency.latestCommercialRate != null && currency.latestCustomsRate != null) {
      final spread = (currency.latestCommercialRate! - currency.latestCustomsRate!).toStringAsFixed(4);
      b.writeln('- الفارق المالي بين السعرين: $spread جنيه');
    }
    b.writeln('- الحالة: ${currency.isActive ? "مفعّلة" : "غير مفعّلة"}');
    b.writeln('\nشاكرين حسن تعاونكم،،،');
    b.writeln('إدارة الحسابات والعمليات المالية');
    b.writeln('Sorour Logistics ERP');
    return b.toString().trim();
  }

}
