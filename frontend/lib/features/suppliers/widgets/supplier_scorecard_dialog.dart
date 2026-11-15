import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import 'scorecard/supplier_scorecard_sections.dart';

void showSupplierScorecardDialog(
  BuildContext context,
  WidgetRef ref, {
  required int supplierId,
  required String supplierName,
  required String country,
}) {
  showDialog(
    context: context,
    builder: (ctx) => SupplierScorecardDialog(
      supplierId: supplierId,
      supplierName: supplierName,
      country: country,
    ),
  );
}

class SupplierScorecardDialog extends ConsumerStatefulWidget {
  final int supplierId;
  final String supplierName;
  final String country;

  const SupplierScorecardDialog({
    super.key,
    required this.supplierId,
    required this.supplierName,
    required this.country,
  });

  @override
  ConsumerState<SupplierScorecardDialog> createState() => _SupplierScorecardDialogState();
}

class _SupplierScorecardDialogState extends ConsumerState<SupplierScorecardDialog> {
  bool _isLoading = true;
  String? _error;
  Map<String, dynamic>? _scorecard;

  @override
  void initState() {
    super.initState();
    _fetchScorecard();
  }

  Future<void> _fetchScorecard() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final dio = ref.read(dioProvider);
      final res = await dio.get('/suppliers/${widget.supplierId}/scorecard');
      if (mounted) {
        setState(() {
          _scorecard = res.data is Map<String, dynamic> ? res.data : null;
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
                        onRetry: _fetchScorecard,
                      ),
                    )
                  : _buildContent(context),
        ),
      ),
    );
  }

  Widget _buildContent(BuildContext context) {
    final qualityScore = (_scorecard?['quality_score_out_of_100'] as num?)?.toDouble() ?? 0.0;
    final starRating = (_scorecard?['star_rating'] as num?)?.toDouble() ?? 4.0;
    final tier = _scorecard?['tier_badge']?.toString() ?? 'Gold A';
    final totalOrders = _scorecard?['total_orders_completed'] ?? 0;
    final crdRate = (_scorecard?['crd_adherence_rate'] as num?)?.toDouble() ?? 0.0;
    final docAccuracy = (_scorecard?['documentation_accuracy_rate'] as num?)?.toDouble() ?? 0.0;
    final fulfillmentRate = (_scorecard?['order_fulfillment_rate'] as num?)?.toDouble() ?? 0.0;
    final summaryAr = _scorecard?['executive_summary_ar']?.toString() ?? '';

    Color tierColor;
    if (tier.contains('Platinum')) {
      tierColor = AppTheme.emerald;
    } else if (tier.contains('Gold')) {
      tierColor = AppTheme.cobalt;
    } else if (tier.contains('Silver')) {
      tierColor = AppTheme.orange;
    } else {
      tierColor = AppTheme.crimson;
    }

    return SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          ScorecardHeader(
            supplierName: widget.supplierName,
            country: widget.country,
            tierColor: tierColor,
          ),
          const SizedBox(height: 16),
          ScorecardTierCard(
            tier: tier,
            qualityScore: qualityScore,
            starRating: starRating,
            tierColor: tierColor,
            summaryAr: summaryAr,
          ),
          const SizedBox(height: 16),
          ScorecardKpiGrid(
            totalOrders: totalOrders,
            crdRate: crdRate,
            docAccuracy: docAccuracy,
            fulfillmentRate: fulfillmentRate,
          ),
          const SizedBox(height: 16),
          ScorecardPerformanceBars(
            crdRate: crdRate,
            docAccuracy: docAccuracy,
            fulfillmentRate: fulfillmentRate,
          ),
        ],
      ),
    );
  }
}
