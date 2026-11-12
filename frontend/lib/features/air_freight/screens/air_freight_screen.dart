import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../models/air_shipment_model.dart';
import '../providers/air_freight_provider.dart';
import '../widgets/air_shipment_form_dialog.dart';

/// Air Freight Operations & Draft AWB Review Hub (Phase 4 Lifecycle).
class AirFreightScreen extends ConsumerStatefulWidget {
  const AirFreightScreen({super.key});

  @override
  ConsumerState<AirFreightScreen> createState() => _AirFreightScreenState();
}

class _AirFreightScreenState extends ConsumerState<AirFreightScreen> {
  String _searchQuery = '';
  final TextEditingController _searchCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      if (!ref.read(importFilesProvider).isLoading) {
        ref.read(importFilesProvider.notifier).fetchImportFiles();
      }
    });
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  void _refresh() {
    ref.invalidate(airRecordsProvider);
    ref.invalidate(draftAwbSessionsProvider);
  }

  Future<void> _confirmDelete(AirShipmentRecordModel record, bool isAr) async {
    final confirmed = await AppConfirmDialog.showDelete(
      context,
      entityName: record.recordCode,
    );
    if (!confirmed || !mounted) return;
    try {
      await ref.read(airFreightActionsProvider).deleteRecord(record.recordId);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            ApiErrorText.of(context.l10n, e),
            severity: AppSeverity.danger,
          ),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final isAr = ref.watch(localeProvider).languageCode == 'ar';
    final density = ref.watch(displayDensityProvider);
    final recordsAsync = ref.watch(airRecordsProvider);

    return SelectionArea(
      child: Scaffold(
        backgroundColor: AppTheme.surfaceAltOf(context),
        appBar: PageHeader(
          icon: Icons.flight_outlined,
          iconColor: AppTheme.sorourSky,
          title: isAr
              ? 'عمليات الشحن الجوي ومراجعة بوليصة AWB'
              : 'Air Freight Operations & Draft AWB',
          subtitle: isAr ? 'المرحلة 4 — حجز الشحن الجوي' : 'Phase 4 — Air Freight Booking',
          actions: [
            AppButton(
              label: isAr ? 'شحنة جوية جديدة' : 'New Air Shipment',
              icon: Icons.add,
              variant: AppButtonVariant.primary,
              size: AppButtonSize.small,
              onPressed: () => AirShipmentFormDialog.show(context),
            ),
            const SizedBox(width: 8),
            IconButton(
              icon: Icon(Icons.refresh, color: AppTheme.white, size: density.buttonIconSize),
              tooltip: isAr ? 'تحديث' : 'Refresh',
              onPressed: _refresh,
            ),
            const BackToDashboardButton(),
            const SizedBox(width: 12),
          ],
        ),
        body: Padding(
          padding: const EdgeInsetsDirectional.all(16),
          child: Column(
            children: [
              recordsAsync.when(
                data: (items) => _buildMetrics(items, isAr),
                loading: () => const SizedBox.shrink(),
                error: (_, __) => const SizedBox.shrink(),
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  SizedBox(
                    width: 320,
                    child: AppSearchField(
                      controller: _searchCtrl,
                      hint: isAr
                          ? 'بحث برقم MAWB أو الرحلة أو شركة الطيران'
                          : 'Search MAWB, flight or airline',
                      onChanged: (v) => setState(() => _searchQuery = v.trim().toLowerCase()),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Expanded(
                child: recordsAsync.when(
                  loading: () => const AppLoadingState(),
                  error: (err, _) => AppErrorState(
                    message: ApiErrorText.of(context.l10n, err),
                    onRetry: _refresh,
                  ),
                  data: (items) {
                    final filtered = _searchQuery.isEmpty
                        ? items
                        : items.where((r) {
                            return r.recordCode.toLowerCase().contains(_searchQuery) ||
                                (r.masterAwb ?? '').toLowerCase().contains(_searchQuery) ||
                                (r.airlineName ?? '').toLowerCase().contains(_searchQuery) ||
                                (r.flightNumber ?? '').toLowerCase().contains(_searchQuery);
                          }).toList();

                    if (filtered.isEmpty) {
                      return AppEmptyState(
                        message: isAr ? 'لا توجد سجلات شحن جوي بعد' : 'No air freight records yet',
                        icon: Icons.flight_takeoff_outlined,
                      );
                    }

                    return ListView.separated(
                      itemCount: filtered.length,
                      separatorBuilder: (_, __) => const SizedBox(height: 8),
                      itemBuilder: (_, idx) => _buildRecordCard(filtered[idx], isAr, density),
                    );
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildMetrics(List<AirShipmentRecordModel> items, bool isAr) {
    final totalWeight = items.fold<double>(0, (s, r) => s + r.chargeableWeightKg);
    final totalAmount = items.fold<double>(0, (s, r) => s + r.freightTotalAmount);
    final inTransit = items.where((r) => r.status == 'IN_TRANSIT').length;

    return MetricCardStrip(
      metrics: [
        MetricCardData(
          title: isAr ? 'إجمالي الشحنات الجوية' : 'Total Air Shipments',
          value: '${items.length}',
          icon: Icons.flight_outlined,
          color: AppTheme.cobalt,
        ),
        MetricCardData(
          title: isAr ? 'شحنات في الجو' : 'In Transit',
          value: '$inTransit',
          icon: Icons.flight_takeoff_outlined,
          color: AppTheme.orange,
        ),
        MetricCardData(
          title: isAr ? 'الوزن المحاسبي كجم' : 'Chargeable Weight KG',
          value: totalWeight.toStringAsFixed(1),
          icon: Icons.scale_outlined,
          color: AppTheme.emerald,
        ),
        MetricCardData(
          title: isAr ? 'إجمالي النولون الجوي' : 'Total Air Freight',
          value: totalAmount.toStringAsFixed(2),
          icon: Icons.attach_money_outlined,
          color: AppTheme.charcoal,
        ),
      ],
    );
  }

  Widget _buildRecordCard(
    AirShipmentRecordModel r,
    bool isAr,
    DisplayDensityMode density,
  ) {
    return Container(
      padding: const EdgeInsetsDirectional.all(14),
      decoration: AppTheme.cardDecorationOf(context),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsetsDirectional.all(10),
            decoration: BoxDecoration(
              color: AppTheme.cobaltLight,
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            ),
            child: const Icon(Icons.flight_outlined, color: AppTheme.cobalt),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Directionality(
                      textDirection: TextDirection.ltr,
                      child: Text(
                        r.recordCode,
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          fontSize: DisplayDensityMode.clampFontSize(13.5),
                          color: AppTheme.textPrimaryOf(context),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    AppStatusBadge.fromStatus(status: r.status),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  '${r.airlineName ?? '-'} | MAWB: ${r.masterAwb ?? '-'} | ${r.originAirport ?? '-'} -> ${r.destinationAirport ?? '-'}',
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(12),
                    color: AppTheme.textSecondaryOf(context),
                  ),
                ),
              ],
            ),
          ),
          Text(
            '${r.chargeableWeightKg.toStringAsFixed(1)} KG / ${r.freightTotalAmount.toStringAsFixed(2)} ${r.currency}',
            style: TextStyle(
              fontWeight: FontWeight.w600,
              fontSize: DisplayDensityMode.clampFontSize(12.5),
              color: AppTheme.textPrimaryOf(context),
            ),
          ),
          const SizedBox(width: 12),
          IconButton(
            icon: const Icon(Icons.edit_outlined, color: AppTheme.cobalt),
            tooltip: isAr ? 'تعديل' : 'Edit',
            onPressed: () => AirShipmentFormDialog.show(context, existing: r),
          ),
          IconButton(
            icon: const Icon(Icons.delete_outline, color: AppTheme.crimson),
            tooltip: isAr ? 'حذف' : 'Delete',
            onPressed: () => _confirmDelete(r, isAr),
          ),
        ],
      ),
    );
  }
}
