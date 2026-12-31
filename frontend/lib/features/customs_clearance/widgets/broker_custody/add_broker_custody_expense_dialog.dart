import 'package:flutter/material.dart';
import '../../../../core/localization/api_error_text.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../../../core/widgets/wht_subject_field.dart';
import '../../models/broker_custody_model.dart';

class AddBrokerCustodyExpenseDialog extends StatefulWidget {
  final BrokerCustodyAdvanceModel advance;
  final bool isForeignBroker;
  final bool defaultWhtSubject;
  final String? brokerLockedReason;
  final Future<void> Function({
    required String expenseCategory,
    required double amount,
    required bool isEInvoiceBacked,
    String? eInvoiceUuid,
    String? receiptReference,
    bool whtSubject,
    bool vatIncluded,
    double vatAmount,
    double taxWithholdingRate,
    String? notes,
  }) onSubmit;

  const AddBrokerCustodyExpenseDialog({
    super.key,
    required this.advance,
    this.isForeignBroker = false,
    this.defaultWhtSubject = false,
    this.brokerLockedReason,
    required this.onSubmit,
  });

  /// Mirrors backend `modules/broker_custody/service.py` exempt categories.
  static bool isExemptCategory(String category) {
    return const {
      'OFFICIAL_DUTIES_TAXES',
      'WHITE_RECEIPT_CUSTOMS_DUTIES',
      'PORT_AUTHORITY_RECEIPT',
      'PORT_AUTHORITY_FEES',
      'OTHER_OFFICIAL_RECEIPT',
      'RED_RECEIPT_EXAMINATION_INSPECTION',
    }.contains(category.trim().toUpperCase());
  }

  /// Resolves default WHT rate fraction (0.0..1.0) for a broker expense line.
  static double defaultWhtRateFor({
    required String category,
    required bool isForeignBroker,
    required bool whtSubject,
    double configuredRate = 0.0,
  }) {
    if (isForeignBroker || !whtSubject || isExemptCategory(category)) {
      return 0.0;
    }
    return configuredRate;
  }

  @override
  State<AddBrokerCustodyExpenseDialog> createState() => _AddBrokerCustodyExpenseDialogState();
}

class _AddBrokerCustodyExpenseDialogState extends State<AddBrokerCustodyExpenseDialog> {
  String _category = 'OFFICIAL_DUTIES_TAXES';
  late final TextEditingController _amountController;
  late final TextEditingController _vatAmountController;
  late final TextEditingController _whtRateController;
  bool _vatIncluded = false;
  late bool _whtSubject;
  bool _isEInvoice = false;
  late final TextEditingController _uuidController;
  late final TextEditingController _refController;
  late final TextEditingController _notesController;
  bool _isSubmitting = false;

  bool get _isWhtLocked =>
      widget.isForeignBroker || AddBrokerCustodyExpenseDialog.isExemptCategory(_category);

  bool get _effectiveWhtSubject => !_isWhtLocked && _whtSubject;

  @override
  void initState() {
    super.initState();
    _amountController = TextEditingController();
    _vatAmountController = TextEditingController(text: '0.00');
    _whtRateController = TextEditingController(text: '0.0');
    _whtSubject = !widget.isForeignBroker &&
        !AddBrokerCustodyExpenseDialog.isExemptCategory(_category) &&
        widget.defaultWhtSubject;
    _uuidController = TextEditingController();
    _refController = TextEditingController();
    _notesController = TextEditingController();
  }

  @override
  void dispose() {
    _amountController.dispose();
    _vatAmountController.dispose();
    _whtRateController.dispose();
    _uuidController.dispose();
    _refController.dispose();
    _notesController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final l = AppLocalizations.of(context);
    final amt = double.tryParse(_amountController.text.trim());
    if (amt == null || !amt.isFinite || amt <= 0) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(context, 'يرجى إدخال مبلغ صحيح', severity: AppSeverity.warning),
      );
      return;
    }
    final vatRaw = _vatAmountController.text.trim();
    final vatAmt = vatRaw.isEmpty ? 0.0 : (double.tryParse(vatRaw) ?? -1.0);
    if (!vatAmt.isFinite || vatAmt < 0 || (_vatIncluded && vatAmt > amt)) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(context, l.ccExpTaxAmountInvalid, severity: AppSeverity.warning),
      );
      return;
    }
    final effectiveSubject = _effectiveWhtSubject;
    if (_vatIncluded && effectiveSubject && vatAmt <= 0) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(context, l.whtVatRequiredError, severity: AppSeverity.danger),
      );
      return;
    }
    final ratePctRaw = _whtRateController.text.trim();
    final ratePct = effectiveSubject
        ? (ratePctRaw.isEmpty ? 0.0 : (double.tryParse(ratePctRaw) ?? -1.0))
        : 0.0;
    if (!ratePct.isFinite || ratePct < 0 || ratePct > 100) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(context, l.ccExpTaxAmountInvalid, severity: AppSeverity.warning),
      );
      return;
    }
    final rateFraction = AddBrokerCustodyExpenseDialog.defaultWhtRateFor(
      category: _category,
      isForeignBroker: widget.isForeignBroker,
      whtSubject: effectiveSubject,
      configuredRate: ratePct / 100.0,
    );

    setState(() => _isSubmitting = true);
    try {
      await widget.onSubmit(
        expenseCategory: _category,
        amount: amt,
        isEInvoiceBacked: _isEInvoice,
        eInvoiceUuid: _uuidController.text.trim().isNotEmpty ? _uuidController.text.trim() : null,
        receiptReference: _refController.text.trim().isNotEmpty ? _refController.text.trim() : null,
        whtSubject: effectiveSubject,
        vatIncluded: _vatIncluded,
        vatAmount: vatAmt,
        taxWithholdingRate: rateFraction,
        notes: _notesController.text.trim().isNotEmpty ? _notesController.text.trim() : null,
      );
      if (mounted) {
        Navigator.of(context).pop();
      }
    } catch (e) {
      if (mounted) {
        setState(() => _isSubmitting = false);
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, ApiErrorText.of(l, e), severity: AppSeverity.danger),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context);
    return AlertDialog(
      title: Text('إضافة بند مصروف للعهدة — ${widget.advance.advanceCode}'),
      content: SizedBox(
        width: 500,
        child: SelectionArea(
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SearchableDropdownField<String>(
                  value: _category,
                  labelText: 'بند وتصنيف المصروف',
                  items: const [
                    SearchableDropdownItem(value: 'OFFICIAL_DUTIES_TAXES', label: 'ضرائب ورسوم جمركية رسمية (معفية من الخصم)'),
                    SearchableDropdownItem(value: 'PORT_AUTHORITY_FEES', label: 'رسوم وأرضيات هيئة الميناء'),
                    SearchableDropdownItem(value: 'LAB_TESTING_FEES', label: 'رسوم فحص معملي وسحب عينات'),
                    SearchableDropdownItem(value: 'HANDLING_AND_PORTERAGE', label: 'عتالة ومصروفات مناولة وتعتيق'),
                    SearchableDropdownItem(value: 'INSPECTION_TRANSPORT', label: 'انتقالات لجان الكشف والمعاينة'),
                    SearchableDropdownItem(value: 'SUNDRY_PETTY_CASH', label: 'نثريات ومصروفات متنوعة'),
                  ],
                  onChanged: (v) {
                    if (v != null) {
                      setState(() {
                        final wasExempt = AddBrokerCustodyExpenseDialog.isExemptCategory(_category);
                        _category = v;
                        if (_isWhtLocked) {
                          _whtSubject = false;
                          _whtRateController.text = '0.0';
                        } else if (wasExempt) {
                          _whtSubject = widget.defaultWhtSubject;
                        }
                      });
                    }
                  },
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: CustomTextField(
                        label: 'المبلغ الإجمالي (ج.م)',
                        controller: _amountController,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: CustomTextField(
                        label: 'رقم الإيصال أو المستند',
                        controller: _refController,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                WhtSubjectField(
                  key: const Key('brokerExpenseWhtSubjectField'),
                  value: _effectiveWhtSubject,
                  isForeign: _isWhtLocked,
                  lockedReason: AddBrokerCustodyExpenseDialog.isExemptCategory(_category)
                      ? l.whtExemptCategoryLockedHint
                      : (widget.isForeignBroker ? widget.brokerLockedReason : null),
                  onChanged: (val) => setState(() {
                    _whtSubject = val;
                    if (!val) _whtRateController.text = '0.0';
                  }),
                ),
                CheckboxListTile(
                  key: const Key('brokerExpenseVatIncludedCheckbox'),
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  controlAffinity: ListTileControlAffinity.leading,
                  title: Text(l.ccVatCheckboxLabel, style: const TextStyle(fontSize: 12.5)),
                  value: _vatIncluded,
                  onChanged: (v) => setState(() => _vatIncluded = v ?? false),
                ),
                Row(
                  children: [
                    Expanded(
                      child: CustomTextField(
                        label: l.ccVatAmountLabel,
                        controller: _vatAmountController,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      ),
                    ),
                    if (_effectiveWhtSubject) ...[
                      const SizedBox(width: 10),
                      Expanded(
                        child: CustomTextField(
                          label: 'نسبة الخصم من المنبع (%)',
                          controller: _whtRateController,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        ),
                      ),
                    ],
                  ],
                ),
                const SizedBox(height: 8),
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('معتمد بفاتورة إلكترونية ضريبية رسمية', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.bold)),
                  value: _isEInvoice,
                  onChanged: (v) => setState(() => _isEInvoice = v ?? false),
                ),
                if (_isEInvoice) ...[
                  const SizedBox(height: 8),
                  CustomTextField(
                    label: 'الرقم التعريفي الموحد للفاتورة الإلكترونية',
                    controller: _uuidController,
                    hint: '3fa85f64-5717-4562-b3fc-2c963f66afa6',
                  ),
                ],
                const SizedBox(height: 8),
                Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(color: Colors.amber.shade50, borderRadius: BorderRadius.circular(6)),
                  child: const Text(
                    'ملاحظة ضريبية: لا يُطبق الخصم من المنبع على الرسوم الرسمية والجهات السيادية أو الموردين الأجانب. يتم احتساب الخصم من المنبع على المبلغ قبل ضريبة القيمة المضافة عند خضوع المورد.',
                    style: TextStyle(fontSize: 11, color: AppTheme.charcoal),
                  ),
                ),
                const SizedBox(height: 10),
                CustomTextField(
                  label: 'ملاحظات وتفاصيل إضافية',
                  controller: _notesController,
                ),
              ],
            ),
          ),
        ),
      ),
      actions: [
        TextButton(onPressed: _isSubmitting ? null : () => Navigator.of(context).pop(), child: const Text('إلغاء')),
        AppButton(
          label: 'حفظ واحتساب البند',
          variant: AppButtonVariant.primary,
          isLoading: _isSubmitting,
          onPressed: _isSubmitting ? null : _submit,
        ),
      ],
    );
  }
}
