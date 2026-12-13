import 'package:flutter/material.dart';

import '../localization/app_localizations.dart';
import '../models/whitelist_models.dart';
import '../theme/app_theme.dart';
import 'buttons/app_button.dart';
import 'custom_text_field.dart';

class WhiteListDistributionCenterControllers {
  final TextEditingController nameCtrl;
  final TextEditingController countryCtrl;
  final TextEditingController addressCtrl;

  WhiteListDistributionCenterControllers({
    String name = '',
    String country = '',
    String address = '',
  })  : nameCtrl = TextEditingController(text: name),
        countryCtrl = TextEditingController(text: country),
        addressCtrl = TextEditingController(text: address);

  factory WhiteListDistributionCenterControllers.fromModel(
      WhiteListDistributionCenter center) {
    return WhiteListDistributionCenterControllers(
      name: center.name,
      country: center.country ?? '',
      address: center.address ?? '',
    );
  }

  WhiteListDistributionCenter toModel() {
    return WhiteListDistributionCenter(
      name: nameCtrl.text.trim(),
      country: countryCtrl.text.trim().isEmpty ? null : countryCtrl.text.trim(),
      address: addressCtrl.text.trim().isEmpty ? null : addressCtrl.text.trim(),
    );
  }

  void dispose() {
    nameCtrl.dispose();
    countryCtrl.dispose();
    addressCtrl.dispose();
  }
}

class WhiteListRegisteredIndustryControllers {
  final TextEditingController factoryCtrl;
  final TextEditingController countryCtrl;
  final TextEditingController industryCtrl;
  final TextEditingController hsCodesCtrl;

  WhiteListRegisteredIndustryControllers({
    String factory = '',
    String country = '',
    String industry = '',
    String hsCodes = '',
  })  : factoryCtrl = TextEditingController(text: factory),
        countryCtrl = TextEditingController(text: country),
        industryCtrl = TextEditingController(text: industry),
        hsCodesCtrl = TextEditingController(text: hsCodes);

  factory WhiteListRegisteredIndustryControllers.fromModel(
      WhiteListRegisteredIndustry entry) {
    return WhiteListRegisteredIndustryControllers(
      factory: entry.factory,
      country: entry.country ?? '',
      industry: entry.industry ?? '',
      hsCodes: entry.hsCodes.join(', '),
    );
  }

  WhiteListRegisteredIndustry toModel() {
    return WhiteListRegisteredIndustry(
      factory: factoryCtrl.text.trim(),
      country: countryCtrl.text.trim().isEmpty ? null : countryCtrl.text.trim(),
      industry:
          industryCtrl.text.trim().isEmpty ? null : industryCtrl.text.trim(),
      hsCodes: WhiteListRegisteredIndustry.parseHsCodesText(hsCodesCtrl.text),
    );
  }

  void dispose() {
    factoryCtrl.dispose();
    countryCtrl.dispose();
    industryCtrl.dispose();
    hsCodesCtrl.dispose();
  }
}

class WhiteListDynamicFieldsController {
  final List<WhiteListDistributionCenterControllers> distributionCenters;
  final List<WhiteListRegisteredIndustryControllers> registeredIndustries;

  WhiteListDynamicFieldsController({
    List<WhiteListDistributionCenter>? initialCenters,
    List<WhiteListRegisteredIndustry>? initialIndustries,
  })  : distributionCenters = (initialCenters ?? const [])
            .map(WhiteListDistributionCenterControllers.fromModel)
            .toList(),
        registeredIndustries = (initialIndustries ?? const [])
            .map(WhiteListRegisteredIndustryControllers.fromModel)
            .toList();

  void addDistributionCenter() {
    distributionCenters.add(WhiteListDistributionCenterControllers());
  }

  void removeDistributionCenter(int index) {
    if (index < 0 || index >= distributionCenters.length) return;
    distributionCenters.removeAt(index).dispose();
  }

  void addRegisteredIndustry() {
    registeredIndustries.add(WhiteListRegisteredIndustryControllers());
  }

  void removeRegisteredIndustry(int index) {
    if (index < 0 || index >= registeredIndustries.length) return;
    registeredIndustries.removeAt(index).dispose();
  }

  void clear() {
    for (final c in distributionCenters) {
      c.dispose();
    }
    distributionCenters.clear();
    for (final i in registeredIndustries) {
      i.dispose();
    }
    registeredIndustries.clear();
  }

  List<WhiteListDistributionCenter> buildDistributionCenters(
      bool whiteListRegistered) {
    if (!whiteListRegistered) return const [];
    return distributionCenters
        .map((c) => c.toModel())
        .where((c) => c.name.isNotEmpty)
        .toList();
  }

  List<WhiteListRegisteredIndustry> buildRegisteredIndustries(
      bool whiteListRegistered) {
    if (!whiteListRegistered) return const [];
    return registeredIndustries
        .map((i) => i.toModel())
        .where((i) => i.factory.isNotEmpty || i.hsCodes.isNotEmpty)
        .toList();
  }

  void dispose() {
    clear();
  }
}

class WhiteListDynamicFieldsSection extends StatelessWidget {
  static final RegExp _hsPattern = RegExp(r'^\d{4}(\.?\d{0,2}){0,3}$');

  final WhiteListDynamicFieldsController controller;
  final ValueChanged<VoidCallback> onStateChanged;

  const WhiteListDynamicFieldsSection({
    super.key,
    required this.controller,
    required this.onStateChanged,
  });

  @override
  Widget build(BuildContext context) {
    final isAr = context.l10n.isArabic;

    return Padding(
      padding: const EdgeInsetsDirectional.only(start: 12, end: 12, bottom: 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SizedBox(height: 8),
          _buildDistributionCentersBlock(context, isAr),
          const SizedBox(height: 12),
          _buildRegisteredIndustriesBlock(context, isAr),
        ],
      ),
    );
  }

  Widget _buildDistributionCentersBlock(BuildContext context, bool isAr) {
    return Container(
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: AppTheme.white,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.emerald.withValues(alpha: 0.35)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.warehouse_outlined,
                  size: 16, color: AppTheme.emerald),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  isAr
                      ? 'مراكز التوزيع المعتمدة بالقائمة البيضاء'
                      : 'White List Distribution Centers',
                  style: const TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: 12.5,
                    color: AppTheme.charcoal,
                  ),
                ),
              ),
              AppButton(
                key: const ValueKey('wl_dc_add_btn'),
                label: isAr ? 'إضافة مركز' : 'Add Center',
                icon: Icons.add,
                variant: AppButtonVariant.secondary,
                onPressed: () =>
                    onStateChanged(controller.addDistributionCenter),
              ),
            ],
          ),
          if (controller.distributionCenters.isEmpty) ...[
            const SizedBox(height: 6),
            Text(
              isAr
                  ? 'لم يتم إضافة مراكز توزيع بعد.'
                  : 'No distribution centers added yet.',
              style: const TextStyle(
                  fontSize: 11.5, color: AppTheme.textSecondary),
            ),
          ] else ...[
            const SizedBox(height: 8),
            for (var i = 0; i < controller.distributionCenters.length; i++)
              _buildDistributionCenterCard(
                context,
                isAr,
                i,
                controller.distributionCenters[i],
              ),
          ],
        ],
      ),
    );
  }

  Widget _buildDistributionCenterCard(
    BuildContext context,
    bool isAr,
    int index,
    WhiteListDistributionCenterControllers item,
  ) {
    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 8),
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: AppTheme.cloudWhite,
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  isAr ? 'مركز توزيع #${index + 1}' : 'Center #${index + 1}',
                  style: const TextStyle(
                    fontWeight: FontWeight.w600,
                    fontSize: 12,
                    color: AppTheme.charcoal,
                  ),
                ),
              ),
              IconButton(
                key: ValueKey('wl_dc_remove_$index'),
                icon: const Icon(Icons.delete_outline,
                    size: 18, color: AppTheme.crimson),
                tooltip: isAr ? 'حذف' : 'Remove',
                onPressed: () => onStateChanged(
                    () => controller.removeDistributionCenter(index)),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Row(
            children: [
              Expanded(
                flex: 3,
                child: CustomTextField(
                  key: ValueKey('wl_dc_name_$index'),
                  controller: item.nameCtrl,
                  label: isAr ? 'اسم مركز التوزيع' : 'Center Name',
                  icon: Icons.store_outlined,
                  isRequired: true,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                flex: 2,
                child: CustomTextField(
                  key: ValueKey('wl_dc_country_$index'),
                  controller: item.countryCtrl,
                  label: isAr ? 'الدولة' : 'Country',
                  icon: Icons.public,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          CustomTextField(
            key: ValueKey('wl_dc_address_$index'),
            controller: item.addressCtrl,
            label: isAr ? 'العنوان' : 'Address',
            icon: Icons.location_on_outlined,
          ),
        ],
      ),
    );
  }

  Widget _buildRegisteredIndustriesBlock(BuildContext context, bool isAr) {
    return Container(
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: AppTheme.white,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.35)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.factory_outlined,
                  size: 16, color: AppTheme.cobalt),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  isAr
                      ? 'الصناعات والمصانع والبنود الجمركية المسجلة'
                      : 'Registered Industries, Factories & HS Codes',
                  style: const TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: 12.5,
                    color: AppTheme.charcoal,
                  ),
                ),
              ),
              AppButton(
                key: const ValueKey('wl_ind_add_btn'),
                label: isAr ? 'إضافة مصنع' : 'Add Factory',
                icon: Icons.add,
                variant: AppButtonVariant.secondary,
                onPressed: () =>
                    onStateChanged(controller.addRegisteredIndustry),
              ),
            ],
          ),
          if (controller.registeredIndustries.isEmpty) ...[
            const SizedBox(height: 6),
            Text(
              isAr
                  ? 'لم يتم إضافة مصانع أو صناعات مسجلة بعد.'
                  : 'No registered factories or industries added yet.',
              style: const TextStyle(
                  fontSize: 11.5, color: AppTheme.textSecondary),
            ),
          ] else ...[
            const SizedBox(height: 8),
            for (var i = 0; i < controller.registeredIndustries.length; i++)
              _buildRegisteredIndustryCard(
                context,
                isAr,
                i,
                controller.registeredIndustries[i],
              ),
          ],
        ],
      ),
    );
  }

  Widget _buildRegisteredIndustryCard(
    BuildContext context,
    bool isAr,
    int index,
    WhiteListRegisteredIndustryControllers item,
  ) {
    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 8),
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: AppTheme.cloudWhite,
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  isAr
                      ? 'مصنع / صناعة #${index + 1}'
                      : 'Factory / Industry #${index + 1}',
                  style: const TextStyle(
                    fontWeight: FontWeight.w600,
                    fontSize: 12,
                    color: AppTheme.charcoal,
                  ),
                ),
              ),
              IconButton(
                key: ValueKey('wl_ind_remove_$index'),
                icon: const Icon(Icons.delete_outline,
                    size: 18, color: AppTheme.crimson),
                tooltip: isAr ? 'حذف' : 'Remove',
                onPressed: () => onStateChanged(
                    () => controller.removeRegisteredIndustry(index)),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Row(
            children: [
              Expanded(
                flex: 3,
                child: CustomTextField(
                  key: ValueKey('wl_ind_factory_$index'),
                  controller: item.factoryCtrl,
                  label: isAr ? 'اسم المصنع' : 'Factory Name',
                  icon: Icons.precision_manufacturing_outlined,
                  isRequired: true,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                flex: 2,
                child: CustomTextField(
                  key: ValueKey('wl_ind_country_$index'),
                  controller: item.countryCtrl,
                  label: isAr ? 'بلد المنشأ' : 'Country',
                  icon: Icons.public,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                flex: 2,
                child: CustomTextField(
                  key: ValueKey('wl_ind_industry_$index'),
                  controller: item.industryCtrl,
                  label: isAr ? 'القطاع الصناعي' : 'Industry Sector',
                  icon: Icons.category_outlined,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                flex: 3,
                child: CustomTextField(
                  key: ValueKey('wl_ind_hs_$index'),
                  controller: item.hsCodesCtrl,
                  label: isAr
                      ? 'البنود الجمركية المعتمدة'
                      : 'Approved HS Codes',
                  hint: '8418, 8415.10',
                  icon: Icons.tag,
                  textDirection: TextDirection.ltr,
                  validator: (val) {
                    final codes = WhiteListRegisteredIndustry.parseHsCodesText(
                        val ?? '');
                    for (final code in codes) {
                      if (!_hsPattern.hasMatch(code)) {
                        return isAr
                            ? 'بند جمركي غير صالح: $code'
                            : 'Invalid HS code: $code';
                      }
                    }
                    return null;
                  },
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class WhiteListDetailsSummary extends StatelessWidget {
  final List<WhiteListDistributionCenter> distributionCenters;
  final List<WhiteListRegisteredIndustry> registeredIndustries;

  const WhiteListDetailsSummary({
    super.key,
    required this.distributionCenters,
    required this.registeredIndustries,
  });

  @override
  Widget build(BuildContext context) {
    if (distributionCenters.isEmpty && registeredIndustries.isEmpty) {
      return const SizedBox.shrink();
    }
    final isAr = context.l10n.isArabic;

    return Container(
      margin: const EdgeInsetsDirectional.only(top: 10),
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: AppTheme.emerald.withValues(alpha: 0.05),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.emerald.withValues(alpha: 0.3)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (distributionCenters.isNotEmpty) ...[
            Text(
              isAr
                  ? 'مراكز التوزيع المعتمدة:'
                  : 'Approved Distribution Centers:',
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.bold,
                color: AppTheme.charcoal,
              ),
            ),
            const SizedBox(height: 4),
            for (final c in distributionCenters)
              Padding(
                padding: const EdgeInsetsDirectional.only(bottom: 3),
                child: SelectableText(
                  '• ${c.name}${c.country != null ? " (${c.country})" : ""}${c.address != null ? " — ${c.address}" : ""}',
                  style: const TextStyle(
                      fontSize: 12, color: AppTheme.charcoal),
                ),
              ),
          ],
          if (distributionCenters.isNotEmpty &&
              registeredIndustries.isNotEmpty)
            const SizedBox(height: 8),
          if (registeredIndustries.isNotEmpty) ...[
            Text(
              isAr
                  ? 'المصانع والصناعات والبنود المسجلة:'
                  : 'Registered Factories, Industries & HS Scope:',
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.bold,
                color: AppTheme.charcoal,
              ),
            ),
            const SizedBox(height: 4),
            for (final ind in registeredIndustries)
              Padding(
                padding: const EdgeInsetsDirectional.only(bottom: 3),
                child: SelectableText(
                  '• ${ind.factory}${ind.country != null ? " (${ind.country})" : ""}${ind.industry != null ? " — ${ind.industry}" : ""}${ind.hsCodes.isNotEmpty ? " [${ind.hsCodes.join(", ")}]" : ""}',
                  style: const TextStyle(
                      fontSize: 12, color: AppTheme.charcoal),
                ),
              ),
          ],
        ],
      ),
    );
  }
}
