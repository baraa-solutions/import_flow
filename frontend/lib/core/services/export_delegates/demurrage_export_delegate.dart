import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';


import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/demurrage_detention/models/demurrage_model.dart';

class DemurrageExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static String buildTrackingsExportFileName({
    String extension = 'csv',
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic ? 'تتبع_غرامات_الحاويات' : 'Demurrage_Trackings',
      extension: extension,
    );
  }

  static String buildTrackingSlipPdfFileName(
    DemurrageTrackingModel tracking, {
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    return resolver.buildDynamicFileName(
      companyOrEntityName: tracking.trackingCode,
      docType: resolver.isArabic ? 'إذن_غرامات_حاويات' : 'Demurrage_Slip',
      extension: 'pdf',
    );
  }

  static String buildPoliciesExportFileName({
    String extension = 'csv',
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic ? 'سياسات_غرامات_الخطوط' : 'Carrier_Demurrage_Policies',
      extension: extension,
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 13. DEMURRAGE, DETENTION & PORT STORAGE (غرامات الحاويات وأرضيات الموانئ)
  // ═══════════════════════════════════════════════════════════════════════════

  static String buildTrackingsCsv(
    List<DemurrageTrackingModel> trackings, {
    bool isAr = true,
  }) {
    final headers = [
      isAr ? 'كود التتبع' : 'Tracking Code',
      isAr ? 'رقم بوليصة الشحن' : 'Bill of Lading No',
      isAr ? 'الخط الملاحي' : 'Shipping Line',
      isAr ? 'ميناء الوصول' : 'Arrival Port',
      isAr ? 'تاريخ التفريغ' : 'Discharge Date',
      isAr ? 'تاريخ خروج البوابة' : 'Gate-Out Date',
      isAr ? 'تاريخ إرجاع الفارغ' : 'Empty Return Date',
      isAr ? 'عدد الحاويات' : 'Containers Count',
      isAr ? 'غرامات الخط (عملة أجنبية)' : 'Demurrage Fee (FX)',
      isAr ? 'غرامات التأخير (عملة أجنبية)' : 'Detention Fee (FX)',
      isAr ? 'أرضيات الميناء (جنيه)' : 'Port Storage (EGP)',
      isAr ? 'العملة' : 'Currency',
      isAr ? 'سعر الصرف' : 'Exchange Rate',
      isAr ? 'إجمالي التكلفة التقديرية (جنيه)' : 'Total Cost (EGP)',
      isAr ? 'حالة التتبع' : 'Status',
      isAr ? 'مرحل للتسوية' : 'Pushed to Settlement',
    ];

    final rows = trackings.map((t) {
      return [
        t.trackingCode,
        t.billOfLadingNo,
        t.carrierName,
        t.portName,
        formatDateSafe(t.dischargeDate),
        t.gateOutDate != null ? formatDateSafe(t.gateOutDate) : (isAr ? 'لم تخرج بعد' : 'Not Gated Out'),
        t.emptyReturnDate != null ? formatDateSafe(t.emptyReturnDate) : (isAr ? 'لم تُعد بعد' : 'Not Returned'),
        t.containers.length.toString(),
        t.totalDemurrageFx.toStringAsFixed(2),
        t.totalDetentionFx.toStringAsFixed(2),
        t.totalStorageEgp.toStringAsFixed(2),
        t.currency,
        t.exchangeRate?.toStringAsFixed(2) ?? '-',
        t.totalCostEgp.toStringAsFixed(2),
        t.status,
        t.isPushedToSettlement ? (isAr ? 'نعم' : 'Yes') : (isAr ? 'لا' : 'No'),
      ];
    }).toList();

    final csvContent = StringBuffer();
    csvContent.writeln(headers.map((h) => '"$h"').join(','));
    for (final r in rows) {
      csvContent.writeln(r.map((c) => '"${c.replaceAll('"', '""')}"').join(','));
    }
    return csvContent.toString();
  }

  static Future<void> exportDemurrageTrackingsToExcel(
    BuildContext context,
    List<DemurrageTrackingModel> trackings, {
    bool isAr = true,
  }) async {
    final csvText = buildTrackingsCsv(trackings, isAr: isAr);
    final filename = buildTrackingsExportFileName(extension: 'csv', isAr: isAr);
    if (!context.mounted) return;
    await FileSaveHelper.saveText(
      context: context,
      textContent: csvText,
      defaultFileName: filename,
      dialogTitle: isAr ? 'تصدير جلسات تتبع الحاويات' : 'Export Container Trackings',
      allowedExtensions: ['csv', 'xlsx'],
    );
  }

  static Future<void> printOrSaveDemurrageTrackingsListPdf(
    BuildContext context,
    List<DemurrageTrackingModel> trackings, {
    bool isAr = true,
  }) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    final totalCost = trackings.fold<double>(0.0, (sum, t) => sum + t.totalCostEgp);

    pdf.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4.landscape,
        margin: const pw.EdgeInsets.all(20),
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        build: (pw.Context ctx) => [
          pw.Directionality(
            textDirection: isAr ? pw.TextDirection.rtl : pw.TextDirection.ltr,
            child: pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.start,
              children: [
                // Header Banner
                pw.Container(
                  padding: const pw.EdgeInsets.all(10),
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
                            isAr ? 'نظام سرور للخدمات اللوجستية — كشف ومتابعة غرامات الحاويات وأرضيات الموانئ' : 'Sorour Logistics ERP — Demurrage, Detention & Port Storage Registry',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 12, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            isAr ? 'تقرير حي بفترات السماح، تواريخ خروج البوابة، إرجاع الفارغ، والتكلفة التقديرية بالجنيه' : 'Live tracking report for container free-time, gate-out milestones, and accrued charges in EGP',
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 8),
                          ),
                        ],
                      ),
                      pw.Text(
                        '${trackings.length} ${isAr ? "جلسة تتبع" : "Trackings"}  •  ${isAr ? "الإجمالي" : "Total"}: ${totalCost.toStringAsFixed(0)} ${isAr ? "ج.م" : "EGP"}',
                        style: pw.TextStyle(color: PdfColors.white, fontSize: 9.5, fontWeight: pw.FontWeight.bold),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 10),

                // Table
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
                  columnWidths: {
                    0: const pw.FlexColumnWidth(1.6),
                    1: const pw.FlexColumnWidth(1.8),
                    2: const pw.FlexColumnWidth(1.5),
                    3: const pw.FlexColumnWidth(1.6),
                    4: const pw.FlexColumnWidth(1.3),
                    5: const pw.FlexColumnWidth(1.3),
                    6: const pw.FlexColumnWidth(1.3),
                    7: const pw.FlexColumnWidth(0.9),
                    8: const pw.FlexColumnWidth(1.8),
                    9: const pw.FlexColumnWidth(1.8),
                  },
                  children: [
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#3498DB')),
                      children: [
                        _pdfDemHeaderCell(isAr ? 'كود التتبع' : 'Tracking Code', isAr),
                        _pdfDemHeaderCell(isAr ? 'البوليصة' : 'B/L No', isAr),
                        _pdfDemHeaderCell(isAr ? 'الخط الملاحي' : 'Carrier', isAr),
                        _pdfDemHeaderCell(isAr ? 'ميناء الوصول' : 'Port', isAr),
                        _pdfDemHeaderCell(isAr ? 'التفريغ' : 'Discharge', isAr),
                        _pdfDemHeaderCell(isAr ? 'الخروج' : 'Gate-Out', isAr),
                        _pdfDemHeaderCell(isAr ? 'إعادة الفارغ' : 'Return', isAr),
                        _pdfDemHeaderCell(isAr ? 'العدد' : 'Qty', isAr),
                        _pdfDemHeaderCell(isAr ? 'إجمالي التكلفة' : 'Total Cost', isAr),
                        _pdfDemHeaderCell(isAr ? 'الحالة' : 'Status', isAr),
                      ],
                    ),
                    ...trackings.map((t) {
                      return pw.TableRow(
                        children: [
                          _pdfDemDataCell(t.trackingCode, isAr),
                          _pdfDemDataCell(t.billOfLadingNo, isAr),
                          _pdfDemDataCell(t.carrierName, isAr),
                          _pdfDemDataCell(t.portName, isAr),
                          _pdfDemDataCell(formatDateSafe(t.dischargeDate), isAr),
                          _pdfDemDataCell(formatDateSafe(t.gateOutDate), isAr),
                          _pdfDemDataCell(formatDateSafe(t.emptyReturnDate), isAr),
                          _pdfDemDataCell(t.containers.length.toString(), isAr),
                          _pdfDemDataCell('${t.totalCostEgp.toStringAsFixed(2)} ${isAr ? "ج.م" : "EGP"}', isAr, color: t.totalCostEgp > 0 ? PdfColor.fromHex('#C0392B') : PdfColor.fromHex('#27AE60')),
                          _pdfDemDataCell(t.status, isAr),
                        ],
                      );
                    }),
                  ],
                ),
                pw.SizedBox(height: 10),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text(
                      isAr ? 'كشف معتمد من إدارة العمليات اللوجستية والحسابات' : 'Certified operational demurrage report — Sorour Logistics ERP',
                      style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
                    ),
                    pw.Text(
                      '${isAr ? "تاريخ الطباعة" : "Printed"}: ${formatDateSafe(DateTime.now())}',
                      style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );

    final bytes = await pdf.save();
    final filename = buildTrackingsExportFileName(extension: 'pdf', isAr: isAr);
    if (!context.mounted) return;
    await FileSaveHelper.saveBytes(
      context: context,
      bytes: bytes,
      defaultFileName: filename,
      dialogTitle: isAr ? 'تصدير كشف المتابعة بصيغة بي دي إف' : 'Export Demurrage List as PDF',
      allowedExtensions: ['pdf'],
    );
  }

  static Future<void> printOrSaveDemurrageTrackingSlipPdf(
    BuildContext context,
    DemurrageTrackingModel tracking, {
    bool isAr = true,
  }) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    pdf.addPage(
      pw.Page(
        pageFormat: PdfPageFormat.a4,
        margin: const pw.EdgeInsets.all(24),
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        build: (pw.Context ctx) {
          return pw.Directionality(
            textDirection: isAr ? pw.TextDirection.rtl : pw.TextDirection.ltr,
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
                            isAr ? 'Sorour Logistics ERP — إذن احتساب غرامات وأرضيات الحاويات' : 'Sorour Logistics ERP — Demurrage & Port Storage Slip',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            isAr ? 'وثيقة احتساب معتمدة ومطابقة لسياسات الخط الملاحي وهيئة الميناء' : 'Official calculation slip verified against carrier tariffs and port storage tiers',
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
                          tracking.trackingCode,
                          style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 10),
                        ),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // Shipment Metadata Card
                pw.Container(
                  padding: const pw.EdgeInsets.all(10),
                  decoration: pw.BoxDecoration(
                    border: pw.Border.all(color: PdfColors.grey300),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.start,
                    children: [
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('${isAr ? "رقم بوليصة الشحن" : "Bill of Lading"}: ${tracking.billOfLadingNo}', style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold))),
                          pw.Expanded(child: pw.Text('${isAr ? "الخط الملاحي" : "Shipping Line"}: ${tracking.carrierName}', style: const pw.TextStyle(fontSize: 10))),
                        ],
                      ),
                      pw.SizedBox(height: 6),
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('${isAr ? "ميناء الوصول" : "Arrival Port"}: ${tracking.portName}', style: const pw.TextStyle(fontSize: 10))),
                          pw.Expanded(child: pw.Text('${isAr ? "تاريخ التفريغ" : "Discharge Date"}: ${formatDateSafe(tracking.dischargeDate)}', style: const pw.TextStyle(fontSize: 10))),
                        ],
                      ),
                      pw.SizedBox(height: 6),
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('${isAr ? "خروج البوابة" : "Gate-Out"}: ${tracking.gateOutDate != null ? formatDateSafe(tracking.gateOutDate) : (isAr ? "لم تخرج بعد" : "Not Gated Out")}', style: const pw.TextStyle(fontSize: 10))),
                          pw.Expanded(child: pw.Text('${isAr ? "إعادة الفارغ" : "Empty Return"}: ${tracking.emptyReturnDate != null ? formatDateSafe(tracking.emptyReturnDate) : (isAr ? "لم تُعد بعد" : "Not Returned")}', style: const pw.TextStyle(fontSize: 10))),
                        ],
                      ),
                      pw.SizedBox(height: 6),
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('${isAr ? "عدد الحاويات" : "Containers Count"}: ${tracking.containers.length}', style: const pw.TextStyle(fontSize: 10))),
                          pw.Expanded(child: pw.Text('${isAr ? "سعر الصرف المعتمد" : "Exchange Rate"}: ${tracking.exchangeRate?.toStringAsFixed(2) ?? '-'} ${isAr ? "ج.م/\$" : "EGP/\$"}', style: const pw.TextStyle(fontSize: 10))),
                        ],
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // Containers Breakdown Table
                pw.Text(
                  isAr ? 'بيان تفصيلي للحاويات المسجلة والغرامات المحتسبة:' : 'Registered Containers & Accrued Demurrage Breakdown:',
                  style: pw.TextStyle(fontSize: 11, fontWeight: pw.FontWeight.bold),
                ),
                pw.SizedBox(height: 6),
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
                  columnWidths: {
                    0: const pw.FlexColumnWidth(2.5),
                    1: const pw.FlexColumnWidth(2.0),
                    2: const pw.FlexColumnWidth(1.8),
                    3: const pw.FlexColumnWidth(1.8),
                    4: const pw.FlexColumnWidth(2.0),
                    5: const pw.FlexColumnWidth(2.2),
                  },
                  children: [
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#27AE60')),
                      children: [
                        _pdfDemHeaderCell(isAr ? 'رقم الحاوية' : 'Container No', isAr),
                        _pdfDemHeaderCell(isAr ? 'النوع' : 'Type', isAr),
                        _pdfDemHeaderCell(isAr ? 'أيام الأرضيات' : 'Demurrage', isAr),
                        _pdfDemHeaderCell(isAr ? 'أيام الفارغ' : 'Detention', isAr),
                        _pdfDemHeaderCell(isAr ? 'أيام التخزين' : 'Storage', isAr),
                        _pdfDemHeaderCell(isAr ? 'إجمالي الحاوية' : 'Container Total', isAr),
                      ],
                    ),
                    ...tracking.containers.map((c) {
                      final cNo = c is Map ? (c['container_no'] ?? '-') : '-';
                      final cType = c is Map ? (c['container_type'] ?? '-') : '-';
                      final demDays = c is Map ? (c['demurrage_days'] ?? 0) : 0;
                      final detDays = c is Map ? (c['detention_days'] ?? 0) : 0;
                      final storDays = c is Map ? (c['storage_days'] ?? 0) : 0;
                      final totalEgp = c is Map ? (c['total_egp'] ?? 0.0) : 0.0;
                      return pw.TableRow(
                        children: [
                          _pdfDemDataCell(cNo.toString(), isAr),
                          _pdfDemDataCell(cType.toString(), isAr),
                          _pdfDemDataCell('$demDays ${isAr ? "يوم" : "days"}', isAr),
                          _pdfDemDataCell('$detDays ${isAr ? "يوم" : "days"}', isAr),
                          _pdfDemDataCell('$storDays ${isAr ? "يوم" : "days"}', isAr),
                          _pdfDemDataCell('${(totalEgp as num).toStringAsFixed(2)} ${isAr ? "ج.م" : "EGP"}', isAr),
                        ],
                      );
                    }),
                  ],
                ),
                pw.SizedBox(height: 14),

                // Cost Summary Breakdown
                pw.Container(
                  padding: const pw.EdgeInsets.all(12),
                  decoration: pw.BoxDecoration(
                    color: PdfColors.grey100,
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                    border: pw.Border.all(color: PdfColors.grey300),
                  ),
                  child: pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.start,
                    children: [
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text(isAr ? 'غرامات أرضيات الخط الملاحي:' : 'Carrier Demurrage Fee:', style: const pw.TextStyle(fontSize: 10)),
                          pw.Text('${tracking.totalDemurrageFx.toStringAsFixed(2)} ${tracking.currency}', style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold)),
                        ],
                      ),
                      pw.SizedBox(height: 4),
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text(isAr ? 'غرامات تأخير إعادة الفارغ:' : 'Carrier Detention Fee:', style: const pw.TextStyle(fontSize: 10)),
                          pw.Text('${tracking.totalDetentionFx.toStringAsFixed(2)} ${tracking.currency}', style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold)),
                        ],
                      ),
                      pw.SizedBox(height: 4),
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text(isAr ? 'أرضيات ساحات هيئة الميناء:' : 'Port Storage Charges:', style: const pw.TextStyle(fontSize: 10)),
                          pw.Text('${tracking.totalStorageEgp.toStringAsFixed(2)} ${isAr ? "ج.م" : "EGP"}', style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold)),
                        ],
                      ),
                      pw.Divider(color: PdfColors.grey400),
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text(
                            isAr ? 'إجمالي التكلفة الشاملة المستحقة:' : 'Grand Total Payable Cost:',
                            style: pw.TextStyle(fontSize: 12, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#C0392B')),
                          ),
                          pw.Text(
                            '${tracking.totalCostEgp.toStringAsFixed(2)} ${isAr ? "جنيه مصري" : "EGP"}',
                            style: pw.TextStyle(fontSize: 13, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#C0392B')),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 10),

                // Settlement status note
                pw.Container(
                  width: double.infinity,
                  padding: const pw.EdgeInsets.all(8),
                  decoration: pw.BoxDecoration(
                    color: tracking.isPushedToSettlement ? PdfColor.fromHex('#E8F8F5') : PdfColor.fromHex('#FEF9E7'),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                    border: pw.Border.all(color: tracking.isPushedToSettlement ? PdfColor.fromHex('#27AE60') : PdfColor.fromHex('#F39C12')),
                  ),
                  child: pw.Text(
                    tracking.isPushedToSettlement
                        ? (isAr ? 'تم ترحيل هذا المصروف تلقائياً إلى تسوية التكلفة الإجمالية للشحنة (Landed Cost Settlement).' : 'This expense has been automatically pushed to Landed Cost Financial Settlement.')
                        : (isAr ? 'جلسة التتبع قيد المراجعة والمتابعة التشغيلية — لم يتم الترحيل النهائي للتسوية المالية بعد.' : 'Tracking session is in active review — Not yet pushed to Landed Cost Settlement.'),
                    style: const pw.TextStyle(fontSize: 8.5, color: PdfColors.grey800),
                  ),
                ),

                pw.Spacer(),
                pw.Divider(color: PdfColors.grey300),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text(
                      isAr ? 'قسم اللوجستيات وحسابات الشحن — اعتماد المحاسب المسؤول' : 'Logistics & Freight Accounting — Verified by Operations',
                      style: pw.TextStyle(fontSize: 8.5, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#0F386A')),
                    ),
                    pw.Text(
                      '${isAr ? "تاريخ الإصدار" : "Issued"}: ${formatDateSafe(DateTime.now())}',
                      style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
                    ),
                    pw.Text(
                      'Sorour Logistics ERP System',
                      style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
                    ),
                  ],
                ),
              ],
            ),
          );
        },
      ),
    );

    await Printing.layoutPdf(
      onLayout: (PdfPageFormat format) async => pdf.save(),
      name: buildTrackingSlipPdfFileName(tracking, isAr: isAr),
    );
  }

  static String generateDemurrageTrackingWhatsAppText(DemurrageTrackingModel tracking, {bool isAr = true}) {
    if (isAr) {
      return '''
*نظام إدارة الاستيراد واللوجستيات — إشعار غرامات وأرضيات الحاويات*
📋 *كود التتبع:* ${tracking.trackingCode}
📦 *بوليصة الشحن:* ${tracking.billOfLadingNo}
🚢 *الخط الملاحي:* ${tracking.carrierName}
⚓ *ميناء الوصول:* ${tracking.portName}
📅 *تاريخ التفريغ:* ${formatDateSafe(tracking.dischargeDate)}
🚚 *خروج البوابة:* ${tracking.gateOutDate != null ? formatDateSafe(tracking.gateOutDate) : "لم تخرج بعد"}
🔄 *إعادة الفارغ:* ${tracking.emptyReturnDate != null ? formatDateSafe(tracking.emptyReturnDate) : "لم تُعد بعد"}
🔢 *عدد الحاويات:* ${tracking.containers.length}
💰 *إجمالي الغرامات:* ${tracking.totalCostEgp.toStringAsFixed(2)} جنيه مصري
📊 *الحالة التشغيلية:* ${tracking.status}
_تم الإنشاء عبر نظام سرور للخدمات اللوجستية_
'''.trim();
    } else {
      return '''
*Sorour Logistics ERP — Demurrage & Port Storage Status Notice*
📋 *Tracking Code:* ${tracking.trackingCode}
📦 *Bill of Lading:* ${tracking.billOfLadingNo}
🚢 *Shipping Line:* ${tracking.carrierName}
⚓ *Arrival Port:* ${tracking.portName}
📅 *Discharge Date:* ${formatDateSafe(tracking.dischargeDate)}
🚚 *Gate-Out:* ${tracking.gateOutDate != null ? formatDateSafe(tracking.gateOutDate) : "Not Gated Out"}
🔄 *Empty Return:* ${tracking.emptyReturnDate != null ? formatDateSafe(tracking.emptyReturnDate) : "Not Returned"}
🔢 *Containers Count:* ${tracking.containers.length}
💰 *Total Accrued Cost:* ${tracking.totalCostEgp.toStringAsFixed(2)} EGP
📊 *Status:* ${tracking.status}
_Generated via Sorour Logistics ERP_
'''.trim();
    }
  }

  static String generateDemurrageTrackingEmailSubject(DemurrageTrackingModel tracking, {bool isAr = true}) {
    return isAr
        ? 'تقرير غرامات وأرضيات الشحنة [${tracking.trackingCode}] — بوليصة: ${tracking.billOfLadingNo}'
        : 'Demurrage & Storage Calculation [${tracking.trackingCode}] — B/L: ${tracking.billOfLadingNo}';
  }

  static String generateDemurrageTrackingEmailBody(DemurrageTrackingModel tracking, {bool isAr = true}) {
    return generateDemurrageTrackingWhatsAppText(tracking, isAr: isAr);
  }

  static String buildPoliciesCsv(
    List<DemurragePolicyModel> policies, {
    bool isAr = true,
  }) {
    final headers = [
      isAr ? 'الخط الملاحي' : 'Shipping Line',
      isAr ? 'نوع الحاوية' : 'Container Type',
      isAr ? 'سماح الأرضيات (يوم)' : 'Demurrage Free Days',
      isAr ? 'سماح الفارغ (يوم)' : 'Detention Free Days',
      isAr ? 'سماح تخزين الميناء (يوم)' : 'Port Storage Free Days',
      isAr ? 'رسم التخزين اليومي (جنيه)' : 'Daily Storage Rate (EGP)',
      isAr ? 'العملة' : 'Currency',
    ];

    final rows = policies.map((p) {
      return [
        p.carrierName,
        p.containerType,
        p.demurrageFreeDays.toString(),
        p.detentionFreeDays.toString(),
        p.portStorageFreeDays.toString(),
        p.portStorageDailyRateEgp.toStringAsFixed(2),
        p.currency,
      ];
    }).toList();

    final csvContent = StringBuffer();
    csvContent.writeln(headers.map((h) => '"$h"').join(','));
    for (final r in rows) {
      csvContent.writeln(r.map((c) => '"${c.replaceAll('"', '""')}"').join(','));
    }
    return csvContent.toString();
  }

  static Future<void> exportDemurragePoliciesToExcel(
    BuildContext context,
    List<DemurragePolicyModel> policies, {
    bool isAr = true,
  }) async {
    final csvText = buildPoliciesCsv(policies, isAr: isAr);
    final filename = buildPoliciesExportFileName(extension: 'csv', isAr: isAr);
    if (!context.mounted) return;
    await FileSaveHelper.saveText(
      context: context,
      textContent: csvText,
      defaultFileName: filename,
      dialogTitle: isAr ? 'تصدير سياسات الخطوط الملاحية' : 'Export Carrier Policies',
      allowedExtensions: ['csv', 'xlsx'],
    );
  }

  static pw.Widget _pdfDemHeaderCell(String text, bool isAr) {
    return pw.Container(
      padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
      alignment: isAr ? pw.Alignment.centerRight : pw.Alignment.centerLeft,
      child: pw.Text(
        text,
        style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 8),
      ),
    );
  }

  static pw.Widget _pdfDemDataCell(String text, bool isAr, {PdfColor? color}) {
    return pw.Container(
      padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
      alignment: isAr ? pw.Alignment.centerRight : pw.Alignment.centerLeft,
      child: pw.Text(
        text,
        style: pw.TextStyle(fontSize: 7.5, color: color ?? PdfColors.black),
      ),
    );
  }
}
