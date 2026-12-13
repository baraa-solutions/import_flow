import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../../core/widgets/permission_gate.dart';

/// Approval & Governance tab:
/// Allows switching invoice verification status (Draft, Under Review, Approved, Rejected),
/// enforces material blocking details (field name + expected vs actual),
/// exposes a permission-gated manager exception path (`import_documentation.approve`),
/// and saves the session.
class InvoiceHubGovernanceTab extends StatelessWidget {
  final String selectedStatus;
  final ValueChanged<String> onStatusChanged;
  final TextEditingController overrideReasonController;
  final TextEditingController notesController;
  final bool hasIssues;
  final bool approvalBlocked;
  final List<String> blockingReasons;
  final int? sessionId;
  final Map<String, dynamic>? managerException;
  final bool isApprovingException;
  final Future<void> Function(String reason)? onApproveMaterialException;
  final bool isSaving;
  final void Function({bool isDraft}) onSaveSession;

  const InvoiceHubGovernanceTab({
    super.key,
    required this.selectedStatus,
    required this.onStatusChanged,
    required this.overrideReasonController,
    required this.notesController,
    required this.hasIssues,
    this.approvalBlocked = false,
    this.blockingReasons = const [],
    this.sessionId,
    this.managerException,
    this.isApprovingException = false,
    this.onApproveMaterialException,
    required this.isSaving,
    required this.onSaveSession,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final hasLoggedException = managerException != null;
    final effectiveBlocked = approvalBlocked && !hasLoggedException;

    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            l10n.standardInvoiceGovernanceTitle,
            style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: AppTheme.charcoal),
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 12,
            runSpacing: 8,
            children: [
              _buildStatusRadio(
                value: 'DRAFT',
                label: l10n.standardInvoiceStatusDraft,
                color: Colors.grey,
              ),
              _buildStatusRadio(
                value: 'UNDER_REVIEW',
                label: l10n.standardInvoiceStatusUnderReview,
                color: AppTheme.orange,
              ),
              _buildStatusRadio(
                value: 'APPROVED',
                label: l10n.standardInvoiceStatusApproved,
                color: AppTheme.emerald,
              ),
              _buildStatusRadio(
                value: 'REJECTED_NEEDS_MODIFICATION',
                label: l10n.standardInvoiceStatusRejected,
                color: AppTheme.crimson,
              ),
            ],
          ),
          const SizedBox(height: 20),
          if (hasLoggedException) ...[
            Container(
              padding: const EdgeInsets.all(14),
              margin: const EdgeInsets.only(bottom: 14),
              decoration: BoxDecoration(
                color: AppTheme.emerald.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppTheme.emerald, width: 1.5),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Icon(Icons.verified_user, color: AppTheme.emerald),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          isAr
                              ? 'تم تسجيل استثناء إداري موثق للفروق الجوهرية — يمكن اعتماد الفاتورة الآن'
                              : 'Logged Manager Material Exception Approved — Ready for Final Approval',
                          style: const TextStyle(
                            color: AppTheme.emerald,
                            fontWeight: FontWeight.bold,
                            fontSize: 13,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(
                    isAr
                        ? 'المعتمد: ${managerException!['approved_by'] ?? '—'} | السبب: ${managerException!['reason'] ?? '—'}'
                        : 'Approved by: ${managerException!['approved_by'] ?? '—'} | Reason: ${managerException!['reason'] ?? '—'}',
                    style: const TextStyle(color: AppTheme.charcoal, fontSize: 12),
                  ),
                ],
              ),
            ),
          ],
          if (effectiveBlocked) ...[
            Container(
              padding: const EdgeInsets.all(14),
              margin: const EdgeInsets.only(bottom: 14),
              decoration: BoxDecoration(
                color: AppTheme.crimson.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppTheme.crimson, width: 1.5),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Icon(Icons.block, color: AppTheme.crimson),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          isAr
                              ? 'محظور الاعتماد النهائي: توجد فروق جوهرية غير مطابقة يجب تصحيحها قبل الاعتماد'
                              : 'Final Approval Blocked: Material discrepancies must be resolved before approval',
                          style: const TextStyle(
                            color: AppTheme.crimson,
                            fontWeight: FontWeight.bold,
                            fontSize: 13,
                          ),
                        ),
                      ),
                    ],
                  ),
                  if (blockingReasons.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    ...blockingReasons.map(
                      (reason) => Padding(
                        padding: const EdgeInsetsDirectional.only(start: 32, bottom: 2),
                        child: Text(
                          '• $reason',
                          style: const TextStyle(color: AppTheme.crimson, fontSize: 12),
                        ),
                      ),
                    ),
                  ],
                  const SizedBox(height: 10),
                  if (sessionId == null)
                    Text(
                      isAr
                          ? 'احفظ الجلسة أولاً كمسودة أو قيد المراجعة لتتمكن من رفع/اعتماد استثناء إداري موثق في سجل التدقيق.'
                          : 'Save this session as Draft or Under Review first to enable audited manager exception approval.',
                      style: const TextStyle(color: AppTheme.charcoal, fontSize: 12),
                    )
                  else if (onApproveMaterialException != null)
                    PermissionGate(
                      code: 'import_documentation.approve',
                      fallback: Text(
                        isAr
                            ? 'يتطلب تجاوز هذا الحظر اعتماد استثناء إداري من مختص يمتلك صلاحية اعتماد مستندات الاستيراد (import_documentation.approve).'
                            : 'Overriding this material block requires a logged manager exception from an import_documentation.approve holder.',
                        style: const TextStyle(color: AppTheme.charcoal, fontSize: 12),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          TextFormField(
                            controller: overrideReasonController,
                            decoration: InputDecoration(
                              labelText: isAr
                                  ? 'مبرر الاستثناء الإداري الموثق (5 أحرف على الأقل)'
                                  : 'Logged Manager Exception Reason (min 5 chars)',
                              hintText: isAr
                                  ? 'اكتب سبب الموافقة الإدارية على الفروق الجوهرية الموضحة أعلاه...'
                                  : 'Enter clear business justification for overriding material discrepancies...',
                              border: const OutlineInputBorder(),
                              fillColor: Colors.white,
                              filled: true,
                              prefixIcon: const Icon(Icons.admin_panel_settings, color: AppTheme.crimson),
                            ),
                            maxLines: 2,
                          ),
                          const SizedBox(height: 10),
                          AppButton(
                            label: isAr
                                ? 'اعتماد استثناء إداري للفروق الجوهرية (Audit Log)'
                                : 'Approve Manager Material Exception',
                            icon: Icons.verified_user_outlined,
                            variant: AppButtonVariant.danger,
                            isLoading: isApprovingException,
                            onPressed: isApprovingException
                                ? null
                                : () => onApproveMaterialException!(overrideReasonController.text),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
          ],
          if (!effectiveBlocked && !hasLoggedException && selectedStatus == 'APPROVED' && hasIssues) ...[
            Container(
              padding: const EdgeInsets.all(12),
              margin: const EdgeInsets.only(bottom: 12),
              decoration: BoxDecoration(
                color: AppTheme.crimson.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppTheme.crimson),
              ),
              child: Row(
                children: [
                  const Icon(Icons.lock_clock, color: AppTheme.crimson),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      l10n.standardInvoiceOverrideWarningBanner,
                      style: const TextStyle(
                        color: AppTheme.crimson,
                        fontWeight: FontWeight.bold,
                        fontSize: 12,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            TextFormField(
              controller: overrideReasonController,
              decoration: InputDecoration(
                labelText: l10n.standardInvoiceOverrideReasonLabel,
                hintText: l10n.standardInvoiceOverrideReasonHint,
                border: const OutlineInputBorder(),
                prefixIcon: const Icon(Icons.gavel, color: AppTheme.crimson),
              ),
              maxLines: 3,
              validator: (v) {
                if (selectedStatus == 'APPROVED' && hasIssues && (v == null || v.trim().isEmpty)) {
                  return l10n.standardInvoiceOverrideRequiredError;
                }
                return null;
              },
            ),
            const SizedBox(height: 16),
          ],
          TextFormField(
            controller: notesController,
            decoration: InputDecoration(
              labelText: l10n.standardInvoiceInternalNotesLabel,
              helperText: isAr
                  ? 'ملاحظات نصية للعرض فقط — لا تدخل في المقارنة ولا تحظر الاعتماد'
                  : 'Free-text informational notes — excluded from comparison rules',
              border: const OutlineInputBorder(),
              prefixIcon: const Icon(Icons.note_alt),
            ),
            maxLines: 2,
          ),
          const SizedBox(height: 24),
          Row(
            children: [
              Expanded(
                child: AppButton(
                  label: isAr ? 'حفظ المسودة' : 'Save Draft',
                  icon: Icons.save_outlined,
                  variant: AppButtonVariant.saveDraft,
                  isLoading: false,
                  onPressed: isSaving ? null : () => onSaveSession(isDraft: true),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                flex: 2,
                child: AppButton(
                  label: (effectiveBlocked && selectedStatus == 'APPROVED')
                      ? (isAr ? 'الاعتماد محظور لوجود فروق جوهرية' : 'Approval Blocked (Material Diff)')
                      : l10n.standardInvoiceSaveSessionBtn,
                  icon: (effectiveBlocked && selectedStatus == 'APPROVED') ? Icons.block : Icons.check_circle_outline,
                  variant: (effectiveBlocked && selectedStatus == 'APPROVED') ? AppButtonVariant.danger : AppButtonVariant.success,
                  isLoading: isSaving,
                  onPressed: (isSaving || (effectiveBlocked && selectedStatus == 'APPROVED'))
                      ? null
                      : () => onSaveSession(isDraft: false),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildStatusRadio({
    required String value,
    required String label,
    required Color color,
  }) {
    final isSelected = selectedStatus == value;
    return InkWell(
      onTap: () => onStatusChanged(value),
      borderRadius: BorderRadius.circular(8),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        decoration: BoxDecoration(
          color: isSelected ? color.withValues(alpha: 0.12) : Colors.transparent,
          border: Border.all(
            color: isSelected ? color : Colors.grey.shade300,
            width: isSelected ? 2 : 1,
          ),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              isSelected ? Icons.radio_button_checked : Icons.radio_button_off,
              color: isSelected ? color : Colors.grey,
              size: 18,
            ),
            const SizedBox(width: 6),
            Text(
              label,
              style: TextStyle(
                fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
                color: isSelected ? color : Colors.black87,
                fontSize: 12,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
