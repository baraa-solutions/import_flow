import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/permission_gate.dart';
import '../../../core/widgets/widgets.dart';
import '../models/document_validity_models.dart';
import '../providers/document_validity_provider.dart';
import '../widgets/gafta_members_tab.dart';
import '../widgets/validity_rule_edit_dialog.dart';

/// Screen 91 (Type B): Document Validity Rules & GAFTA Member Countries.
class DocumentValidityRulesScreen extends ConsumerStatefulWidget {
  const DocumentValidityRulesScreen({super.key});

  @override
  ConsumerState<DocumentValidityRulesScreen> createState() =>
      _DocumentValidityRulesScreenState();
}

class _DocumentValidityRulesScreenState
    extends ConsumerState<DocumentValidityRulesScreen>
    with SingleTickerProviderStateMixin {
  late final TabController _tabController;
  final TextEditingController _searchCtrl = TextEditingController();
  String _statusFilter = 'ALL';
  bool _includeInactive = false;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
    Future.microtask(() {
      ref.read(documentValidityRulesProvider.notifier).fetchRules();
      ref.read(gaftaMembersProvider.notifier).fetchMembers();
    });
  }

  @override
  void dispose() {
    _tabController.dispose();
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _openCreateDialog() async {
    final saved = await ValidityRuleEditDialog.show(context);
    if (saved == true && mounted) {
      AppTheme.snackBar(
        context,
        context.l10n.savedSuccessfully,
        severity: AppSeverity.success,
      );
    }
  }

  Future<void> _openEditDialog(DocumentValidityRuleModel item) async {
    final saved = await ValidityRuleEditDialog.show(context, existing: item);
    if (saved == true && mounted) {
      AppTheme.snackBar(
        context,
        context.l10n.savedSuccessfully,
        severity: AppSeverity.success,
      );
    }
  }

  Future<void> _deleteRule(DocumentValidityRuleModel item) async {
    final l10n = context.l10n;
    final confirmed = await AppConfirmDialog.showDelete(
      context,
      entityName: item.ruleCode,
    );
    if (!confirmed) return;

    try {
      await ref
          .read(documentValidityRulesProvider.notifier)
          .deleteRule(item.ruleId);
      if (mounted) {
        AppTheme.snackBar(
          context,
          l10n.deletedSuccessfully,
          severity: AppSeverity.success,
        );
      }
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          ApiErrorText.of(l10n, e),
          severity: AppSeverity.danger,
        );
      }
    }
  }

  Widget _buildRulesTab(bool isArabic, AppLocalizations l10n) {
    final rulesAsync = ref.watch(documentValidityRulesProvider);
    return rulesAsync.when(
      loading: () => const AppLoadingState(),
      error: (err, _) => AppErrorState(
        error: err,
        onRetry: () =>
            ref.read(documentValidityRulesProvider.notifier).fetchRules(),
      ),
      data: (allItems) {
        final q = _searchCtrl.text.trim().toLowerCase();
        final filtered = allItems.where((r) {
          if (_statusFilter != 'ALL' &&
              r.verificationStatus != _statusFilter) {
            return false;
          }
          if (q.isEmpty) return true;
          return r.ruleCode.toLowerCase().contains(q) ||
              r.documentType.toLowerCase().contains(q) ||
              r.ruleNameAr.toLowerCase().contains(q) ||
              r.ruleNameEn.toLowerCase().contains(q) ||
              (r.sourceReference ?? '').toLowerCase().contains(q);
        }).toList();

        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            ActionToolbar(
              searchController: _searchCtrl,
              onSearchChanged: (_) => setState(() {}),
              filters: [
                SizedBox(
                  width: 155,
                  child: SearchableDropdownField<String>(
                    value: _statusFilter,
                    labelText: isArabic ? 'حالة الاعتماد' : 'Status',
                    items: const [
                      SearchableDropdownItem(value: 'ALL', label: 'ALL'),
                      SearchableDropdownItem(
                        value: 'TEMPORARY',
                        label: 'TEMPORARY',
                      ),
                      SearchableDropdownItem(
                        value: 'CONFIRMED',
                        label: 'CONFIRMED',
                      ),
                    ],
                    onChanged: (v) {
                      if (v != null) setState(() => _statusFilter = v);
                    },
                  ),
                ),
                const SizedBox(width: 8),
                FilterChip(
                  label: Text(
                    isArabic ? 'عرض غير النشط' : 'Include Inactive',
                    style: const TextStyle(fontSize: 12),
                  ),
                  selected: _includeInactive,
                  onSelected: (v) {
                    setState(() => _includeInactive = v);
                    ref
                        .read(documentValidityRulesProvider.notifier)
                        .fetchRules(includeInactive: v);
                  },
                ),
              ],
              quickDataActions: [
                IconButton(
                  icon: const Icon(Icons.refresh, size: 18),
                  tooltip: l10n.refresh,
                  onPressed: () => ref
                      .read(documentValidityRulesProvider.notifier)
                      .fetchRules(),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Expanded(
              child: EnterpriseDataTable<DocumentValidityRuleModel>(
                data: filtered,
                storageKey: 'document_validity_rules_table',
                emptyMessage: isArabic
                    ? 'لا توجد قواعد صلاحية مطابقة'
                    : 'No matching validity rules',
                emptyIcon: Icons.rule_outlined,
                showHeaderToolbar: false,
                isScrollable: true,
                columns: [
                  EnterpriseColumn<DocumentValidityRuleModel>(
                    id: 'rule_code',
                    title: isArabic ? 'الكود' : 'Code',
                    width: 160,
                    cellBuilder: (_, r, __) => Text(
                      r.ruleCode,
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                  ),
                  EnterpriseColumn<DocumentValidityRuleModel>(
                    id: 'rule_name',
                    title: isArabic ? 'اسم القاعدة' : 'Rule Name',
                    width: 220,
                    cellBuilder: (_, r, __) => Text(
                      r.displayName(isArabic),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  EnterpriseColumn<DocumentValidityRuleModel>(
                    id: 'document_type',
                    title: isArabic ? 'نوع المستند' : 'Doc Type',
                    width: 150,
                    cellBuilder: (_, r, __) => AppStatusBadge(
                      label: r.documentType,
                      severity: AppSeverity.info,
                      size: AppStatusBadgeSize.small,
                    ),
                  ),
                  EnterpriseColumn<DocumentValidityRuleModel>(
                    id: 'validity',
                    title: isArabic ? 'مدة الصلاحية' : 'Validity',
                    width: 120,
                    cellBuilder: (_, r, __) =>
                        Text(r.validityDurationDisplay(isArabic)),
                  ),
                  EnterpriseColumn<DocumentValidityRuleModel>(
                    id: 'warning_days',
                    title: isArabic ? 'تنبيه قبل' : 'Warn Days',
                    width: 95,
                    isNumeric: true,
                    cellBuilder: (_, r, __) => Text(
                      r.warningDaysBefore != null
                          ? '${r.warningDaysBefore}'
                          : '—',
                    ),
                  ),
                  EnterpriseColumn<DocumentValidityRuleModel>(
                    id: 'effective_date',
                    title: isArabic ? 'تاريخ السريان' : 'Effective Date',
                    width: 120,
                    cellBuilder: (_, r, __) => Text(r.effectiveDateDisplay),
                  ),
                  EnterpriseColumn<DocumentValidityRuleModel>(
                    id: 'verification_status',
                    title: isArabic ? 'حالة التحقق' : 'Verification',
                    width: 130,
                    cellBuilder: (_, r, __) => AppStatusBadge(
                      label: r.verificationStatus,
                      severity: r.verificationStatus == 'CONFIRMED'
                          ? AppSeverity.success
                          : AppSeverity.warning,
                      size: AppStatusBadgeSize.small,
                    ),
                  ),
                  EnterpriseColumn<DocumentValidityRuleModel>(
                    id: 'source_reference',
                    title: isArabic ? 'المصدر' : 'Source',
                    width: 210,
                    cellBuilder: (_, r, __) => Text(
                      r.sourceReference ?? '—',
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  EnterpriseColumn<DocumentValidityRuleModel>(
                    id: 'actions',
                    title: isArabic ? 'إجراءات' : 'Actions',
                    width: 110,
                    isSortable: false,
                    isSearchable: false,
                    cellBuilder: (_, r, __) => PermissionGate(
                      code: 'master_data.edit',
                      child: RowActionsPill(
                        onEdit: () => _openEditDialog(r),
                        onDelete: () => _deleteRule(r),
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

  @override
  Widget build(BuildContext context) {
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';
    final l10n = context.l10n;

    return SelectionArea(
      child: Scaffold(
        backgroundColor: AppTheme.surfaceAltOf(context),
        appBar: PageHeader(
          icon: Icons.rule_folder_outlined,
          iconColor: AppTheme.cobalt,
          title: isArabic
              ? 'قواعد صلاحية المستندات ودول جافتا'
              : 'Document Validity Rules & GAFTA',
          subtitle: isArabic
              ? 'إدارة مدد الصلاحية ومصادر القواعد وحالة تطبيق اتفاقية جافتا'
              : 'Manage validity durations, source verification, and GAFTA status',
          actions: [
            PermissionGate(
              code: 'master_data.edit',
              child: AppButton(
                label: isArabic ? 'إضافة قاعدة' : 'Add Rule',
                icon: Icons.add,
                variant: AppButtonVariant.primary,
                size: AppButtonSize.small,
                onPressed: _openCreateDialog,
              ),
            ),
            const BackToDashboardButton(),
          ],
        ),
        body: Padding(
          padding: const EdgeInsetsDirectional.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Material(
                color: AppTheme.surfaceOf(context),
                borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                child: TabBar(
                  controller: _tabController,
                  labelColor: AppTheme.cobaltTextOf(context),
                  unselectedLabelColor: AppTheme.textSecondaryOf(context),
                  indicatorColor: AppTheme.cobalt,
                  tabs: [
                    Tab(
                      icon: const Icon(Icons.rule_outlined, size: 18),
                      text: isArabic ? 'قواعد الصلاحية' : 'Validity Rules',
                    ),
                    Tab(
                      icon: const Icon(Icons.public_outlined, size: 18),
                      text: isArabic ? 'دول اتفاقية جافتا' : 'GAFTA Members',
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              Expanded(
                child: TabBarView(
                  controller: _tabController,
                  children: [
                    _buildRulesTab(isArabic, l10n),
                    const GaftaMembersTab(),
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
