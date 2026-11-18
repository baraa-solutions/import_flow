import 'package:flutter/material.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/widgets/widgets.dart';

/// PackingListItemVariantVO
/// Value object representing a single variant / color sub-row
class PackingListItemVariantVO {
  final int? variantId;
  final String variantCode;
  final double cartons;
  final double pcs;
  final double? grossWeightKg;
  final double? netWeightKg;
  final double? cbm;

  const PackingListItemVariantVO({
    this.variantId,
    required this.variantCode,
    required this.cartons,
    required this.pcs,
    this.grossWeightKg,
    this.netWeightKg,
    this.cbm,
  });

  Map<String, dynamic> toJson() => {
        if (variantId != null) 'variant_id': variantId,
        'variant_code': variantCode,
        'cartons': cartons,
        'pcs': pcs,
        if (grossWeightKg != null) 'gross_weight_kg': grossWeightKg,
        if (netWeightKg != null) 'net_weight_kg': netWeightKg,
        if (cbm != null) 'cbm': cbm,
      };

  factory PackingListItemVariantVO.fromJson(Map<String, dynamic> json) {
    return PackingListItemVariantVO(
      variantId: json['variant_id'] as int?,
      variantCode: (json['variant_code'] ?? '') as String,
      cartons: (json['cartons'] as num?)?.toDouble() ?? 0.0,
      pcs: (json['pcs'] as num?)?.toDouble() ?? 0.0,
      grossWeightKg: (json['gross_weight_kg'] as num?)?.toDouble(),
      netWeightKg: (json['net_weight_kg'] as num?)?.toDouble(),
      cbm: (json['cbm'] as num?)?.toDouble(),
    );
  }
}

/// Expandable packing list item variants widget
class PackingVariantsBreakdownWidget extends StatefulWidget {
  final String parentItemCode;
  final double parentCartons;
  final double parentPcs;
  final List<PackingListItemVariantVO> initialVariants;
  final ValueChanged<List<PackingListItemVariantVO>>? onVariantsChanged;
  final bool readOnly;

  const PackingVariantsBreakdownWidget({
    super.key,
    required this.parentItemCode,
    required this.parentCartons,
    required this.parentPcs,
    this.initialVariants = const [],
    this.onVariantsChanged,
    this.readOnly = false,
  });

  @override
  State<PackingVariantsBreakdownWidget> createState() =>
      _PackingVariantsBreakdownWidgetState();
}

class _PackingVariantsBreakdownWidgetState
    extends State<PackingVariantsBreakdownWidget> {
  bool _isExpanded = false;
  late List<PackingListItemVariantVO> _variants;

  @override
  void initState() {
    super.initState();
    _variants = List.from(widget.initialVariants);
  }

  double get _totalCartons =>
      _variants.fold(0.0, (acc, item) => acc + item.cartons);

  double get _totalPcs => _variants.fold(0.0, (acc, item) => acc + item.pcs);

  bool get _hasMismatch =>
      _variants.isNotEmpty &&
      ((_totalCartons - widget.parentCartons).abs() > 0.001 ||
          (_totalPcs - widget.parentPcs).abs() > 0.001);

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';

    return SelectionArea(
      child: Container(
        margin: const EdgeInsetsDirectional.only(top: 8, bottom: 8),
        decoration: BoxDecoration(
          color: AppTheme.surfaceOf(context),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(
            color: _hasMismatch
                ? AppTheme.orange
                : AppTheme.charcoal.withAlpha(40),
            width: _hasMismatch ? 1.5 : 1.0,
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            InkWell(
              onTap: () => setState(() => _isExpanded = !_isExpanded),
              borderRadius: BorderRadius.circular(8),
              child: Padding(
                padding: const EdgeInsetsDirectional.fromSTEB(12, 10, 12, 10),
                child: Row(
                  children: [
                    Icon(
                      _isExpanded ? Icons.expand_less : Icons.expand_more,
                      size: 20,
                      color: AppTheme.cobalt,
                    ),
                    const SizedBox(width: 8),
                    Text(
                      isAr ? 'تفاصيل الألوان والمتغيرات' : 'Color & Variant Breakdown',
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(width: 8),
                    Container(
                      padding: const EdgeInsetsDirectional.fromSTEB(6, 2, 6, 2),
                      decoration: BoxDecoration(
                        color: AppTheme.cobalt.withAlpha(30),
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Text(
                        '${_variants.length}',
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.bold,
                          color: AppTheme.cobalt,
                        ),
                      ),
                    ),
                    const Spacer(),
                    if (_hasMismatch)
                      Row(
                        children: [
                          Icon(Icons.warning_amber_rounded,
                              size: 16, color: AppTheme.orange),
                          const SizedBox(width: 4),
                          Text(
                            isAr ? 'عدم تطابق في المجموع' : 'Sum Mismatch',
                            style: TextStyle(
                              fontSize: 12,
                              color: AppTheme.orange,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                        ],
                      ),
                  ],
                ),
              ),
            ),
            if (_isExpanded) ...[
              const Divider(height: 1),
              Padding(
                padding: const EdgeInsetsDirectional.all(12),
                child: Column(
                  children: [
                    if (_variants.isEmpty)
                      Padding(
                        padding: const EdgeInsetsDirectional.all(16),
                        child: Text(
                          isAr
                              ? 'لا توجد متغيرات فرعية مسجلة لهذا البند'
                              : 'No sub-variants recorded for this line',
                          style: TextStyle(
                            color: AppTheme.textPrimaryOf(context).withAlpha(120),
                          ),
                        ),
                      )
                    else
                      Table(
                        columnWidths: const {
                          0: FlexColumnWidth(2),
                          1: FlexColumnWidth(1),
                          2: FlexColumnWidth(1),
                          3: FlexColumnWidth(1),
                        },
                        children: [
                          TableRow(
                            decoration: BoxDecoration(
                              color: AppTheme.cobalt.withAlpha(15),
                            ),
                            children: [
                              _buildHeaderCell(isAr ? 'كود اللون/المتغير' : 'Variant Code'),
                              _buildHeaderCell(isAr ? 'الكراتين' : 'Cartons'),
                              _buildHeaderCell(isAr ? 'القطع' : 'Pieces'),
                              _buildHeaderCell(isAr ? 'حجم CBM' : 'CBM'),
                            ],
                          ),
                          ..._variants.map((v) => TableRow(
                                children: [
                                  _buildDataCell(v.variantCode),
                                  _buildDataCell('${v.cartons}'),
                                  _buildDataCell('${v.pcs}'),
                                  _buildDataCell(
                                      v.cbm != null ? '${v.cbm}' : '-'),
                                ],
                              )),
                          TableRow(
                            decoration: BoxDecoration(
                              color: AppTheme.charcoal.withAlpha(15),
                            ),
                            children: [
                              _buildDataCell(
                                isAr ? 'المجموع' : 'Total',
                                isBold: true,
                              ),
                              _buildDataCell(
                                '$_totalCartons / ${widget.parentCartons}',
                                isBold: true,
                                color: (_totalCartons - widget.parentCartons).abs() > 0.001
                                    ? AppTheme.orange
                                    : null,
                              ),
                              _buildDataCell(
                                '$_totalPcs / ${widget.parentPcs}',
                                isBold: true,
                                color: (_totalPcs - widget.parentPcs).abs() > 0.001
                                    ? AppTheme.orange
                                    : null,
                              ),
                              _buildDataCell('-', isBold: true),
                            ],
                          ),
                        ],
                      ),
                  ],
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildHeaderCell(String text) {
    return Padding(
      padding: const EdgeInsetsDirectional.fromSTEB(8, 6, 8, 6),
      child: Text(
        text,
        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
      ),
    );
  }

  Widget _buildDataCell(String text, {bool isBold = false, Color? color}) {
    return Padding(
      padding: const EdgeInsetsDirectional.fromSTEB(8, 6, 8, 6),
      child: Text(
        text,
        style: TextStyle(
          fontSize: 12,
          fontWeight: isBold ? FontWeight.bold : FontWeight.normal,
          color: color,
        ),
      ),
    );
  }
}
