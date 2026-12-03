import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/app_date_picker_field.dart';
import '../../../core/widgets/custom_text_field.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../../../core/widgets/standard_form_action_bar.dart';
import '../../import_files/models/import_file_model.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../vendor_quality_provider.dart';

/// Modal dialog for recording a new vendor quality assessment and PSI.
/// Linked with Import Files & PO selector. Strict < 250 lines.
class NewVendorAssessmentDialog extends ConsumerStatefulWidget {
  const NewVendorAssessmentDialog({super.key});

  static Future<void> show(BuildContext context) {
    return showDialog<void>(
      context: context,
      builder: (ctx) => const NewVendorAssessmentDialog(),
    );
  }

  @override
  ConsumerState<NewVendorAssessmentDialog> createState() =>
      _NewVendorAssessmentDialogState();
}

class _NewVendorAssessmentDialogState
    extends ConsumerState<NewVendorAssessmentDialog> {
  final _vendorNameController = TextEditingController();
  final _qualityController = TextEditingController(text: '95.0');
  final _timelinessController = TextEditingController(text: '90.0');
  final _docsController = TextEditingController(text: '95.0');
  final _complianceController = TextEditingController(text: '90.0');

  int? _selectedFileId;
  int? _selectedSupplierId;
  int? _selectedPoId;

  String _agency = 'SGS';
  DateTime? _inspectionDate = DateTime.now();
  bool _isSaving = false;

  @override
  void dispose() {
    _vendorNameController.dispose();
    _qualityController.dispose();
    _timelinessController.dispose();
    _docsController.dispose();
    _complianceController.dispose();
    super.dispose();
  }

  void _onShipmentSelected(ImportFileModel? file) {
    if (file == null) return;
    setState(() {
      _selectedFileId = file.importFileId;
      _selectedSupplierId = file.supplierId;
      _selectedPoId = (file.poIds != null && file.poIds!.isNotEmpty)
          ? file.poIds!.first
          : null;
      _vendorNameController.text = file.supplierName;
    });
  }

  Future<void> _handleSubmit() async {
    if (_vendorNameController.text.trim().isEmpty) return;
    final q = double.tryParse(_qualityController.text.trim()) ?? 100.0;
    final t = double.tryParse(_timelinessController.text.trim()) ?? 100.0;
    final d = double.tryParse(_docsController.text.trim()) ?? 100.0;
    final c = double.tryParse(_complianceController.text.trim()) ?? 100.0;

    setState(() => _isSaving = true);
    try {
      await ref.read(vendorQualityActionsProvider).createAssessment({
        'vendor_name': _vendorNameController.text.trim(),
        'vendor_id': _selectedSupplierId,
        'import_file_id': _selectedFileId,
        'purchase_order_id': _selectedPoId,
        'inspection_agency': _agency,
        'inspection_date': _inspectionDate?.toIso8601String().substring(0, 10),
        'quality_score': q,
        'delivery_timeliness_score': t,
        'documentation_accuracy_score': d,
        'compliance_score': c,
      });
      if (mounted) Navigator.of(context).pop();
    } finally {
      if (mounted) setState(() => _isSaving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final filesAsync = ref.watch(importFilesProvider);
    final screenSize = MediaQuery.sizeOf(context);

    final agencyOptions = [
      SearchableDropdownItem(value: 'SGS', label: l10n.vendorAssessmentAgencySgs),
      SearchableDropdownItem(value: 'BUREAU_VERITAS', label: l10n.vendorAssessmentAgencyBureauVeritas),
      SearchableDropdownItem(value: 'COTECNA', label: l10n.vendorAssessmentAgencyCotecna),
      SearchableDropdownItem(value: 'TUV', label: l10n.vendorAssessmentAgencyTuv),
      SearchableDropdownItem(value: 'INTERTEK', label: l10n.vendorAssessmentAgencyIntertek),
      SearchableDropdownItem(value: 'INTERNAL_QA', label: l10n.vendorAssessmentAgencyInternalQa),
    ];

    final shipmentOptions = filesAsync.maybeWhen(
      data: (files) => files
          .map((f) => SearchableDropdownItem<int?>(
                value: f.importFileId,
                label: '${f.importFileCode} - ${f.supplierName}',
              ))
          .toList(),
      orElse: () => <SearchableDropdownItem<int?>>[],
    );

    return Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusLg)),
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxWidth: math.min(680.0, screenSize.width * 0.9),
          maxHeight: screenSize.height * 0.85,
        ),
        child: SelectionArea(
          child: Padding(
            padding: EdgeInsetsDirectional.all(density.byDensity(24.0, 16.0, 12.0)),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    l10n.vendorAssessmentDialogTitle,
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(18),
                      fontWeight: FontWeight.bold,
                      color: AppTheme.textPrimaryOf(context),
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    l10n.vendorAssessmentDialogSubtitle,
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(12),
                      color: AppTheme.textSecondaryOf(context),
                    ),
                  ),
                  const Divider(height: 24),

                  // Optional linked shipment selector
                  if (shipmentOptions.isNotEmpty) ...[
                    SearchableDropdownField<int?>(
                      labelText: l10n.vendorQualitySelectShipmentLabel,
                      value: _selectedFileId,
                      items: shipmentOptions,
                      onChanged: (id) {
                        if (id == null) return;
                        final files = filesAsync.value ?? [];
                        final match = files.firstWhere((f) => f.importFileId == id);
                        _onShipmentSelected(match);
                      },
                    ),
                    const SizedBox(height: 12),
                  ],

                  CustomTextField(
                    controller: _vendorNameController,
                    label: l10n.vendorAssessmentVendorNameLabel,
                    isRequired: true,
                  ),
                  const SizedBox(height: 12),
                  SearchableDropdownField<String>(
                    labelText: l10n.vendorAssessmentAgencyLabel,
                    value: _agency,
                    items: agencyOptions,
                    onChanged: (v) => setState(() => _agency = v ?? 'SGS'),
                  ),
                  const SizedBox(height: 12),
                  AppDatePickerField(
                    label: l10n.vendorAssessmentInspectionDateLabel,
                    value: _inspectionDate,
                    onChanged: (d) => setState(() => _inspectionDate = d),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: CustomTextField(
                          controller: _qualityController,
                          label: l10n.vendorAssessmentQualityScoreLabel,
                          keyboardType: TextInputType.number,
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: CustomTextField(
                          controller: _timelinessController,
                          label: l10n.vendorAssessmentTimelinessScoreLabel,
                          keyboardType: TextInputType.number,
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: CustomTextField(
                          controller: _docsController,
                          label: l10n.vendorAssessmentDocsScoreLabel,
                          keyboardType: TextInputType.number,
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: CustomTextField(
                          controller: _complianceController,
                          label: l10n.vendorAssessmentComplianceScoreLabel,
                          keyboardType: TextInputType.number,
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 24),
                  StandardFormActionBar(
                    isSaving: _isSaving,
                    submitLabel: l10n.vendorAssessmentSubmitBtn,
                    closeLabel: l10n.vendorAssessmentCancelBtn,
                    onSubmit: _handleSubmit,
                    onClose: () => Navigator.of(context).pop(),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
