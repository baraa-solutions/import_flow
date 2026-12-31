import 'package:frontend/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/services/record_lock_service.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/concurrency_conflict_dialog.dart';
import '../../../core/widgets/error_details_dialog.dart';
import '../../../core/widgets/record_edit_lock_banner.dart';
import '../../../core/localization/app_localizations.dart';
import '../models/bank_package_model.dart';
import '../models/import_documentation_model.dart';
import '../providers/bank_package_provider.dart';
import '../providers/import_documentation_provider.dart';
import 'bank_form4/bank_package_checklist_section.dart';
import 'idoc_ui_b.dart';

/// Lazy Modal dialog for receiving and endorsing a bank Form 4 document.
/// Encapsulates text editing controllers with strict disposal lifecycle
/// to prevent memory leaks.
class ReceiveBankDocDialog extends ConsumerStatefulWidget {
  final BankingDocumentModel doc;
  final VoidCallback onSubmitted;

  const ReceiveBankDocDialog({
    super.key,
    required this.doc,
    required this.onSubmitted,
  });

  static Future<void> show(
    BuildContext context, {
    required BankingDocumentModel doc,
    required VoidCallback onSubmitted,
  }) {
    return showDialog<void>(
      context: context,
      builder: (ctx) => ReceiveBankDocDialog(
        doc: doc,
        onSubmitted: onSubmitted,
      ),
    );
  }

  @override
  ConsumerState<ReceiveBankDocDialog> createState() => _ReceiveBankDocDialogState();
}

class _ReceiveBankDocDialogState extends ConsumerState<ReceiveBankDocDialog> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _numCtrl;
  late final TextEditingController _dateCtrl;
  late final TextEditingController _notesCtrl;
  bool _isSubmitting = false;
  BankPackageIncompleteDetail? _incompleteDetail;
  RecordLockKey? _lockKey;

  @override
  void initState() {
    super.initState();
    final doc = widget.doc;
    _numCtrl = TextEditingController(
      text: doc.docReferenceNumber != 'PENDING' ? doc.docReferenceNumber : '',
    );
    _dateCtrl = TextEditingController(
      text: DateTime.now().toIso8601String().substring(0, 10),
    );
    _notesCtrl = TextEditingController(text: doc.notes ?? '');
    if (doc.bankDocId > 0) {
      _lockKey = RecordLockKey(
        entityType: 'banking_document_sessions',
        entityId: doc.bankDocId,
      );
      Future.microtask(() {
        if (!mounted || _lockKey == null) return;
        ref.read(recordLockControllerProvider(_lockKey!).notifier).acquire();
      });
    }
  }

  @override
  void dispose() {
    _numCtrl.dispose();
    _dateCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() {
      _isSubmitting = true;
      _incompleteDetail = null;
    });
    final payload = {
      'version': widget.doc.version,
      'form4_number': _numCtrl.text.trim(),
      'received_date': _dateCtrl.text.trim(),
      'notes': _notesCtrl.text.trim(),
    };
    try {
      await ref.read(bankingDocumentsProvider.notifier).receiveBankingDocument(
        widget.doc.bankDocId,
        payload,
      );
      if (mounted) {
        Navigator.of(context).pop();
        widget.onSubmitted();
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, context.l10n.idocBBankEndorsedSuccess),
        );
      }
    } catch (e) {
      if (ConcurrencyConflictDialog.isVersionConflict(e) && mounted) {
        setState(() => _isSubmitting = false);
        final res = await ConcurrencyConflictDialog.showFromError(
          context,
          e,
          fallbackEntityName: 'banking_document_sessions',
          fallbackRecordId: widget.doc.bankDocId,
          fallbackSubmittedVersion: widget.doc.version,
          currentDraftData: payload,
        );
        if (res == ConcurrencyResolution.discardAndReload && mounted) {
          await ref.read(bankingDocumentsProvider.notifier).fetchBankingDocuments();
          if (mounted) Navigator.of(context).pop();
        }
        return;
      }
      if (mounted) {
        final incomplete = BankPackageIncompleteDetail.tryParse(e);
        setState(() {
          _isSubmitting = false;
          _incompleteDetail = incomplete;
        });
        if (incomplete != null && widget.doc.importFileId != null) {
          ref.invalidate(bankPackageChecklistProvider(widget.doc.importFileId!));
        } else if (incomplete == null) {
          showErrorDetailsDialog(
            context,
            title: context.l10n.idocBBankEndorseError,
            error: e,
          );
        }
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final doc = widget.doc;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final lk = _lockKey;
    final lockState = lk != null
        ? ref.watch(recordLockControllerProvider(lk))
        : const RecordLockState();

    return RecordLockActivityScope(
      lockKey: lk,
      child: SelectionArea(
        child: AlertDialog(
        title: Row(
          children: [
            const Icon(Icons.verified, color: AppTheme.wcagEmerald),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                context.l10n.idocBBankReceiptTitle(doc.docType),
                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
              ),
            ),
          ],
        ),
        content: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 560),
          child: SingleChildScrollView(
            child: Form(
              key: _formKey,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (lk != null)
                    RecordEditLockBanner(
                      lockKey: lk,
                      onRetryAcquire: () =>
                          ref.read(recordLockControllerProvider(lk).notifier).acquire(),
                    ),
                  if (lk != null && (lockState.isReadOnly || lockState.isIdleWarning))
                    const SizedBox(height: 12),
                  Text(
                    context.l10n.idocBBankReceiptIntro(doc.bankName),
                    style: TextStyle(
                      fontSize: 12,
                      color: isDark ? AppTheme.darkTextSecondary : AppTheme.textStrong,
                    ),
                  ),
                  const SizedBox(height: 12),
                  BankPackageChecklistSection(
                    importFileId: doc.importFileId,
                    incompleteDetail: _incompleteDetail,
                    onOverrideApproved: () => setState(() => _incompleteDetail = null),
                  ),
                  const SizedBox(height: 16),
                TextFormField(
                  controller: _numCtrl,
                  decoration: InputDecoration(
                    labelText: context.l10n.idocBBankReceiptNumLabel(doc.docType),
                    hintText: context.l10n.idocBBankReceiptNumHint,
                    prefixIcon: const Icon(Icons.confirmation_number_outlined),
                    border: const OutlineInputBorder(),
                  ),
                  validator: (v) => v == null || v.trim().isEmpty
                      ? (context.l10n.idocBBankReceiptNumRequired)
                      : null,
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _dateCtrl,
                  decoration: InputDecoration(
                    labelText: context.l10n.idocBBankReceiptDateLabel,
                    prefixIcon: const Icon(Icons.calendar_today_outlined),
                    border: const OutlineInputBorder(),
                  ),
                  validator: (v) => v == null || v.trim().isEmpty
                      ? (context.l10n.idocBBankReceiptDateRequired)
                      : null,
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _notesCtrl,
                  maxLines: 2,
                  decoration: InputDecoration(
                    labelText: context.l10n.idocBBankReceiptNotesLabel,
                    border: const OutlineInputBorder(),
                  ),
                ),
                ],
              ),
            ),
          ),
        ),
        actions: [
          IdocBUi.fit(AppButton(
            label: context.l10n.cancel,
            onPressed: _isSubmitting ? null : () => Navigator.of(context).pop(),
            variant: AppButtonVariant.secondary,
          )),
          IdocBUi.fit(AppButton(
            label: _isSubmitting
                ? context.l10n.idocBBankEndorsing
                : context.l10n.idocBBankEndorseAndLink,
            onPressed: (_isSubmitting || lockState.isReadOnly) ? null : _submit,
            icon: Icons.check,
            isLoading: _isSubmitting,
          )),
        ],
      ),
    ),
    );
  }
}
