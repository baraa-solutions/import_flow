import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/customs_abandonment_model.dart';
import '../services/customs_abandonment_service.dart';
import 'hazardous_storage_warning.dart';
import 'abandonment_extension_request_dialog.dart';
import 'abandonment_radar_card.dart';
import 'warehouse_transfer_dialog.dart';

class CustomsAbandonmentRadarDialog extends ConsumerStatefulWidget {
  const CustomsAbandonmentRadarDialog({super.key});

  static Future<void> show(BuildContext context) {
    return showDialog(
      context: context,
      barrierDismissible: true,
      builder: (context) => const CustomsAbandonmentRadarDialog(),
    );
  }

  @override
  ConsumerState<CustomsAbandonmentRadarDialog> createState() => _CustomsAbandonmentRadarDialogState();
}

class _CustomsAbandonmentRadarDialogState extends ConsumerState<CustomsAbandonmentRadarDialog> {
  final TextEditingController _searchController = TextEditingController();
  List<CustomsAbandonmentRadarModel> _records = [];
  CustomsAbandonmentSummaryModel? _summary;
  bool _isLoading = false;
  String _selectedRisk = 'All';
  String? _errorMessage;

  @override
  void initState() {
    super.initState();
    _loadData();
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _loadData() async {
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });
    try {
      final service = ref.read(customsAbandonmentServiceProvider);
      final list = await service.listRadars(
        riskLevel: _selectedRisk == 'NEEDS_REVIEW' ? null : _selectedRisk,
        abandonmentStatus: _selectedRisk == 'NEEDS_REVIEW' ? 'NEEDS_REVIEW' : null,
        search: _searchController.text.trim(),
      );
      final sum = await service.getSummary();
      if (mounted) {
        setState(() {
          _records = list;
          _summary = sum;
          _isLoading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _errorMessage = e.toString();
          _isLoading = false;
        });
      }
    }
  }

  Future<void> _triggerRecalculate() async {
    setState(() => _isLoading = true);
    try {
      final service = ref.read(customsAbandonmentServiceProvider);
      await service.recalculate();
      if (!mounted) return;
      AppTheme.snackBar(context, 'تمت إعادة تقييم مدد المهمل الجمركي بنجاح', severity: AppSeverity.success);
      await _loadData();
    } catch (e) {
      if (!mounted) return;
      AppTheme.snackBar(context, 'فشل في إعادة الاحتساب: $e', severity: AppSeverity.danger);
      setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Dialog(
      insetPadding: const EdgeInsets.symmetric(horizontal: 24, vertical: 24),
      backgroundColor: Colors.transparent,
      child: SelectionArea(
        child: Container(
          width: 1100,
          constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.85),
          decoration: BoxDecoration(
            color: Theme.of(context).scaffoldBackgroundColor,
            borderRadius: BorderRadius.circular(12),
            boxShadow: [
              BoxShadow(
                color: AppTheme.charcoal.withValues(alpha: 0.2),
                blurRadius: 16,
                offset: const Offset(0, 4),
              ),
            ],
          ),
          child: Column(
            children: [
              // Header
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
                decoration: const BoxDecoration(
                  color: AppTheme.charcoal,
                  borderRadius: BorderRadius.vertical(top: Radius.circular(12)),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.radar_rounded, color: AppTheme.crimson, size: 26),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            context.l10n.abandonmentRadar,
                            style: const TextStyle(color: AppTheme.cloudWhite, fontSize: 16, fontWeight: FontWeight.bold),
                          ),
                          Text(
                            '${context.l10n.estimatedPeriodNotice} — ${context.l10n.customsLegalReview}',
                            style: const TextStyle(color: AppTheme.darkTextMuted, fontSize: 11.5),
                          ),
                        ],
                      ),
                    ),
                    AppButton(
                      label: 'إعادة احتساب',
                      icon: Icons.refresh_rounded,
                      variant: AppButtonVariant.secondary,
                      size: AppButtonSize.small,
                      onPressed: _isLoading ? null : _triggerRecalculate,
                    ),
                    const SizedBox(width: 8),
                    IconButton(
                      icon: const Icon(Icons.close_rounded, color: AppTheme.cloudWhite),
                      onPressed: () => Navigator.of(context).pop(),
                    ),
                  ],
                ),
              ),

              const HazardousStorageWarning(),

              // Summary Metrics Bar
              if (_summary != null)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
                  color: AppTheme.surfaceAlt,
                  child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: [
                        _buildMetricChip('إجمالي الشحنات', '${_summary!.totalRadars}', AppTheme.charcoal),
                        const SizedBox(width: 8),
                        _buildMetricChip('طبيعي 🟢', '${_summary!.normalCount}', AppTheme.emerald),
                        const SizedBox(width: 8),
                        _buildMetricChip('إنذار (15 يوم) 🟡', '${_summary!.warning15DaysCount}', AppTheme.orange),
                        const SizedBox(width: 8),
                        _buildMetricChip('حرج (7 أيام) 🔴', '${_summary!.critical7DaysCount}', AppTheme.crimson),
                        const SizedBox(width: 8),
                        _buildMetricChip(context.l10n.estimatedPeriodExpired, '${_summary!.underInventoryCount}', AppTheme.sorourNavy),
                        const SizedBox(width: 24),
                        Text(
                          'موانئ بحرية: ${_summary!.seaportCount} | جافة/جوية: ${_summary!.dryPortCount + _summary!.airportCount}',
                          style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary, fontWeight: FontWeight.bold),
                        ),
                      ],
                    ),
                  ),
                ),

              // Filter & Search Toolbar
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
                child: Row(
                  children: [
                    SizedBox(
                      width: 240,
                      child: AppSearchField(
                        controller: _searchController,
                        hint: 'بحث برقم الملف، البوليصة، أو الجمرك...',
                        onChanged: (_) => _loadData(),
                      ),
                    ),
                    const SizedBox(width: 12),
                    const Text('مستوى الخطورة: ', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                    DropdownButton<String>(
                      value: _selectedRisk,
                      underline: const SizedBox(),
                      items: [
                        const DropdownMenuItem(value: 'All', child: Text('كافة المستويات')),
                        DropdownMenuItem(value: 'NEEDS_REVIEW', child: Text(context.l10n.abandonmentReview)),
                        const DropdownMenuItem(value: 'CRITICAL_7_DAYS', child: Text('🔴 حرج (≤ 7 أيام)')),
                        const DropdownMenuItem(value: 'WARNING_15_DAYS', child: Text('🟡 إنذار (≤ 15 يوماً)')),
                        const DropdownMenuItem(value: 'NORMAL', child: Text('🟢 طبيعي')),
                        DropdownMenuItem(value: 'UNDER_ABANDONMENT_INVENTORY', child: Text(context.l10n.estimatedPeriodExpired)),
                      ],
                      onChanged: (val) {
                        if (val != null) {
                          setState(() => _selectedRisk = val);
                          _loadData();
                        }
                      },
                    ),
                    const Spacer(),
                    IconButton(
                      icon: const Icon(Icons.refresh),
                      tooltip: 'تحديث القائمة',
                      onPressed: _loadData,
                    ),
                  ],
                ),
              ),

              const Divider(height: 1),

              // Content Table
              Expanded(
                child: _isLoading
                    ? const AppLoadingState()
                    : _errorMessage != null
                        ? AppErrorState(message: _errorMessage!, onRetry: _loadData)
                        : _records.isEmpty
                            ? Center(
                                child: Column(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    const Icon(Icons.shield_outlined, size: 54, color: AppTheme.emerald),
                                    const SizedBox(height: 12),
                                    Text(
                                      context.l10n.abandonmentNoMatches,
                                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                                    ),
                                  ],
                                ),
                              )
                            : ListView.separated(
                                padding: const EdgeInsets.all(12),
                                itemCount: _records.length,
                                separatorBuilder: (_, __) => const SizedBox(height: 8),
                                itemBuilder: (context, idx) {
                                  final item = _records[idx];
                                  return AbandonmentRadarCard(
                                    item: item,
                                    onRecordTransfer: () async {
                                      final recorded = await showDialog<bool>(
                                        context: context,
                                        barrierDismissible: false,
                                        builder: (_) => WarehouseTransferDialog(item: item),
                                      );
                                      if (mounted && recorded == true) await _loadData();
                                    },
                                    onRequestExtension: () => AbandonmentExtensionRequestDialog.show(
                                      context,
                                      item: item,
                                      onSuccess: _loadData,
                                    ),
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

  Widget _buildMetricChip(String label, String value, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: color.withValues(alpha: 0.3)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(label, style: TextStyle(fontSize: 11, color: color, fontWeight: FontWeight.bold)),
          const SizedBox(width: 6),
          Text(value, style: TextStyle(fontSize: 13, color: color, fontWeight: FontWeight.w900)),
        ],
      ),
    );
  }
}
