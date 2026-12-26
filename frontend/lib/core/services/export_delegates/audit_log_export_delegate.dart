import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'package:frontend/core/services/file_save_helper.dart';


import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/features/audit_logs/models/audit_log_model.dart';

class AuditLogExportDelegate {
  static String formatDateSafe(dynamic dt) => MasterDataExportService.formatDateSafe(dt);

  static String buildAuditLogsExportFileName({
    String extension = 'csv',
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    return resolver.buildDynamicFileName(
      companyOrEntityName: 'Sorour_Logistics',
      docType: resolver.isArabic ? 'سجلات_التدقيق' : 'AuditLogs',
      extension: extension,
    );
  }

  static String buildAuditLogPdfFileName(
    AuditLogModel log, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final resolver = ExportLanguageResolver(lang: lang);
    final entity = (log.entityCode != null && log.entityCode!.trim().isNotEmpty)
        ? log.entityCode!.trim()
        : '${log.entityType}_${log.logId}';
    return resolver.buildDynamicFileName(
      companyOrEntityName: entity,
      docType: resolver.isArabic ? 'حركة_تدقيق_${log.action}' : 'AuditLog_${log.action}',
      extension: 'pdf',
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // 8. AUDIT LOGS & OPERATIONAL HISTORY (سجلات التدقيق وتتبع العمليات)
  // ═══════════════════════════════════════════════════════════════════════════

  static PdfColor _getAuditPdfActionColor(String action) {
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

  static Future<void> printOrSaveAuditLogPdf(AuditLogModel log) async {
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
                          pw.Text(
                            'Sorour Logistics ERP',
                            style: pw.TextStyle(color: PdfColors.white, fontSize: 16, fontWeight: pw.FontWeight.bold),
                          ),
                          pw.SizedBox(height: 4),
                          pw.Text(
                            'إشعار وبيان حركة تدقيق نظام — System Audit Log',
                            style: const pw.TextStyle(color: PdfColors.grey300, fontSize: 11),
                          ),
                        ],
                      ),
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: pw.BoxDecoration(
                          color: _getAuditPdfActionColor(log.action),
                          borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                        ),
                        child: pw.Text(
                          log.action.toUpperCase(),
                          style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 11),
                        ),
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 18),

                // Details Card
                pw.Container(
                  padding: const pw.EdgeInsets.all(14),
                  decoration: pw.BoxDecoration(
                    border: pw.Border.all(color: PdfColors.grey300),
                    borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
                  ),
                  child: pw.Column(
                    children: [
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text('معرف الحركة:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10)),
                          pw.Text('#${log.logId}', style: const pw.TextStyle(fontSize: 10)),
                        ],
                      ),
                      pw.Divider(color: PdfColors.grey200),
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text('الكيان المتأثر:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10)),
                          pw.Text('${log.entityType} (${log.entityCode ?? log.entityId.toString()})', style: const pw.TextStyle(fontSize: 10)),
                        ],
                      ),
                      pw.Divider(color: PdfColors.grey200),
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text('نوع الإجراء:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10)),
                          pw.Text(log.action.toUpperCase(), style: pw.TextStyle(fontSize: 10, fontWeight: pw.FontWeight.bold, color: _getAuditPdfActionColor(log.action))),
                        ],
                      ),
                      pw.Divider(color: PdfColors.grey200),
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text('المستخدم المنفذ:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10)),
                          pw.Text(log.performedBy, style: const pw.TextStyle(fontSize: 10)),
                        ],
                      ),
                      pw.Divider(color: PdfColors.grey200),
                      pw.Row(
                        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                        children: [
                          pw.Text('التاريخ والتوقيت:', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 10)),
                          pw.Text(log.performedAt.toLocal().toString().split('.').first, style: const pw.TextStyle(fontSize: 10)),
                        ],
                      ),
                    ],
                  ),
                ),
                pw.SizedBox(height: 16),

                // Changes Summary
                pw.Container(
                  width: double.infinity,
                  padding: const pw.EdgeInsets.all(14),
                  decoration: const pw.BoxDecoration(
                    color: PdfColors.grey100,
                    borderRadius: pw.BorderRadius.all(pw.Radius.circular(6)),
                  ),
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
                        pw.Expanded(
                          child: pw.Container(
                            padding: const pw.EdgeInsets.all(10),
                            decoration: pw.BoxDecoration(
                              color: PdfColors.red50,
                              border: pw.Border.all(color: PdfColors.red200),
                              borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                            ),
                            child: pw.Column(
                              crossAxisAlignment: pw.CrossAxisAlignment.start,
                              children: [
                                pw.Text('القيم السابقة (Old Values):', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9, color: PdfColors.red800)),
                                pw.SizedBox(height: 4),
                                pw.Text(log.oldValues!, style: const pw.TextStyle(fontSize: 8, color: PdfColors.red900)),
                              ],
                            ),
                          ),
                        ),
                      if (log.oldValues != null && log.newValues != null) pw.SizedBox(width: 10),
                      if (log.newValues != null)
                        pw.Expanded(
                          child: pw.Container(
                            padding: const pw.EdgeInsets.all(10),
                            decoration: pw.BoxDecoration(
                              color: PdfColors.green50,
                              border: pw.Border.all(color: PdfColors.green200),
                              borderRadius: const pw.BorderRadius.all(pw.Radius.circular(4)),
                            ),
                            child: pw.Column(
                              crossAxisAlignment: pw.CrossAxisAlignment.start,
                              children: [
                                pw.Text('القيم الجديدة (New Values):', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 9, color: PdfColors.green800)),
                                pw.SizedBox(height: 4),
                                pw.Text(log.newValues!, style: const pw.TextStyle(fontSize: 8, color: PdfColors.green900)),
                              ],
                            ),
                          ),
                        ),
                    ],
                  ),
                ],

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
      name: buildAuditLogPdfFileName(log),
    );
  }

  static Future<void> printOrSaveAuditLogsListPdf(
    List<AuditLogModel> logs, {
    String title = 'سجل تتبع العمليات وتدقيق النظام',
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
                        pw.Text('إجمالي الحركات: ${logs.length}', style: pw.TextStyle(color: PdfColors.white, fontWeight: pw.FontWeight.bold, fontSize: 12)),
                      ],
                    ),
                  ),
                  pw.SizedBox(height: 14),

                  // Table
                  pw.TableHelper.fromTextArray(
                    headers: ['#', 'النوع', 'الكيان', 'كود الكيان', 'ملخص التغيير', 'المستخدم', 'التاريخ والوقت'],
                    data: logs.take(100).map((l) {
                      return [
                        '#${l.logId}',
                        l.action.toUpperCase(),
                        l.entityType,
                        l.entityCode ?? l.entityId.toString(),
                        l.changesSummary ?? 'تعديل',
                        l.performedBy,
                        l.performedAt.toLocal().toString().split('.').first,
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
                      pw.Text('تم استخراج هذه الوثيقة من نظام Sorour Logistics ERP', style: const pw.TextStyle(color: PdfColors.grey600, fontSize: 8)),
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
      name: buildAuditLogsExportFileName(extension: 'pdf'),
    );
  }

  static Future<String?> exportAuditLogsToExcel(
    BuildContext context,
    List<AuditLogModel> logs, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final buffer = StringBuffer();
    // UTF-8 BOM for Arabic support
    buffer.write('\uFEFF');

    // Headers in plain CSV format
    buffer.writeln(
      'Log ID,Action,Entity Type,Entity Code,Changes Summary,Performed By,Date & Time',
    );

    for (final l in logs) {
      final id = l.logId.toString();
      final act = '"${l.action.replaceAll('"', '""')}"';
      final entity = '"${l.entityType.replaceAll('"', '""')}"';
      final code = '"${(l.entityCode ?? l.entityId.toString()).replaceAll('"', '""')}"';
      final summary = '"${(l.changesSummary ?? "").replaceAll('"', '""')}"';
      final by = '"${l.performedBy.replaceAll('"', '""')}"';
      final time = '"${l.performedAt.toLocal().toString().split('.').first}"';

      buffer.writeln('$id,$act,$entity,$code,$summary,$by,$time');
    }

    final filename = buildAuditLogsExportFileName(extension: 'csv', lang: lang);
    return FileSaveHelper.saveText(
      context: context,
      textContent: buffer.toString(),
      defaultFileName: filename,
      dialogTitle: 'تصدير سجلات التدقيق والمراجعة بصيغة Excel / CSV',
      allowedExtensions: ['csv', 'xlsx'],
    );
  }

  static String generateAuditLogWhatsAppText(AuditLogModel log) {
    final b = StringBuffer();
    b.writeln('*Sorour Logistics ERP — بيان حركة تدقيق نظام*');
    b.writeln('🆔 *رقم الحركة:* #${log.logId}');
    b.writeln('⚡ *الإجراء:* ${log.action.toUpperCase()}');
    b.writeln('📦 *الكيان:* ${log.entityType} (#${log.entityCode ?? log.entityId})');
    b.writeln('📝 *ملخص التعديل:* ${log.changesSummary ?? "تم تسجيل حركة بالنظام"}');
    b.writeln('👤 *المستخدم:* ${log.performedBy}');
    b.writeln('⏰ *التوقيت:* ${log.performedAt.toLocal().toString().split(".")[0]}');
    b.writeln('\n_تم الإنشاء عبر Sorour Logistics ERP_');
    return b.toString().trim();
  }

  static String generateAuditLogEmailSubject(AuditLogModel log) {
    return 'إشعار حركة تدقيق نظام [#${log.logId}] - ${log.entityType} (${log.action})';
  }

  static String generateAuditLogEmailBody(AuditLogModel log) {
    final b = StringBuffer();
    b.writeln('تحية طيبة وبعد،،،\n');
    b.writeln('مرفق لسيادتكم بيان حركة التدقيق المسجلة بالنظام:\n');
    b.writeln('- رقم الحركة: #${log.logId}');
    b.writeln('- نوع الإجراء: ${log.action.toUpperCase()}');
    b.writeln('- الكيان المتأثر: ${log.entityType}');
    b.writeln('- كود/معرف الكيان: ${log.entityCode ?? log.entityId.toString()}');
    b.writeln('- تفاصيل التعديل: ${log.changesSummary ?? "تم تسجيل حركة بالنظام"}');
    b.writeln('- المنفذ: ${log.performedBy}');
    b.writeln('- التوقيت: ${log.performedAt.toLocal().toString().split(".")[0]}');
    b.writeln('\nشاكرين حسن تعاونكم،،،');
    b.writeln('إدارة أمن وتدقيق النظام');
    b.writeln('Sorour Logistics ERP');
    return b.toString().trim();
  }

}
