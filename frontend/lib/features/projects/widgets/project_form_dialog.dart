import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_companies/providers/import_companies_provider.dart';
import '../../incoterms/providers/incoterms_provider.dart';
import '../../suppliers/providers/suppliers_provider.dart';
import '../models/project_model.dart';
import '../providers/projects_provider.dart';
import 'project_form/project_form_budget_section.dart';
import 'project_form/project_form_parties_section.dart';

/// Modal dialog for creating or editing a Project & Cost Center record.
class ProjectFormDialog extends ConsumerStatefulWidget {
  final ProjectModel? project;

  const ProjectFormDialog({
    super.key,
    this.project,
  });

  /// Shows the project form dialog after verifying master prerequisites.
  static Future<void> show(
    BuildContext context, {
    WidgetRef? ref,
    ProjectModel? project,
  }) async {
    final l10n = context.l10n;
    if (ref != null) {
      final companies = ref.read(importCompaniesProvider).valueOrNull ?? [];
      final suppliers = ref.read(suppliersProvider).valueOrNull ?? [];
      final incoterms = ref.read(incotermsProvider).valueOrNull ?? [];

      if (companies.isEmpty || suppliers.isEmpty || incoterms.isEmpty) {
        AppTheme.snackBar(
          context,
          l10n.projectPrerequisitesMissing,
          severity: AppSeverity.warning,
        );
        return;
      }
    }

    return showDialog<void>(
      context: context,
      barrierDismissible: true,
      builder: (ctx) => ProjectFormDialog(project: project),
    );
  }

  @override
  ConsumerState<ProjectFormDialog> createState() => _ProjectFormDialogState();
}

class _ProjectFormDialogState extends ConsumerState<ProjectFormDialog> {
  final _formKey = GlobalKey<FormState>();

  late final TextEditingController _nameCtrl;
  late final TextEditingController _ownerCtrl;
  late final TextEditingController _budgetCtrl;
  late final TextEditingController _targetEndDateCtrl;
  late final TextEditingController _notesCtrl;

  late Set<int> _selectedCompanyIds;
  int? _selectedSupplierId;
  int? _selectedIncotermId;
  late String _selectedImportType;
  late String _selectedPriority;
  late String _selectedStatus;
  late bool _allowMultiShipment;
  late bool _allowMultiCompany;
  late String _selectedCurrency;
  late Set<String> _selectedCategories;
  bool _isSubmitting = false;

  final List<String> _availableCategories = const [
    'FCL Container',
    'LCL Breakbulk',
    'Air Freight',
    'Bulk Cargo',
    'Multimodal',
    'Courier',
  ];

  late final List<String> _availableCurrencies;

  @override
  void initState() {
    super.initState();
    final p = widget.project;

    _nameCtrl = TextEditingController(text: p?.projectName ?? '');
    _ownerCtrl = TextEditingController(text: p?.projectOwner ?? '');
    _budgetCtrl = TextEditingController(text: p?.totalBudgetUsd?.toString() ?? '');
    _targetEndDateCtrl = TextEditingController(text: p?.targetEndDate ?? '');
    _notesCtrl = TextEditingController(text: p?.notes ?? '');

    _selectedCompanyIds = p != null && p.companyIds.isNotEmpty
        ? p.companyIds.toSet()
        : <int>{};

    _selectedSupplierId = p?.supplierId;
    _selectedIncotermId = p?.incotermId;
    _selectedImportType = p?.importType ?? 'Direct Commercial';
    _selectedPriority = p?.priority ?? 'Medium';
    _selectedStatus = p?.status ?? 'Open';
    _allowMultiShipment = p?.allowMultiShipment ?? true;
    _allowMultiCompany = p?.allowMultiCompany ?? true;

    _selectedCurrency = p?.budgetCurrency ?? 'USD';
    _availableCurrencies = ['USD', 'EUR', 'EGP', 'GBP', 'CNY', 'AED', 'SAR', 'JPY'];
    if (!_availableCurrencies.contains(_selectedCurrency)) {
      _availableCurrencies.insert(0, _selectedCurrency);
    }

    _selectedCategories = p != null && p.shipmentCategory.isNotEmpty
        ? p.shipmentCategory
            .split(',')
            .map((e) => e.trim())
            .where((e) => e.isNotEmpty)
            .toSet()
        : {'FCL Container'};
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _ownerCtrl.dispose();
    _budgetCtrl.dispose();
    _targetEndDateCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final l10n = context.l10n;
    if (!_formKey.currentState!.validate()) return;

    if (_selectedCompanyIds.isEmpty) {
      AppTheme.snackBar(
        context,
        l10n.selectAtLeastOneCompanyError,
        severity: AppSeverity.warning,
      );
      return;
    }
    if (_selectedCategories.isEmpty) {
      AppTheme.snackBar(
        context,
        l10n.selectAtLeastOneCategoryError,
        severity: AppSeverity.warning,
      );
      return;
    }
    if (_selectedSupplierId == null) {
      AppTheme.snackBar(
        context,
        l10n.primarySupplierLabel,
        severity: AppSeverity.warning,
      );
      return;
    }
    if (_selectedIncotermId == null) {
      AppTheme.snackBar(
        context,
        l10n.defaultIncotermLabel,
        severity: AppSeverity.warning,
      );
      return;
    }

    setState(() => _isSubmitting = true);
    try {
      final budget = double.tryParse(_budgetCtrl.text.trim());
      final categoryString = _selectedCategories.join(', ');
      final companyIdsList = _selectedCompanyIds.toList();

      if (widget.project == null) {
        final newModel = ProjectModel(
          projectCode: '',
          projectName: _nameCtrl.text.trim(),
          projectOwner: _ownerCtrl.text.trim(),
          companyId: companyIdsList.first,
          companyIds: companyIdsList,
          supplierId: _selectedSupplierId!,
          incotermId: _selectedIncotermId!,
          importType: _selectedImportType,
          priority: _selectedPriority,
          shipmentCategory: categoryString,
          allowMultiShipment: _allowMultiShipment,
          allowMultiCompany: _allowMultiCompany,
          totalBudgetUsd: budget,
          budgetCurrency: _selectedCurrency,
          targetEndDate: _targetEndDateCtrl.text.trim().isEmpty
              ? null
              : _targetEndDateCtrl.text.trim(),
          notes: _notesCtrl.text.trim().isEmpty ? null : _notesCtrl.text.trim(),
        );
        final ok = await ref.read(projectsProvider.notifier).createProject(newModel);
        if (ok && mounted) Navigator.pop(context);
      } else {
        final updateData = {
          'project_name': _nameCtrl.text.trim(),
          'project_owner': _ownerCtrl.text.trim(),
          'company_id': companyIdsList.first,
          'company_ids': companyIdsList,
          'supplier_id': _selectedSupplierId,
          'incoterm_id': _selectedIncotermId,
          'import_type': _selectedImportType,
          'priority': _selectedPriority,
          'shipment_category': categoryString,
          'allow_multi_shipment': _allowMultiShipment,
          'allow_multi_company': _allowMultiCompany,
          'total_budget_usd': budget,
          'budget_currency': _selectedCurrency,
          'target_end_date': _targetEndDateCtrl.text.trim().isEmpty
              ? null
              : _targetEndDateCtrl.text.trim(),
          'status': _selectedStatus,
          'notes': _notesCtrl.text.trim().isEmpty ? null : _notesCtrl.text.trim(),
        };
        final ok = await ref
            .read(projectsProvider.notifier)
            .updateProject(widget.project!.projectId!, updateData);
        if (ok && mounted) Navigator.pop(context);
      }
    } finally {
      if (mounted) {
        setState(() => _isSubmitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final companies = ref.watch(importCompaniesProvider).valueOrNull ?? [];
    final suppliers = ref.watch(suppliersProvider).valueOrNull ?? [];
    final incoterms = ref.watch(incotermsProvider).valueOrNull ?? [];

    final title = widget.project == null
        ? l10n.createProjectDialogTitle
        : l10n.editProjectDialogTitle(widget.project!.projectCode);

    return SelectionArea(
      child: AlertDialog(
        title: Text(title),
        content: SizedBox(
          width: 650,
          child: Form(
            key: _formKey,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  TextFormField(
                    controller: _nameCtrl,
                    decoration: InputDecoration(
                      labelText: l10n.projectNameLabel,
                      hintText: l10n.projectNameHint,
                      suffixIcon: IconButton(
                        icon: const Icon(Icons.copy_rounded, size: 16),
                        tooltip: l10n.projectsCopyFieldTooltip,
                        onPressed: () => CopyHelper.copy(context, _nameCtrl.text),
                      ),
                    ),
                    validator: (v) =>
                        v == null || v.trim().isEmpty ? l10n.requiredField : null,
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _ownerCtrl,
                    decoration: InputDecoration(
                      labelText: l10n.projectOwnerLabelField,
                      hintText: l10n.projectOwnerHint,
                      suffixIcon: IconButton(
                        icon: const Icon(Icons.copy_rounded, size: 16),
                        tooltip: l10n.projectsCopyFieldTooltip,
                        onPressed: () => CopyHelper.copy(context, _ownerCtrl.text),
                      ),
                    ),
                    validator: (v) =>
                        v == null || v.trim().isEmpty ? l10n.requiredField : null,
                  ),
                  const SizedBox(height: 14),

                  // Parties Section
                  ProjectFormPartiesSection(
                    companies: companies,
                    suppliers: suppliers,
                    incoterms: incoterms,
                    selectedCompanyIds: _selectedCompanyIds,
                    onToggleCompanyId: (id) {
                      setState(() {
                        if (_selectedCompanyIds.contains(id)) {
                          if (_selectedCompanyIds.length > 1) {
                            _selectedCompanyIds.remove(id);
                          }
                        } else {
                          _selectedCompanyIds.add(id);
                        }
                      });
                    },
                    selectedSupplierId: _selectedSupplierId,
                    onSupplierChanged: (v) => setState(() => _selectedSupplierId = v),
                    selectedIncotermId: _selectedIncotermId,
                    onIncotermChanged: (v) => setState(() => _selectedIncotermId = v),
                    selectedImportType: _selectedImportType,
                    onImportTypeChanged: (v) =>
                        setState(() => _selectedImportType = v ?? 'Direct Commercial'),
                    selectedPriority: _selectedPriority,
                    onPriorityChanged: (v) =>
                        setState(() => _selectedPriority = v ?? 'Medium'),
                  ),
                  const SizedBox(height: 14),

                  // Budget & Classification Section
                  ProjectFormBudgetSection(
                    selectedStatus: _selectedStatus,
                    onStatusChanged: (v) =>
                        setState(() => _selectedStatus = v ?? 'Open'),
                    availableCategories: _availableCategories,
                    selectedCategories: _selectedCategories,
                    onToggleCategory: (cat) {
                      setState(() {
                        if (_selectedCategories.contains(cat)) {
                          if (_selectedCategories.length > 1) {
                            _selectedCategories.remove(cat);
                          }
                        } else {
                          _selectedCategories.add(cat);
                        }
                      });
                    },
                    budgetCtrl: _budgetCtrl,
                    selectedCurrency: _selectedCurrency,
                    availableCurrencies: _availableCurrencies,
                    onCurrencyChanged: (v) {
                      if (v != null) setState(() => _selectedCurrency = v);
                    },
                    targetEndDateCtrl: _targetEndDateCtrl,
                    onTargetEndDateChanged: (d) {
                      setState(() {
                        _targetEndDateCtrl.text =
                            d != null ? AppDatePickerField.format(d) : '';
                      });
                    },
                    allowMultiShipment: _allowMultiShipment,
                    onAllowMultiShipmentChanged: (v) =>
                        setState(() => _allowMultiShipment = v ?? true),
                    allowMultiCompany: _allowMultiCompany,
                    onAllowMultiCompanyChanged: (v) =>
                        setState(() => _allowMultiCompany = v ?? true),
                    notesCtrl: _notesCtrl,
                  ),
                ],
              ),
            ),
          ),
        ),
        actions: [
          AppButton(
            label: l10n.cancel,
            variant: AppButtonVariant.secondary,
            onPressed: () => Navigator.pop(context),
          ),
          AppButton(
            label: widget.project == null
                ? l10n.createProjectSubmitBtn
                : l10n.saveChangesSubmitBtn,
            variant: AppButtonVariant.primary,
            isLoading: _isSubmitting,
            onPressed: _isSubmitting ? null : _submit,
          ),
        ],
      ),
    );
  }
}
