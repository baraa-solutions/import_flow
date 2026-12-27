import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/permission_gate.dart';
import '../../../core/widgets/widgets.dart';
import '../models/document_validity_models.dart';
import '../providers/document_validity_provider.dart';
import 'gafta_member_edit_dialog.dart';

class GaftaMembersTab extends ConsumerStatefulWidget {
  const GaftaMembersTab({super.key});

  @override
  ConsumerState<GaftaMembersTab> createState() => _GaftaMembersTabState();
}

class _GaftaMembersTabState extends ConsumerState<GaftaMembersTab> {
  final TextEditingController _searchCtrl = TextEditingController();
  String _statusFilter = 'ALL';

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  AppSeverity _appStatusSeverity(String status) {
    switch (status.toUpperCase()) {
      case 'APPLIED':
        return AppSeverity.success;
      case 'SPECIAL_TREATMENT':
        return AppSeverity.warning;
      case 'NOT_APPLIED':
      default:
        return AppSeverity.danger;
    }
  }

  AppSeverity _ruleStatusSeverity(String status) =>
      status.toUpperCase() == 'CONFIRMED'
          ? AppSeverity.success
          : AppSeverity.warning;

  Future<void> _openEditDialog(GaftaMemberCountryModel item) async {
    final saved = await GaftaMemberEditDialog.show(context, item);
    if (saved == true && mounted) {
      AppTheme.snackBar(
        context,
        context.l10n.savedSuccessfully,
        severity: AppSeverity.success,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';
    final l10n = context.l10n;
    final membersAsync = ref.watch(gaftaMembersProvider);

    return membersAsync.when(
      loading: () => const AppLoadingState(),
      error: (err, _) => AppErrorState(
        error: err,
        onRetry: () => ref.read(gaftaMembersProvider.notifier).fetchMembers(),
      ),
      data: (allItems) {
        final q = _searchCtrl.text.trim().toLowerCase();
        final filtered = allItems.where((m) {
          if (_statusFilter != 'ALL' && m.applicationStatus != _statusFilter) {
            return false;
          }
          if (q.isEmpty) return true;
          return m.countryCode.toLowerCase().contains(q) ||
              m.countryNameAr.toLowerCase().contains(q) ||
              m.countryNameEn.toLowerCase().contains(q) ||
              (m.source ?? '').toLowerCase().contains(q);
        }).toList();

        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Container(
              padding: const EdgeInsetsDirectional.all(10),
              decoration: BoxDecoration(
                color: AppTheme.severityBackgroundOf(
                  context,
                  AppSeverity.warning,
                ),
                borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                border: Border.all(
                  color: AppTheme.severityForegroundOf(
                    context,
                    AppSeverity.warning,
                  ),
                ),
              ),
              child: Row(
                children: [
                  Icon(
                    Icons.warning_amber_rounded,
                    size: 18,
                    color: AppTheme.severityForegroundOf(
                      context,
                      AppSeverity.warning,
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      isArabic
                          ? 'تحذير المناطق الحرة: يُشترط شهادة منشأ عربية + قواعد المنشأ، وبعض البيانات المؤقتة مقفلة لحين موافقة المالك.'
                          : 'Free-zone warning: Arab CoO + RoO required; temporary rules remain locked pending owner approval.',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: AppTheme.severityForegroundOf(
                          context,
                          AppSeverity.warning,
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 10),
            ActionToolbar(
              searchController: _searchCtrl,
              onSearchChanged: (_) => setState(() {}),
              filters: [
                SizedBox(
                  width: 175,
                  child: SearchableDropdownField<String>(
                    value: _statusFilter,
                    labelText: isArabic ? 'حالة التطبيق' : 'Status',
                    items: const [
                      SearchableDropdownItem(value: 'ALL', label: 'ALL'),
                      SearchableDropdownItem(value: 'APPLIED', label: 'APPLIED'),
                      SearchableDropdownItem(
                        value: 'SPECIAL_TREATMENT',
                        label: 'SPECIAL_TREATMENT',
                      ),
                      SearchableDropdownItem(
                        value: 'NOT_APPLIED',
                        label: 'NOT_APPLIED',
                      ),
                    ],
                    onChanged: (v) {
                      if (v != null) setState(() => _statusFilter = v);
                    },
                  ),
                ),
              ],
              quickDataActions: [
                IconButton(
                  icon: const Icon(Icons.refresh, size: 18),
                  tooltip: l10n.refresh,
                  onPressed: () =>
                      ref.read(gaftaMembersProvider.notifier).fetchMembers(),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Expanded(
              child: EnterpriseDataTable<GaftaMemberCountryModel>(
                data: filtered,
                storageKey: 'gafta_member_countries_table',
                emptyMessage: isArabic
                    ? 'لا توجد دول مطابقة'
                    : 'No matching GAFTA members',
                emptyIcon: Icons.public_off_outlined,
                showHeaderToolbar: false,
                isScrollable: true,
                columns: [
                  EnterpriseColumn<GaftaMemberCountryModel>(
                    id: 'country',
                    title: isArabic ? 'الدولة' : 'Country',
                    width: 190,
                    searchValue: (m) =>
                        '${m.countryCode} ${m.countryNameAr} ${m.countryNameEn}',
                    exportValue: (m) =>
                        '${m.countryCode} - ${m.displayName(isArabic)}',
                    cellBuilder: (_, m, __) => Text(
                      '${m.countryCode} — ${m.displayName(isArabic)}',
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                  ),
                  EnterpriseColumn<GaftaMemberCountryModel>(
                    id: 'application_status',
                    title: isArabic ? 'حالة التطبيق' : 'Application',
                    width: 160,
                    cellBuilder: (_, m, __) => AppStatusBadge(
                      label: m.applicationStatus,
                      severity: _appStatusSeverity(m.applicationStatus),
                      size: AppStatusBadgeSize.small,
                    ),
                  ),
                  EnterpriseColumn<GaftaMemberCountryModel>(
                    id: 'rule_status',
                    title: isArabic ? 'حالة الاعتماد' : 'Rule Status',
                    width: 135,
                    cellBuilder: (_, m, __) => Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        AppStatusBadge(
                          label: m.ruleStatus,
                          severity: _ruleStatusSeverity(m.ruleStatus),
                          size: AppStatusBadgeSize.small,
                        ),
                        if (m.ruleStatus == 'TEMPORARY') ...[
                          const SizedBox(width: 4),
                          Icon(
                            Icons.lock_outline,
                            size: 14,
                            color: AppTheme.orangeTextOf(context),
                          ),
                        ],
                      ],
                    ),
                  ),
                  EnterpriseColumn<GaftaMemberCountryModel>(
                    id: 'effective_date',
                    title: isArabic ? 'تاريخ السريان' : 'Effective Date',
                    width: 120,
                    cellBuilder: (_, m, __) => Text(m.effectiveDateDisplay),
                  ),
                  EnterpriseColumn<GaftaMemberCountryModel>(
                    id: 'source',
                    title: isArabic ? 'المصدر' : 'Source',
                    width: 240,
                    cellBuilder: (_, m, __) => Wrap(
                      spacing: 6,
                      runSpacing: 4,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        if (m.isNewsSource)
                          const AppStatusBadge(
                            label: 'المصدر خبري',
                            severity: AppSeverity.warning,
                            size: AppStatusBadgeSize.small,
                            icon: Icons.newspaper_outlined,
                          ),
                        Text(
                          m.source ?? '—',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ],
                    ),
                  ),
                  EnterpriseColumn<GaftaMemberCountryModel>(
                    id: 'requirements',
                    title: isArabic ? 'الاشتراطات' : 'Requirements',
                    width: 190,
                    isSortable: false,
                    cellBuilder: (_, m, __) => Wrap(
                      spacing: 4,
                      runSpacing: 4,
                      children: [
                        if (m.freeZoneWarning)
                          AppStatusBadge(
                            label: isArabic ? 'مناطق حرة' : 'Free Zone',
                            severity: AppSeverity.warning,
                            size: AppStatusBadgeSize.small,
                            icon: Icons.warning_amber_rounded,
                          ),
                        if (m.requiresArabCooAndRoo)
                          const AppStatusBadge(
                            label: 'CoO+RoO',
                            severity: AppSeverity.info,
                            size: AppStatusBadgeSize.small,
                          ),
                      ],
                    ),
                  ),
                  EnterpriseColumn<GaftaMemberCountryModel>(
                    id: 'actions',
                    title: isArabic ? 'إجراءات' : 'Actions',
                    width: 80,
                    isSortable: false,
                    isSearchable: false,
                    cellBuilder: (_, m, __) => PermissionGate(
                      code: 'master_data.edit',
                      child: RowActionsPill(
                        onEdit: () => _openEditDialog(m),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        );
      },
    );
  }
}
