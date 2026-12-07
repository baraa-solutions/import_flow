import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/localization/api_error_text.dart';
import '../../core/localization/app_localizations.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/density_provider.dart';
import '../../core/widgets/searchable_dropdown_field.dart';
import '../../core/widgets/buttons/app_button.dart';
import '../../core/widgets/import_file_scope_selector.dart';
import '../../core/widgets/metric_card.dart';
import '../../core/widgets/page_header.dart';
import 'container_tracking_provider.dart';
import 'widgets/container_timeline_drawer.dart';
import 'widgets/container_tracker_table.dart';
import 'widgets/demurrage_per_container_card.dart';

/// Container Tracking Board Screen (Type C Coordinator)
/// Displays individual container lifecycle progression, milestone updates, and demurrage penalties.
class ContainerTrackingBoardScreen extends ConsumerStatefulWidget {
  /// Import file to open on; null shows the file picker's empty state.
  final int? shipmentId;

  const ContainerTrackingBoardScreen({super.key, this.shipmentId});

  @override
  ConsumerState<ContainerTrackingBoardScreen> createState() => _ContainerTrackingBoardScreenState();
}

class _ContainerTrackingBoardScreenState extends ConsumerState<ContainerTrackingBoardScreen> {
  final GlobalKey<ScaffoldState> _scaffoldKey = GlobalKey<ScaffoldState>();
  ContainerUnitData? _selectedContainerForDrawer;

  late int? _fileId = widget.shipmentId;

  void _showDemurrageDialog(ContainerUnitData container) {
    showDialog(
      context: context,
      builder: (ctx) => DemurragePerContainerCard(
        container: container,
        onRecalculate: () async {
          Navigator.of(ctx).pop();
          final repo = ref.read(containerTrackingRepositoryProvider);
          await repo.calculateDemurrage(container.id);
          ref.invalidate(containerTrackingListProvider);
        },
        onClose: () => Navigator.of(ctx).pop(),
      ),
    );
  }

  void _openTimelineDrawer(ContainerUnitData container) {
    setState(() {
      _selectedContainerForDrawer = container;
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        _scaffoldKey.currentState?.openEndDrawer();
      }
    });
  }

  void _showAddContainerDialog() {
    final l10n = context.l10n;
    final numController = TextEditingController();
    final sealController = TextEditingController();
    final weightController = TextEditingController();
    String isoType = '40HC';

    final isoTypeOptions = [
      SearchableDropdownItem(value: '20GP', label: l10n.containerTrackingType20Gp),
      SearchableDropdownItem(value: '40GP', label: l10n.containerTrackingType40Gp),
      SearchableDropdownItem(value: '40HC', label: l10n.containerTrackingType40Hc),
      SearchableDropdownItem(value: '45HC', label: l10n.containerTrackingType45Hc),
      SearchableDropdownItem(value: '20RF', label: l10n.containerTrackingType20Rf),
      SearchableDropdownItem(value: '40RF', label: l10n.containerTrackingType40Rf),
    ];

    showDialog(
      context: context,
      builder: (ctx) {
        final density = ref.read(displayDensityProvider);
        final fieldGap = density.byDensity(12.0, 8.0, 6.0);
        return SelectionArea(
          child: AlertDialog(
            title: Text(
              l10n.containerTrackingAddDialogTitle,
              style: TextStyle(
                fontWeight: FontWeight.bold,
                fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
              ),
            ),
            content: ConstrainedBox(
              constraints: BoxConstraints(
                maxWidth: 380,
                maxHeight: MediaQuery.sizeOf(ctx).height * 0.75,
              ),
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    TextField(
                      controller: numController,
                      decoration: InputDecoration(
                        labelText: l10n.containerTrackingNumberLabel,
                        hintText: l10n.containerTrackingNumberHint,
                      ),
                    ),
                    SizedBox(height: fieldGap),
                    TextField(
                      controller: sealController,
                      decoration: InputDecoration(labelText: l10n.containerTrackingSealNumberLabel),
                    ),
                    SizedBox(height: fieldGap),
                    StatefulBuilder(
                      builder: (context, setFieldState) => SearchableDropdownField<String>(
                        labelText: l10n.containerTrackingIsoTypeLabel,
                        value: isoType,
                        items: isoTypeOptions,
                        onChanged: (v) => setFieldState(() => isoType = v ?? '40HC'),
                        decoration: InputDecoration(labelText: l10n.containerTrackingIsoTypeLabel),
                      ),
                    ),
                    SizedBox(height: fieldGap),
                    TextField(
                      controller: weightController,
                      keyboardType: TextInputType.number,
                      decoration: InputDecoration(labelText: l10n.containerTrackingGrossWeightLabel),
                    ),
                  ],
                ),
              ),
            ),
            actions: [
              AppButton(label: l10n.cancel, variant: AppButtonVariant.secondary, onPressed: () => Navigator.of(ctx).pop()),
              AppButton(
                label: l10n.containerTrackingSaveContainerBtn,
                variant: AppButtonVariant.primary,
                onPressed: () async {
                  if (numController.text.trim().isEmpty) return;
                  final fileId = _fileId;
                  if (fileId == null) return;
                  Navigator.of(ctx).pop();
                  final repo = ref.read(containerTrackingRepositoryProvider);
                  await repo.createContainer(fileId, {
                    'container_number': numController.text.trim().toUpperCase(),
                    'seal_number': sealController.text.trim(),
                    'iso_type': isoType,
                    'gross_weight': double.tryParse(weightController.text.trim()),
                    'initial_free_time_days': 14,
                    'daily_demurrage_rate': 50.0,
                  });
                  ref.invalidate(containerTrackingListProvider);
                },
              ),
            ],
          ),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final fileId = _fileId;
    final l10n = context.l10n;

    return SelectionArea(
      child: Scaffold(
        key: _scaffoldKey,
        backgroundColor: AppTheme.surfaceAlt,
        appBar: PageHeader(
          icon: Icons.view_in_ar,
          iconColor: AppTheme.cobalt,
          title: l10n.containerTrackingTitle,
          subtitle: l10n.containerTrackingSubtitle,
          actions: [
            AppButton(
              label: l10n.refresh,
              icon: Icons.refresh,
              variant: AppButtonVariant.secondary,
              onPressed: fileId == null ? null : () => ref.invalidate(containerTrackingListProvider),
            ),
            const SizedBox(width: 8),
            AppButton(
              label: l10n.containerTrackingAddBtn,
              icon: Icons.add,
              variant: AppButtonVariant.primary,
              onPressed: fileId == null ? null : _showAddContainerDialog,
            ),
            const SizedBox(width: 12),
          ],
        ),
        endDrawer: _selectedContainerForDrawer != null
            ? Drawer(
                width: (MediaQuery.sizeOf(context).width * 0.9).clamp(280.0, 360.0),
                child: ContainerTimelineDrawer(
                  container: _selectedContainerForDrawer!,
                  onClose: () => Navigator.of(context).pop(),
                  onUpdateMilestone: (payload) async {
                    Navigator.of(context).pop();
                    final repo = ref.read(containerTrackingRepositoryProvider);
                    await repo.updateContainer(_selectedContainerForDrawer!.id, payload);
                    ref.invalidate(containerTrackingListProvider);
                  },
                ),
              )
            : null,
        body: Column(
          children: [
            ImportFileScopeSelector(selectedImportFileId: fileId, onChanged: (id) => setState(() => _fileId = id)),
            Expanded(child: fileId == null ? const ImportFileRequiredState() : _buildBoard(fileId, density)),
          ],
        ),
      ),
    );
  }

  Widget _buildBoard(int fileId, DisplayDensityMode density) {
    final l10n = context.l10n;
    final pad = density.contentPadding;
    final sectionGap = density.byDensity(12.0, 8.0, 4.0);

    return ref
        .watch(containerTrackingListProvider(fileId))
        .when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (err, _) => Center(
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const Icon(Icons.error_outline, size: 48, color: AppTheme.crimson),
                SizedBox(height: sectionGap),
                Text(
                  ApiErrorText.of(context.l10n, err),
                  style: TextStyle(
                    color: AppTheme.crimson,
                    fontSize: DisplayDensityMode.clampFontSize(density.inputFontSize),
                  ),
                ),
                SizedBox(height: sectionGap),
                AppButton(
                  label: l10n.retry,
                  icon: Icons.refresh,
                  variant: AppButtonVariant.primary,
                  onPressed: () => ref.invalidate(containerTrackingListProvider),
                ),
              ],
            ),
          ),
          data: (result) {
            final metrics = [
              MetricCardData(
                title: l10n.containerTrackingMetricTotal,
                value: '${result.total}',
                icon: Icons.inventory_2,
                color: AppTheme.cobalt,
              ),
              MetricCardData(
                title: l10n.containerTrackingMetricOnVessel,
                value: '${result.onVesselCount}',
                icon: Icons.directions_boat,
                color: AppTheme.textSecondary,
              ),
              MetricCardData(
                title: l10n.containerTrackingMetricDischarged,
                value: '${result.dischargedCount}',
                icon: Icons.download,
                color: AppTheme.charcoal,
              ),
              MetricCardData(
                title: l10n.containerTrackingMetricGateOutHeld,
                value: '${result.gateOutHeldCount}',
                icon: Icons.local_shipping,
                color: AppTheme.orange,
              ),
              MetricCardData(
                title: l10n.containerTrackingMetricReturnedEmpty,
                value: '${result.returnedEmptyCount}',
                icon: Icons.check_circle,
                color: AppTheme.emerald,
              ),
              MetricCardData(
                title: l10n.containerTrackingMetricTotalDemurrage,
                value: '${result.totalDemurrageAccrued.toStringAsFixed(0)} ${l10n.usdCurrency}',
                icon: Icons.warning_amber,
                color: result.totalDemurrageAccrued > 0 ? AppTheme.crimson : AppTheme.emerald,
              ),
            ];

            return Column(
              children: [
                Padding(
                  padding: EdgeInsets.symmetric(vertical: density.byDensity(8.0, 4.0, 2.0)),
                  child: MetricCardStrip(metrics: metrics),
                ),
                Expanded(
                  child: Padding(
                    padding: EdgeInsetsDirectional.fromSTEB(pad.left, 0, pad.right, pad.bottom),
                    child: Card(
                      elevation: 0,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(10),
                        side: BorderSide(color: AppTheme.border.withValues(alpha: 0.3)),
                      ),
                      child: ContainerTrackerTable(
                        containers: result.items,
                        onRefresh: () => ref.invalidate(containerTrackingListProvider),
                        onSelectTimeline: _openTimelineDrawer,
                        onSelectDemurrage: _showDemurrageDialog,
                      ),
                    ),
                  ),
                ),
              ],
            );
          },
        );
  }
}
