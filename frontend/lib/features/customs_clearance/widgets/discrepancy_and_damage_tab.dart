import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/metric_card.dart';
import '../models/customs_clearance_model.dart';
import '../services/discrepancy_and_damage_export_service.dart';
import 'customs_ui.dart';
import 'discrepancy_and_damage_table.dart';
import 'discrepancy_protocol_dialog.dart';

/// Screen 61: Customs Clearance - Discrepancy & Damage Registry SubTab.
class DiscrepancyAndDamageTab extends ConsumerStatefulWidget {
  final List<CustomsClearanceModel> records;
  final List<Map<String, dynamic>> discrepancyProtocols;
  final VoidCallback? onRefresh;
  final ValueChanged<Map<String, dynamic>>? onAddProtocol;

  const DiscrepancyAndDamageTab({
    super.key,
    required this.records,
    required this.discrepancyProtocols,
    this.onRefresh,
    this.onAddProtocol,
  });

  @override
  ConsumerState<DiscrepancyAndDamageTab> createState() => _DiscrepancyAndDamageTabState();
}

class _DiscrepancyAndDamageTabState extends ConsumerState<DiscrepancyAndDamageTab> {
  final TextEditingController _searchController = TextEditingController();
  String _statusFilter = 'ALL'; // ALL, CLAIM_SUBMITTED, APPROVED, UNDER_REVIEW
  bool _isExporting = false;

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  List<Map<String, dynamic>> get _filteredProtocols {
    return widget.discrepancyProtocols.where((p) {
      if (_statusFilter != 'ALL' && p['insurance_claim_status'] != _statusFilter) {
        return false;
      }
      final q = _searchController.text.trim().toLowerCase();
      if (q.isEmpty) return true;
      final protoNo = (p['protocol_no'] ?? '').toString().toLowerCase();
      final declNo = (p['declaration_no'] ?? '').toString().toLowerCase();
      final containerNo = (p['container_no'] ?? '').toString().toLowerCase();
      final damageType = (p['damage_type'] ?? '').toString().toLowerCase();
      final party = (p['responsible_party'] ?? '').toString().toLowerCase();
      final notes = (p['notes'] ?? '').toString().toLowerCase();
      return protoNo.contains(q) ||
          declNo.contains(q) ||
          containerNo.contains(q) ||
          damageType.contains(q) ||
          party.contains(q) ||
          notes.contains(q);
    }).toList();
  }

  Future<void> _addProtocol() async {
    final l = context.l10n;
    final protocol = await showAddDiscrepancyProtocolDialog(context);
    if (protocol == null || !mounted) return;
    widget.onAddProtocol?.call(protocol);
    ScaffoldMessenger.of(context).showSnackBar(
      AppTheme.snackBar(context, l.discrepancyDamageSaveSuccess, severity: AppSeverity.success),
    );
  }

  Future<void> _runExport(Future<void> Function() action) async {
    setState(() => _isExporting = true);
    try {
      await action();
    } finally {
      if (mounted) setState(() => _isExporting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final hasScope = context
            .getElementForInheritedWidgetOfExactType<UncontrolledProviderScope>() !=
        null;
    final density = hasScope
        ? ref.watch(displayDensityProvider)
        : DisplayDensityMode.comfortable;
    final filtered = _filteredProtocols;

    // KPI Metrics calculation
    final totalProtocols = widget.discrepancyProtocols.length;
    final totalLoss = widget.discrepancyProtocols.fold<double>(
      0.0,
      (sum, p) => sum + ((p['estimated_loss_egp'] as num?)?.toDouble() ?? 0.0),
    );
    final submittedClaims =
        widget.discrepancyProtocols.where((p) => p['insurance_claim_status'] == 'CLAIM_SUBMITTED').length;
    final approvedClaims =
        widget.discrepancyProtocols.where((p) => p['insurance_claim_status'] == 'APPROVED').length;

    final metrics = [
      MetricCardData(
        title: l.discrepancyDamageKpiTotalProtocols,
        value: '$totalProtocols',
        icon: Icons.assignment_outlined,
        color: AppTheme.charcoal,
      ),
      MetricCardData(
        title: '${l.discrepancyDamageKpiTotalLoss} (${l.egpCurrency})',
        value: CcFormat.money(totalLoss),
        icon: Icons.trending_down_rounded,
        color: AppTheme.crimson,
      ),
      MetricCardData(
        title: l.discrepancyDamageKpiClaimsSubmitted,
        value: '$submittedClaims',
        icon: Icons.pending_actions_rounded,
        color: AppTheme.orange,
      ),
      MetricCardData(
        title: l.discrepancyDamageKpiClaimsApproved,
        value: '$approvedClaims',
        icon: Icons.verified_user_rounded,
        color: AppTheme.emerald,
      ),
    ];

    return SelectionArea(
      child: SingleChildScrollView(
        padding: density.contentPadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            CcSectionCard(
              title: l.discrepancyDamageScreenTitle,
              icon: Icons.report_problem_rounded,
              accent: AppTheme.crimson,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    l.discrepancyDamageScreenSubtitle,
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(density.headerSubtitleFontSize),
                      color: AppTheme.textSecondaryOf(context),
                    ),
                  ),
                  SizedBox(height: density.byDensity(10.0, 8.0, 6.0)),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      AppButton(
                        label: l.discrepancyDamageExportTsvBtn,
                        icon: Icons.table_chart_outlined,
                        variant: AppButtonVariant.secondary,
                        size: AppButtonSize.small,
                        onPressed: _isExporting
                            ? null
                            : () => _runExport(
                                  () => DiscrepancyAndDamageExportService.saveDiscrepanciesTsvToFile(
                                    context,
                                    widget.discrepancyProtocols,
                                  ),
                                ),
                      ),
                      AppButton(
                        label: l.discrepancyDamageExportExcelBtn,
                        icon: Icons.file_present_outlined,
                        variant: AppButtonVariant.success,
                        size: AppButtonSize.small,
                        onPressed: _isExporting
                            ? null
                            : () => _runExport(
                                  () => DiscrepancyAndDamageExportService.saveDiscrepanciesCsvToFile(
                                    context,
                                    widget.discrepancyProtocols,
                                  ),
                                ),
                      ),
                      AppButton(
                        label: l.discrepancyDamagePrintPdfBtn,
                        icon: Icons.picture_as_pdf_outlined,
                        variant: AppButtonVariant.danger,
                        size: AppButtonSize.small,
                        onPressed: _isExporting
                            ? null
                            : () => _runExport(
                                  () => DiscrepancyAndDamageExportService.printOrSaveDiscrepancyPdf(
                                    context,
                                    widget.discrepancyProtocols,
                                  ),
                                ),
                      ),
                      AppButton(
                        label: l.discrepancyDamageCopyDossierBtn,
                        icon: Icons.copy_all_outlined,
                        variant: AppButtonVariant.ghost,
                        size: AppButtonSize.small,
                        onPressed: () => DiscrepancyAndDamageExportService.copyDossierToClipboard(
                          context,
                          widget.discrepancyProtocols,
                        ),
                      ),
                      AppButton(
                        label: l.discrepancyDamageAddProtocolBtn,
                        icon: Icons.add,
                        size: AppButtonSize.small,
                        onPressed: _addProtocol,
                      ),
                    ],
                  ),
                ],
              ),
            ),
            CcUi.metrics(metrics),
            const SizedBox(height: 16),
            CcSectionCard(
              title: l.discrepancyDamageSummaryHeader,
              icon: Icons.inventory_2_outlined,
              accent: AppTheme.crimson,
              margin: EdgeInsets.zero,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    spacing: 12,
                    runSpacing: 8,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      SizedBox(
                        width: 300,
                        child: TextField(
                          controller: _searchController,
                          style: const TextStyle(fontSize: 13),
                          decoration: InputDecoration(
                            hintText: l.discrepancyDamageSearchHint,
                            isDense: true,
                            prefixIcon: const Icon(Icons.search, size: 18),
                            suffixIcon: ValueListenableBuilder<TextEditingValue>(
                              valueListenable: _searchController,
                              builder: (context, val, _) {
                                if (val.text.isEmpty) return const SizedBox.shrink();
                                return Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    IconButton(
                                      icon: const Icon(Icons.copy, size: 14),
                                      tooltip: l.discrepancyDamageCopyFieldTooltip,
                                      onPressed: () => CopyHelper.copy(context, _searchController.text),
                                    ),
                                    IconButton(
                                      icon: const Icon(Icons.clear, size: 16),
                                      onPressed: () {
                                        _searchController.clear();
                                        setState(() {});
                                      },
                                    ),
                                  ],
                                );
                              },
                            ),
                            border: const OutlineInputBorder(),
                          ),
                          onChanged: (_) => setState(() {}),
                        ),
                      ),
                      Wrap(
                        spacing: 8,
                        runSpacing: 6,
                        children: [
                          _buildFilterChip(label: l.discrepancyDamageFilterAll, value: 'ALL'),
                          _buildFilterChip(label: l.discrepancyDamageFilterSubmitted, value: 'CLAIM_SUBMITTED'),
                          _buildFilterChip(label: l.discrepancyDamageFilterApproved, value: 'APPROVED'),
                          _buildFilterChip(label: l.discrepancyDamageFilterUnderReview, value: 'UNDER_REVIEW'),
                        ],
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  if (filtered.isEmpty)
                    SizedBox(
                      height: 170,
                      child: CcStateView.empty(
                        message: l.discrepancyDamageEmptyRecords,
                        icon: Icons.inventory_rounded,
                      ),
                    )
                  else
                    DiscrepancyAndDamageTable(protocols: filtered),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildFilterChip({required String label, required String value}) {
    final isSelected = _statusFilter == value;
    return FilterChip(
      selected: isSelected,
      label: Text(label, style: TextStyle(fontSize: 12, fontWeight: isSelected ? FontWeight.bold : FontWeight.normal)),
      selectedColor: AppTheme.crimsonLight,
      checkmarkColor: AppTheme.crimson,
      onSelected: (_) {
        setState(() => _statusFilter = value);
      },
    );
  }
}
