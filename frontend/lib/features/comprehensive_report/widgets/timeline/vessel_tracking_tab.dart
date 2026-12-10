import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../../core/widgets/ltr_text.dart';
import '../../models/shipment_audit_timeline_model.dart';

/// Tab showing the 3-day vessel tracking pulse logs and updates.
class VesselTrackingTab extends ConsumerStatefulWidget {
  final List<VesselTrackingPulseItemModel> pulses;
  final bool isDark;

  const VesselTrackingTab({
    super.key,
    required this.pulses,
    required this.isDark,
  });

  @override
  ConsumerState<VesselTrackingTab> createState() => _VesselTrackingTabState();
}

class _VesselTrackingTabState extends ConsumerState<VesselTrackingTab> {
  final ScrollController _verticalController = ScrollController();

  @override
  void dispose() {
    _verticalController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);
    final isDark = widget.isDark;

    if (widget.pulses.isEmpty) {
      return Center(
        child: Text(
          'لا توجد نبضات تتبع مسجلة لهذه الشحنة حتى الآن.',
          style: TextStyle(fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize)),
        ),
      );
    }

    return LayoutBuilder(
      builder: (context, constraints) => Scrollbar(
        controller: _verticalController,
        thumbVisibility: true,
        child: SingleChildScrollView(
          controller: _verticalController,
          scrollDirection: Axis.vertical,
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: ConstrainedBox(
              constraints: BoxConstraints(minWidth: math.max(1050.0, constraints.maxWidth)),
              child: DataTable(
                headingRowColor: WidgetStateProperty.all(
                  isDark ? AppTheme.darkElevatedSurface : AppTheme.charcoal,
                ),
                headingTextStyle: TextStyle(fontWeight: FontWeight.bold, color: Colors.white, fontSize: headerFontSize),
                headingRowHeight: density.tableHeadingHeight,
                dataRowMinHeight: density.tableRowHeight,
                dataRowMaxHeight: density.tableRowHeight + 10,
                horizontalMargin: density.byDensity(14.0, 10.0, 8.0),
                columnSpacing: density.byDensity(16.0, 12.0, 8.0),
                columns: const [
                  DataColumn(label: Text('# التحديث')),
                  DataColumn(label: Text('تاريخ ووقت التحديث')),
                  DataColumn(label: Text('الموقع الجغرافي للباخرة')),
                  DataColumn(label: Text('الـ ETA المعلن')),
                  DataColumn(label: Text('أيام الانحراف')),
                  DataColumn(label: Text('حالة الرسو')),
                  DataColumn(label: Text('الملاحظات المكتوبة من مسؤول الشحن والخط')),
                ],
                rows: widget.pulses.map((p) {
                  final isAta = p.isAtaConfirmed;
                  return DataRow(
                    color: WidgetStateProperty.all(
                      isAta ? AppTheme.emerald.withValues(alpha: isDark ? 0.15 : 0.08) : Colors.transparent,
                    ),
                    cells: [
                      DataCell(
                        Text(
                          'تحديث ${p.updateSeq}',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize),
                        ),
                      ),
                      DataCell(
                        LtrText(p.trackingDate, style: TextStyle(fontSize: cellFontSize)),
                      ),
                      DataCell(
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(isAta ? Icons.anchor : Icons.navigation,
                                size: 14, color: isAta ? AppTheme.emerald : AppTheme.cobalt),
                            const SizedBox(width: 6),
                            Text(p.vesselLocation, style: TextStyle(fontWeight: FontWeight.w600, fontSize: cellFontSize)),
                          ],
                        ),
                      ),
                      DataCell(
                        LtrText(p.currentEta,
                            style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize, color: AppTheme.cobalt)),
                      ),
                      DataCell(
                        p.delayDays == 0
                            ? Text('0 يوم',
                                style: TextStyle(color: AppTheme.emerald, fontWeight: FontWeight.bold, fontSize: cellFontSize))
                            : Text('+${p.delayDays} يوم تأخير',
                                style: TextStyle(
                                    color: AppTheme.wcagCrimson, fontWeight: FontWeight.bold, fontSize: cellFontSize)),
                      ),
                      DataCell(
                        isAta
                            ? Container(
                                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                decoration:
                                    BoxDecoration(color: AppTheme.emerald, borderRadius: BorderRadius.circular(4)),
                                child: Text('⚓ رسو مؤكد (ATA)',
                                    style: TextStyle(color: Colors.white, fontSize: cellFontSize, fontWeight: FontWeight.bold)),
                              )
                            : Text('إبحار نشط', style: TextStyle(fontSize: cellFontSize, color: Colors.blueGrey)),
                      ),
                      DataCell(
                        SizedBox(
                          width: 320,
                          child: CopyableTableCell(
                            value: p.remarks ?? '',
                            rowSummary: 'تحديث ${p.updateSeq} - ${p.vesselLocation}',
                            child: Text(
                              p.remarks ?? '-',
                              style: TextStyle(
                                  fontSize: cellFontSize, color: isDark ? AppTheme.darkTextSecondary : Colors.grey.shade800),
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        ),
                      ),
                    ],
                  );
                }).toList(),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
