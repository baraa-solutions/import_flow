import 'package:flutter/material.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';

import 'helpers/currency_pdf_helper.dart';

class CurrencyExportDelegate {
  static String formatDateSafe(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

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

  static Future<void> printOrSaveCurrencyPdf(CurrencyModel currency) =>
      CurrencyPdfHelper.printOrSaveCurrencyPdf(
        currency,
        fileName: buildCurrencyPdfFileName(currency),
      );

  /// Builds real OOXML `.xlsx` bytes for currencies and exchange rates.
  static List<int> buildCurrenciesXlsxBytes(
    List<CurrencyModel> currencies, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final isAr = lang == ExportLanguage.ar;
    final headers = isAr
        ? const [
            'كود ISO',
            'اسم العملة',
            'الرمز',
            'عملة الأساس',
            'السعر التجاري (EGP)',
            'السعر الجمركي (EGP)',
            'الكسور العشرية',
            'الحالة',
          ]
        : const [
            'ISO Code',
            'Currency Name',
            'Symbol',
            'Base Currency',
            'Commercial Rate (EGP)',
            'Customs Rate (EGP)',
            'Decimal Places',
            'Status',
          ];

    final rows = currencies.map<List<dynamic>>((c) {
      final dynamic commRate = c.isBaseCurrency ? 1.0 : c.latestCommercialRate;
      final dynamic custRate = c.isBaseCurrency ? 1.0 : c.latestCustomsRate;
      return [
        c.currencyCode,
        c.currencyName,
        c.currencySymbol,
        c.isBaseCurrency ? (isAr ? 'نعم' : 'Yes') : (isAr ? 'لا' : 'No'),
        commRate,
        custRate,
        c.decimalPlaces,
        c.isActive ? (isAr ? 'مفعّلة' : 'Active') : (isAr ? 'متوقفة' : 'Inactive'),
      ];
    }).toList();

    return XlsxWorkbookBuilder.build(
      headers: headers,
      rows: rows,
      sheetName: isAr ? 'العملات' : 'Currencies',
      rightToLeft: isAr,
    );
  }

  static Future<String?> exportCurrenciesToExcel(
    BuildContext context,
    List<CurrencyModel> currencies, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final isAr = lang == ExportLanguage.ar;
    final xlsxBytes = buildCurrenciesXlsxBytes(currencies, lang: lang);
    final filename =
        buildCurrenciesExportFileName(extension: 'xlsx', lang: lang);
    return FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: xlsxBytes,
      defaultFileName: filename,
      extension: 'xlsx',
      allowedExtensions: const ['xlsx'],
      customDialogTitle: isAr
          ? 'تصدير جدول العملات وأسعار الصرف بصيغة إكسيل'
          : 'Export Currencies to Excel',
    );
  }

  static String generateCurrencyWhatsAppText(CurrencyModel currency) {
    final b = StringBuffer();
    b.writeln('*Sorour Logistics ERP — بيان العملة وأسعار الصرف*');
    b.writeln('• *كود العملة:* ${currency.currencyCode} (${currency.currencySymbol})');
    b.writeln('• *الاسم:* ${currency.currencyName}');
    b.writeln('• *سعر البنك التجاري:* ${currency.isBaseCurrency ? "1.0000 جنيه" : (currency.latestCommercialRate != null ? "${currency.latestCommercialRate!.toStringAsFixed(4)} جنيه" : "—")}');
    b.writeln('• *سعر الصرف الجمركي:* ${currency.isBaseCurrency ? "1.0000 جنيه" : (currency.latestCustomsRate != null ? "${currency.latestCustomsRate!.toStringAsFixed(4)} جنيه" : "—")}');
    if (!currency.isBaseCurrency &&
        currency.latestCommercialRate != null &&
        currency.latestCustomsRate != null) {
      final spread = (currency.latestCommercialRate! - currency.latestCustomsRate!)
          .toStringAsFixed(4);
      b.writeln('• *الفارق بين السعرين:* $spread جنيه');
    }
    b.writeln('• *الحالة:* ${currency.isActive ? "مفعّلة" : "متوقفة"}');
    b.writeln('\n_تم الإنشاء عبر Sorour Logistics ERP_');
    return b.toString().trim();
  }

  static String generateCurrencyEmailSubject(CurrencyModel currency) {
    return 'بيان أسعار صرف عملة [${currency.currencyCode}] - ${currency.currencyName}';
  }

  static String generateCurrencyEmailBody(CurrencyModel currency) {
    final b = StringBuffer();
    b.writeln('تحية طيبة وبعد،،،\n');
    b.writeln('مرفق لسيادتكم بيان أسعار الصرف الرسمية لعملة ${currency.currencyName}:\n');
    b.writeln('- كود العملة: ${currency.currencyCode}');
    b.writeln('- رمز العملة: ${currency.currencySymbol}');
    b.writeln('- سعر البنك التجاري: ${currency.isBaseCurrency ? "1.0000 جنيه" : (currency.latestCommercialRate != null ? "${currency.latestCommercialRate!.toStringAsFixed(4)} جنيه" : "—")}');
    b.writeln('- سعر الصرف الجمركي الرسمي: ${currency.isBaseCurrency ? "1.0000 جنيه" : (currency.latestCustomsRate != null ? "${currency.latestCustomsRate!.toStringAsFixed(4)} جنيه" : "—")}');
    if (!currency.isBaseCurrency &&
        currency.latestCommercialRate != null &&
        currency.latestCustomsRate != null) {
      final spread = (currency.latestCommercialRate! - currency.latestCustomsRate!)
          .toStringAsFixed(4);
      b.writeln('- الفارق المالي بين السعرين: $spread جنيه');
    }
    b.writeln('- الحالة: ${currency.isActive ? "مفعّلة" : "غير مفعّلة"}');
    b.writeln('\nشاكرين حسن تعاونكم،،،');
    b.writeln('إدارة الحسابات والعمليات المالية');
    b.writeln('Sorour Logistics ERP');
    return b.toString().trim();
  }
}
