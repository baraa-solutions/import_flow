import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/api_error_text.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/network/api_client.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../models/supplier_request_letter_model.dart';
import '../services/supplier_request_letter_service.dart';
import 'idoc_ui.dart';
import 'supplier_request_letter_form.dart';

class SupplierRequestLetterDialog extends ConsumerStatefulWidget {
  final int importFileId;
  final VoidCallback? onStatusUpdated;

  const SupplierRequestLetterDialog({
    super.key,
    required this.importFileId,
    this.onStatusUpdated,
  });

  static Future<void> show(
    BuildContext context, {
    required int importFileId,
    VoidCallback? onStatusUpdated,
  }) {
    return showDialog(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => SupplierRequestLetterDialog(
        importFileId: importFileId,
        onStatusUpdated: onStatusUpdated,
      ),
    );
  }

  @override
  ConsumerState<SupplierRequestLetterDialog> createState() => _SupplierRequestLetterDialogState();
}

class _SupplierRequestLetterDialogState extends ConsumerState<SupplierRequestLetterDialog> {
  bool _isLoading = true;
  bool _isSaving = false;
  String? _errorMessage;
  SupplierRequestStatusModel? _status;

  // Mark-as-sent form controllers
  late TextEditingController _sentDateController;
  late TextEditingController _dueDateController;
  late TextEditingController _responseDateController;
  late TextEditingController _responseNotesController;
  late TextEditingController _notesController;
  String _sentMethod = 'Email';
  bool _supplierResponded = false;

  @override
  void initState() {
    super.initState();
    final today = DateTime.now();
    final dueDate = today.add(const Duration(days: 7));
    _sentDateController = TextEditingController(text: _formatDate(today));
    _dueDateController = TextEditingController(text: _formatDate(dueDate));
    _responseDateController = TextEditingController(text: _formatDate(today));
    _responseNotesController = TextEditingController();
    _notesController = TextEditingController();
    Future.microtask(_fetchStatus);
  }

  @override
  void dispose() {
    _sentDateController.dispose();
    _dueDateController.dispose();
    _responseDateController.dispose();
    _responseNotesController.dispose();
    _notesController.dispose();
    super.dispose();
  }

  String _formatDate(DateTime dt) {
    return '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')}';
  }

  Future<void> _fetchStatus() async {
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });
    try {
      final dio = ref.read(dioProvider);
      final res = await SupplierRequestLetterService.fetchStatus(dio, widget.importFileId);
      if (mounted) {
        setState(() {
          _status = res;
          _isLoading = false;
          if (res.sentDate != null && res.sentDate!.isNotEmpty) {
            _sentDateController.text = res.sentDate!;
          }
          if (res.sentMethod != null && res.sentMethod!.isNotEmpty) {
            _sentMethod = res.sentMethod!;
          }
          _supplierResponded = res.supplierResponded;
          if (res.responseDate != null) {
            _responseDateController.text = res.responseDate!;
          }
          if (res.responseNotes != null) {
            _responseNotesController.text = res.responseNotes!;
          }
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _errorMessage = ApiErrorText.of(context.l10n, e);
          _isLoading = false;
        });
      }
    }
  }

  Future<void> _handleSaveSentTracking() async {
    if (_status == null) return;
    setState(() => _isSaving = true);
    try {
      final dio = ref.read(dioProvider);
      final model = MarkSupplierRequestSentModel(
        importFileId: widget.importFileId,
        sentDate: _sentDateController.text.trim(),
        sentMethod: _sentMethod,
        followupDueDate: _dueDateController.text.trim().isNotEmpty ? _dueDateController.text.trim() : null,
        supplierResponded: _supplierResponded,
        responseDate: _supplierResponded && _responseDateController.text.trim().isNotEmpty ? _responseDateController.text.trim() : null,
        responseNotes: _supplierResponded && _responseNotesController.text.trim().isNotEmpty ? _responseNotesController.text.trim() : null,
        notes: _notesController.text.trim().isNotEmpty ? _notesController.text.trim() : null,
      );
      final updated = await SupplierRequestLetterService.markSent(dio, model);
      if (mounted) {
        setState(() {
          _status = updated;
          _isSaving = false;
        });
        widget.onStatusUpdated?.call();
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            'تم تسجيل حالة إرسال الطلب للمورد وتحديث مهمة المتابعة الذكية بنجاح',
            severity: AppSeverity.success,
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        setState(() => _isSaving = false);
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, 'فشل الحفظ: ${ApiErrorText.of(context.l10n, e)}', severity: AppSeverity.danger),
        );
      }
    }
  }

  Future<void> _handleGenerateLetterRecord() async {
    setState(() => _isSaving = true);
    try {
      final dio = ref.read(dioProvider);
      await SupplierRequestLetterService.generateLetter(
        dio,
        importFileId: widget.importFileId,
        includeArabicCopy: true,
      );
      await _fetchStatus();
      if (mounted) {
        widget.onStatusUpdated?.call();
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, 'تم إصدار وتسجيل الخطاب الرسمي في سجل المكاتبات بنجاح', severity: AppSeverity.success),
        );
      }
    } catch (e) {
      if (mounted) {
        setState(() => _isSaving = false);
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, 'فشل إصدار الخطاب: ${ApiErrorText.of(context.l10n, e)}', severity: AppSeverity.danger),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = AppTheme.isDark(context);

    return Dialog(
      backgroundColor: isDark ? AppTheme.darkSurface : AppTheme.white,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: 820, maxHeight: MediaQuery.sizeOf(context).height * 0.85),
        child: SelectionArea(
          child: Padding(
            padding: const EdgeInsetsDirectional.all(24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _buildDialogHeader(context),
                const Divider(height: 24),
                Expanded(
                  child: _isLoading
                      ? const Center(child: CircularProgressIndicator())
                      : _errorMessage != null
                          ? Center(child: Text(_errorMessage!, style: const TextStyle(color: AppTheme.crimson)))
                          : _status == null
                              ? const SizedBox.shrink()
                              : !_status!.canGenerate
                                  ? _buildCannotGenerateView(context)
                                  : _buildMainContent(context),
                ),
                const SizedBox(height: 16),
                _buildDialogFooter(context),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildDialogHeader(BuildContext context) {
    return Row(
      children: [
        Container(
          padding: const EdgeInsetsDirectional.all(10),
          decoration: BoxDecoration(
            color: AppTheme.cobalt.withValues(alpha: 0.12),
            borderRadius: BorderRadius.circular(10),
          ),
          child: const Icon(Icons.mark_email_read_outlined, color: AppTheme.cobalt, size: 28),
        ),
        const SizedBox(width: 14),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'طلب أصول المستندات والرفع على CargoX من المورد',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: AppTheme.charcoal),
              ),
              const SizedBox(height: 4),
              Text(
                'Workflow Step 25: Official Request for Final Approved Originals & CargoX Upload',
                style: TextStyle(fontSize: 12, color: AppTheme.textSecondaryOf(context)),
              ),
            ],
          ),
        ),
        IconButton(
          icon: const Icon(Icons.close),
          onPressed: () => Navigator.of(context).pop(),
          tooltip: context.l10n.cancel,
        ),
      ],
    );
  }

  Widget _buildCannotGenerateView(BuildContext context) {
    return Center(
      child: SingleChildScrollView(
        child: Container(
          padding: const EdgeInsetsDirectional.all(24),
          decoration: BoxDecoration(
            color: AppTheme.orange.withValues(alpha: 0.08),
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: AppTheme.orange.withValues(alpha: 0.4)),
          ),
          child: Column(
            mainAxisSize: minAxisSize,
            children: [
              const Icon(Icons.warning_amber_rounded, size: 48, color: AppTheme.orange),
              const SizedBox(height: 16),
              const Text(
                'لا يمكن إصدار طلب أصول المستندات حالياً',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: AppTheme.orange),
              ),
              const SizedBox(height: 10),
              Text(
                _status?.cannotGenerateReason ?? 'يجب اعتماد مسودة المستندات الجمركية بالكامل أولاً.',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 14, color: AppTheme.textPrimaryOf(context)),
              ),
            ],
          ),
        ),
      ),
    );
  }

  static const MainAxisSize minAxisSize = MainAxisSize.min;

  Widget _buildMainContent(BuildContext context) {
    final status = _status!;
    return SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _buildInfoBanner(context, status),
          const SizedBox(height: 16),
          _buildTrackingStatusCard(context, status),
          const SizedBox(height: 16),
          _buildApprovedDocsSection(context, status),
          const SizedBox(height: 16),
          SupplierRequestEmailActions(
            status: status,
            isSaving: _isSaving,
            onGenerateLetter: _handleGenerateLetterRecord,
          ),
          const SizedBox(height: 16),
          SupplierRequestMarkSentForm(
            sentDateController: _sentDateController,
            dueDateController: _dueDateController,
            responseDateController: _responseDateController,
            responseNotesController: _responseNotesController,
            notesController: _notesController,
            sentMethod: _sentMethod,
            supplierResponded: _supplierResponded,
            isSaving: _isSaving,
            onMethodChanged: (val) {
              if (val != null) setState(() => _sentMethod = val);
            },
            onRespondedChanged: (val) => setState(() => _supplierResponded = val ?? false),
            onSave: _handleSaveSentTracking,
          ),
        ],
      ),
    );
  }

  Widget _buildInfoBanner(BuildContext context, SupplierRequestStatusModel status) {
    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.cobalt.withValues(alpha: 0.06),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.2)),
      ),
      child: Wrap(
        spacing: 16,
        runSpacing: 8,
        children: [
          _buildMetaPill('الشحنة', status.importFileCode),
          _buildMetaPill('المورد', status.supplierName ?? '-'),
          _buildMetaPill('البريد', status.supplierEmail ?? '-'),
          _buildMetaPill('ACID', status.acidNumber ?? '-'),
          if (status.poNumber != null) _buildMetaPill('PO', status.poNumber!),
          if (status.piNumber != null) _buildMetaPill('PI', status.piNumber!),
        ],
      ),
    );
  }

  Widget _buildMetaPill(String label, String value) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text('$label: ', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: AppTheme.cobalt)),
        Text(value, style: const TextStyle(fontSize: 12, color: AppTheme.charcoal)),
      ],
    );
  }

  Widget _buildTrackingStatusCard(BuildContext context, SupplierRequestStatusModel status) {
    final isSent = status.requestSent;
    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: isSent ? AppTheme.emerald.withValues(alpha: 0.08) : AppTheme.orange.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: isSent ? AppTheme.emerald : AppTheme.orange),
      ),
      child: Row(
        children: [
          Icon(isSent ? Icons.check_circle : Icons.schedule, color: isSent ? AppTheme.emerald : AppTheme.orange, size: 22),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              isSent
                  ? 'تم إرسال الطلب للمورد في ${status.sentDate ?? "-"} عبر ${status.sentMethod ?? "Email"}${status.supplierResponded ? " — ورد المورد: ${status.responseDate ?? ""}" : " — بانتظار رد المورد"}'
                  : 'لم يتم تسجيل إرسال الطلب للمورد حتى الآن.',
              style: TextStyle(
                fontWeight: FontWeight.bold,
                fontSize: 13,
                color: isSent ? AppTheme.emerald : AppTheme.orange,
              ),
            ),
          ),
          if (status.existingLetterCode != null)
            Text(
              'كود الخطاب: ${status.existingLetterCode}',
              style: const TextStyle(fontSize: 11, color: AppTheme.cobalt, fontWeight: FontWeight.bold),
            ),
        ],
      ),
    );
  }

  Widget _buildApprovedDocsSection(BuildContext context, SupplierRequestStatusModel status) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'قائمة المستندات المعتمدة المطلوب إرسال أصولها (Final Approved Documents):',
          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: status.approvedDocuments.map((doc) {
            return Chip(
              avatar: const Icon(Icons.verified, size: 16, color: AppTheme.emerald),
              label: Text(
                '${doc.documentName}${doc.documentNumber != null && doc.documentNumber!.isNotEmpty ? " (#${doc.documentNumber})" : ""}',
                style: const TextStyle(fontSize: 12),
              ),
              backgroundColor: AppTheme.emerald.withValues(alpha: 0.1),
            );
          }).toList(),
        ),
      ],
    );
  }

  Widget _buildDialogFooter(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.end,
      children: [
        IdocUi.fit(
          AppButton(
            label: context.l10n.cancel,
            variant: AppButtonVariant.ghost,
            onPressed: () => Navigator.of(context).pop(),
          ),
        ),
      ],
    );
  }
}
