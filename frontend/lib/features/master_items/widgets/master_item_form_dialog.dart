import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/custom_text_field.dart';
import '../models/master_item_model.dart';
import '../providers/master_items_provider.dart';
import 'master_item_customs_tariff_selector.dart';
import 'master_item_descriptions_section.dart';
import 'master_item_dimensions_section.dart';

/// Form Dialog for Adding and Editing Master Items
class MasterItemFormDialog extends ConsumerStatefulWidget {
  final MasterItemModel? itemToEdit;
  const MasterItemFormDialog({super.key, this.itemToEdit});

  static Future<bool?> show(BuildContext context, {MasterItemModel? itemToEdit}) =>
      showDialog<bool>(context: context, barrierDismissible: false, builder: (ctx) => MasterItemFormDialog(itemToEdit: itemToEdit));

  @override
  ConsumerState<MasterItemFormDialog> createState() => _MasterItemFormDialogState();
}

class _MasterItemFormDialogState extends ConsumerState<MasterItemFormDialog> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _itemCodeCtrl, _descArCtrl, _descEnCtrl;
  late final TextEditingController _cbmCtrl, _grossWeightCtrl, _netWeightCtrl;
  late final TextEditingController _subCategoryCtrl, _notesCtrl;

  int? _selectedTariffId;
  String _selectedUom = 'PCS', _selectedPkgType = 'Carton';
  String? _selectedCategory;
  bool _isActive = true, _isSaving = false;

  bool get isEditMode => widget.itemToEdit != null;

  @override
  void initState() {
    super.initState();
    final it = widget.itemToEdit;
    _itemCodeCtrl = TextEditingController(text: it?.itemCode ?? '');
    _descArCtrl = TextEditingController(text: it?.descriptionAr ?? '');
    _descEnCtrl = TextEditingController(text: it?.descriptionEn ?? '');
    _cbmCtrl = TextEditingController(text: (it?.cbmPerUnit ?? 0.0).toString());
    _grossWeightCtrl = TextEditingController(text: (it?.grossWeightKg ?? 0.0).toString());
    _netWeightCtrl = TextEditingController(text: (it?.netWeightKg ?? 0.0).toString());
    _subCategoryCtrl = TextEditingController(text: it?.productSubcategory ?? '');
    _notesCtrl = TextEditingController(text: it?.notes ?? '');
    _selectedTariffId = it?.tariffId;
    _selectedCategory = it?.productCategory;
    _selectedUom = it?.defaultUom ?? 'PCS';
    _selectedPkgType = it?.defaultPkgType ?? 'Carton';
    _isActive = it?.isActive ?? true;
  }

  @override
  void dispose() {
    for (final c in [_itemCodeCtrl, _descArCtrl, _descEnCtrl, _cbmCtrl, _grossWeightCtrl, _netWeightCtrl, _subCategoryCtrl, _notesCtrl]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _submitForm() async {
    if (!_formKey.currentState!.validate()) return;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    setState(() => _isSaving = true);
    final payload = <String, dynamic>{
      'item_code': _itemCodeCtrl.text.trim(), 'description_ar': _descArCtrl.text.trim(),
      'description_en': _descEnCtrl.text.trim().isEmpty ? null : _descEnCtrl.text.trim(),
      'tariff_id': _selectedTariffId, 'default_uom': _selectedUom, 'default_pkg_type': _selectedPkgType,
      'cbm_per_unit': double.tryParse(_cbmCtrl.text) ?? 0.0,
      'gross_weight_kg': double.tryParse(_grossWeightCtrl.text) ?? 0.0,
      'net_weight_kg': double.tryParse(_netWeightCtrl.text) ?? 0.0,
      'product_category': _selectedCategory,
      'product_subcategory': _subCategoryCtrl.text.trim().isEmpty ? null : _subCategoryCtrl.text.trim(),
      'notes': _notesCtrl.text.trim().isEmpty ? null : _notesCtrl.text.trim(), 'is_active': _isActive,
    };
    try {
      final notifier = ref.read(masterItemsProvider.notifier);
      final code = _itemCodeCtrl.text;
      if (isEditMode) {
        await notifier.updateItem(widget.itemToEdit!.itemId, payload);
      } else {
        await notifier.createItem(payload);
      }
      if (mounted) {
        final msg = isEditMode
            ? (isAr ? 'تم تحديث الصنف "$code" بنجاح' : 'Item "$code" updated successfully')
            : (isAr ? 'تم إضافة الصنف "$code" للكتالوج بنجاح' : 'Item "$code" added to catalog successfully');
        AppTheme.snackBar(context, msg, severity: AppSeverity.success);
        Navigator.of(context).pop(true);
      }
    } catch (e) {
      if (mounted) AppTheme.snackBar(context, isAr ? 'فشل حفظ الصنف: $e' : 'Failed to save item: $e', severity: AppSeverity.danger);
    } finally {
      if (mounted) setState(() => _isSaving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    return Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      elevation: 8,
      backgroundColor: isDark ? AppTheme.darkCardBackground : AppTheme.surface,
      child: SelectionArea(
        child: SizedBox(
          width: 780,
          height: 600,
          child: DefaultTabController(
            length: 3,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _buildHeader(isDark, isAr),
                _buildTabBar(isDark, isAr),
                Expanded(
                  child: Form(
                    key: _formKey,
                    child: TabBarView(children: [_buildBasicInfoTab(isAr), _buildCustomsTab(isAr), _buildDimensionsTab(isAr)]),
                  ),
                ),
                _buildFooter(isDark, isAr),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildHeader(bool isDark, bool isAr) => Container(
    padding: const EdgeInsetsDirectional.symmetric(horizontal: 20, vertical: 14),
    decoration: BoxDecoration(
      color: isDark ? AppTheme.darkElevatedSurface : AppTheme.charcoal,
      borderRadius: const BorderRadius.vertical(top: Radius.circular(12)),
      border: Border(bottom: BorderSide(color: isDark ? AppTheme.darkBorder : AppTheme.cobaltBorder)),
    ),
    child: Row(
      children: [
        Container(
          padding: const EdgeInsetsDirectional.all(6),
          decoration: BoxDecoration(color: AppTheme.cobalt.withValues(alpha: 0.2), borderRadius: BorderRadius.circular(6)),
          child: Icon(isEditMode ? Icons.edit_note_rounded : Icons.add_box_outlined, color: AppTheme.cobalt, size: 20),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                isEditMode ? (isAr ? 'تعديل بيانات الصنف: ${widget.itemToEdit!.itemCode}' : 'Edit Item: ${widget.itemToEdit!.itemCode}') : (isAr ? 'إضافة صنف مرجعي جديد للكتالوج' : 'Add New Item to Catalog'),
                maxLines: 1, overflow: TextOverflow.ellipsis,
                style: const TextStyle(color: AppTheme.cloudWhite, fontWeight: FontWeight.bold, fontSize: 15),
              ),
              Text(
                isAr ? 'توحيد توصيف البضائع، التعريفة الجمركية، ومعايير الشحن والتعبئة' : 'Standardized item descriptions, customs tariff & packaging specs',
                maxLines: 1, overflow: TextOverflow.ellipsis,
                style: const TextStyle(color: AppTheme.darkTextMuted, fontSize: 11.5),
              ),
            ],
          ),
        ),
        IconButton(
          icon: const Icon(Icons.close, color: AppTheme.cloudWhite, size: 20),
          tooltip: isAr ? 'إغلاق' : 'Close',
          onPressed: _isSaving ? null : () => Navigator.of(context).pop(false),
        ),
      ],
    ),
  );

  Widget _buildTabBar(bool isDark, bool isAr) => Container(
    decoration: BoxDecoration(
      color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
      border: Border(bottom: BorderSide(color: isDark ? AppTheme.darkBorder : AppTheme.border)),
    ),
    child: TabBar(
      indicatorColor: AppTheme.cobalt,
      labelColor: AppTheme.cobalt,
      unselectedLabelColor: isDark ? AppTheme.darkTextMuted : AppTheme.textSecondary,
      indicatorWeight: 3,
      tabs: [
        Tab(icon: const Icon(Icons.description_outlined, size: 18), text: isAr ? 'البيانات الأساسية' : 'Basic Info'),
        Tab(icon: const Icon(Icons.receipt_long_outlined, size: 18), text: isAr ? 'الجمارك والتعريفة' : 'Customs & Tariff'),
        Tab(icon: const Icon(Icons.inventory_2_outlined, size: 18), text: isAr ? 'الأبعاد والتعبئة' : 'Dimensions & Packaging'),
      ],
    ),
  );

  Widget _buildBasicInfoTab(bool isAr) => _KeepAliveTab(
    child: SingleChildScrollView(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 24, vertical: 18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          MasterItemDescriptionsSection(
            itemCodeCtrl: _itemCodeCtrl,
            descArCtrl: _descArCtrl,
            descEnCtrl: _descEnCtrl,
            selectedCategory: _selectedCategory,
            isArabic: isAr,
            onCategoryChanged: (val) => setState(() => _selectedCategory = val),
          ),
          const SizedBox(height: 14),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                flex: 4,
                child: CustomTextField(controller: _subCategoryCtrl, label: isAr ? 'الفئة الفرعية' : 'Subcategory', hint: isAr ? 'مثال: قطع ميكانيكية' : 'e.g. Mechanical parts'),
              ),
              const SizedBox(width: 14),
              Expanded(
                flex: 6,
                child: CustomTextField(controller: _notesCtrl, label: isAr ? 'ملاحظات ومواصفات' : 'Notes & Specs', hint: isAr ? 'اشتراطات فحص مسبق أو متطلبات خاصة' : 'Pre-inspection or special requirements', maxLines: 2),
              ),
            ],
          ),
          if (isEditMode) ...[
            const SizedBox(height: 14),
            Row(children: [
              Switch(value: _isActive, activeThumbColor: AppTheme.cobalt, onChanged: (v) => setState(() => _isActive = v)),
              const SizedBox(width: 8),
              Text(
                _isActive ? (isAr ? 'الصنف مفعّل ونشط في الكتالوج' : 'Item is active') : (isAr ? 'الصنف معطل ومؤرشف' : 'Item is inactive'),
                style: TextStyle(fontWeight: FontWeight.w600, color: _isActive ? AppTheme.emerald : AppTheme.crimson),
              ),
            ]),
          ],
        ],
      ),
    ),
  );

  Widget _buildCustomsTab(bool isAr) => _KeepAliveTab(
    child: SingleChildScrollView(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 24, vertical: 18),
      child: MasterItemCustomsTariffSelector(
        selectedTariffId: _selectedTariffId,
        isArabic: isAr,
        onTariffChanged: (val) => setState(() => _selectedTariffId = val),
      ),
    ),
  );

  Widget _buildDimensionsTab(bool isAr) => _KeepAliveTab(
    child: SingleChildScrollView(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 24, vertical: 18),
      child: MasterItemDimensionsSection(
        selectedUom: _selectedUom, selectedPkgType: _selectedPkgType,
        cbmCtrl: _cbmCtrl, grossWeightCtrl: _grossWeightCtrl, netWeightCtrl: _netWeightCtrl,
        isArabic: isAr, onUomChanged: (v) => setState(() => _selectedUom = v),
        onPkgTypeChanged: (v) => setState(() => _selectedPkgType = v),
      ),
    ),
  );

  Widget _buildFooter(bool isDark, bool isAr) => Container(
    padding: const EdgeInsetsDirectional.symmetric(horizontal: 20, vertical: 12),
    decoration: BoxDecoration(
      color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
      borderRadius: const BorderRadius.vertical(bottom: Radius.circular(12)),
      border: Border(top: BorderSide(color: isDark ? AppTheme.darkBorder : AppTheme.border)),
    ),
    child: Row(
      mainAxisAlignment: MainAxisAlignment.end,
      children: [
        AppButton(
          label: isAr ? 'إلغاء' : 'Cancel',
          variant: AppButtonVariant.secondary,
          size: AppButtonSize.small,
          onPressed: _isSaving ? null : () => Navigator.of(context).pop(false),
        ),
        const SizedBox(width: 10),
        AppButton(
          label: isEditMode ? (isAr ? 'حفظ التعديلات' : 'Save Changes') : (isAr ? 'إضافة الصنف للكتالوج' : 'Add Item'),
          icon: isEditMode ? Icons.check_circle_outline : Icons.add,
          variant: AppButtonVariant.primary,
          size: AppButtonSize.small,
          isLoading: _isSaving,
          onPressed: _isSaving ? null : _submitForm,
        ),
      ],
    ),
  );
}

class _KeepAliveTab extends StatefulWidget {
  final Widget child;
  const _KeepAliveTab({required this.child});
  @override
  State<_KeepAliveTab> createState() => _KeepAliveTabState();
}

class _KeepAliveTabState extends State<_KeepAliveTab> with AutomaticKeepAliveClientMixin {
  @override
  bool get wantKeepAlive => true;
  @override
  Widget build(BuildContext context) {
    super.build(context);
    return widget.child;
  }
}
