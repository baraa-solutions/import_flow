import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../../experience_guide/models/guide_entry_model.dart';
import '../../experience_guide/providers/experience_guide_provider.dart';
import '../../experience_guide/widgets/experience_guide_alert_banner.dart';
import '../../external_service_providers/providers/partners_provider.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../models/customs_clearance_model.dart';
import '../providers/customs_clearance_provider.dart';
import '../widgets/clearance_followup_tab.dart';
import '../widgets/clearance_screen_dialogs.dart';
import '../widgets/clearance_stage_actions_coordinator.dart';
import '../widgets/discrepancy_and_damage_tab.dart';
import '../widgets/drawing_samples_and_shortage_tab.dart';
import '../widgets/final_duty_payment_tab.dart';
import '../widgets/search_and_clone_customs_clearance_dialog.dart';
import '../widgets/under_bond_release_dialog.dart';

/// Operational Stage Screen for Customs Clearance & Port Operations (Type A Screen).
/// Strictly adheres to Clean Architecture, 400-Line ceiling, and Canonical Design Tokens.
class CustomsClearanceScreen extends ConsumerStatefulWidget {
  final int initialSubTab;
  final int? initialImportFileId;

  const CustomsClearanceScreen({
    super.key,
    this.initialSubTab = 0,
    this.initialImportFileId,
  });

  @override
  ConsumerState<CustomsClearanceScreen> createState() => _CustomsClearanceScreenState();
}

class _CustomsClearanceScreenState extends ConsumerState<CustomsClearanceScreen> {
  int _selectedTab = 0;
  final List<Map<String, dynamic>> _discrepancyProtocols = [];
  GuideMatchResultModel? _clearanceGuideMatchResult;

  late ClearanceStageActionsCoordinator _coordinator;

  @override
  void initState() {
    super.initState();
    _selectedTab = widget.initialSubTab;
    Future.microtask(() {
      _refreshData();
    });
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _coordinator = ClearanceStageActionsCoordinator(
      context: context,
      ref: ref,
      initialImportFileId: widget.initialImportFileId,
      onRefresh: _refreshData,
    );
  }

  @override
  void didUpdateWidget(covariant CustomsClearanceScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.initialSubTab != oldWidget.initialSubTab) {
      setState(() => _selectedTab = widget.initialSubTab);
    }
    if (widget.initialImportFileId != oldWidget.initialImportFileId) {
      _loadClearanceGuide(widget.initialImportFileId);
    }
  }

  void _refreshData() {
    if (!ref.read(customsClearanceProvider).isLoading) {
      ref.read(customsClearanceProvider.notifier).fetchRecords();
    }
    if (!ref.read(importFilesProvider).isLoading) {
      ref.read(importFilesProvider.notifier).fetchImportFiles();
    }
    if (!ref.read(partnersProvider).isLoading) {
      ref.read(partnersProvider.notifier).fetchPartners();
    }
    _loadClearanceGuide(widget.initialImportFileId);
  }

  Future<void> _loadClearanceGuide(int? fileId) async {
    if (fileId == null) {
      if (mounted) setState(() => _clearanceGuideMatchResult = null);
      return;
    }
    final files = ref.read(importFilesProvider).valueOrNull ?? [];
    final file = files.where((f) => f.importFileId == fileId).firstOrNull;
    if (file == null) {
      if (mounted) setState(() => _clearanceGuideMatchResult = null);
      return;
    }

    try {
      final res = await ref.read(experienceGuideProvider.notifier).matchImportFile(file);
      if (mounted) {
        setState(() => _clearanceGuideMatchResult = res);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, ApiErrorText.of(context.l10n, e), severity: AppSeverity.danger),
        );
      }
    }
  }

  void _showAddEditDialog([CustomsClearanceModel? recordToEdit, bool isCloneDraft = false]) {
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (context) => ClearanceFormDialog(
        recordToEdit: recordToEdit,
        isCloneDraft: isCloneDraft,
      ),
    );
  }

  void _openSearchAndCloneClearanceDialog(List<CustomsClearanceModel> records) {
    showDialog(
      context: context,
      builder: (ctx) => SearchAndCloneCustomsClearanceDialog(
        records: records,
        onSelectRecord: (rec) => _coordinator.cloneClearance(rec, (draft) {
          if (mounted) _showAddEditDialog(draft, true);
        }),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    ref.watch(displayDensityProvider);
    final clearanceAsync = ref.watch(customsClearanceProvider);

    return VerticalStageScaffold(
      stageCode: 'PHASE-5',
      titleAr: 'الميناء والتخليص الجمركي والمعاينة والمطابقة',
      titleEn: 'Port Operations & Customs Clearance Hub',
      headerIcon: Icons.gavel_rounded,
      headerColor: AppTheme.cobalt,
      showStageLifecycleControls: true,
      headerActions: _coordinator.buildHeaderActions(
        onRefreshData: _refreshData,
        onClone: () {
          final records = clearanceAsync.valueOrNull ?? [];
          if (records.isNotEmpty) _openSearchAndCloneClearanceDialog(records);
        },
      ),
      selectedIndex: _selectedTab,
      onTabSelected: (idx) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) setState(() => _selectedTab = idx);
        });
      },
      selectedImportFileId: widget.initialImportFileId,
      onShipmentStatusChanged: _refreshData,
      topBanner: (_clearanceGuideMatchResult != null && _clearanceGuideMatchResult!.matchedEntries.isNotEmpty)
          ? Padding(
              padding: const EdgeInsetsDirectional.fromSTEB(16, 12, 16, 0),
              child: ExperienceGuideAlertBanner(
                matchResult: _clearanceGuideMatchResult!,
              ),
            )
          : null,
      tabs: const [
        VerticalNavTabItem(
          icon: Icons.fact_check_outlined,
          titleAr: 'متابعة الكشف والتثمين والتفتيش الجمركي',
          titleEn: 'Customs Clearance Follow-up',
        ),
        VerticalNavTabItem(
          icon: Icons.science_outlined,
          titleAr: 'سحب العينات وتحديد عجز البضائع',
          titleEn: 'Drawing Samples & Shortage Tracking',
        ),
        VerticalNavTabItem(
          icon: Icons.report_problem_outlined,
          titleAr: 'إثبات الفاقد والتلف الجمركي ومحاضر النقص',
          titleEn: 'Discrepancy & Damage Registry',
        ),
        VerticalNavTabItem(
          icon: Icons.receipt_long_outlined,
          titleAr: 'سداد الرسوم والضرائب الجمركية النهائية',
          titleEn: 'Final Customs Duty Payment & Release',
        ),
      ],
      body: SelectionArea(
        child: clearanceAsync.when(
          loading: () => const AppLoadingState(),
          error: (err, stack) => AppErrorState(
            error: err,
            message: l.customsClearanceErrorFetch(ApiErrorText.of(l, err)),
            onRetry: _refreshData,
          ),
          data: (records) {
            switch (_selectedTab) {
              case 1:
                return DrawingSamplesAndShortageTab(
                  records: records,
                  onRefresh: _refreshData,
                );
              case 2:
                return DiscrepancyAndDamageTab(
                  records: records,
                  discrepancyProtocols: _discrepancyProtocols,
                  onRefresh: _refreshData,
                  onAddProtocol: (protocol) {
                    setState(() => _discrepancyProtocols.insert(0, protocol));
                  },
                );
              case 3:
                return FinalDutyPaymentTab(
                  records: records,
                  onRefresh: _refreshData,
                  onView: _coordinator.showClearanceDetails,
                  onPay: _coordinator.showDutyPaymentDialog,
                  onRelease: _coordinator.showFinalReleaseDialog,
                );
              case 0:
              default:
                return ClearanceFollowupTab(
                  records: records,
                  onRefresh: _refreshData,
                  onAddNew: () => _showAddEditDialog(),
                  onCloneFromList: _openSearchAndCloneClearanceDialog,
                  onViewDetails: _coordinator.showClearanceDetails,
                  onBrokerAuth: _coordinator.showBrokerAuth,
                  onDeliveryOrder: _coordinator.showDeliveryOrder,
                  onDeclaration46: _coordinator.showDeclaration46,
                  onInspection: _coordinator.showInspection,
                  onAssessDuties: _coordinator.showAssessDuties,
                  onEdit: (r) => _showAddEditDialog(r),
                  onCloneRecord: (rec) => _coordinator.cloneClearance(rec, (draft) {
                    if (mounted) _showAddEditDialog(draft, true);
                  }),
                  onUnderBond: (r) => showUnderBondReleaseDialog(
                    context,
                    ref,
                    clearanceId: r.customsClearanceId,
                    declarationNo: r.declaration46No ?? r.clearanceCode,
                    isAlreadyUnderBond: r.isUnderBondRelease,
                    version: r.version,
                    onDone: _refreshData,
                  ),
                  onPayDuty: _coordinator.showDutyPaymentDialog,
                  onRelease: _coordinator.showFinalReleaseDialog,
                  onExpenses: _coordinator.showClearanceExpensesDialog,
                  onFollowups: _coordinator.showFollowupDialog,
                );
            }
          },
        ),
      ),
    );
  }
}
