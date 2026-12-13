import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/import_company_model.dart';
import '../providers/import_companies_provider.dart';
import 'form/company_compliance_fields.dart';
import 'form/company_contact_fields.dart';
import 'form/company_form_controllers.dart';
import 'form/company_form_header.dart';
import 'form/company_nafeza_token_fields.dart';
import 'form/company_registration_fields.dart';
import 'form/company_trademark_fields.dart';

/// نافذة إضافة أو تعديل بيانات الشركة المستوردة (Type B Master Data Dialog)
class ImportCompanyFormDialog extends ConsumerStatefulWidget {
  final ImportCompanyModel? companyToEdit;

  const ImportCompanyFormDialog({
    super.key,
    this.companyToEdit,
  });

  static Future<void> show(BuildContext context, [ImportCompanyModel? companyToEdit]) {
    return showDialog(
      context: context,
      barrierDismissible: true,
      builder: (dialogCtx) => ImportCompanyFormDialog(companyToEdit: companyToEdit),
    );
  }

  @override
  ConsumerState<ImportCompanyFormDialog> createState() => _ImportCompanyFormDialogState();
}

class _ImportCompanyFormDialogState extends ConsumerState<ImportCompanyFormDialog> {
  final _formKey = GlobalKey<FormState>();
  late final CompanyFormControllers _controllers;
  bool _isSubmitting = false;

  @override
  void initState() {
    super.initState();
    _controllers = CompanyFormControllers.fromCompany(widget.companyToEdit);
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
    final company = _controllers.buildCompanyModel(widget.companyToEdit);

    try {
      String? errorMessage;
      if (widget.companyToEdit != null && widget.companyToEdit!.companyId != null) {
        errorMessage = await ref.read(importCompaniesProvider.notifier).updateCompany(widget.companyToEdit!.companyId!, company);
      } else {
        errorMessage = await ref.read(importCompaniesProvider.notifier).createCompany(company);
      }

      if (errorMessage == null) {
        if (mounted) Navigator.pop(context);
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            AppTheme.snackBar(
              context,
              errorMessage,
              severity: AppSeverity.danger,
            ),
          );
        }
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
    final isEditing = widget.companyToEdit != null;

    return Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: SelectionArea(
        child: SizedBox(
          width: 680,
          height: MediaQuery.of(context).size.height * 0.9,
          child: Column(
            children: [
              CompanyFormHeader(
                isEditing: isEditing,
                onClose: () => Navigator.pop(context),
              ),
              Expanded(
                child: SingleChildScrollView(
                  padding: const EdgeInsetsDirectional.all(24.0),
                  child: Form(
                    key: _formKey,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        CompanyRegistrationFields(
                          nameCtrl: _controllers.nameCtrl,
                          addressCtrl: _controllers.addressCtrl,
                          countryCtrl: _controllers.countryCtrl,
                          impIdCtrl: _controllers.impIdCtrl,
                          vatIdCtrl: _controllers.vatIdCtrl,
                          regNumCtrl: _controllers.regNumCtrl,
                          impExpiry: _controllers.impExpiry,
                          vatExpiry: _controllers.vatExpiry,
                          regExpiry: _controllers.regExpiry,
                          onImpExpiryChanged: (d) => setState(() => _controllers.impExpiry = d),
                          onVatExpiryChanged: (d) => setState(() => _controllers.vatExpiry = d),
                          onRegExpiryChanged: (d) => setState(() => _controllers.regExpiry = d),
                        ),
                        const SizedBox(height: 16),
                        CompanyContactFields(
                          phoneCtrl: _controllers.phoneCtrl,
                          mobileCtrl: _controllers.mobileCtrl,
                          faxCtrl: _controllers.faxCtrl,
                          emailCtrl: _controllers.emailCtrl,
                          secondaryEmailCtrl: _controllers.secondaryEmailCtrl,
                          websiteCtrl: _controllers.websiteCtrl,
                        ),
                        const SizedBox(height: 16),
                        CompanyComplianceFields(
                          hasIso: _controllers.hasIso,
                          isoExpiry: _controllers.isoExpiry,
                          onIsoChanged: (v) => setState(() => _controllers.hasIso = v ?? false),
                          onIsoExpiryChanged: (d) => setState(() {
                            _controllers.hasIso = true;
                            _controllers.isoExpiry = d;
                          }),
                          registeredDecree43: _controllers.registeredDecree43,
                          decree43Expiry: _controllers.decree43Expiry,
                          onDecree43Changed: (v) => setState(() => _controllers.registeredDecree43 = v ?? false),
                          onDecree43ExpiryChanged: (d) => setState(() {
                            _controllers.registeredDecree43 = true;
                            _controllers.decree43Expiry = d;
                          }),
                          whiteListRegistered: _controllers.whiteListRegistered,
                          whiteListExpiry: _controllers.whiteListExpiry,
                          onWhiteListChanged: (v) => setState(() {
                            final next = v ?? false;
                            _controllers.whiteListRegistered = next;
                            if (!next) {
                              _controllers.whiteListExpiry = null;
                              _controllers.whiteListController.clear();
                            }
                          }),
                          onWhiteListExpiryChanged: (d) => setState(() {
                            _controllers.whiteListRegistered = true;
                            _controllers.whiteListExpiry = d;
                          }),
                          whiteListController: _controllers.whiteListController,
                          onStateChanged: (fn) => setState(fn),
                        ),
                        const SizedBox(height: 16),
                        CompanyNafezaTokenFields(
                          nafezaTokenCtrl: _controllers.nafezaTokenCtrl,
                          obscureToken: _controllers.obscureToken,
                          onToggleObscure: () => setState(() => _controllers.obscureToken = !_controllers.obscureToken),
                          nafezaTokenExpiry: _controllers.nafezaTokenExpiry,
                          onNafezaTokenExpiryChanged: (d) => setState(() => _controllers.nafezaTokenExpiry = d),
                          copySuffix: _controllers.buildCopySuffix(context, _controllers.nafezaTokenCtrl),
                          hint: (widget.companyToEdit?.hasNafezaToken == true)
                              ? (widget.companyToEdit?.maskedNafezaToken ?? '****')
                              : 'NFZ-TK-xxxxxxxx',
                        ),
                        const SizedBox(height: 16),
                        CompanyTrademarkFields(
                          hasWipo: _controllers.hasWipo,
                          wipoCtrl: _controllers.wipoCtrl,
                          wipoExpiry: _controllers.wipoExpiry,
                          onWipoChanged: (v) => setState(() => _controllers.hasWipo = v ?? false),
                          onWipoExpiryChanged: (d) => setState(() {
                            _controllers.hasWipo = true;
                            _controllers.wipoExpiry = d;
                          }),
                          hasEuipo: _controllers.hasEuipo,
                          euipoCtrl: _controllers.euipoCtrl,
                          euipoExpiry: _controllers.euipoExpiry,
                          onEuipoChanged: (v) => setState(() => _controllers.hasEuipo = v ?? false),
                          onEuipoExpiryChanged: (d) => setState(() {
                            _controllers.hasEuipo = true;
                            _controllers.euipoExpiry = d;
                          }),
                          hasGlobalBrand: _controllers.hasGlobalBrand,
                          globalBrandCtrl: _controllers.globalBrandCtrl,
                          globalBrandExpiry: _controllers.globalBrandExpiry,
                          onGlobalBrandChanged: (v) => setState(() => _controllers.hasGlobalBrand = v ?? false),
                          onGlobalBrandExpiryChanged: (d) => setState(() {
                            _controllers.hasGlobalBrand = true;
                            _controllers.globalBrandExpiry = d;
                          }),
                          hasIso9001: _controllers.hasIso9001,
                          iso9001Ctrl: _controllers.iso9001Ctrl,
                          iso9001Expiry: _controllers.iso9001Expiry,
                          onIso9001Changed: (v) => setState(() => _controllers.hasIso9001 = v ?? false),
                          onIso9001ExpiryChanged: (d) => setState(() {
                            _controllers.hasIso9001 = true;
                            _controllers.iso9001Expiry = d;
                          }),
                          copySuffixBuilder: (ctx, ctrl) => _controllers.buildCopySuffix(ctx, ctrl),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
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
                      label: isEditing ? l10n.updateCompanyBtn : l10n.saveCompanyBtn,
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
