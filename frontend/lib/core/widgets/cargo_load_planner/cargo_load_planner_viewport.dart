import 'package:flutter/material.dart';

import '../../localization/app_localizations.dart';
import '../../theme/app_theme.dart';
import '../../utils/container_requirement_engine.dart';
import '../container_load_plan_painter.dart';

/// Enlarged, high-clarity 2D/3D Container Simulation Viewport.
///
/// Complies with:
/// - Desktop and mobile responsive viewport with horizontal scroll fallback.
/// - Enlarged canvas heights (up to 380px) for maximum legibility of packages & text.
/// - Bound to [simulationRepaintKey] for high-res PNG and PDF captures.
class CargoLoadPlannerViewport extends StatelessWidget {
  final List<ContainerPackingResult> plan;
  final String viewProjection;
  final GlobalKey simulationRepaintKey;

  const CargoLoadPlannerViewport({
    super.key,
    required this.plan,
    required this.viewProjection,
    required this.simulationRepaintKey,
  });

  Widget _buildContainerCanvas({
    required ContainerPackingResult res,
    required bool isTopView,
    required double height,
    required double minWidth,
  }) {
    return Container(
      height: height,
      width: double.infinity,
      constraints: BoxConstraints(minWidth: minWidth),
      decoration: BoxDecoration(
        color: AppTheme.charcoal,
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: const Color(0xFF2C3440), width: 1.5),
        boxShadow: const [
          BoxShadow(color: Colors.black26, blurRadius: 4, offset: Offset(0, 2)),
        ],
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(5),
        child: CustomPaint(
          painter: ContainerLoadPlanPainter(plan: res, isTopView: isTopView),
          child: Container(),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return RepaintBoundary(
      key: simulationRepaintKey,
      child: LayoutBuilder(
        builder: (context, constraints) {
          final isNarrow = constraints.maxWidth < 750;
          final double minContentWidth = isNarrow ? 740.0 : constraints.maxWidth;

          final double sideViewHeight = viewProjection == 'side'
              ? 380.0
              : (viewProjection == 'both' ? 280.0 : 0.0);
          final double topViewHeight = viewProjection == 'top'
              ? 340.0
              : (viewProjection == 'both' ? 220.0 : 0.0);

          return ListView.builder(
            itemCount: plan.length,
            itemBuilder: (ctx, pIdx) {
              final res = plan[pIdx];

              if (res.containerCode == 'FAILED') {
                return Container(
                  padding: const EdgeInsets.all(16),
                  margin: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: AppTheme.crimsonLight,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppTheme.crimsonBorder),
                  ),
                  child: Row(
                    children: [
                      const Icon(Icons.error_outline_rounded, color: AppTheme.crimson, size: 28),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              res.failureReason ?? 'FAILED',
                              style: const TextStyle(color: AppTheme.crimson, fontWeight: FontWeight.bold, fontSize: 13),
                            ),
                            if (res.unplacedItems.isNotEmpty) ...[
                              const SizedBox(height: 4),
                              Text(
                                '# ${res.unplacedItems.map((u) => u.itemId).join(', ')}',
                                style: const TextStyle(color: AppTheme.crimson, fontSize: 11),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ],
                  ),
                );
              }

              final containerCard = Card(
                margin: const EdgeInsets.only(bottom: 16),
                elevation: 3,
                color: isDark ? AppTheme.darkCardBackground : AppTheme.white,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(
                        alignment: WrapAlignment.spaceBetween,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        spacing: 8,
                        runSpacing: 6,
                        children: [
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Container(
                                padding: const EdgeInsets.all(6),
                                decoration: BoxDecoration(
                                  color: AppTheme.cobalt.withValues(alpha: 0.1),
                                  borderRadius: BorderRadius.circular(6),
                                ),
                                child: const Icon(Icons.inventory_2_outlined, color: AppTheme.cobalt, size: 18),
                              ),
                              const SizedBox(width: 8),
                              Flexible(
                                child: Text(
                                  '${l.containerPlanTitle} #${pIdx + 1}: ${res.spec.name} (${res.spec.code})',
                                  style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                            ],
                          ),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                            decoration: BoxDecoration(
                              color: AppTheme.cobaltLight,
                              borderRadius: BorderRadius.circular(4),
                              border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.3)),
                            ),
                            child: Text(
                              '${l.internalDimensions}: ${res.spec.internalLength.toStringAsFixed(0)} × ${res.spec.internalWidth.toStringAsFixed(0)} × ${res.spec.internalHeight.toStringAsFixed(0)} cm',
                              style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppTheme.cobalt),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),

                      // Side View
                      if (viewProjection == 'both' || viewProjection == 'side') ...[
                        _buildContainerCanvas(
                          res: res,
                          isTopView: false,
                          height: sideViewHeight,
                          minWidth: minContentWidth,
                        ),
                        if (viewProjection == 'both') const SizedBox(height: 12),
                      ],

                      // Top View
                      if (viewProjection == 'both' || viewProjection == 'top') ...[
                        _buildContainerCanvas(
                          res: res,
                          isTopView: true,
                          height: topViewHeight,
                          minWidth: minContentWidth,
                        ),
                      ],
                    ],
                  ),
                ),
              );

              if (isNarrow) {
                return SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: SizedBox(
                    width: minContentWidth,
                    child: containerCard,
                  ),
                );
              }

              return containerCard;
            },
          );
        },
      ),
    );
  }
}
