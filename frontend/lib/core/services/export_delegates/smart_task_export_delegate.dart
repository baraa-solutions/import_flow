import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';


import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/smart_tasks/models/smart_task_model.dart';

class SmartTaskExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static String buildSmartTasksExportFileName({
    String extension = 'csv',
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic ? 'المهام_الذكية' : 'SmartTasks',
      extension: extension,
    );
  }

  static String buildSmartTaskPdfFileName(
    SmartTaskModel task, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: task.taskCode,
      docType: resolver.isArabic ? 'بطاقة_مهمة' : 'SmartTask',
      extension: 'pdf',
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 9. SMART TASKS & PRIORITY REMINDERS (المهام الذكية ومحرك التذكيرات)
  // ═══════════════════════════════════════════════════════════════════════════

  static Future<void> printOrSaveSmartTaskPdf(SmartTaskModel task) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    PdfColor priorityColor;
    switch (task.priority.toLowerCase()) {
      case 'critical':
      case 'high':
        priorityColor = PdfColor.fromHex('#C0392B');
        break;
      case 'medium':
        priorityColor = PdfColor.fromHex('#E67E22');
        break;
      default:
        priorityColor = PdfColor.fromHex('#27AE60');
    }

    PdfColor statusColor;
    switch (task.status.toLowerCase()) {
      case 'completed':
        statusColor = PdfColor.fromHex('#27AE60');
        break;
      case 'in progress':
        statusColor = PdfColor.fromHex('#3498DB');
        break;
      default:
        statusColor = PdfColor.fromHex('#7F8C8D');
    }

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
                            'Sorour Logistics ERP — بطاقة مهمة تشغيلية ومحرك تذكيرات',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.Text(
                            'وثيقة رسمية ببيانات المهمة والمتابعة اللوجستية',
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 9),
                          ),
                        ],
                      ),
                      pw.Row(
                        children: [
                          pw.Container(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                            decoration: pw.BoxDecoration(
                              color: priorityColor,
                              borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                            ),
                            child: pw.Text(
                              task.priority,
                              style: pw.TextStyle(color: PdfColors.white, fontSize: 9, fontWeight: pw.FontWeight.bold),
                            ),
                          ),
                          pw.SizedBox(width: 6),
                          pw.Container(
                            padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                            decoration: pw.BoxDecoration(
                              color: statusColor,
                              borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                            ),
                            child: pw.Text(
                              task.status,
                              style: pw.TextStyle(color: PdfColors.white, fontSize: 9, fontWeight: pw.FontWeight.bold),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 14),

                // Main Info Box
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

                // Details Grid Table
                pw.Table(
                  border: pw.TableBorder.all(color: PdfColors.grey300),
                  children: [
                    pw.TableRow(
                      decoration: const pw.BoxDecoration(color: PdfColors.grey200),
                      children: [
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text('البند التشغيلي', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9))),
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text('البيان والقيمة', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9))),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text('الشحنة / ملف الاستيراد المرتبط', style: const pw.TextStyle(fontSize: 9))),
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text(task.importFileCode ?? 'مهمة عامة غير مرتبطة بملف استيراد', style: pw.TextStyle(fontSize: 9, fontWeight: task.importFileCode != null ? pw.FontWeight.bold : pw.FontWeight.normal))),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text('المرحلة التشغيلية', style: const pw.TextStyle(fontSize: 9))),
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text(task.phaseName ?? '-', style: const pw.TextStyle(fontSize: 9))),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text('نوع محرك التذكير', style: const pw.TextStyle(fontSize: 9))),
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text(task.reminderType, style: const pw.TextStyle(fontSize: 9))),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text('تاريخ الاستحقاق والإنجاز', style: const pw.TextStyle(fontSize: 9))),
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text(formatDateSafe(task.dueDate), style: const pw.TextStyle(fontSize: 9))),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text('تاريخ إطلاق التنبيه والتذكير', style: const pw.TextStyle(fontSize: 9))),
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text(formatDateSafe(task.reminderDate), style: const pw.TextStyle(fontSize: 9))),
                      ],
                    ),
                    pw.TableRow(
                      children: [
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text('المستخدم المكلف بالمتابعة', style: const pw.TextStyle(fontSize: 9))),
                        pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text(task.assignedUser, style: pw.TextStyle(fontSize: 9, fontWeight: pw.FontWeight.bold))),
                      ],
                    ),
                    if (task.notes != null && task.notes!.isNotEmpty)
                      pw.TableRow(
                        children: [
                          pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text('ملاحظات تشغيلية إضافية', style: const pw.TextStyle(fontSize: 9))),
                          pw.Padding(padding: const pw.EdgeInsets.all(6), child: pw.Text(task.notes!, style: const pw.TextStyle(fontSize: 9))),
                        ],
                      ),
                  ],
                ),
                pw.SizedBox(height: 14),

                // Audit metadata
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
                      pw.Text('تاريخ الإنشاء: ${formatDateSafe(task.createdAt)}', style: const pw.TextStyle(color: PdfColors.grey700, fontSize: 8)),
                      pw.Text('أنشئت بواسطة: ${task.createdBy}', style: const pw.TextStyle(color: PdfColors.grey700, fontSize: 8)),
                    ],
                  ),
                ),
                pw.Spacer(),

                // Footer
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
      name: buildSmartTaskPdfFileName(task),
    );
  }

  static Future<void> printOrSaveSmartTasksListPdf(
    List<SmartTaskModel> tasks, {
    String title = 'تقرير قائمة المهام الذكية والتذكيرات التشغيلية',
  }) async {
    final pdf = pw.Document();
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBold = await PdfGoogleFonts.cairoBold();

    pdf.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4.landscape,
        theme: pw.ThemeData.withFont(base: arabicFont, bold: arabicBold),
        build: (pw.Context context) {
          return [
            pw.Directionality(
              textDirection: pw.TextDirection.rtl,
              child: pw.Column(
                crossAxisAlignment: pw.CrossAxisAlignment.start,
                children: [
                  // Header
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

                  // Table
                  pw.TableHelper.fromTextArray(
                    headers: ['كود المهمة', 'النوع', 'عنوان المهمة', 'الشحنة', 'الأولوية', 'محرك التذكير', 'الاستحقاق', 'الحالة', 'المسؤول'],
                    data: tasks.take(150).map((t) {
                      return [
                        t.taskCode,
                        t.taskType == 'System Generated' ? 'آلية' : 'يدوية',
                        t.title,
                        t.importFileCode ?? 'عام',
                        t.priority,
                        t.reminderType,
                        formatDateSafe(t.dueDate),
                        t.status,
                        t.assignedUser,
                      ];
                    }).toList(),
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
                      pw.Text('تاريخ الطباعة: ${formatDateSafe(DateTime.now())}', style: const pw.TextStyle(color: PdfColors.grey600, fontSize: 8)),
                    ],
                  ),
                ],
              ),
            ),
          ];
        },
      ),
    );

    await Printing.layoutPdf(
      onLayout: (format) async => pdf.save(),
      name: buildSmartTasksExportFileName(extension: 'pdf'),
    );
  }

  static Future<String?> exportSmartTasksToExcel(
    BuildContext context,
    List<SmartTaskModel> tasks, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final buffer = StringBuffer();
    // UTF-8 BOM for Arabic support in Excel
    buffer.write('\uFEFF');

    // CSV Headers
    buffer.writeln(
      'كود المهمة,نوع المهمة,عنوان المهمة,الوصف,الشحنة المرتبطة,المرحلة,الأولوية,نوع التذكير,تاريخ الاستحقاق,تاريخ التنبيه,الحالة,المستخدم المسؤول,ملاحظات,تاريخ الإنشاء,منشئ المهمة',
    );

    for (final t in tasks) {
      final code = '"${t.taskCode.replaceAll('"', '""')}"';
      final type = '"${t.taskType.replaceAll('"', '""')}"';
      final title = '"${t.title.replaceAll('"', '""')}"';
      final desc = '"${(t.description ?? "").replaceAll('"', '""')}"';
      final fileCode = '"${(t.importFileCode ?? "").replaceAll('"', '""')}"';
      final phase = '"${(t.phaseName ?? "").replaceAll('"', '""')}"';
      final priority = '"${t.priority.replaceAll('"', '""')}"';
      final reminder = '"${t.reminderType.replaceAll('"', '""')}"';
      final due = '"${formatDateSafe(t.dueDate)}"';
      final alertDate = '"${formatDateSafe(t.reminderDate)}"';
      final status = '"${t.status.replaceAll('"', '""')}"';
      final user = '"${t.assignedUser.replaceAll('"', '""')}"';
      final notes = '"${(t.notes ?? "").replaceAll('"', '""')}"';
      final createdAt = '"${formatDateSafe(t.createdAt)}"';
      final createdBy = '"${t.createdBy.replaceAll('"', '""')}"';

      buffer.writeln('$code,$type,$title,$desc,$fileCode,$phase,$priority,$reminder,$due,$alertDate,$status,$user,$notes,$createdAt,$createdBy');
    }

    final filename = buildSmartTasksExportFileName(extension: 'csv', lang: lang);
    return FileSaveHelper.saveText(
      context: context,
      textContent: buffer.toString(),
      defaultFileName: filename,
      dialogTitle: 'تصدير قائمة المهام الذكية والتذكيرات بصيغة إكسيل',
      allowedExtensions: ['csv', 'xlsx'],
    );
  }

  static String generateSmartTaskWhatsAppText(SmartTaskModel task) {
    final b = StringBuffer();
    b.writeln('*Sorour Logistics ERP — بطاقة مهمة ذكية*');
    b.writeln('📋 *كود المهمة:* ${task.taskCode}');
    b.writeln('🏷️ *النوع:* ${task.taskType}');
    b.writeln('📌 *العنوان:* ${task.title}');
    if (task.description != null && task.description!.isNotEmpty) {
      b.writeln('📝 *التفاصيل:* ${task.description}');
    }
    if (task.importFileCode != null) {
      b.writeln('📦 *الشحنة:* ${task.importFileCode}');
    }
    b.writeln('⚡ *الأولوية:* ${task.priority}');
    b.writeln('🔔 *محرك التذكير:* ${task.reminderType}');
    if (task.dueDate != null) {
      b.writeln('📅 *تاريخ الاستحقاق:* ${formatDateSafe(task.dueDate)}');
    }
    b.writeln('🚦 *الحالة:* ${task.status}');
    b.writeln('👤 *المسؤول:* ${task.assignedUser}');
    b.writeln('\n_تم الإنشاء عبر Sorour Logistics ERP_');
    return b.toString().trim();
  }

  static String generateSmartTaskEmailSubject(SmartTaskModel task) {
    return 'مهمة تشغيلية وتذكير [${task.taskCode}] - ${task.title}';
  }

  static String generateSmartTaskEmailBody(SmartTaskModel task) {
    final b = StringBuffer();
    b.writeln('تحية طيبة وبعد،،،\n');
    b.writeln('مرفق لسيادتكم بيان المهمة التشغيلية والتذكير المطلوب متابعته:\n');
    b.writeln('- كود المهمة: ${task.taskCode}');
    b.writeln('- نوع المهمة: ${task.taskType}');
    b.writeln('- عنوان المهمة: ${task.title}');
    if (task.description != null && task.description!.isNotEmpty) {
      b.writeln('- التفاصيل والمتطلبات: ${task.description}');
    }
    if (task.importFileCode != null) {
      b.writeln('- الشحنة / ملف الاستيراد: ${task.importFileCode}');
    }
    b.writeln('- الأولوية: ${task.priority}');
    b.writeln('- محرك التذكير: ${task.reminderType}');
    if (task.dueDate != null) {
      b.writeln('- تاريخ الاستحقاق: ${formatDateSafe(task.dueDate)}');
    }
    b.writeln('- الحالة الحالية: ${task.status}');
    b.writeln('- المستخدم المكلف: ${task.assignedUser}');
    if (task.notes != null && task.notes!.isNotEmpty) {
      b.writeln('- ملاحظات إضافية: ${task.notes}');
    }
    b.writeln('\nيرجى التكرم باتخاذ اللازم والمتابعة لإنجاز المطلوب.');
    b.writeln('\nشاكرين حسن تعاونكم،،،');
    b.writeln('فريق العمليات واللوجستيات');
    b.writeln('Sorour Logistics ERP');
    return b.toString().trim();
  }

}
