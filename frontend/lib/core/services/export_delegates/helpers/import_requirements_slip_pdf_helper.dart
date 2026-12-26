import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/import_requirements/models/import_requirement_model.dart';

import 'export_delegate_helpers.dart';

class ImportRequirementsSlipPdfHelper {
  static String _fmtDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static Future<void> printOrSaveImportRequirementSlipPdf(
    BuildContext context,
    ImportRequirementModel req, {
    required String fileName,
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
        build: (pw.Context ctx) => pw.Directionality(
          textDirection: isAr ? pw.TextDirection.rtl : pw.TextDirection.ltr,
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
                        pw.Text(
                          isAr ? 'إشعار استيفاء المتطلبات التنظيمية وما قبل الشحن' : 'Pre-Shipment Regulatory Compliance Slip',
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
              pw.Container(
                padding: const pw.EdgeInsets.all(10),
                decoration: pw.BoxDecoration(
                  border: pw.Border.all(color: PdfColors.grey300),
                  borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                ),
                child: pw.Column(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    pw.Row(children: [
                      pw.Expanded(child: pw.Text('${isAr ? "ملف الشحنة" : "Import File"}: ${req.importFileCode ?? "—"}', style: const pw.TextStyle(fontSize: 9.5))),
                      pw.Expanded(child: pw.Text('${isAr ? "رقم القيد المسبق" : "ACID No"}: ${req.acidNumber ?? (isAr ? "لم يصدر بعد" : "Not Issued")}', style: const pw.TextStyle(fontSize: 9.5))),
                    ]),
                    pw.SizedBox(height: 6),
                    pw.Row(children: [
                      pw.Expanded(child: pw.Text('${isAr ? "بند التعريفة الجمركية" : "HS Code"}: ${req.hsCode ?? "—"}', style: const pw.TextStyle(fontSize: 9.5))),
                      pw.Expanded(child: pw.Text('${isAr ? "القيمة المصرحة" : "Value"}: ${req.shipmentValue.toStringAsFixed(2)} ${req.currency}', style: const pw.TextStyle(fontSize: 9.5))),
                    ]),
                    pw.SizedBox(height: 6),
                    pw.Row(children: [
                      pw.Expanded(child: pw.Text('${isAr ? "المورد الخارجي" : "Supplier"}: ${req.supplierName ?? "—"}', style: const pw.TextStyle(fontSize: 9.5))),
                      pw.Expanded(child: pw.Text('${isAr ? "بلد المنشأ والتصدير" : "Origin"}: ${req.countryOfOrigin ?? "—"}', style: const pw.TextStyle(fontSize: 9.5))),
                    ]),
                  ],
                ),
              ),
              pw.SizedBox(height: 12),
              pw.Text(
                isAr ? 'مصفوفة استيفاء ومطابقة المحاور الرقابية الخمسة:' : '5 Regulatory Pillars Compliance Matrix:',
                style: pw.TextStyle(fontSize: 11, fontWeight: pw.FontWeight.bold),
              ),
              pw.SizedBox(height: 6),
              pw.Table(
                border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
                columnWidths: const {
                  0: pw.FlexColumnWidth(2.5),
                  1: pw.FlexColumnWidth(2.5),
                  2: pw.FlexColumnWidth(2.0),
                  3: pw.FlexColumnWidth(3.0),
                },
                children: [
                  pw.TableRow(
                    decoration: pw.BoxDecoration(color: PdfColor.fromHex('#27AE60')),
                    children: [
                      ExportDelegateHelpers.pdfHeaderCell(isAr ? 'المحور الرقابي' : 'Regulatory Pillar', isAr),
                      ExportDelegateHelpers.pdfHeaderCell(isAr ? 'الاشتراط / الجهة' : 'Requirement / Authority', isAr),
                      ExportDelegateHelpers.pdfHeaderCell(isAr ? 'حالة الاستيفاء' : 'Compliance Status', isAr),
                      ExportDelegateHelpers.pdfHeaderCell(isAr ? 'البيان / المستند المرجعي' : 'Reference / Notes', isAr),
                    ],
                  ),
                  _pillarRow(
                    isAr,
                    isAr ? '١. قرار ٤٣ تسجيل المصانع' : '1. Decree 43 Whitelist',
                    req.decree43Applicable ? (isAr ? 'خاضع لقرار ٤٣' : 'Decree 43 Applicable') : (isAr ? 'معفى' : 'Exempted'),
                    req.decree43Applicable ? (req.whiteListVerified ? (isAr ? 'مسجل ومعتمد' : 'Verified') : (isAr ? 'قيد المتابعة' : 'Pending')) : (isAr ? 'معفى' : 'N/A'),
                    req.factoryRegistrationNo ?? req.decree43Justification ?? '—',
                  ),
                  _pillarRow(
                    isAr,
                    isAr ? '٢. شهادة المنشأ والاتفاقيات' : '2. Certificate of Origin',
                    req.cooRequired ? (req.cooType ?? 'COO') : (isAr ? 'غير مطلوبة' : 'Not Required'),
                    req.cooRequired ? req.cooStatus : (isAr ? 'معفى' : 'N/A'),
                    req.cooNotes ?? '—',
                  ),
                  _pillarRow(
                    isAr,
                    isAr ? '٣. فحص ما قبل الشحن' : '3. Pre-Shipment Inspection',
                    req.inspectionRequired ? (req.inspectionBody ?? '—') : (isAr ? 'غير مطلوب' : 'Not Required'),
                    req.inspectionRequired ? req.inspectionStatus : (isAr ? 'معفى' : 'N/A'),
                    req.inspectionReportNo ?? req.inspectionNotes ?? '—',
                  ),
                  _pillarRow(
                    isAr,
                    isAr ? '٤. الموافقات والتصاريح' : '4. Regulatory Permits',
                    req.importPermitRequired ? (req.permitIssuingAuthority ?? '—') : (isAr ? 'غير مطلوب' : 'Not Required'),
                    req.importPermitRequired ? req.permitStatus : (isAr ? 'معفى' : 'N/A'),
                    req.permitNumber ?? req.permitNotes ?? '—',
                  ),
                  _pillarRow(
                    isAr,
                    isAr ? '٥. الشهادات الفنية والإبحار' : '5. Tech Certs & Sailing',
                    '${isAr ? "الإبحار" : "Sailing"}: ${req.sailingStatus}',
                    req.overallStatus,
                    '${isAr ? "تقييم المخاطر" : "Risk"}: ${req.riskLevel}',
                  ),
                ],
              ),
              pw.SizedBox(height: 12),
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
                  pw.Text('${isAr ? "تاريخ التقييم" : "Date"}: ${_fmtDate(req.createdAt)}', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                  pw.Text('Sorour Logistics ERP', style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600)),
                ],
              ),
            ],
          ),
        ),
      ),
    );

    await Printing.layoutPdf(onLayout: (PdfPageFormat format) async => pdf.save(), name: fileName);
  }

  static pw.TableRow _pillarRow(bool isAr, String a, String b, String c, String d) =>
      pw.TableRow(children: [
        ExportDelegateHelpers.pdfDataCell(a, isAr),
        ExportDelegateHelpers.pdfDataCell(b, isAr),
        ExportDelegateHelpers.pdfDataCell(c, isAr),
        ExportDelegateHelpers.pdfDataCell(d, isAr),
      ]);
}
