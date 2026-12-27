import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/smart_tasks/models/smart_task_model.dart';

class SmartTaskPdfHelper {
  static String _fmtDate(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static PdfColor _priorityColor(String priority) {
    switch (priority.toLowerCase()) {
      case 'critical':
      case 'high':
        return PdfColor.fromHex('#C0392B');
      case 'medium':
        return PdfColor.fromHex('#E67E22');
      default:
        return PdfColor.fromHex('#27AE60');
    }
  }

  static PdfColor _statusColor(String status) {
    switch (status.toLowerCase()) {
      case 'completed':
        return PdfColor.fromHex('#27AE60');
      case 'in progress':
        return PdfColor.fromHex('#3498DB');
      default:
        return PdfColor.fromHex('#7F8C8D');
    }
  }

  static Future<void> printOrSaveSmartTaskPdf(SmartTaskModel task, {required String fileName}) async {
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
                        pw.Text('بطاقة مهمة تشغيلية ومحرك تذكيرات', style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold)),
                        pw.Text('وثيقة رسمية ببيانات المهمة والمتابعة اللوجستية', style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9)),
                      ],
                    ),
                    pw.Row(children: [
                      _badge(task.priority, _priorityColor(task.priority)),
                      pw.SizedBox(width: 6),
                      _badge(task.status, _statusColor(task.status)),
                    ]),
                  ],
                ),
              ),
              pw.SizedBox(height: 14),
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
                        pw.Text('كود المهمة: ${task.taskCode}', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 12, color: PdfColor.fromHex('#3498DB'))),
                        pw.Text('نوع المهمة: ${task.taskType}', style: const pw.TextStyle(fontSize: 10, color: PdfColors.grey700)),
                      ],
                    ),
                    pw.SizedBox(height: 8),
                    pw.Text('عنوان المهمة: ${task.title}', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 13, color: PdfColor.fromHex('#0F386A'))),
                    if (task.description != null && task.description!.isNotEmpty) ...[
                      pw.SizedBox(height: 6),
                      pw.Text('الوصف والمتطلبات: ${task.description}', style: const pw.TextStyle(fontSize: 10, color: PdfColors.grey800)),
                    ],
                  ],
                ),
              ),
              pw.SizedBox(height: 14),
              pw.Table(
                border: pw.TableBorder.all(color: PdfColors.grey300),
                children: [
                  pw.TableRow(
                    decoration: const pw.BoxDecoration(color: PdfColors.grey200),
                    children: [_tCell('البند التشغيلي', bold: true), _tCell('البيان والقيمة', bold: true)],
                  ),
                  _row('الشحنة المرتبطة', task.importFileCode ?? 'مهمة عامة غير مرتبطة بملف استيراد', boldValue: task.importFileCode != null),
                  _row('المرحلة التشغيلية', task.phaseName ?? '—'),
                  _row('نوع محرك التذكير', task.reminderType),
                  _row('تاريخ الاستحقاق', _fmtDate(task.dueDate)),
                  _row('تاريخ التنبيه', _fmtDate(task.reminderDate)),
                  _row('المستخدم المكلف', task.assignedUser, boldValue: true),
                  if (task.notes != null && task.notes!.isNotEmpty) _row('ملاحظات تشغيلية إضافية', task.notes!),
                ],
              ),
              pw.SizedBox(height: 14),
              pw.Container(
                padding: const pw.EdgeInsets.all(8),
                decoration: pw.BoxDecoration(
                  color: PdfColors.grey50,
                  borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                  border: pw.Border.all(color: PdfColors.grey200),
                ),
                child: pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text('تاريخ الإنشاء: ${_fmtDate(task.createdAt)}', style: const pw.TextStyle(color: PdfColors.grey700, fontSize: 8)),
                    pw.Text('أنشئت بواسطة: ${task.createdBy}', style: const pw.TextStyle(color: PdfColors.grey700, fontSize: 8)),
                  ],
                ),
              ),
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

  static Future<void> printOrSaveSmartTasksListPdf(
    List<SmartTaskModel> tasks, {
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
                      pw.Text('إجمالي المهام: ${tasks.length}', style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 12)),
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),
                pw.TableHelper.fromTextArray(
                  headers: const ['كود المهمة', 'النوع', 'عنوان المهمة', 'الشحنة', 'الأولوية', 'محرك التذكير', 'الاستحقاق', 'الحالة', 'المسؤول'],
                  data: tasks.take(150).map((t) => [
                        t.taskCode,
                        t.taskType == 'System Generated' ? 'آلية' : 'يدوية',
                        t.title,
                        t.importFileCode ?? 'عام',
                        t.priority,
                        t.reminderType,
                        _fmtDate(t.dueDate),
                        t.status,
                        t.assignedUser,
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
                    pw.Text('تم استخراج هذا التقرير من نظام Sorour Logistics ERP', style: const pw.TextStyle(color: PdfColors.grey600, fontSize: 8)),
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

  static pw.Widget _badge(String text, PdfColor color) => pw.Container(
        padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        decoration: pw.BoxDecoration(color: color, borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4))),
        child: pw.Text(text, style: pw.TextStyle(color: PdfColors.white, fontSize: 9, fontWeight: pw.FontWeight.bold)),
      );

  static pw.Widget _tCell(String text, {bool bold = false}) => pw.Padding(
        padding: const pw.EdgeInsets.all(6),
        child: pw.Text(text, style: pw.TextStyle(fontWeight: bold ? pw.FontWeight.bold : pw.FontWeight.normal, fontSize: 9)),
      );

  static pw.TableRow _row(String k, String v, {bool boldValue = false}) =>
      pw.TableRow(children: [_tCell(k), _tCell(v, bold: boldValue)]);
}
