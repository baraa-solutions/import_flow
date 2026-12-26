import 'package:flutter/material.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/audit_logs/models/audit_log_model.dart';

import 'helpers/audit_log_pdf_helper.dart';

class AuditLogExportDelegate {
  static String formatDateSafe(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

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
      docType:
          resolver.isArabic ? 'حركة_تدقيق_${log.action}' : 'AuditLog_${log.action}',
      extension: 'pdf',
    );
  }

  static Future<void> printOrSaveAuditLogPdf(AuditLogModel log) =>
      AuditLogPdfHelper.printOrSaveAuditLogPdf(
        log,
        fileName: buildAuditLogPdfFileName(log),
      );

  static Future<void> printOrSaveAuditLogsListPdf(
    List<AuditLogModel> logs, {
    String title = 'سجل تتبع العمليات وتدقيق النظام',
  }) =>
      AuditLogPdfHelper.printOrSaveAuditLogsListPdf(
        logs,
        title: title,
        fileName: buildAuditLogsExportFileName(extension: 'pdf'),
      );

  /// Builds real OOXML `.xlsx` bytes for audit logs.
  static List<int> buildAuditLogsXlsxBytes(
    List<AuditLogModel> logs, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final isAr = lang == ExportLanguage.ar;
    final headers = isAr
        ? const [
            'رقم الحركة',
            'نوع الإجراء',
            'نوع الكيان',
            'كود الكيان',
            'ملخص التغيير',
            'المستخدم المنفذ',
            'التاريخ والوقت',
          ]
        : const [
            'Log ID',
            'Action',
            'Entity Type',
            'Entity Code',
            'Changes Summary',
            'Performed By',
            'Date & Time',
          ];

    final rows = logs
        .map<List<dynamic>>((l) => [
              l.logId,
              l.action,
              l.entityType,
              l.entityCode ?? l.entityId.toString(),
              l.changesSummary ?? '',
              l.performedBy,
              l.performedAt.toLocal().toString().split('.').first,
            ])
        .toList();

    return XlsxWorkbookBuilder.build(
      headers: headers,
      rows: rows,
      sheetName: isAr ? 'سجلات التدقيق' : 'Audit Logs',
      rightToLeft: isAr,
    );
  }

  static Future<String?> exportAuditLogsToExcel(
    BuildContext context,
    List<AuditLogModel> logs, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final isAr = lang == ExportLanguage.ar;
    final xlsxBytes = buildAuditLogsXlsxBytes(logs, lang: lang);
    final filename = buildAuditLogsExportFileName(extension: 'xlsx', lang: lang);
    return FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: xlsxBytes,
      defaultFileName: filename,
      extension: 'xlsx',
      allowedExtensions: const ['xlsx'],
      customDialogTitle:
          isAr ? 'تصدير سجلات التدقيق بصيغة إكسيل' : 'Export Audit Logs to Excel',
    );
  }

  static String generateAuditLogWhatsAppText(AuditLogModel log) {
    final b = StringBuffer();
    b.writeln('*Sorour Logistics ERP — بيان حركة تدقيق نظام*');
    b.writeln('• *رقم الحركة:* #${log.logId}');
    b.writeln('• *الإجراء:* ${log.action.toUpperCase()}');
    b.writeln('• *الكيان:* ${log.entityType} - #${log.entityCode ?? log.entityId}');
    b.writeln(
        '• *ملخص التعديل:* ${log.changesSummary ?? "تم تسجيل حركة بالنظام"}');
    b.writeln('• *المستخدم:* ${log.performedBy}');
    b.writeln(
        '• *التوقيت:* ${log.performedAt.toLocal().toString().split(".")[0]}');
    b.writeln('\n_تم الإنشاء عبر Sorour Logistics ERP_');
    return b.toString().trim();
  }

  static String generateAuditLogEmailSubject(AuditLogModel log) {
    return 'إشعار حركة تدقيق نظام [#${log.logId}] - ${log.entityType} - ${log.action}';
  }

  static String generateAuditLogEmailBody(AuditLogModel log) {
    final b = StringBuffer();
    b.writeln('تحية طيبة وبعد،،،\n');
    b.writeln('مرفق لسيادتكم بيان حركة التدقيق المسجلة بالنظام:\n');
    b.writeln('- رقم الحركة: #${log.logId}');
    b.writeln('- نوع الإجراء: ${log.action.toUpperCase()}');
    b.writeln('- الكيان المتأثر: ${log.entityType}');
    b.writeln('- كود الكيان: ${log.entityCode ?? log.entityId.toString()}');
    b.writeln(
        '- تفاصيل التعديل: ${log.changesSummary ?? "تم تسجيل حركة بالنظام"}');
    b.writeln('- المنفذ: ${log.performedBy}');
    b.writeln(
        '- التوقيت: ${log.performedAt.toLocal().toString().split(".")[0]}');
    b.writeln('\nشاكرين حسن تعاونكم،،،');
    b.writeln('إدارة أمن وتدقيق النظام');
    b.writeln('Sorour Logistics ERP');
    return b.toString().trim();
  }
}
