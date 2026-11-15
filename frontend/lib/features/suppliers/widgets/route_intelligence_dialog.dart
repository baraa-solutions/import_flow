import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../../../core/widgets/widgets.dart';
import 'route_intelligence/route_intelligence_sections.dart';

void showRouteIntelligenceDialog(
  BuildContext context,
  WidgetRef ref, {
  required int supplierId,
  required String supplierName,
}) {
  showDialog(
    context: context,
    builder: (ctx) => RouteIntelligenceDialog(
      supplierId: supplierId,
      supplierName: supplierName,
    ),
  );
}

class RouteIntelligenceDialog extends ConsumerStatefulWidget {
  final int supplierId;
  final String supplierName;

  const RouteIntelligenceDialog({
    super.key,
    required this.supplierId,
    required this.supplierName,
  });

  @override
  ConsumerState<RouteIntelligenceDialog> createState() => _RouteIntelligenceDialogState();
}

class _RouteIntelligenceDialogState extends ConsumerState<RouteIntelligenceDialog> {
  bool _isLoading = true;
  String? _error;
  Map<String, dynamic>? _card;

  @override
  void initState() {
    super.initState();
    _fetchIntelligenceCard();
  }

  Future<void> _fetchIntelligenceCard() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final dio = ref.read(dioProvider);
      final res = await dio.get('/route-intelligence/supplier/${widget.supplierId}');
      if (mounted) {
        setState(() {
          _card = res.data is Map<String, dynamic> ? res.data : null;
          _isLoading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = e.toString();
          _isLoading = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: SelectionArea(
        child: Container(
          width: 820,
          padding: const EdgeInsetsDirectional.all(24),
          child: _isLoading
              ? const SizedBox(
                  height: 320,
                  child: AppLoadingState(),
                )
              : _error != null
                  ? SizedBox(
                      height: 250,
                      child: AppErrorState(
                        message: _error!,
                        onRetry: _fetchIntelligenceCard,
                      ),
                    )
                  : _buildContent(context),
        ),
      ),
    );
  }

  Widget _buildContent(BuildContext context) {
    final isArabic = Directionality.of(context) == TextDirection.rtl;
    final country = _card?['country_name'] ?? _card?['country'] ?? '';
    final code = _card?['country_code'] ?? _card?['supplier_code'] ?? '';
    final avgCycleDays = _card?['average_cycle_days'] ?? _card?['last_actual_lead_time_days'] ?? 0;

    final rawPoints = isArabic
        ? (_card?['advisory_points_ar'] as List<dynamic>?)
        : (_card?['advisory_points_en'] as List<dynamic>?);
    final recommendation = isArabic
        ? (_card?['executive_recommendation_ar'] ?? _card?['advisory_recommendation_ar'] ?? '').toString()
        : (_card?['executive_recommendation_en'] ?? _card?['advisory_recommendation_en'] ?? _card?['executive_recommendation_ar'] ?? '').toString();

    List<String> recommendationPoints = [];
    if (rawPoints != null && rawPoints.isNotEmpty) {
      recommendationPoints = rawPoints.map((e) => e.toString()).toList();
    } else if (recommendation.isNotEmpty) {
      final lines = recommendation.split('\n').map((s) => s.trim()).where((s) => s.isNotEmpty).toList();
      recommendationPoints = lines.where((l) => !l.startsWith('تقرير استشاري') && !l.startsWith('Executive AI')).toList();
      if (recommendationPoints.isEmpty) {
        recommendationPoints = [recommendation];
      }
    }

    final historicalPrices = (_card?['historical_prices'] ?? _card?['items_price_history']) as List<dynamic>? ?? [];
    final recentFreight = (_card?['recent_freight'] ?? _card?['shipping_memory']) as Map<String, dynamic>?;
    final clearance = (_card?['customs_clearance'] ?? _card?['customs_memory']) as Map<String, dynamic>?;
    final notes = (_card?['operational_notes'] as List<dynamic>?) ?? [];
    final avgTransitDays = recentFreight?['average_transit_days'] ?? 0;

    return SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          RouteIntelligenceHeader(
            supplierName: widget.supplierName,
            country: country,
            code: code,
            avgCycleDays: avgCycleDays,
            avgTransitDays: avgTransitDays,
            recentFreight: recentFreight,
            clearance: clearance,
            recommendation: recommendation,
          ),
          const SizedBox(height: 16),
          RouteIntelligenceAiRecommendation(
            recommendation: recommendation,
            recommendationPoints: recommendationPoints,
          ),
          RouteIntelligenceKpiGrid(
            avgCycleDays: avgCycleDays,
            avgTransitDays: avgTransitDays,
            recentFreight: recentFreight,
            clearance: clearance,
          ),
          const SizedBox(height: 18),
          RouteIntelligencePricesTable(
            historicalPrices: historicalPrices,
          ),
          RouteIntelligenceNotes(
            notes: notes,
          ),
        ],
      ),
    );
  }
}
