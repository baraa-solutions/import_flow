import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/supplier_model.dart';
import 'form/supplier_bank_compliance_section.dart';
import 'form/supplier_contact_fields.dart';
import 'form/supplier_form_controllers.dart';
import 'form/supplier_form_header.dart';
import 'form/supplier_form_submit_helper.dart';
import 'form/supplier_general_info_fields.dart';
import 'form/supplier_trademark_section.dart';

/// نافذة إضافة أو تعديل بيانات المورد الأجنبي (Type B Master Data Dialog)
class SupplierFormDialog extends ConsumerStatefulWidget {
  final SupplierModel? supplierToEdit;

  const SupplierFormDialog({
    super.key,
    this.supplierToEdit,
  });

  static Future<void> show(BuildContext context, {SupplierModel? supplierToEdit}) {
    return showDialog(
      context: context,
      barrierDismissible: false,
      builder: (dialogCtx) => SupplierFormDialog(supplierToEdit: supplierToEdit),
    );
  }

  @override
  ConsumerState<SupplierFormDialog> createState() => _SupplierFormDialogState();
}

class _SupplierFormDialogState extends ConsumerState<SupplierFormDialog> {
  final _formKey = GlobalKey<FormState>();
  late final SupplierFormControllers _controllers;
  bool _isSubmitting = false;

  @override
  void initState() {
    super.initState();
    _controllers = SupplierFormControllers.fromSupplier(widget.supplierToEdit);
  }

  @override
  void dispose() {
    _controllers.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) {
      return;
    }

    setState(() => _isSubmitting = true);
    try {
      final supplier = _controllers.buildSupplierModel(widget.supplierToEdit);
      await SupplierFormSubmitHelper.submit(
        context: context,
        ref: ref,
        supplierToEdit: widget.supplierToEdit,
        supplier: supplier,
      );
    } finally {
      if (mounted) {
        setState(() => _isSubmitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isEditing = widget.supplierToEdit != null;

    return Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: SelectionArea(
        child: SizedBox(
          width: 680,
          height: MediaQuery.of(context).size.height * 0.9,
          child: Column(
            children: [
              // Header Banner
              SupplierFormHeader(isEditing: isEditing),

              // Form Body
              Expanded(
                child: SingleChildScrollView(
                  padding: const EdgeInsetsDirectional.all(24.0),
                  child: Form(
                    key: _formKey,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SupplierGeneralInfoFields(
                          controllers: _controllers,
                          onStateChanged: (fn) => setState(fn),
                        ),
                        const SizedBox(height: 16),
                        SupplierContactFields(controllers: _controllers),
                        const SizedBox(height: 16),
                        SupplierBankComplianceSection(
                          controllers: _controllers,
                          onStateChanged: (fn) => setState(fn),
                        ),
                        const SizedBox(height: 16),
                        SupplierTrademarkSection(
                          controllers: _controllers,
                          onStateChanged: (fn) => setState(fn),
                        ),
                      ],
                    ),
                  ),
                ),
              ),

              // Dialog Action Buttons
              Container(
                padding: const EdgeInsetsDirectional.all(20),
                decoration: BoxDecoration(
                  color: AppTheme.surfaceOf(context),
                  border: Border(top: BorderSide(color: AppTheme.borderOf(context))),
                  borderRadius: const BorderRadiusDirectional.only(
                    bottomStart: Radius.circular(16),
                    bottomEnd: Radius.circular(16),
                  ),
                ),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.end,
                  children: [
                    AppButton(
                      label: l10n.cancelAndCloseBtn,
                      variant: AppButtonVariant.secondary,
                      onPressed: () => Navigator.pop(context),
                    ),
                    const SizedBox(width: 12),
                    AppButton(
                      label: isEditing ? l10n.updateSupplierBtn : l10n.saveSupplierBtn,
                      icon: Icons.check,
                      variant: AppButtonVariant.primary,
                      isLoading: _isSubmitting,
                      onPressed: _isSubmitting ? null : _submit,
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
