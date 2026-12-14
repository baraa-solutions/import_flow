import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../auth/providers/auth_provider.dart';
import '../../auth/providers/current_permissions_provider.dart';
import 'idoc_ui.dart';

/// Server-backed check for whether the signed-in user can approve material exceptions.
///
/// Denies by default while permissions are loading or failed.
bool isMaterialExceptionAuthorized(WidgetRef ref) {
  final authState = ref.watch(authProvider);
  final permAsync = ref.watch(currentPermissionsProvider);
  return permAsync.maybeWhen(
    data: (permSet) => permSet.canApproveMaterialException(
      fallbackRole: authState.user?.role,
    ),
    orElse: () => false,
  );
}

/// Shared modal dialog for approving a material discrepancy exception with mandatory
/// justification (>= 5 characters) across COO/EUR.1, Inspection (ILAC/COC), and Invoice-BL.
class MaterialExceptionDialog extends StatefulWidget {
  final String? summaryText;
  final String? initialNotes;
  final bool includeNotes;
  final Future<void> Function(String reason, String? notes) onSubmit;

  const MaterialExceptionDialog({
    super.key,
    this.summaryText,
    this.initialNotes,
    this.includeNotes = false,
    required this.onSubmit,
  });

  static Future<bool> show(
    BuildContext context, {
    String? summaryText,
    String? initialNotes,
    bool includeNotes = false,
    required Future<void> Function(String reason, String? notes) onSubmit,
  }) async {
    final result = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (_) => MaterialExceptionDialog(
        summaryText: summaryText,
        initialNotes: initialNotes,
        includeNotes: includeNotes,
        onSubmit: onSubmit,
      ),
    );
    return result == true;
  }

  @override
  State<MaterialExceptionDialog> createState() => _MaterialExceptionDialogState();
}

class _MaterialExceptionDialogState extends State<MaterialExceptionDialog> {
  final _formKey = GlobalKey<FormState>();
  final _reasonCtrl = TextEditingController();
  late final TextEditingController _notesCtrl;
  bool _isSubmitting = false;
  Object? _submitError;

  @override
  void initState() {
    super.initState();
    _notesCtrl = TextEditingController(text: widget.initialNotes ?? '');
  }

  @override
  void dispose() {
    _reasonCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _handleSubmit() async {
    if (_isSubmitting) return;
    if (!_formKey.currentState!.validate()) return;

    setState(() {
      _isSubmitting = true;
      _submitError = null;
    });

    try {
      final notes = widget.includeNotes ? _notesCtrl.text.trim() : null;
      await widget.onSubmit(
        _reasonCtrl.text.trim(),
        (notes != null && notes.isNotEmpty) ? notes : null,
      );
      if (!mounted) return;
      Navigator.of(context).pop(true);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isSubmitting = false;
        _submitError = e;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return SelectionArea(
      child: AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        titlePadding: const EdgeInsetsDirectional.fromSTEB(20, 16, 12, 8),
        contentPadding: const EdgeInsetsDirectional.fromSTEB(20, 8, 20, 12),
        title: Row(
          children: [
            Container(
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(
                color: AppTheme.crimson.withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(8),
              ),
              child: const Icon(
                Icons.verified_user_outlined,
                color: AppTheme.crimson,
                size: 22,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                l10n.materialExceptionDialogTitle,
                style: TextStyle(
                  fontSize: 15.5,
                  fontWeight: FontWeight.bold,
                  color: AppTheme.textPrimaryOf(context),
                ),
              ),
            ),
            IconButton(
              icon: Icon(Icons.close, color: AppTheme.textMutedOf(context), size: 20),
              tooltip: l10n.cancel,
              onPressed: _isSubmitting ? null : () => Navigator.of(context).pop(false),
            ),
          ],
        ),
        content: SizedBox(
          width: 480,
          child: SingleChildScrollView(
            child: Form(
              key: _formKey,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: AppTheme.severityBackgroundOf(context, AppSeverity.warning),
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(
                        color: AppTheme.orange.withValues(alpha: 0.5),
                      ),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          l10n.materialExceptionDialogSubtitle,
                          style: TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w600,
                            color: AppTheme.textPrimaryOf(context),
                          ),
                        ),
                        if (widget.summaryText != null && widget.summaryText!.trim().isNotEmpty) ...[
                          const SizedBox(height: 6),
                          Text(
                            widget.summaryText!.trim(),
                            style: TextStyle(
                              fontSize: 12,
                              color: AppTheme.textSecondaryOf(context),
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                  if (_submitError != null) ...[
                    const SizedBox(height: 12),
                    Container(
                      key: const Key('materialExceptionErrorBanner'),
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: AppTheme.severityBackgroundOf(context, AppSeverity.danger),
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: AppTheme.crimson),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.error_outline, color: AppTheme.crimson, size: 18),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              ApiErrorText.of(l10n, _submitError),
                              style: const TextStyle(
                                color: AppTheme.crimson,
                                fontSize: 12.5,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                  const SizedBox(height: 14),
                  TextFormField(
                    key: const Key('materialExceptionReasonField'),
                    controller: _reasonCtrl,
                    maxLines: 3,
                    enabled: !_isSubmitting,
                    decoration: InputDecoration(
                      labelText: l10n.materialExceptionReasonLabel,
                      hintText: l10n.materialExceptionReasonHint,
                      border: const OutlineInputBorder(),
                      filled: true,
                      fillColor: AppTheme.surfaceOf(context),
                      prefixIcon: const Icon(Icons.admin_panel_settings_outlined, color: AppTheme.crimson),
                    ),
                    validator: (value) {
                      final trimmed = value?.trim() ?? '';
                      if (trimmed.isEmpty) {
                        return l10n.materialExceptionReasonRequired;
                      }
                      if (trimmed.length < 5) {
                        return l10n.materialExceptionReasonMinLength;
                      }
                      return null;
                    },
                  ),
                  if (widget.includeNotes) ...[
                    const SizedBox(height: 12),
                    TextFormField(
                      key: const Key('materialExceptionNotesField'),
                      controller: _notesCtrl,
                      maxLines: 2,
                      enabled: !_isSubmitting,
                      decoration: InputDecoration(
                        labelText: l10n.materialExceptionNotesLabel,
                        border: const OutlineInputBorder(),
                        filled: true,
                        fillColor: AppTheme.surfaceOf(context),
                        prefixIcon: const Icon(Icons.notes_outlined),
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
        actions: [
          IdocUi.fit(
            AppButton(
              key: const Key('materialExceptionCancelBtn'),
              label: l10n.cancel,
              variant: AppButtonVariant.ghost,
              onPressed: _isSubmitting ? null : () => Navigator.of(context).pop(false),
            ),
          ),
          IdocUi.fit(
            AppButton(
              key: const Key('materialExceptionSubmitBtn'),
              label: l10n.materialExceptionSubmitBtn,
              icon: Icons.verified_user_outlined,
              variant: AppButtonVariant.danger,
              isLoading: _isSubmitting,
              onPressed: _isSubmitting ? null : _handleSubmit,
            ),
          ),
        ],
      ),
    );
  }
}

/// Shared governance banner & permission-gated trigger button rendered on document
/// verification tabs when material discrepancies block standard certification.
class MaterialExceptionBanner extends ConsumerWidget {
  final bool hasDiscrepancies;
  final bool isExceptionApproved;
  final String? approvedBy;
  final String? approvedReason;
  final String? summaryText;
  final String? initialNotes;
  final bool includeNotes;
  final bool isBusy;
  final Future<void> Function(String reason, String? notes)? onApproveException;
  final VoidCallback? onApproved;

  const MaterialExceptionBanner({
    super.key,
    required this.hasDiscrepancies,
    this.isExceptionApproved = false,
    this.approvedBy,
    this.approvedReason,
    this.summaryText,
    this.initialNotes,
    this.includeNotes = false,
    this.isBusy = false,
    required this.onApproveException,
    this.onApproved,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;

    if (isExceptionApproved) {
      return Container(
        key: const Key('materialExceptionApprovedBanner'),
        padding: const EdgeInsets.all(14),
        margin: const EdgeInsets.only(bottom: 12),
        decoration: BoxDecoration(
          color: AppTheme.severityBackgroundOf(context, AppSeverity.success),
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: AppTheme.emerald, width: 1.5),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.verified_user, color: AppTheme.emerald, size: 20),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    l10n.materialExceptionApprovedBannerTitle,
                    style: const TextStyle(
                      color: AppTheme.emerald,
                      fontWeight: FontWeight.bold,
                      fontSize: 13,
                    ),
                  ),
                ),
              ],
            ),
            if ((approvedBy != null && approvedBy!.trim().isNotEmpty) ||
                (approvedReason != null && approvedReason!.trim().isNotEmpty)) ...[
              const SizedBox(height: 6),
              Text(
                [
                  if (approvedBy != null && approvedBy!.trim().isNotEmpty) approvedBy!.trim(),
                  if (approvedReason != null && approvedReason!.trim().isNotEmpty) approvedReason!.trim(),
                ].join(' — '),
                style: TextStyle(
                  fontSize: 12,
                  color: AppTheme.textPrimaryOf(context),
                ),
              ),
            ],
          ],
        ),
      );
    }

    if (!hasDiscrepancies || onApproveException == null) {
      return const SizedBox.shrink();
    }

    final authorized = isMaterialExceptionAuthorized(ref);

    return Container(
      key: const Key('materialExceptionBlockedBanner'),
      padding: const EdgeInsets.all(14),
      margin: const EdgeInsets.only(bottom: 12),
      decoration: BoxDecoration(
        color: AppTheme.severityBackgroundOf(context, AppSeverity.danger),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.crimson, width: 1.5),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.block, color: AppTheme.crimson, size: 22),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  l10n.materialExceptionBlockedTitle,
                  style: const TextStyle(
                    color: AppTheme.crimson,
                    fontWeight: FontWeight.bold,
                    fontSize: 13,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  l10n.materialExceptionBlockedDesc,
                  style: TextStyle(
                    color: AppTheme.textPrimaryOf(context),
                    fontSize: 12,
                  ),
                ),
                const SizedBox(height: 10),
                if (authorized)
                  IdocUi.fit(
                    AppButton(
                      key: const Key('openMaterialExceptionDialogBtn'),
                      label: l10n.materialExceptionApproveBtn,
                      icon: Icons.verified_user_outlined,
                      variant: AppButtonVariant.danger,
                      size: AppButtonSize.small,
                      isLoading: isBusy,
                      onPressed: isBusy
                          ? null
                          : () async {
                              final ok = await MaterialExceptionDialog.show(
                                context,
                                summaryText: summaryText,
                                initialNotes: initialNotes,
                                includeNotes: includeNotes,
                                onSubmit: onApproveException!,
                              );
                              if (ok && context.mounted) {
                                ScaffoldMessenger.of(context).showSnackBar(
                                  AppTheme.snackBar(
                                    context,
                                    l10n.materialExceptionSuccessToast,
                                    severity: AppSeverity.success,
                                  ),
                                );
                                onApproved?.call();
                              }
                            },
                    ),
                  )
                else
                  Text(
                    l10n.materialExceptionRequiresAuthorityHint,
                    key: const Key('materialExceptionNoAuthorityHint'),
                    style: TextStyle(
                      color: AppTheme.textSecondaryOf(context),
                      fontSize: 12,
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
