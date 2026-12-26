import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/audit_logs/models/audit_log_model.dart';

class AuditLogPdfHelper {
  static String _fmtDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static PdfColor _actionColor(String action) {
    switch (action.toUpperCase()) {
      case 'CREATE':
        return PdfColor.fromHex('#27AE60');
      case 'UPDATE':
        return PdfColor.fromHex('#3498DB');
      case 'DELETE':
        return PdfColor.fromHex('#C0392B');
      case 'RESTORE':
        return PdfColor.fromHex('#E67E22');
      default:
        return PdfColor.fromHex('#0F386A');
    }
  }

  static Future<void> printOrSaveAuditLogPdf(AuditLogModel log, {required String fileName}) async {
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
                padding: const pw.EdgeInsets.all(14),
                decoration: pw.BoxDecoration(
                  color: PdfColor.fromHex('#0F386A'),
                  borderRadius: const pw.BorderRadius.all(pw.Radius.circular(8)),
                ),
                child: pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Column(
                      crossAxisAlignment: pw.CrossAxisAlignment.start,
                      children: [
                        pw.Text('Sorour Logistics ERP', style: pw.TextStyle(color: PdfColors.white, fontSize: 16, fontWeight: pw.FontWeight.bold)),
                        pw.SizedBox(height: 4),
                        pw.Text('إشعار وبيان حركة تدقيق نظام', style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 11)),
                      ],
                    ),
                    pw.Container(
                      padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                      decoration: pw.BoxDecoration(
                        color: _actionColor(log.action),
                        borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                      ),
                      child: pw.Text(log.action.toUpperCase(), style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 11)),
                    ),
                  ],
                ),
              ),
              pw.SizedBox(height: 18),
              pw.Container(
                padding: const pw.EdgeInsets.all(14),
                decoration: pw.BoxDecoration(
                  border: pw.Border.all(color: PdfColors.grey300),
                  borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                ),
                child: pw.Column(children: [
                  _detailRow('معرف الحركة:', '#${log.logId}'),
                  pw.Divider(color: PdfColors.grey200),
                  _detailRow('الكيان المتأثر:', '${log.entityType} - ${log.entityCode ?? log.entityId}'),
                  pw.Divider(color: PdfColors.grey200),
                  pw.Row(
                    mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                    children: [
                      pw.Text('نوع الإجراء:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10)),
                      pw.Text(log.action.toUpperCase(), style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold, color: _actionColor(log.action))),
                    ],
                  ),
                  pw.Divider(color: PdfColors.grey200),
                  _detailRow('المستخدم المنفذ:', log.performedBy),
                  pw.Divider(color: PdfColors.grey200),
                  _detailRow('التاريخ والتوقيت:', log.performedAt.toLocal().toString().split('.').first),
                ]),
              ),
              pw.SizedBox(height: 16),
              pw.Container(
                width: double.infinity,
                padding: const pw.EdgeInsets.all(14),
                decoration: const pw.BoxDecoration(color: PdfColors.grey100, borderRadius: pw.BorderRadius.all(pw.Radius.circular(6))),
                child: pw.Column(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    pw.Text('ملخص وبيان التغيير:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 11)),
                    pw.SizedBox(height: 6),
                    pw.Text(log.changesSummary ?? 'تم تنفيذ حركة تعديل بالنظام', style: const pw.TextStyle(fontSize: 10)),
                  ],
                ),
              ),
              if (log.oldValues != null || log.newValues != null) ...[
                pw.SizedBox(height: 16),
                pw.Row(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    if (log.oldValues != null)
                      pw.Expanded(child: _diffCard('القيم السابقة:', log.oldValues!, PdfColors.red50, PdfColors.red200, PdfColors.red800, PdfColors.red900)),
                    if (log.oldValues != null && log.newValues != null) pw.SizedBox(width: 10),
                    if (log.newValues != null)
                      pw.Expanded(child: _diffCard('القيم الجديدة:', log.newValues!, PdfColors.green50, PdfColors.green200, PdfColors.green800, PdfColors.green900)),
                  ],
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

  static Future<void> printOrSaveAuditLogsListPdf(
    List<AuditLogModel> logs, {
    required String title,
    required String fileName,
  }) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    pdf.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4.landscape,
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        build: (pw.Context context) => [
          pw.Directionality(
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
                          pw.Text('Sorour Logistics ERP', style: pw.TextStyle(color: PdfColors.white, fontSize: 16, fontWeight: pw.FontWeight.bold)),
                          pw.SizedBox(height: 4),
                          pw.Text(title, style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 11)),
                        ],
                      ),
                      pw.Text('إجمالي الحركات: ${logs.length}', style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 12)),
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),
                pw.TableHelper.fromTextArray(
                  headers: const ['#', 'النوع', 'الكيان', 'كود الكيان', 'ملخص التغيير', 'المستخدم', 'التاريخ والوقت'],
                  data: logs.take(100).map((l) => [
                        '#${l.logId}',
                        l.action.toUpperCase(),
                        l.entityType,
                        l.entityCode ?? l.entityId.toString(),
                        l.changesSummary ?? 'تعديل',
                        l.performedBy,
                        l.performedAt.toLocal().toString().split('.').first,
                      ]).toList(),
                  headerStyle: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9, color: PdfColors.white),
                  headerDecoration: pw.BoxDecoration(color: PdfColor.fromHex('#0F386A')),
                  cellAlignment: pw.Alignment.centerLeft,
                  cellStyle: const pw.TextStyle(fontSize: 8),
                  cellPadding: const pw.EdgeInsets.symmetric(vertical: 4, horizontal: 6),
                ),
                pw.SizedBox(height: 14),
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
        ],
      ),
    );

    await Printing.layoutPdf(onLayout: (format) async => pdf.save(), name: fileName);
  }

  static pw.Widget _detailRow(String label, String value) => pw.Row(
        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
        children: [
          pw.Text(label, style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10)),
          pw.Text(value, style: const pw.TextStyle(fontSize: 10)),
        ],
      );

  static pw.Widget _diffCard(String title, String content, PdfColor bg, PdfColor border, PdfColor titleColor, PdfColor bodyColor) =>
      pw.Container(
        padding: const pw.EdgeInsets.all(10),
        decoration: pw.BoxDecoration(color: bg, border: pw.Border.all(color: border), borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4))),
        child: pw.Column(
          crossAxisAlignment: pw.CrossAxisAlignment.start,
          children: [
            pw.Text(title, style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9, color: titleColor)),
            pw.SizedBox(height: 4),
            pw.Text(content, style: pw.TextStyle(fontSize: 8, color: bodyColor)),
          ],
        ),
      );
}
