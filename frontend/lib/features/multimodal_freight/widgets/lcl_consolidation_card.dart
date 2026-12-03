import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../multimodal_freight_provider.dart';

/// Card managing LCL cargo consolidation parameters, CBM rates, and CFS fees.
class LclConsolidationCard extends ConsumerStatefulWidget {
  final MultimodalFreightRecord? record;
  final Function(Map<String, dynamic> payload) onSave;

  const LclConsolidationCard({
    super.key,
    this.record,
    required this.onSave,
  });

  @override
  ConsumerState<LclConsolidationCard> createState() => _LclConsolidationCardState();
}

class _LclConsolidationCardState extends ConsumerState<LclConsolidationCard> {
  late final TextEditingController _cbmController;
  late final TextEditingController _rateController;
  late final TextEditingController _cfsController;
  final _formKey = GlobalKey<FormState>();

  double _calculatedSubtotal = 0.0;

  @override
  void initState() {
    super.initState();
    _cbmController = TextEditingController(
      text: widget.record != null && widget.record!.lclCbm > 0
          ? widget.record!.lclCbm.toStringAsFixed(2)
          : '',
    );
    _rateController = TextEditingController(
      text: widget.record != null && widget.record!.lclRatePerCbm > 0
          ? widget.record!.lclRatePerCbm.toStringAsFixed(2)
          : '',
    );
    _cfsController = TextEditingController(
      text: widget.record != null && widget.record!.lclCfsFee > 0
          ? widget.record!.lclCfsFee.toStringAsFixed(2)
          : '',
    );

    _updateSubtotal();
    _cbmController.addListener(_updateSubtotal);
    _rateController.addListener(_updateSubtotal);
    _cfsController.addListener(_updateSubtotal);
  }

  @override
  void dispose() {
    _cbmController.dispose();
    _rateController.dispose();
    _cfsController.dispose();
    super.dispose();
  }

  void _updateSubtotal() {
    final cbm = double.tryParse(_cbmController.text.trim()) ?? 0.0;
    final rate = double.tryParse(_rateController.text.trim()) ?? 0.0;
    final cfs = double.tryParse(_cfsController.text.trim()) ?? 0.0;
    setState(() {
      _calculatedSubtotal = (cbm * rate) + cfs;
    });
  }

  void _handleSubmit() {
    if (!_formKey.currentState!.validate()) return;
    widget.onSave({
      'transport_mode': 'LCL',
      'lcl_cbm': double.tryParse(_cbmController.text.trim()) ?? 0.0,
      'lcl_rate_per_cbm': double.tryParse(_rateController.text.trim()) ?? 0.0,
      'lcl_cfs_fee': double.tryParse(_cfsController.text.trim()) ?? 0.0,
    });
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final gap = density.byDensity(16.0, 12.0, 8.0);

    final cbmField = TextFormField(
      controller: _cbmController,
      keyboardType: TextInputType.number,
      decoration: InputDecoration(labelText: l10n.multimodalLclCbmLabel),
      validator: (v) {
        final val = double.tryParse(v ?? '');
        if (val == null || val <= 0) return l10n.multimodalLclCbmValidation;
        return null;
      },
    );
    final rateField = TextFormField(
      controller: _rateController,
      keyboardType: TextInputType.number,
      decoration: InputDecoration(labelText: l10n.multimodalLclRateLabel),
      validator: (v) {
        final val = double.tryParse(v ?? '');
        if (val == null || val < 0) return l10n.multimodalLclRateValidation;
        return null;
      },
    );
    final cfsField = TextFormField(
      controller: _cfsController,
      keyboardType: TextInputType.number,
      decoration: InputDecoration(labelText: l10n.multimodalLclCfsFeeLabel),
    );

    return Card(
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: BorderSide(color: AppTheme.border.withValues(alpha: 0.3)),
      ),
      child: Padding(
        padding: density.cardPadding,
        child: LayoutBuilder(
          builder: (context, constraints) {
            final narrow = constraints.maxWidth < 560;
            return Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Row(
                    children: [
                      Icon(Icons.inventory_2_outlined, color: AppTheme.cobalt, size: density.headerIconSize),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          l10n.multimodalLclTitle,
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
                            color: AppTheme.charcoal,
                          ),
                        ),
                      ),
                    ],
                  ),
                  SizedBox(height: gap),
                  if (narrow) ...[
                    cbmField,
                    SizedBox(height: density.byDensity(12.0, 8.0, 6.0)),
                    rateField,
                    SizedBox(height: density.byDensity(12.0, 8.0, 6.0)),
                    cfsField,
                  ] else
                    Row(
                      children: [
                        Expanded(child: cbmField),
                        SizedBox(width: gap),
                        Expanded(child: rateField),
                        SizedBox(width: gap),
                        Expanded(child: cfsField),
                      ],
                    ),
                  SizedBox(height: gap),

                  // Live cost preview box
                  Container(
                    padding: density.cardPadding,
                    decoration: BoxDecoration(
                      color: AppTheme.surfaceAlt,
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: AppTheme.border.withValues(alpha: 0.3)),
                    ),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Flexible(
                          child: Text(
                            l10n.multimodalLclEstimatedTotal,
                            style: TextStyle(
                              fontWeight: FontWeight.bold,
                              fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
                              color: AppTheme.charcoal,
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text(
                          '${_calculatedSubtotal.toStringAsFixed(2)} ${l10n.usdCurrency}',
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            fontSize: DisplayDensityMode.clampFontSize(density.metricValueFontSize + 2),
                            color: AppTheme.cobalt,
                          ),
                        ),
                      ],
                    ),
                  ),
                  SizedBox(height: density.byDensity(20.0, 14.0, 10.0)),
                  Align(
                    alignment: AlignmentDirectional.centerEnd,
                    child: AppButton(
                      label: l10n.multimodalLclSaveBtn,
                      icon: Icons.check,
                      variant: AppButtonVariant.primary,
                      onPressed: _handleSubmit,
                    ),
                  ),
                ],
              ),
            );
          },
        ),
      ),
    );
  }
}
