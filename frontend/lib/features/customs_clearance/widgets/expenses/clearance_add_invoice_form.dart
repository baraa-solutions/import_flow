import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/localization/domain_enum_labels.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../../core/widgets/ltr_text.dart';
import '../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../../core/widgets/wht_subject_field.dart';
import '../../../external_service_providers/models/partner_model.dart';
import '../cc_dialog_shell.dart';
import '../customs_ui.dart';

class ClearanceAddInvoiceForm extends StatelessWidget {
  final GlobalKey<FormState> formKey;
  final TextEditingController providerNameController;
  final TextEditingController invoiceNumberController;
  final TextEditingController amountEgpController;
  final TextEditingController vatAmountController;
  final TextEditingController whtAmountController;
  final TextEditingController notesController;
  final List<PartnerModel> partners;
  final int? selectedProviderId;
  final ValueChanged<PartnerModel?> onProviderChanged;
  final bool isForeignProvider;
  final bool whtSubject;
  final ValueChanged<bool> onWhtSubjectChanged;
  final String expenseCategory;
  final ValueChanged<String> onExpenseCategoryChanged;
  final List<String> expenseCategories;
  final DateTime invoiceDate;
  final ValueChanged<DateTime> onInvoiceDateChanged;
  final String allocationRule;
  final ValueChanged<String> onAllocationRuleChanged;
  final bool vatIncluded;
  final ValueChanged<bool> onVatIncludedChanged;
  final bool whtDeducted;
  final ValueChanged<bool> onWhtDeductedChanged;
  final bool isSubmitting;
  final VoidCallback onCancel;
  final VoidCallback onSubmit;

  const ClearanceAddInvoiceForm({
    super.key,
    required this.formKey,
    required this.providerNameController,
    required this.invoiceNumberController,
    required this.amountEgpController,
    required this.vatAmountController,
    required this.whtAmountController,
    required this.notesController,
    this.partners = const [],
    this.selectedProviderId,
    required this.onProviderChanged,
    this.isForeignProvider = false,
    this.whtSubject = false,
    required this.onWhtSubjectChanged,
    required this.expenseCategory,
    required this.onExpenseCategoryChanged,
    required this.expenseCategories,
    required this.invoiceDate,
    required this.onInvoiceDateChanged,
    required this.allocationRule,
    required this.onAllocationRuleChanged,
    required this.vatIncluded,
    required this.onVatIncludedChanged,
    required this.whtDeducted,
    required this.onWhtDeductedChanged,
    required this.isSubmitting,
    required this.onCancel,
    required this.onSubmit,
  });

  /// Mirrors backend `modules/common/withholding_tax.py`:
  /// pre-VAT WHT base is `amountEgp - vatAmount` when [vatIncluded] is true.
  static double computeTaxableBase({
    required double amountEgp,
    required double vatAmount,
    required bool vatIncluded,
  }) {
    final base = vatIncluded ? (amountEgp - vatAmount) : amountEgp;
    return base < 0.0 ? 0.0 : base;
  }

  /// Mirrors backend `modules/customs_clearance/service.py` (Q2):
  /// when [vatIncluded] is true, [amountEgp] already includes VAT so
  /// [vatAmount] must not be added again.
  static double computeNetPayable({
    required double amountEgp,
    required double vatAmount,
    required double whtAmount,
    required bool vatIncluded,
  }) {
    return vatIncluded
        ? (amountEgp - whtAmount)
        : (amountEgp + vatAmount - whtAmount);
  }

  /// Validates optional tax inputs (VAT/WHT): empty is treated as `0.0`,
  /// otherwise the value must be a finite number `>= 0.0`.
  static String? validateOptionalNonNegativeAmount(String? raw, String errorMessage) {
    final trimmed = raw?.trim() ?? '';
    if (trimmed.isEmpty) return null;
    final parsed = double.tryParse(trimmed);
    if (parsed == null || !parsed.isFinite || parsed < 0.0) {
      return errorMessage;
    }
    return null;
  }

  static double _parseFiniteNonNegative(String raw) {
    final parsed = double.tryParse(raw.trim());
    if (parsed == null || !parsed.isFinite || parsed < 0.0) return 0.0;
    return parsed;
  }

  InputDecoration _dec(BuildContext context, String label, {String? hint, IconData? icon}) => InputDecoration(
        labelText: label,
        hintText: hint,
        prefixIcon: icon == null ? null : Icon(icon),
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(AppTheme.radiusMd)),
      );

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final allocationRules = <String, String>{
      'Equal': l.ccExpAllocEqual,
      'Value-Based': l.ccExpAllocValue,
      'Weight-Based': l.ccExpAllocWeight,
      'Volume-Based': l.ccExpAllocVolume,
    };

    return Form(
      key: formKey,
      child: CcFormSection(
        title: l.ccExpFormTitle,
        icon: Icons.note_add,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              l.ccExpFormNote,
              style: TextStyle(
                fontSize: 11.5,
                color: AppTheme.textSecondaryOf(context),
                fontStyle: FontStyle.italic,
              ),
            ),
            const SizedBox(height: 12),

            // Row 1: registered provider picker, provider name, invoice number, date
            if (partners.isNotEmpty) ...[
              Row(
                children: [
                  Expanded(
                    child: SearchableDropdownField<int?>(
                      key: const Key('invoiceProviderPicker'),
                      value: selectedProviderId,
                      isDense: false,
                      labelText: l.ccExpSelectProviderLabel,
                      hintText: l.ccExpSelectProviderHint,
                      decoration: _dec(context, l.ccExpSelectProviderLabel, hint: l.ccExpSelectProviderHint, icon: Icons.apartment_outlined),
                      items: partners
                          .map((p) => SearchableDropdownItem<int?>(
                                value: p.providerId,
                                label: p.partnerName,
                                subtitle: p.partnerType,
                                searchValue: '${p.partnerName} ${p.partnerCode} ${p.country}',
                              ))
                          .toList(),
                      onChanged: (id) {
                        if (id == null) {
                          onProviderChanged(null);
                          return;
                        }
                        final match = partners.where((p) => p.providerId == id).firstOrNull;
                        onProviderChanged(match);
                      },
                    ),
                  ),
                  if (selectedProviderId != null) ...[
                    const SizedBox(width: 8),
                    IconButton(
                      key: const Key('clearInvoiceProviderBtn'),
                      icon: const Icon(Icons.clear, size: 20),
                      tooltip: l.cancel,
                      onPressed: () => onProviderChanged(null),
                    ),
                  ],
                ],
              ),
              const SizedBox(height: 12),
            ],
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  flex: 2,
                  child: TextFormField(
                    key: const Key('invoiceProviderNameField'),
                    controller: providerNameController,
                    decoration: _dec(context, l.ccExpProviderLabel, hint: l.ccExpProviderHint, icon: Icons.business_outlined),
                    validator: (val) {
                      if (val == null || val.trim().isEmpty) return l.ccExpProviderRequired;
                      return null;
                    },
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  flex: 2,
                  child: TextFormField(
                    key: const Key('invoiceNumberField'),
                    controller: invoiceNumberController,
                    textDirection: TextDirection.ltr,
                    decoration: _dec(context, l.ccExpNumberLabel, hint: l.ccExpNumberHint, icon: Icons.tag),
                    validator: (val) {
                      if (val == null || val.trim().isEmpty) return l.ccExpNumberRequired;
                      return null;
                    },
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: InkWell(
                    onTap: () async {
                      final picked = await showDatePicker(
                        context: context,
                        initialDate: invoiceDate,
                        firstDate: DateTime(2020),
                        lastDate: DateTime(2035),
                      );
                      if (picked != null) onInvoiceDateChanged(picked);
                    },
                    child: InputDecorator(
                      decoration: _dec(context, l.ccExpDateLabel, icon: Icons.calendar_today),
                      child: LtrText(CcFormat.date(invoiceDate),
                          style: const TextStyle(fontWeight: FontWeight.w600)),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),

            // Row 2: category & allocation rule
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  flex: 3,
                  child: SearchableDropdownField<String>(
                    key: const Key('invoiceCategoryDropdown'),
                    value: expenseCategory,
                    isDense: false,
                    isRequired: true,
                    labelText: l.ccExpCategoryLabel,
                    decoration: _dec(context, l.ccExpCategoryLabel, icon: Icons.category_outlined),
                    items: expenseCategories
                        .map((cat) => SearchableDropdownItem<String>(
                              value: cat,
                              label: DomainEnums.label(l, DomainEnumType.clearanceExpenseCategory, cat),
                            ))
                        .toList(),
                    validator: (v) => (v == null || v.isEmpty) ? l.requiredField : null,
                    onChanged: (val) {
                      if (val != null) onExpenseCategoryChanged(val);
                    },
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  flex: 2,
                  child: SearchableDropdownField<String>(
                    key: const Key('invoiceAllocationRuleDropdown'),
                    value: allocationRule,
                    isDense: false,
                    isRequired: true,
                    labelText: l.ccExpAllocationLabel,
                    decoration: _dec(context, l.ccExpAllocationLabel, icon: Icons.pie_chart_outline),
                    items: allocationRules.entries
                        .map((rule) => SearchableDropdownItem<String>(value: rule.key, label: rule.value))
                        .toList(),
                    validator: (v) => (v == null || v.isEmpty) ? l.requiredField : null,
                    onChanged: (val) {
                      if (val != null) onAllocationRuleChanged(val);
                    },
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),

            // WHT Subject toggle (locked to false when selected provider is foreign)
            Material(
              type: MaterialType.transparency,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  WhtSubjectField(
                    key: const Key('invoiceWhtSubjectField'),
                    value: whtSubject,
                    isForeign: isForeignProvider,
                    onChanged: onWhtSubjectChanged,
                  ),
                  if (!isForeignProvider && whtSubject && selectedProviderId == null)
                    Padding(
                      padding: const EdgeInsetsDirectional.only(start: 12, bottom: 4),
                      child: Text(
                        l.whtProviderRequiredError,
                        key: const Key('invoiceWhtProviderRequiredHint'),
                        style: const TextStyle(fontSize: 11.5, color: AppTheme.crimson),
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 8),

            // Row 3: amount, VAT, WHT
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  flex: 2,
                  child: TextFormField(
                    key: const Key('invoiceAmountField'),
                    controller: amountEgpController,
                    textDirection: TextDirection.ltr,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: _dec(context, l.ccExpAmountLabel, hint: '0.00', icon: Icons.attach_money),
                    validator: (val) {
                      if (val == null || val.trim().isEmpty) return l.ccExpAmountRequired;
                      final numVal = double.tryParse(val.trim());
                      if (numVal == null || numVal <= 0) return l.ccExpAmountPositive;
                      return null;
                    },
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  flex: 2,
                  child: Column(
                    children: [
                      Material(
                        type: MaterialType.transparency,
                        child: CheckboxListTile(
                          key: const Key('invoiceVatIncludedCheckbox'),
                          title: Text(l.ccVatCheckboxLabel, overflow: TextOverflow.ellipsis),
                          value: vatIncluded,
                          contentPadding: EdgeInsets.zero,
                          dense: true,
                          controlAffinity: ListTileControlAffinity.leading,
                          onChanged: (val) => onVatIncludedChanged(val ?? false),
                        ),
                      ),
                      TextFormField(
                        key: const Key('invoiceVatAmountField'),
                        controller: vatAmountController,
                        textDirection: TextDirection.ltr,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: _dec(context, l.ccVatAmountLabel, icon: Icons.percent),
                        validator: (val) {
                          final baseErr = validateOptionalNonNegativeAmount(val, l.ccExpTaxAmountInvalid);
                          if (baseErr != null) return baseErr;
                          final amountEgp = _parseFiniteNonNegative(amountEgpController.text);
                          final vatAmount = _parseFiniteNonNegative(val ?? '');
                          if (vatIncluded && amountEgp > 0 && vatAmount > amountEgp) {
                            return l.ccExpTaxAmountInvalid;
                          }
                          final effectiveSubject = !isForeignProvider && whtSubject;
                          if (vatIncluded && effectiveSubject && amountEgp > 0 && vatAmount <= 0) {
                            return l.whtVatRequiredError;
                          }
                          return null;
                        },
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  flex: 2,
                  child: Column(
                    children: [
                      Material(
                        type: MaterialType.transparency,
                        child: CheckboxListTile(
                          key: const Key('invoiceWhtDeductedCheckbox'),
                          title: Text(l.ccExpWhtCheckbox, overflow: TextOverflow.ellipsis),
                          value: !isForeignProvider && whtSubject && whtDeducted,
                          contentPadding: EdgeInsets.zero,
                          dense: true,
                          controlAffinity: ListTileControlAffinity.leading,
                          onChanged: (!isForeignProvider && whtSubject)
                              ? (val) => onWhtDeductedChanged(val ?? false)
                              : null,
                        ),
                      ),
                      if (!isForeignProvider && whtSubject && whtDeducted)
                        TextFormField(
                          key: const Key('invoiceWhtAmountField'),
                          controller: whtAmountController,
                          textDirection: TextDirection.ltr,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: _dec(context, l.ccWhtAmountLabel, icon: Icons.remove_circle_outline),
                          validator: (val) => validateOptionalNonNegativeAmount(val, l.ccExpTaxAmountInvalid),
                        ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),

            TextFormField(
              key: const Key('invoiceNotesField'),
              controller: notesController,
              decoration: _dec(context, l.ccExpNotesLabel, hint: l.ccExpNotesHint, icon: Icons.notes),
              maxLines: 2,
            ),
            const SizedBox(height: 12),

            AnimatedBuilder(
              animation: Listenable.merge([
                amountEgpController,
                vatAmountController,
                whtAmountController,
              ]),
              builder: (context, _) {
                final amountEgp = _parseFiniteNonNegative(amountEgpController.text);
                final vatAmount = _parseFiniteNonNegative(vatAmountController.text);
                final effectiveSubject = !isForeignProvider && whtSubject;
                final whtAmount = (effectiveSubject && whtDeducted)
                    ? _parseFiniteNonNegative(whtAmountController.text)
                    : 0.0;
                final taxableBase = computeTaxableBase(
                  amountEgp: amountEgp,
                  vatAmount: vatAmount,
                  vatIncluded: vatIncluded,
                );
                final netPayable = computeNetPayable(
                  amountEgp: amountEgp,
                  vatAmount: vatAmount,
                  whtAmount: whtAmount,
                  vatIncluded: vatIncluded,
                );
                return Container(
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 10),
                  decoration: BoxDecoration(
                    color: AppTheme.emerald.withValues(alpha: 0.08),
                    borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                    border: Border.all(color: AppTheme.emerald.withValues(alpha: 0.35)),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (effectiveSubject && amountEgp > 0) ...[
                        Text(
                          l.whtBaseHint('${CcFormat.money(taxableBase)} ${l.ccCurrencyShort}'),
                          key: const Key('invoiceWhtBaseHint'),
                          style: TextStyle(
                            fontSize: 11.5,
                            color: AppTheme.textSecondaryOf(context),
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                        const SizedBox(height: 4),
                      ],
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(
                            l.ccExpNetPreviewLabel,
                            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                          ),
                          LtrText(
                            '${CcFormat.money(netPayable)} ${l.ccCurrencyShort}',
                            key: const Key('invoiceNetPayablePreview'),
                            style: const TextStyle(
                              fontSize: 14,
                              fontWeight: FontWeight.bold,
                              color: AppTheme.successForeground,
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                );
              },
            ),
            const SizedBox(height: 16),

            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                AppButton(
                  label: l.cancel,
                  variant: AppButtonVariant.secondary,
                  onPressed: isSubmitting ? null : onCancel,
                ),
                const SizedBox(width: 12),
                AppButton(
                  key: const Key('saveClearanceInvoiceBtn'),
                  label: isSubmitting ? l.ccExpSaving : l.ccExpSave,
                  icon: Icons.check,
                  variant: AppButtonVariant.success,
                  isLoading: isSubmitting,
                  onPressed: isSubmitting ? null : onSubmit,
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
