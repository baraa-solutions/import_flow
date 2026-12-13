import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'package:frontend/core/theme/app_theme.dart';
import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/widgets/app_date_picker_field.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/custom_text_field.dart';
import '../../auth/providers/auth_provider.dart';
import '../../experience_guide/widgets/add_guide_entry_dialog.dart';
import '../../import_files/models/import_file_model.dart';
import '../../warehouse_receiving/widgets/ops_ui_kit.dart';
import '../models/file_closure_model.dart';
import '../providers/file_closure_provider.dart';
import 'closure_alert_boxes.dart';
import 'closure_archival_form_fields.dart';
import 'closure_certificate_export_helper.dart';
import 'closure_certificate_preview_card.dart';
import 'closure_six_pillars_strip.dart';
import 'closure_success_view.dart';

export 'closure_six_pillars_strip.dart';

/// Desktop-oriented modal dialog for CLO-04 Official File Closure & Digital Archive.
///
/// The server evaluates the closure gate (precheck) and re-evaluates it on close: this
/// dialog only DISPLAYS the server checklist and never sends user-edited flags as truth.
class OfficialFileClosureDialog extends ConsumerStatefulWidget {
  final ImportFileModel file;

  const OfficialFileClosureDialog({
    super.key,
    required this.file,
  });

  static Future<bool?> show(
    BuildContext context, {
    required ImportFileModel file,
  }) {
    return showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => OfficialFileClosureDialog(file: file),
    );
  }

  @override
  ConsumerState<OfficialFileClosureDialog> createState() => _OfficialFileClosureDialogState();
}

class _OfficialFileClosureDialogState extends ConsumerState<OfficialFileClosureDialog> {
  final _formKey = GlobalKey<FormState>();

  late final TextEditingController _auditorController;
  late final TextEditingController _archiveLocationController;
  late final TextEditingController _notesController;
  late final TextEditingController _overrideReasonController;
  DateTime? _expectedResolutionDate;

  bool _isLoading = true;
  bool _isSubmitting = false;
  Object? _loadError;
  ClosurePrecheckResponseModel? _precheck;
  OfficialClosureCertificateResponseModel? _certificate;

  ClosurePillars get _pillars => ClosurePillars.fromStatus(_precheck?.checklistStatus ?? const {});

  @override
  void initState() {
    super.initState();
    final user = ref.read(authProvider).user;
    _auditorController = TextEditingController(text: user?.username ?? '');
    _archiveLocationController = TextEditingController();
    _notesController = TextEditingController();
    _overrideReasonController = TextEditingController();
    _loadPrecheck();
  }

  @override
  void dispose() {
    _auditorController.dispose();
    _archiveLocationController.dispose();
    _notesController.dispose();
    _overrideReasonController.dispose();
    super.dispose();
  }

  Future<void> _loadPrecheck() async {
    setState(() {
      _isLoading = true;
      _loadError = null;
    });

    try {
      final precheck = await ref.read(fileClosureProvider.notifier).fetchClosurePrecheck(widget.file.importFileId);
      if (!mounted) return;
      setState(() {
        _precheck = precheck;
        _isLoading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isLoading = false;
        _loadError = e;
      });
    }
  }

  Future<void> _handleExportCertificate() async {
    final cert = _certificate;
    if (cert == null) return;
    await ClosureCertificateExportHelper.exportCertificate(
      context: context,
      cert: cert,
      precheck: _precheck,
      pillars: _pillars,
      defaultFileCode: widget.file.importFileCode,
    );
  }

  Future<void> _handleConfirmClosure() async {
    if (!_formKey.currentState!.validate()) return;
    final l10n = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    if (_precheck != null && !_precheck!.canClose) {
      messenger.showSnackBar(
        AppTheme.snackBar(context, l10n.closureCannotCloseSnack),
      );
      return;
    }

    setState(() => _isSubmitting = true);

    try {
      final payload = {
        'import_file_id': widget.file.importFileId,
        'auditor_name': _auditorController.text.trim(),
        'archive_location': _archiveLocationController.text.trim(),
        'archival_notes': _notesController.text.trim(),
        'closure_checklist': ClosureChecklistModel.fromStatusMap(_precheck?.checklistStatus ?? const {}).toJson(),
        'is_draft': false,
        if (_overrideReasonController.text.trim().isNotEmpty)
          'override_reason': _overrideReasonController.text.trim(),
        if (_expectedResolutionDate != null)
          'expected_resolution_date': _expectedResolutionDate!.toIso8601String().substring(0, 10),
      };

      final certificate = await ref.read(fileClosureProvider.notifier).officialCloseImportFile(payload);

      if (!mounted) return;
      setState(() {
        _certificate = certificate;
        _isSubmitting = false;
      });
      messenger.showSnackBar(
        AppTheme.snackBar(context, l10n.closureOfficialSuccess(certificate.importFileCode, certificate.closureCode)),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _isSubmitting = false);
      messenger.showSnackBar(
        AppTheme.snackBar(context, ApiErrorText.of(l10n, e)),
      );
    }
  }

  void _openLessonDialog() {
    showDialog(
      context: context,
      builder: (dCtx) => SelectionArea(
        child: AddGuideEntryDialog(
          initialSupplier: widget.file.supplierName,
          initialHsCode: widget.file.hsCode,
          initialCategory: widget.file.productCategory,
          initialDestinationPort: widget.file.portOfDischarge,
          initialIncoterm: widget.file.incotermCode,
          initialImportFileReference: widget.file.importFileCode,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isDark = AppTheme.isDark(context);

    return Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
      child: SelectionArea(
        child: Container(
          width: (MediaQuery.of(context).size.width - 32).clamp(320.0, 860.0),
          constraints: BoxConstraints(maxHeight: (MediaQuery.of(context).size.height - 48).clamp(360.0, 740.0)),
          padding: const EdgeInsetsDirectional.all(24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _buildHeader(isDark),
              const SizedBox(height: 16),
              const Divider(height: 1),
              const SizedBox(height: 16),
              Expanded(
                child: _certificate != null
                    ? ClosureSuccessView(
                        certificate: _certificate!,
                        onExportCertificate: _handleExportCertificate,
                        onOpenLessonDialog: _openLessonDialog,
                      )
                    : _isLoading
                        ? OpsLoadingView(message: l10n.closureLoadingPillars)
                        : _loadError != null
                            ? _buildErrorView()
                            : _buildMainContent(isDark),
              ),
              const SizedBox(height: 16),
              const Divider(height: 1),
              const SizedBox(height: 16),
              _buildActionsRow(),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildHeader(bool isDark) {
    final l10n = context.l10n;
    return Row(
      children: [
        Container(
          padding: const EdgeInsetsDirectional.all(10),
          decoration: BoxDecoration(
            color: AppTheme.flatEmerald.withValues(alpha: 0.12),
            shape: BoxShape.circle,
          ),
          child: const Icon(Icons.verified_rounded, color: AppTheme.flatEmerald, size: 26),
        ),
        const SizedBox(width: 14),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(l10n.closureDialogTitle, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
              const SizedBox(height: 2),
              Text(
                l10n.closureDialogSubtitle(
                  widget.file.importFileCode,
                  widget.file.supplierName.isNotEmpty ? widget.file.supplierName : '-',
                  widget.file.status,
                ),
                style: TextStyle(
                  fontSize: 12,
                  color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal.withValues(alpha: 0.7),
                ),
              ),
            ],
          ),
        ),
        IconButton(
          onPressed: _isSubmitting ? null : () => Navigator.of(context).pop(_certificate != null),
          icon: const Icon(Icons.close),
          tooltip: l10n.closureCloseTooltip,
        ),
      ],
    );
  }

  Widget _buildErrorView() {
    final l10n = context.l10n;
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          OpsStateView.error(
            message: l10n.closurePrecheckFailed(ApiErrorText.of(l10n, _loadError)),
          ),
          AppButton(
            key: const Key('closureRetryPrecheckBtn'),
            label: l10n.closureRetryBtn,
            icon: Icons.refresh,
            onPressed: _loadPrecheck,
          ),
        ],
      ),
    );
  }

  Widget _buildMainContent(bool isDark) {
    final l10n = context.l10n;
    final precheck = _precheck!;
    final blocking = precheck.blockingTexts(l10n);
    final warnings = precheck.warningTexts(l10n);

    return Form(
      key: _formKey,
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            ClosureSixPillarsStrip(pillars: _pillars),
            const SizedBox(height: 14),
            if (blocking.isNotEmpty) ...[
              ClosureAlertBox(title: l10n.closureBlockingTitle, items: blocking, isError: true),
              const SizedBox(height: 12),
            ],
            if (precheck.openSupplierRefunds.isNotEmpty) ...[
              ClosureAlertBox(
                title: Localizations.localeOf(context).languageCode == 'ar'
                    ? 'مرتجعات موردين مفتوحة (${precheck.openSupplierRefunds.length})'
                    : 'Open Supplier Refunds (${precheck.openSupplierRefunds.length})',
                items: precheck.openSupplierRefunds
                    .map((r) => '${r['refund_code']}: ${r['amount']} ${r['currency']} — ${r['bank_name'] ?? '-'} (${r['swift_reference_no']}) [${r['status']}]')
                    .toList(),
                isError: false,
              ),
              const SizedBox(height: 10),
            ],
            if (warnings.isNotEmpty) ...[
              ClosureAlertBox(title: l10n.closureWarningsTitle, items: warnings, isError: false),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    flex: 2,
                    child: CustomTextField(
                      controller: _overrideReasonController,
                      label: Localizations.localeOf(context).languageCode == 'ar'
                          ? 'سبب الإغلاق مع بنود معلّقة'
                          : 'Pending Items Override Reason',
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: AppDatePickerField(
                      label: Localizations.localeOf(context).languageCode == 'ar'
                          ? 'تاريخ التسوية المتوقع'
                          : 'Expected Resolution Date',
                      value: _expectedResolutionDate,
                      onChanged: (d) => setState(() => _expectedResolutionDate = d),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
            ],
            ClosureCertificatePreviewCard(precheck: precheck),
            const SizedBox(height: 14),
            ClosureArchivalFormFields(
              auditorController: _auditorController,
              archiveLocationController: _archiveLocationController,
              notesController: _notesController,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildActionsRow() {
    final l10n = context.l10n;
    if (_certificate != null) {
      return Align(
        alignment: AlignmentDirectional.centerEnd,
        child: AppButton(
          key: const Key('closureDoneBtn'),
          label: l10n.closureDoneBtn,
          variant: AppButtonVariant.success,
          icon: Icons.check,
          onPressed: () => Navigator.of(context).pop(true),
        ),
      );
    }
    final canClose = _precheck?.canClose ?? false;

    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        AppButton(
          key: const Key('cancelClosureBtn'),
          label: l10n.cancel,
          icon: Icons.close,
          variant: AppButtonVariant.secondary,
          onPressed: _isSubmitting ? null : () => Navigator.of(context).pop(false),
        ),
        AppButton(
          key: const Key('confirmOfficialClosureBtn'),
          label: _isSubmitting
              ? l10n.closureSubmittingLabel
              : canClose
                  ? ((_precheck?.requiresPendingOverride ?? false)
                      ? (Localizations.localeOf(context).languageCode == 'ar'
                          ? 'إغلاق مع بنود معلّقة'
                          : 'Close With Pending Items')
                      : l10n.closureConfirmBtn)
                  : l10n.closureUnavailableBtn,
          variant: (_precheck?.requiresPendingOverride ?? false)
              ? AppButtonVariant.warning
              : AppButtonVariant.success,
          icon: Icons.lock_person_rounded,
          isLoading: _isSubmitting,
          onPressed: (_isSubmitting || !canClose) ? null : _handleConfirmClosure,
        ),
      ],
    );
  }
}
