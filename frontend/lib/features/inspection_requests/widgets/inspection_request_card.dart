import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../../core/theme/app_theme.dart';
import '../models/inspection_request_model.dart';
import 'inspection_request_form_dialog.dart';
import 'inspection_status_update_dialog.dart';
import 'mark_sent_dialog.dart';

class InspectionRequestCard extends StatelessWidget {
  final InspectionRequestModel request;
  final VoidCallback onRefresh;
  final Future<void> Function(InspectionRequestModel) onGenerateLetter;

  const InspectionRequestCard({
    super.key,
    required this.request,
    required this.onRefresh,
    required this.onGenerateLetter,
  });

  Color _getStatusColor(String status) {
    switch (status) {
      case 'Draft':
        return AppTheme.textSecondary;
      case 'Submitted':
        return AppTheme.cobalt;
      case 'Accepted by inspection body':
        return AppTheme.cobalt;
      case 'Inspection scheduled':
        return AppTheme.orange;
      case 'Inspection completed':
        return AppTheme.emerald;
      case 'Certificate issued':
        return AppTheme.cobalt;
      case 'Rejected':
      case 'Cancelled':
        return AppTheme.crimson;
      default:
        return AppTheme.charcoal;
    }
  }

  void _copyEmailDraft(BuildContext context) {
    final draft = '''
السادة / ${request.inspectionBodyName}
عناية: إدارة فحص ومطابقة الصادرات

السلام عليكم ورحمة الله وبركاته،،،
الموضوع: طلب إجراء فحص ما قبل الشحن وإصدار شهادة المطابقة (${request.requestedCertificateType})

نحيطكم علماً بطلبنا لإجراء الفحص الفني للشحنة الموضحة بياناتها أدناه:
- كود الطلب: ${request.requestCode}
- كود الملف: ${request.importFileCode ?? 'غير محدد'}
- البضاعة: ${request.productSummary ?? 'بضائع عامة'}
- بند التعريفة: ${request.hsCode ?? 'غير محدد'}
- المواصفة القياسية: ${request.standardSpecification ?? 'المواصفات القياسية المصرية'}
- المصنع: ${request.factoryName ?? 'غير محدد'} (${request.factoryCountry ?? ''})
- موقع الفحص: ${request.inspectionLocation ?? 'بمقر المصنع'}
- تاريخ الفحص المطلوب: ${request.requestedInspectionDate ?? 'في أقرب وقت'}
- تاريخ جاهزية البضاعة: ${request.cargoReadyDate ?? 'جاهزة'}
- مسؤول التواصل بالمصنع: ${request.contactPersonName ?? ''} (${request.contactPersonPhone ?? ''} / ${request.contactPersonEmail ?? ''})

يرجى التكرم بتأكيد الموعد واعتماد الفحص.
وتفضلوا بقبول فائق الاحترام والتقدير،،،
''';

    Clipboard.setData(ClipboardData(text: draft));
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('تم نسخ مسودة الإيميل الرسمي إلى الحافظة بنجاح'),
        backgroundColor: AppTheme.emerald,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final statusColor = _getStatusColor(request.status);

    return Card(
      elevation: 1,
      child: Padding(
        padding: const EdgeInsets.all(12.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: BoxDecoration(
                    color: AppTheme.cobalt.withValues(alpha: 0.1),
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Text(
                    request.requestCode,
                    style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                  ),
                ),
                const SizedBox(width: 8),
                Text(
                  request.importFileCode ?? 'ملف رقم ${request.importFileId}',
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
                const Spacer(),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                    color: statusColor.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: statusColor),
                  ),
                  child: Text(
                    request.status,
                    style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: statusColor),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                const Icon(Icons.business, size: 16, color: AppTheme.textSecondary),
                const SizedBox(width: 4),
                Text('الجهة: ${request.inspectionBodyName}', style: const TextStyle(fontSize: 13)),
                const SizedBox(width: 16),
                const Icon(Icons.category, size: 16, color: AppTheme.textSecondary),
                const SizedBox(width: 4),
                Text('النوع: ${request.requestedCertificateType}', style: const TextStyle(fontSize: 13)),
                const SizedBox(width: 16),
                const Icon(Icons.event, size: 16, color: AppTheme.textSecondary),
                const SizedBox(width: 4),
                Text('تاريخ الفحص: ${request.requestedInspectionDate ?? 'غير محدد'}',
                    style: const TextStyle(fontSize: 13)),
              ],
            ),
            if (request.certificateNumber != null) ...[
              const SizedBox(height: 6),
              Row(
                children: [
                  const Icon(Icons.verified, size: 16, color: AppTheme.emerald),
                  const SizedBox(width: 4),
                  Text(
                    'الشهادة الصادرة: ${request.certificateNumber} (تاريخ الإصدار: ${request.certificateIssueDate ?? '-'} / الصلاحية: ${request.certificateExpiryDate ?? '-'})',
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: AppTheme.emerald),
                  ),
                ],
              ),
            ],
            const Divider(height: 16),
            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                TextButton.icon(
                  icon: const Icon(Icons.edit_note, size: 16),
                  label: const Text('تعديل الطلب'),
                  onPressed: () => InspectionRequestFormDialog.show(
                    context,
                    importFileId: request.importFileId,
                    existingRequest: request,
                  ),
                ),
                const SizedBox(width: 4),
                TextButton.icon(
                  icon: const Icon(Icons.sync, size: 16),
                  label: const Text('تحديث الحالة'),
                  onPressed: () => InspectionStatusUpdateDialog.show(context, request),
                ),
                const SizedBox(width: 4),
                TextButton.icon(
                  icon: const Icon(Icons.send, size: 16),
                  label: const Text('تسجيل الإرسال'),
                  onPressed: () => MarkSentDialog.show(context, request),
                ),
                const SizedBox(width: 4),
                TextButton.icon(
                  icon: const Icon(Icons.description, size: 16),
                  label: Text(request.formalLetterId != null ? 'إعادة الخطاب' : 'إنشاء الخطاب'),
                  onPressed: () => onGenerateLetter(request),
                ),
                const SizedBox(width: 4),
                TextButton.icon(
                  icon: const Icon(Icons.mail_outline, size: 16),
                  label: const Text('نسخ الإيميل'),
                  onPressed: () => _copyEmailDraft(context),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
