import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';


import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/import_requirements/models/import_requirement_model.dart';

class ImportRequirementsExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static String buildRequirementsExportFileName({
    String extension = 'csv',
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic ? 'المتطلبات_الرقابية' : 'Import_Requirements',
      extension: extension,
    );
  }

  static String buildRequirementsRegistryPdfFileName({bool isAr = true}) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic ? 'سجل_المتطلبات_الرقابية' : 'Import_Requirements_Registry',
      extension: 'pdf',
    );
  }

  static String buildRequirementSlipPdfFileName(
    ImportRequirementModel req, {
    bool isAr = true,
  }) {
    final resolver = ExportLanguageResolver(
      lang: isAr ? ExportLanguage.ar : ExportLanguage.en,
    );
    final entity = (req.importFileCode != null && req.importFileCode!.trim().isNotEmpty)
        ? req.importFileCode!.trim()
        : req.assessmentCode;
    return resolver.buildDynamicFileName(
      companyOrEntityName: entity,
      docType: resolver.isArabic ? 'إشعار_متطلبات_رقابية' : 'Requirement_Slip',
      extension: 'pdf',
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 12. IMPORT REQUIREMENTS & REGULATORY ENGINE (تقييم متطلبات الاستيراد)
  // ═══════════════════════════════════════════════════════════════════════════

  static pw.Widget _pdfReqHeaderCell(String text, bool isAr) {
    return pw.Padding(
      padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
      child: pw.Text(
        text,
        style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 8),
        textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left,
      ),
    );
  }

  static pw.Widget _pdfReqDataCell(String text, bool isAr) {
    return pw.Padding(
      padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
      child: pw.Text(
        text,
        style: const pw.TextStyle(fontSize: 7.5),
        textAlign: isAr ? pw.TextAlign.right : pw.TextAlign.left,
      ),
    );
  }

  static Future<String?> exportImportRequirementsToExcel(BuildContext context, List<ImportRequirementModel> reqs, {bool isAr = true}) async {
    final buffer = StringBuffer();
    buffer.write('\uFEFF'); // UTF-8 BOM

    if (isAr) {
      buffer.writeln('كود التقييم,رقم ملف الشحنة,بند التعريفة,وصف السلعة,القيمة,العملة,بلد المنشأ,المورد,قرار ٤٣,شهادة المنشأ,فحص ما قبل الشحن,الموافقات الرقابية,الشهادات الفنية,حالة الإبحار,الحالة العامة,مستوى المخاطر,المقيّم,الملاحظات');
    } else {
      buffer.writeln('Assessment Code,Import File,HS Code,Commodity,Value,Currency,Origin,Supplier,Decree 43,COO,Inspection,Permits,Tech Certs,Sailing Status,Overall Status,Risk Level,Assessed By,Notes');
    }

    for (final r in reqs) {
      final decreeText = r.decree43Applicable
          ? (r.whiteListVerified ? (isAr ? 'مسجل ومعتمد' : 'Verified') : (r.decree43Justification ?? (isAr ? 'غير مسجل' : 'Not Registered')))
          : (isAr ? 'غير خاضع' : 'Not Applicable');
      final cooText = r.cooRequired ? '${r.cooType ?? "COO"}: ${r.cooStatus}' : (isAr ? 'غير مطلوب' : 'Not Required');
      final inspText = r.inspectionRequired ? '${r.inspectionBody ?? "Body"}: ${r.inspectionStatus}' : (isAr ? 'غير مطلوب' : 'Not Required');
      final permitText = r.importPermitRequired ? '${r.permitIssuingAuthority ?? "Authority"}: ${r.permitStatus}' : (isAr ? 'غير مطلوب' : 'Not Required');
      final techText = [
        if (r.msdsRequired) 'MSDS: ${r.msdsStatus}',
        if (r.halalCertRequired) 'Halal: ${r.halalCertStatus}',
        if (r.coaRequired) 'COA: ${r.coaStatus}',
      ].join('; ');

      buffer.writeln([
        '"${r.assessmentCode.replaceAll('"', '""')}"',
        '"${(r.importFileCode ?? '').replaceAll('"', '""')}"',
        '"${(r.hsCode ?? '').replaceAll('"', '""')}"',
        '"${(r.commodityDescription ?? '').replaceAll('"', '""')}"',
        r.shipmentValue.toStringAsFixed(2),
        r.currency,
        '"${(r.countryOfOrigin ?? '').replaceAll('"', '""')}"',
        '"${(r.supplierName ?? '').replaceAll('"', '""')}"',
        '"${decreeText.replaceAll('"', '""')}"',
        '"${cooText.replaceAll('"', '""')}"',
        '"${inspText.replaceAll('"', '""')}"',
        '"${permitText.replaceAll('"', '""')}"',
        '"${techText.replaceAll('"', '""')}"',
        '"${r.sailingStatus.replaceAll('"', '""')}"',
        '"${r.overallStatus.replaceAll('"', '""')}"',
        '"${r.riskLevel.replaceAll('"', '""')}"',
        '"${r.assessedBy.replaceAll('"', '""')}"',
        '"${(r.assessmentNotes ?? '').replaceAll('"', '""')}"',
      ].join(','));
    }

    final filename = buildRequirementsExportFileName(extension: 'csv', isAr: isAr);
    return FileSaveHelper.saveText(
      context: context,
      textContent: buffer.toString(),
      defaultFileName: filename,
      dialogTitle: isAr ? 'تصدير دراسات المتطلبات الرقابية بصيغة إكسيل' : 'Export Regulatory Requirements to Excel',
      allowedExtensions: ['csv', 'xlsx'],
    );
  }

  static Future<void> printOrSaveImportRequirementsListPdf(BuildContext context, List<ImportRequirementModel> reqs, {bool isAr = true}) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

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
                // Header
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
                            isAr ? 'نظام سرور للخدمات اللوجستية — سجل تقييمات المتطلبات والموافقات التنظيمية' : 'Sorour Logistics ERP — Regulatory Requirements & Pre-Shipment Compliance Registry',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            isAr ? 'تقرير شامل بالمتطلبات الرقابية، قرار ٤٣، الفحص المسبق، والتصريح بالإبحار' : 'Comprehensive regulatory compliance, Decree 43, inspection, and sailing clearance report',
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 8),
                          ),
                        ],
                      ),
                      pw.Text(
                        '${reqs.length} ${isAr ? "تقييم مسجل" : "Records"}',
                        style: pw.TextStyle(color: PdfColors.white, fontSize: 10, fontWeight: pw.FontWeight.bold),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 10),

                // Table
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
                  columnWidths: {
                    0: const pw.FlexColumnWidth(2.0),
                    1: const pw.FlexColumnWidth(2.2),
                    2: const pw.FlexColumnWidth(1.8),
                    3: const pw.FlexColumnWidth(2.0),
                    4: const pw.FlexColumnWidth(2.2),
                    5: const pw.FlexColumnWidth(2.2),
                    6: const pw.FlexColumnWidth(2.2),
                    7: const pw.FlexColumnWidth(1.8),
                    8: const pw.FlexColumnWidth(1.6),
                  },
                  children: [
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#3498DB')),
                      children: [
                        _pdfReqHeaderCell(isAr ? 'كود التقييم' : 'Assessment', isAr),
                        _pdfReqHeaderCell(isAr ? 'ملف الشحنة' : 'Import File', isAr),
                        _pdfReqHeaderCell(isAr ? 'بند التعريفة' : 'HS Code', isAr),
                        _pdfReqHeaderCell(isAr ? 'قرار ٤٣' : 'Decree 43', isAr),
                        _pdfReqHeaderCell(isAr ? 'شهادة المنشأ' : 'COO', isAr),
                        _pdfReqHeaderCell(isAr ? 'فحص ما قبل الشحن' : 'Inspection', isAr),
                        _pdfReqHeaderCell(isAr ? 'الموافقات' : 'Permits', isAr),
                        _pdfReqHeaderCell(isAr ? 'الإبحار' : 'Sailing', isAr),
                        _pdfReqHeaderCell(isAr ? 'الحالة' : 'Status', isAr),
                      ],
                    ),
                    ...reqs.map((r) {
                      final decreeText = r.decree43Applicable
                          ? (r.whiteListVerified ? (isAr ? 'معتمد' : 'Verified') : (isAr ? 'غير مسجل' : 'Not Reg'))
                          : (isAr ? 'معفى' : 'N/A');
                      return pw.TableRow(
                        children: [
                          _pdfReqDataCell(r.assessmentCode, isAr),
                          _pdfReqDataCell(r.importFileCode ?? '-', isAr),
                          _pdfReqDataCell(r.hsCode ?? '-', isAr),
                          _pdfReqDataCell(decreeText, isAr),
                          _pdfReqDataCell(r.cooRequired ? r.cooStatus : (isAr ? 'معفى' : 'N/A'), isAr),
                          _pdfReqDataCell(r.inspectionRequired ? r.inspectionStatus : (isAr ? 'معفى' : 'N/A'), isAr),
                          _pdfReqDataCell(r.importPermitRequired ? r.permitStatus : (isAr ? 'معفى' : 'N/A'), isAr),
                          _pdfReqDataCell(r.sailingStatus, isAr),
                          _pdfReqDataCell(r.overallStatus, isAr),
                        ],
                      );
                    }),
                  ],
                ),
                pw.SizedBox(height: 12),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text(
                      isAr ? 'وثيقة تنظيمية رسمية — معتمدة من إدارة الالتزام الجمركي والاستيراد' : 'Official regulatory document — Approved by Customs & Import Compliance Dept',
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
    final filename = buildRequirementsRegistryPdfFileName(isAr: isAr);
    if (!context.mounted) return;
    await FileSaveHelper.saveBytes(
      context: context,
      bytes: bytes,
      defaultFileName: filename,
      dialogTitle: isAr ? 'تصدير سجل المتطلبات بصيغة بي دي إف' : 'Export Requirements as PDF',
      allowedExtensions: ['pdf'],
    );
  }

  static Future<void> printOrSaveImportRequirementSlipPdf(BuildContext context, ImportRequirementModel req, {bool isAr = true}) async {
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
                            isAr ? 'Sorour Logistics ERP — إشعار استيفاء المتطلبات التنظيمية وما قبل الشحن' : 'Sorour Logistics ERP — Pre-Shipment Regulatory Compliance Slip',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            isAr ? 'وثيقة رسمية توثق مطابقة المحاور الرقابية الخمسة والتصريح بالإبحار' : 'Official compliance slip verifying 5 regulatory pillars and sailing readiness',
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
                          req.assessmentCode,
                          style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 10),
                        ),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 12),

                // Shipment Dossier Metadata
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
                          pw.Expanded(child: pw.Text('${isAr ? "ملف الشحنة" : "Import File"}: ${req.importFileCode ?? "-"}', style: const pw.TextStyle(fontSize: 9.5))),
                          pw.Expanded(child: pw.Text('${isAr ? "رقم القيد المسبق" : "ACID No"}: ${req.acidNumber ?? (isAr ? "لم يصدر بعد" : "Not Issued")}', style: const pw.TextStyle(fontSize: 9.5))),
                        ],
                      ),
                      pw.SizedBox(height: 6),
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('${isAr ? "بند التعريفة الجمركية" : "HS Code"}: ${req.hsCode ?? "-"}', style: const pw.TextStyle(fontSize: 9.5))),
                          pw.Expanded(child: pw.Text('${isAr ? "القيمة المصرحة" : "Value"}: ${req.shipmentValue.toStringAsFixed(2)} ${req.currency}', style: const pw.TextStyle(fontSize: 9.5))),
                        ],
                      ),
                      pw.SizedBox(height: 6),
                      pw.Row(
                        children: [
                          pw.Expanded(child: pw.Text('${isAr ? "المورد الخارجي" : "Supplier"}: ${req.supplierName ?? "-"}', style: const pw.TextStyle(fontSize: 9.5))),
                          pw.Expanded(child: pw.Text('${isAr ? "بلد المنشأ والتصدير" : "Origin"}: ${req.countryOfOrigin ?? "-"}', style: const pw.TextStyle(fontSize: 9.5))),
                        ],
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 12),

                // 5 Pillars Checklist Table
                pw.Text(
                  isAr ? 'مصفوفة استيفاء ومطابقة المحاور الرقابية الخمسة:' : '5 Regulatory Pillars Compliance Matrix:',
                  style: pw.TextStyle(fontSize: 11, fontWeight: pw.FontWeight.bold),
                ),
                pw.SizedBox(height: 6),
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
                  columnWidths: {
                    0: const pw.FlexColumnWidth(2.5),
                    1: const pw.FlexColumnWidth(2.5),
                    2: const pw.FlexColumnWidth(2.0),
                    3: const pw.FlexColumnWidth(3.0),
                  },
                  children: [
                    pw.TableRow(
                      decoration: pw.BoxDecoration(color: PdfColor.fromHex('#27AE60')),
                      children: [
                        _pdfReqHeaderCell(isAr ? 'المحور الرقابي' : 'Regulatory Pillar', isAr),
                        _pdfReqHeaderCell(isAr ? 'الاشتراط / الجهة' : 'Requirement / Authority', isAr),
                        _pdfReqHeaderCell(isAr ? 'حالة الاستيفاء' : 'Compliance Status', isAr),
                        _pdfReqHeaderCell(isAr ? 'البيان / المستند المرجعي' : 'Reference / Notes', isAr),
                      ],
                    ),
                    // Pillar 1: Decree 43
                    pw.TableRow(
                      children: [
                        _pdfReqDataCell(isAr ? '١. قرار ٤٣ تسجيل المصانع' : '1. Decree 43 Whitelist', isAr),
                        _pdfReqDataCell(req.decree43Applicable ? (isAr ? 'خاضع لقرار ٤٣' : 'Decree 43 Applicable') : (isAr ? 'معفى / غير خاضع' : 'Exempted'), isAr),
                        _pdfReqDataCell(req.decree43Applicable ? (req.whiteListVerified ? (isAr ? 'مسجل ومعتمد' : 'Verified') : (isAr ? 'قيد المتابعة / مستثنى' : 'Pending / Justified')) : (isAr ? 'معفى' : 'N/A'), isAr),
                        _pdfReqDataCell(req.factoryRegistrationNo ?? req.decree43Justification ?? '-', isAr),
                      ],
                    ),
                    // Pillar 2: COO
                    pw.TableRow(
                      children: [
                        _pdfReqDataCell(isAr ? '٢. شهادة المنشأ والاتفاقيات' : '2. Certificate of Origin', isAr),
                        _pdfReqDataCell(req.cooRequired ? (req.cooType ?? "COO") : (isAr ? 'غير مطلوبة' : 'Not Required'), isAr),
                        _pdfReqDataCell(req.cooRequired ? req.cooStatus : (isAr ? 'معفى' : 'N/A'), isAr),
                        _pdfReqDataCell(req.cooNotes ?? '-', isAr),
                      ],
                    ),
                    // Pillar 3: Inspection
                    pw.TableRow(
                      children: [
                        _pdfReqDataCell(isAr ? '٣. فحص ما قبل الشحن' : '3. Pre-Shipment Inspection', isAr),
                        _pdfReqDataCell(req.inspectionRequired ? (req.inspectionBody ?? "SGS") : (isAr ? 'غير مطلوب' : 'Not Required'), isAr),
                        _pdfReqDataCell(req.inspectionRequired ? req.inspectionStatus : (isAr ? 'معفى' : 'N/A'), isAr),
                        _pdfReqDataCell(req.inspectionReportNo ?? req.inspectionNotes ?? '-', isAr),
                      ],
                    ),
                    // Pillar 4: Permits
                    pw.TableRow(
                      children: [
                        _pdfReqDataCell(isAr ? '٤. الموافقات والتصاريح' : '4. Regulatory Permits', isAr),
                        _pdfReqDataCell(req.importPermitRequired ? (req.permitIssuingAuthority ?? "Authority") : (isAr ? 'غير مطلوب' : 'Not Required'), isAr),
                        _pdfReqDataCell(req.importPermitRequired ? req.permitStatus : (isAr ? 'معفى' : 'N/A'), isAr),
                        _pdfReqDataCell(req.permitNumber ?? req.permitNotes ?? '-', isAr),
                      ],
                    ),
                    // Pillar 5: Tech Certs & Sailing
                    pw.TableRow(
                      children: [
                        _pdfReqDataCell(isAr ? '٥. الشهادات الفنية والإبحار' : '5. Tech Certs & Sailing', isAr),
                        _pdfReqDataCell('${isAr ? "الإبحار" : "Sailing"}: ${req.sailingStatus}', isAr),
                        _pdfReqDataCell(req.overallStatus, isAr),
                        _pdfReqDataCell('${isAr ? "تقييم المخاطر" : "Risk"}: ${req.riskLevel}', isAr),
                      ],
                    ),
                  ],
                ),
                pw.SizedBox(height: 12),

                // Notes & Assessment Sign-off
                if (req.assessmentNotes != null && req.assessmentNotes!.isNotEmpty) ...[
                  pw.Text(isAr ? 'ملاحظات وتوصيات التقييم:' : 'Assessment Notes & Recommendations:', style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold)),
                  pw.SizedBox(height: 4),
                  pw.Container(
                    width: double.infinity,
                    padding: const pw.EdgeInsets.all(8),
                    decoration: pw.BoxDecoration(
                      color: PdfColors.grey100,
                      border: pw.Border.all(color: PdfColors.grey300),
                      borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                    ),
                    child: pw.Text(req.assessmentNotes!, style: const pw.TextStyle(fontSize: 8.5)),
                  ),
                  pw.SizedBox(height: 10),
                ],

                pw.Spacer(),
                pw.Divider(color: PdfColors.grey300),
                pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text('${isAr ? "المقيّم المسؤول" : "Assessed By"}: ${req.assessedBy}', style: pw.TextStyle(fontSize: 8.5, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#0F386A'))),
                    pw.Text('${isAr ? "تاريخ التقييم" : "Date"}: ${formatDateSafe(req.createdAt)}', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                    pw.Text(isAr ? 'سرور للخدمات اللوجستية — نظام الالتزام الاستيرادي' : 'Sorour Logistics ERP System', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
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
      name: buildRequirementSlipPdfFileName(req, isAr: isAr),
    );
  }

  static String generateImportRequirementWhatsAppText(ImportRequirementModel req, {bool isAr = true}) {
    if (isAr) {
      return '''
*نظام إدارة الاستيراد واللوجستيات — إشعار دراسة المتطلبات الرقابية*
📋 *كود التقييم:* ${req.assessmentCode}
📁 *ملف الشحنة:* ${req.importFileCode ?? "-"}
🔢 *بند التعريفة:* ${req.hsCode ?? "-"} (${req.commodityDescription ?? "-"})
💰 *القيمة:* ${req.shipmentValue.toStringAsFixed(2)} ${req.currency}
🚢 *حالة الإبحار:* ${req.sailingStatus}
🛡️ *مستوى المخاطر:* ${req.riskLevel}
📊 *الحالة العامة:* ${req.overallStatus}
_تم الإنشاء عبر نظام سرور للخدمات اللوجستية_
'''.trim();
    } else {
      return '''
*Sorour Logistics ERP — Pre-Shipment Regulatory Compliance Summary*
📋 *Assessment Code:* ${req.assessmentCode}
📁 *Import File:* ${req.importFileCode ?? "-"}
🔢 *HS Code:* ${req.hsCode ?? "-"} (${req.commodityDescription ?? "-"})
💰 *Value:* ${req.shipmentValue.toStringAsFixed(2)} ${req.currency}
🚢 *Sailing Status:* ${req.sailingStatus}
🛡️ *Risk Level:* ${req.riskLevel}
📊 *Overall Status:* ${req.overallStatus}
_Generated via Sorour Logistics ERP_
'''.trim();
    }
  }

  static String generateImportRequirementEmailSubject(ImportRequirementModel req, {bool isAr = true}) {
    return isAr
        ? 'دراسة المتطلبات الرقابية للشحنة [${req.assessmentCode}] — ${req.importFileCode ?? ""}'
        : 'Regulatory Compliance Assessment [${req.assessmentCode}] — ${req.importFileCode ?? ""}';
  }

  static String generateImportRequirementEmailBody(ImportRequirementModel req, {bool isAr = true}) {
    return generateImportRequirementWhatsAppText(req, isAr: isAr);
  }

}
