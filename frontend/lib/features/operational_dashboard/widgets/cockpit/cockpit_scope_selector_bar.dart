import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/locale_provider.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../../core/widgets/custom_text_field.dart';
import '../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../import_files/models/import_file_model.dart';
import '../../../projects/models/project_model.dart';
import '../../../projects/providers/projects_provider.dart';
import '../../providers/operational_dashboard_provider.dart';

/// Available scope views for the Operational Dashboard Cockpit.
enum CockpitScope { globalFleet, projectScope, focusedShipment }

/// Riverpod state providers managing cockpit toolbar state.
final cockpitScopeProvider = StateProvider<CockpitScope>((ref) => CockpitScope.globalFleet);
final cockpitSelectedProjectIdProvider = StateProvider<int?>((ref) => null);
final cockpitFocusedShipmentProvider = StateProvider<ImportFileModel?>((ref) => null);

/// Context Switcher Toolbar for the Operational Dashboard Cockpit.
class CockpitScopeSelectorBar extends ConsumerStatefulWidget {
  final VoidCallback? onRefresh;

  const CockpitScopeSelectorBar({super.key, this.onRefresh});

  @override
  ConsumerState<CockpitScopeSelectorBar> createState() => _CockpitScopeSelectorBarState();
}

class _CockpitScopeSelectorBarState extends ConsumerState<CockpitScopeSelectorBar> {
  final TextEditingController _quickSearchController = TextEditingController();

  @override
  void dispose() {
    _quickSearchController.dispose();
    super.dispose();
  }

  void _triggerRefresh() {
    if (widget.onRefresh != null) {
      widget.onRefresh!();
    } else {
      ref.invalidate(operationalDashboardProvider);
      ref.invalidate(projectsProvider);
      ref.read(operationalDashboardProvider.notifier).fetchDashboard();
    }
  }

  @override
  Widget build(BuildContext context) {
    final currentScope = ref.watch(cockpitScopeProvider);
    final selectedProjectId = ref.watch(cockpitSelectedProjectIdProvider);
    final focusedShipment = ref.watch(cockpitFocusedShipmentProvider);
    final dashboardState = ref.watch(operationalDashboardProvider);
    final projectsAsync = ref.watch(projectsProvider);
    final isDark = AppTheme.isDark(context);
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';

    final allShipments = dashboardState.data.asData?.value.shipments ?? const <ImportFileModel>[];
    final allProjects = projectsAsync.asData?.value ?? projectsAsync.valueOrNull ?? const <ProjectModel>[];

    return SelectionArea(
      child: Container(
        width: double.infinity,
        padding: const EdgeInsetsDirectional.fromSTEB(12, 8, 12, 8),
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkCardBackground : AppTheme.surface,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  AppButton(
                    label: isArabic ? 'أسطول العمليات الشامل' : 'Global Operations Fleet',
                    icon: Icons.public_outlined,
                    variant: currentScope == CockpitScope.globalFleet ? AppButtonVariant.primary : AppButtonVariant.ghost,
                    size: AppButtonSize.small,
                    onPressed: () {
                      ref.read(cockpitScopeProvider.notifier).state = CockpitScope.globalFleet;
                      ref.read(cockpitFocusedShipmentProvider.notifier).state = null;
                    },
                  ),
                  const SizedBox(width: 8),
                  AppButton(
                    label: isArabic ? 'حسب المشروع' : 'By Project',
                    icon: Icons.business_outlined,
                    variant: currentScope == CockpitScope.projectScope ? AppButtonVariant.primary : AppButtonVariant.ghost,
                    size: AppButtonSize.small,
                    onPressed: () => ref.read(cockpitScopeProvider.notifier).state = CockpitScope.projectScope,
                  ),
                  const SizedBox(width: 8),
                  AppButton(
                    label: isArabic ? 'كابينة الشحنة الفردية' : 'Single Shipment Cabin',
                    icon: Icons.inventory_2_outlined,
                    variant: currentScope == CockpitScope.focusedShipment ? AppButtonVariant.primary : AppButtonVariant.ghost,
                    size: AppButtonSize.small,
                    onPressed: () => ref.read(cockpitScopeProvider.notifier).state = CockpitScope.focusedShipment,
                  ),
                  const SizedBox(width: 16),
                  AppButton(
                    label: isArabic ? 'تحديث فوري' : 'Live Refresh',
                    icon: Icons.refresh_rounded,
                    variant: AppButtonVariant.outline,
                    size: AppButtonSize.small,
                    onPressed: _triggerRefresh,
                  ),
                ],
              ),
            ),
            if (currentScope == CockpitScope.projectScope) ...[
              const SizedBox(height: 8),
              _buildProjectScopeBar(isDark, isArabic, allProjects, allShipments, selectedProjectId),
            ],
            if (currentScope == CockpitScope.focusedShipment) ...[
              const SizedBox(height: 8),
              _buildFocusedShipmentBar(isDark, isArabic, allShipments, focusedShipment),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildProjectScopeBar(
    bool isDark,
    bool isArabic,
    List<ProjectModel> projects,
    List<ImportFileModel> shipments,
    int? selectedProjectId,
  ) {
    final projectShipments = selectedProjectId == null
        ? shipments
        : shipments.where((s) => s.projectIds.contains(selectedProjectId)).toList();

    final inTransitCount = projectShipments.where((s) {
      final phase = s.currentPhaseId ?? 0;
      final stage = (s.currentStageCode ?? s.currentStage).toUpperCase();
      return phase == 5 || stage.contains('TRANSIT') || stage.contains('SHIPPING') || stage.contains('PHASE_5');
    }).length;

    final totalCost = projectShipments.fold<double>(
      0.0,
      (acc, s) => acc + (s.actualLandedCostTotalEgp > 0 ? s.actualLandedCostTotalEgp : s.estimatedCost),
    );

    final projectItems = projects
        .where((p) => p.projectId != null)
        .map((p) => SearchableDropdownItem<int>(value: p.projectId!, label: '${p.projectCode} - ${p.projectName}'))
        .toList();

    return Wrap(
      spacing: 12,
      runSpacing: 8,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        SizedBox(
          width: 280,
          child: SearchableDropdownField<int>(
            value: selectedProjectId,
            labelText: isArabic ? 'المشروع المستهدف' : 'Target Project',
            hintText: isArabic ? 'اختر المشروع للتركيز...' : 'Select project to focus...',
            items: projectItems,
            onChanged: (val) => ref.read(cockpitSelectedProjectIdProvider.notifier).state = val,
          ),
        ),
        _buildMetricPill(
          Icons.local_shipping_outlined,
          isArabic ? 'إجمالي الشحنات' : 'Total Shipments',
          '${projectShipments.length}',
          AppTheme.cobalt,
          isDark,
        ),
        _buildMetricPill(
          Icons.directions_boat_outlined,
          isArabic ? 'حاويات في البحر' : 'Containers at Sea',
          '$inTransitCount',
          AppTheme.orange,
          isDark,
        ),
        _buildMetricPill(
          Icons.account_balance_wallet_outlined,
          isArabic ? 'تكلفة الإنزال' : 'Landed Cost',
          isArabic ? '${totalCost.toStringAsFixed(0)} ج.م' : '${totalCost.toStringAsFixed(0)} EGP',
          AppTheme.emerald,
          isDark,
        ),
      ],
    );
  }

  Widget _buildFocusedShipmentBar(
    bool isDark,
    bool isArabic,
    List<ImportFileModel> shipments,
    ImportFileModel? focusedShipment,
  ) {
    final shipmentItems = shipments
        .map((s) => SearchableDropdownItem<int>(
              value: s.importFileId,
              label: '${s.importFileCode} - ${s.blNumber ?? (isArabic ? 'بدون بوليصة' : 'No B/L')}',
              subtitle: s.supplierName,
            ))
        .toList();

    return Wrap(
      spacing: 12,
      runSpacing: 8,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        SizedBox(
          width: 200,
          child: CustomTextField(
            controller: _quickSearchController,
            label: isArabic ? 'بحث سريع برقم B/L' : 'Quick Search by B/L',
            hint: isArabic ? 'أدخل رقم B/L أو الكود...' : 'Enter B/L or code...',
            icon: Icons.search_rounded,
            textDirection: TextDirection.ltr,
          ),
        ),
        AppButton(
          label: isArabic ? 'تثبيت' : 'Pin',
          icon: Icons.pin_drop_outlined,
          variant: AppButtonVariant.primary,
          size: AppButtonSize.small,
          onPressed: () {
            final query = _quickSearchController.text.trim().toLowerCase();
            if (query.isEmpty) return;
            final match = shipments.where((s) {
              final code = s.importFileCode.toLowerCase();
              final bl = (s.blNumber ?? '').toLowerCase();
              return code.contains(query) || bl.contains(query);
            }).firstOrNull;
            if (match != null) {
              ref.read(cockpitFocusedShipmentProvider.notifier).state = match;
            }
          },
        ),
        SizedBox(
          width: 270,
          child: SearchableDropdownField<int>(
            value: focusedShipment?.importFileId,
            labelText: isArabic ? 'قائمة الشحنات المتاحة' : 'Available Shipments',
            hintText: isArabic ? 'اختر شحنة للتركيز...' : 'Select shipment to focus...',
            items: shipmentItems,
            onChanged: (id) {
              final selected = shipments.where((s) => s.importFileId == id).firstOrNull;
              ref.read(cockpitFocusedShipmentProvider.notifier).state = selected;
            },
          ),
        ),
        if (focusedShipment != null)
          _buildMetricPill(
            Icons.verified_outlined,
            isArabic ? 'الشحنة المثبتة' : 'Pinned Shipment',
            focusedShipment.importFileCode,
            AppTheme.cobalt,
            isDark,
          ),
        AppButton(
          label: isArabic ? 'إلغاء التثبيت والعودة للوضع العام' : 'Unpin & Return to Fleet',
          icon: Icons.restart_alt_rounded,
          variant: AppButtonVariant.outline,
          size: AppButtonSize.small,
          onPressed: () {
            _quickSearchController.clear();
            ref.read(cockpitScopeProvider.notifier).state = CockpitScope.globalFleet;
            ref.read(cockpitFocusedShipmentProvider.notifier).state = null;
          },
        ),
      ],
    );
  }

  Widget _buildMetricPill(IconData icon, String label, String value, Color color, bool isDark) {
    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(8, 4, 10, 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: isDark ? 0.18 : 0.08),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: color.withValues(alpha: isDark ? 0.4 : 0.25)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: color),
          const SizedBox(width: 6),
          Text(
            '$label: ',
            style: TextStyle(fontSize: 11, color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
          ),
          Text(
            value,
            style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold, color: color),
          ),
        ],
      ),
    );
  }
}
