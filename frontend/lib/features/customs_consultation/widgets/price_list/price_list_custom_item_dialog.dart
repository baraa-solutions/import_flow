import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../providers/customs_consultation_provider.dart';
import 'price_list_alias_section.dart';
import 'price_list_custom_item_saver.dart';
import 'price_list_reference_codes.dart';
import 'price_list_register_code_section.dart';

/// Modal dialog for adding custom expense items or linking them as aliases to the catalog.
class PriceListCustomItemDialog extends StatefulWidget {
  final WidgetRef ref;
  final String? initialName;
  final String? initialCategory;
  final double? initialPrice;
  final Map<String, dynamic>? targetItem;
  final void Function(Map<String, dynamic> itemData) onItemSaved;

  const PriceListCustomItemDialog({
    super.key,
    required this.ref,
    this.initialName,
    this.initialCategory,
    this.initialPrice,
    this.targetItem,
    required this.onItemSaved,
  });

  static Future<void> show({
    required BuildContext context,
    required WidgetRef ref,
    String? initialName,
    String? initialCategory,
    double? initialPrice,
    Map<String, dynamic>? targetItem,
    required void Function(Map<String, dynamic> itemData) onItemSaved,
  }) async {
    await showDialog(
      context: context,
      builder: (c) => PriceListCustomItemDialog(
        ref: ref,
        initialName: initialName,
        initialCategory: initialCategory,
        initialPrice: initialPrice,
        targetItem: targetItem,
        onItemSaved: onItemSaved,
      ),
    );
  }

  @override
  State<PriceListCustomItemDialog> createState() => _PriceListCustomItemDialogState();
}

class _PriceListCustomItemDialogState extends State<PriceListCustomItemDialog> {
  final _formKey = GlobalKey<FormState>();
  int _activeMode = 0; // 0 = Map as alias, 1 = Register new code
  bool _isSubmitting = false;

  late final TextEditingController _aliasPatternCtrl;
  late final TextEditingController _customPriceCtrl;
  late final TextEditingController _customNotesCtrl;
  late final TextEditingController _customCodeCtrl;
  late final TextEditingController _newNameArCtrl;
  late final TextEditingController _newNameEnCtrl;

  String? _selectedCanonicalCode;
  String _selectedReferenceCode = 'OTHER-CLIENT-PAID';
  String _newCategory = 'Other Fees';
  String _newUnit = 'fixed';
  String _customCurrency = 'EGP';

  @override
  void initState() {
    super.initState();
    _aliasPatternCtrl = TextEditingController(text: widget.initialName ?? '');
    _customPriceCtrl = TextEditingController(
      text: widget.initialPrice != null && widget.initialPrice! > 0
          ? widget.initialPrice!.toStringAsFixed(0)
          : '',
    );
    _customNotesCtrl = TextEditingController();
    _customCodeCtrl = TextEditingController();
    _newNameArCtrl = TextEditingController(text: widget.initialName ?? '');
    _newNameEnCtrl = TextEditingController();

    final (inferredCode, inferredCat, inferredUnit) =
        PriceListReferenceCodes.inferInitialSelection(widget.initialName, widget.initialCategory);
    _selectedReferenceCode = inferredCode;
    _newCategory = inferredCat;
    _newUnit = inferredUnit;

    final catalogItems = widget.ref.read(expenseCatalogProvider).valueOrNull ?? [];
    if (catalogItems.isNotEmpty) {
      _selectedCanonicalCode = catalogItems.first.code;
    }
  }

  @override
  void dispose() {
    _aliasPatternCtrl.dispose();
    _customPriceCtrl.dispose();
    _customNotesCtrl.dispose();
    _customCodeCtrl.dispose();
    _newNameArCtrl.dispose();
    _newNameEnCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final catalogItems = widget.ref.read(expenseCatalogProvider).valueOrNull ?? [];

    final referenceCodeItems = PriceListReferenceCodes.buildReferenceCodeItems(
      context: context,
      catalogItems: catalogItems,
      isAr: isAr,
    );

    return SelectionArea(
      child: AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        title: Row(
          children: [
            const Icon(Icons.qr_code_2, color: AppTheme.cobalt, size: 24),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                l.customsExpenseCodingTitle,
                style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
              ),
            ),
          ],
        ),
        content: SizedBox(
          width: 530,
          child: SingleChildScrollView(
            child: Form(
              key: _formKey,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _buildModeToggle(context, l),
                  if (_activeMode == 0)
                    PriceListAliasSection(
                      selectedCanonicalCode: _selectedCanonicalCode,
                      onCanonicalCodeChanged: (v) => setState(() => _selectedCanonicalCode = v),
                      aliasPatternCtrl: _aliasPatternCtrl,
                      catalogItems: catalogItems,
                      isAr: isAr,
                    )
                  else
                    PriceListRegisterCodeSection(
                      selectedReferenceCode: _selectedReferenceCode,
                      onReferenceCodeChanged: (v) {
                        if (v == null) return;
                        setState(() {
                          _selectedReferenceCode = v;
                          final defaults = PriceListReferenceCodes.getDefaultsForCode(v);
                          if (defaults != null) {
                            _newCategory = defaults.category;
                            _newUnit = defaults.unit;
                            if (_newNameArCtrl.text.isEmpty) _newNameArCtrl.text = defaults.defaultNameAr;
                            if (defaults.defaultNameEn != null && _newNameEnCtrl.text.isEmpty) {
                              _newNameEnCtrl.text = defaults.defaultNameEn!;
                            }
                          } else {
                            final matched = catalogItems.where((ci) => ci.code == v).firstOrNull;
                            if (matched != null) {
                              _newCategory = matched.category;
                              _newUnit = matched.unitType;
                              if (_newNameArCtrl.text.isEmpty) _newNameArCtrl.text = matched.canonicalNameAr;
                              if (_newNameEnCtrl.text.isEmpty && matched.canonicalNameEn != null) {
                                _newNameEnCtrl.text = matched.canonicalNameEn!;
                              }
                            }
                          }
                        });
                      },
                      customCodeCtrl: _customCodeCtrl,
                      newCategory: _newCategory,
                      onCategoryChanged: (v) => setState(() => _newCategory = v ?? _newCategory),
                      newUnit: _newUnit,
                      onUnitChanged: (v) => setState(() => _newUnit = v ?? _newUnit),
                      newNameArCtrl: _newNameArCtrl,
                      newNameEnCtrl: _newNameEnCtrl,
                      referenceCodeItems: referenceCodeItems,
                      catalogItems: catalogItems,
                    ),
                  const SizedBox(height: 10),
                  _buildPriceAndCurrencyRow(l),
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: _customNotesCtrl,
                    decoration: InputDecoration(
                      labelText: l.itemNotesAndConditionsLabel,
                      isDense: true,
                      border: const OutlineInputBorder(),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
        actions: [
          AppButton(
            label: l.cancel,
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.small,
            onPressed: () => Navigator.pop(context),
          ),
          AppButton(
            label: _activeMode == 0 ? l.saveAndMapAliasBtn : l.registerCodeInCatalogBtn,
            icon: Icons.check,
            variant: AppButtonVariant.success,
            isLoading: _isSubmitting,
            onPressed: _isSubmitting ? null : _submit,
          ),
        ],
      ),
    );
  }

  Widget _buildModeToggle(BuildContext context, AppLocalizations l) {
    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 14),
      decoration: BoxDecoration(
        color: AppTheme.charcoalSurface,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Row(
        children: [
          Expanded(
            child: InkWell(
              onTap: () => setState(() => _activeMode = 0),
              child: Container(
                padding: const EdgeInsetsDirectional.symmetric(vertical: 8),
                decoration: BoxDecoration(
                  color: _activeMode == 0 ? AppTheme.cobalt : AppTheme.surfaceOf(context),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Center(
                  child: Text(
                    l.linkAsAliasTab,
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.bold,
                      color: _activeMode == 0 ? AppTheme.cloudWhite : AppTheme.charcoal,
                    ),
                  ),
                ),
              ),
            ),
          ),
          Expanded(
            child: InkWell(
              onTap: () => setState(() => _activeMode = 1),
              child: Container(
                padding: const EdgeInsetsDirectional.symmetric(vertical: 8),
                decoration: BoxDecoration(
                  color: _activeMode == 1 ? AppTheme.cobalt : AppTheme.surfaceOf(context),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Center(
                  child: Text(
                    l.registerNewCatalogCodeTab,
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.bold,
                      color: _activeMode == 1 ? AppTheme.cloudWhite : AppTheme.charcoal,
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildPriceAndCurrencyRow(AppLocalizations l) {
    return Row(
      children: [
        Expanded(
          child: TextFormField(
            controller: _customPriceCtrl,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            validator: (v) {
              if (v == null || v.trim().isEmpty) return l.pleaseEnterItemPrice;
              if (double.tryParse(v.trim()) == null) return l.invalidItemPrice;
              return null;
            },
            decoration: InputDecoration(
              labelText: l.approvedPriceLabel,
              isDense: true,
              border: const OutlineInputBorder(),
            ),
          ),
        ),
        const SizedBox(width: 8),
        SizedBox(
          width: 100,
          child: SearchableDropdownField<String>(
            value: _customCurrency,
            items: const [
              SearchableDropdownItem(value: 'EGP', label: 'EGP'),
              SearchableDropdownItem(value: 'USD', label: 'USD'),
              SearchableDropdownItem(value: 'EUR', label: 'EUR'),
            ],
            onChanged: (v) => setState(() => _customCurrency = v ?? 'EGP'),
          ),
        ),
      ],
    );
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _isSubmitting = true);

    final price = double.tryParse(_customPriceCtrl.text.trim()) ?? 0.0;

    if (_activeMode == 0) {
      await PriceListCustomItemSaver.saveAlias(
        context: context,
        ref: widget.ref,
        code: _selectedCanonicalCode,
        alias: _aliasPatternCtrl.text.trim(),
        price: price,
        currency: _customCurrency,
        notes: _customNotesCtrl.text.trim(),
        onItemSaved: widget.onItemSaved,
      );
    } else {
      await PriceListCustomItemSaver.registerNewCode(
        context: context,
        ref: widget.ref,
        selectedReferenceCode: _selectedReferenceCode,
        customCodeText: _customCodeCtrl.text,
        nameAr: _newNameArCtrl.text.trim(),
        nameEn: _newNameEnCtrl.text.trim(),
        newCategory: _newCategory,
        newUnit: _newUnit,
        price: price,
        currency: _customCurrency,
        notes: _customNotesCtrl.text.trim(),
        onItemSaved: widget.onItemSaved,
      );
    }

    if (mounted) setState(() => _isSubmitting = false);
  }
}
