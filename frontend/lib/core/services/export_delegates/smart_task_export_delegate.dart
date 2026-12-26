import 'package:flutter/material.dart';

import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/file_save_helper.dart';
import 'package:frontend/core/services/master_data_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/smart_tasks/models/smart_task_model.dart';

import 'helpers/smart_task_pdf_helper.dart';

class SmartTaskExportDelegate {
  static String formatDateSafe(dynamic dt) =>
      MasterDataExportService.formatDateSafe(dt);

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

  static Future<void> printOrSaveSmartTaskPdf(SmartTaskModel task) =>
      SmartTaskPdfHelper.printOrSaveSmartTaskPdf(
        task,
        fileName: buildSmartTaskPdfFileName(task),
      );

  static Future<void> printOrSaveSmartTasksListPdf(
    List<SmartTaskModel> tasks, {
    String title = 'تقرير قائمة المهام الذكية والتذكيرات التشغيلية',
  }) =>
      SmartTaskPdfHelper.printOrSaveSmartTasksListPdf(
        tasks,
        title: title,
        fileName: buildSmartTasksExportFileName(extension: 'pdf'),
      );

  /// Builds real OOXML `.xlsx` bytes for smart tasks and reminders.
  static List<int> buildSmartTasksXlsxBytes(
    List<SmartTaskModel> tasks, {
    ExportLanguage lang = ExportLanguage.ar,
  }) {
    final isAr = lang == ExportLanguage.ar;
    final headers = isAr
        ? const [
            'كود المهمة',
            'نوع المهمة',
            'عنوان المهمة',
            'الوصف',
            'الشحنة المرتبطة',
            'المرحلة',
            'الأولوية',
            'نوع التذكير',
            'تاريخ الاستحقاق',
            'تاريخ التنبيه',
            'الحالة',
            'المستخدم المسؤول',
            'ملاحظات',
            'تاريخ الإنشاء',
            'منشئ المهمة',
          ]
        : const [
            'Task Code',
            'Task Type',
            'Title',
            'Description',
            'Import File',
            'Phase',
            'Priority',
            'Reminder Type',
            'Due Date',
            'Reminder Date',
            'Status',
            'Assigned User',
            'Notes',
            'Created At',
            'Created By',
          ];

    final rows = tasks
        .map<List<dynamic>>((t) => [
              t.taskCode,
              t.taskType,
              t.title,
              t.description ?? '',
              t.importFileCode ?? '',
              t.phaseName ?? '',
              t.priority,
              t.reminderType,
              formatDateSafe(t.dueDate),
              formatDateSafe(t.reminderDate),
              t.status,
              t.assignedUser,
              t.notes ?? '',
              formatDateSafe(t.createdAt),
              t.createdBy,
            ])
        .toList();

    return XlsxWorkbookBuilder.build(
      headers: headers,
      rows: rows,
      sheetName: isAr ? 'المهام الذكية' : 'Smart Tasks',
      rightToLeft: isAr,
    );
  }

  static Future<String?> exportSmartTasksToExcel(
    BuildContext context,
    List<SmartTaskModel> tasks, {
    ExportLanguage lang = ExportLanguage.ar,
  }) async {
    final isAr = lang == ExportLanguage.ar;
    final xlsxBytes = buildSmartTasksXlsxBytes(tasks, lang: lang);
    final filename =
        buildSmartTasksExportFileName(extension: 'xlsx', lang: lang);
    return FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: xlsxBytes,
      defaultFileName: filename,
      extension: 'xlsx',
      allowedExtensions: const ['xlsx'],
      customDialogTitle: isAr
          ? 'تصدير قائمة المهام الذكية بصيغة إكسيل'
          : 'Export Smart Tasks to Excel',
    );
  }

  static String generateSmartTaskWhatsAppText(SmartTaskModel task) {
    final b = StringBuffer();
    b.writeln('*Sorour Logistics ERP — بطاقة مهمة ذكية*');
    b.writeln('• *كود المهمة:* ${task.taskCode}');
    b.writeln('• *النوع:* ${task.taskType}');
    b.writeln('• *العنوان:* ${task.title}');
    if (task.description != null && task.description!.isNotEmpty) {
      b.writeln('• *التفاصيل:* ${task.description}');
    }
    if (task.importFileCode != null) {
      b.writeln('• *الشحنة:* ${task.importFileCode}');
    }
    b.writeln('• *الأولوية:* ${task.priority}');
    b.writeln('• *محرك التذكير:* ${task.reminderType}');
    if (task.dueDate != null) {
      b.writeln('• *تاريخ الاستحقاق:* ${formatDateSafe(task.dueDate)}');
    }
    b.writeln('• *الحالة:* ${task.status}');
    b.writeln('• *المسؤول:* ${task.assignedUser}');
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
      b.writeln('- الشحنة: ${task.importFileCode}');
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
