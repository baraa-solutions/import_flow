import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';

/// Card form for splitting Master B/L into partial consignments.
class BlAllocationSplitterCard extends ConsumerStatefulWidget {
  final String initialParentBl;
  final String? initialSku;
  final double? maxQuantity;
  final Function(Map<String, dynamic> payload) onConfirmSplit;
  final VoidCallback onCancel;

  const BlAllocationSplitterCard({
    super.key,
    required this.initialParentBl,
    this.initialSku,
    this.maxQuantity,
    required this.onConfirmSplit,
    required this.onCancel,
  });

  @override
  ConsumerState<BlAllocationSplitterCard> createState() =>
      _BlAllocationSplitterCardState();
}

class _BlAllocationSplitterCardState extends ConsumerState<BlAllocationSplitterCard> {
  late final TextEditingController _parentBlController;
  late final TextEditingController _splitBlController;
  late final TextEditingController _skuController;
  late final TextEditingController _qtyController;
  late final TextEditingController _customsPoolController;
  late final TextEditingController _freightPoolController;
  final _formKey = GlobalKey<FormState>();

  @override
  void initState() {
    super.initState();
    _parentBlController = TextEditingController(text: widget.initialParentBl);
    _splitBlController = TextEditingController(
      text: widget.initialParentBl.isNotEmpty ? '${widget.initialParentBl}-A' : '',
    );
    _skuController = TextEditingController(text: widget.initialSku ?? '');
    _qtyController = TextEditingController(
      text: widget.maxQuantity != null ? widget.maxQuantity!.toStringAsFixed(0) : '',
    );
    _customsPoolController = TextEditingController(text: '0');
    _freightPoolController = TextEditingController(text: '0');
  }

  @override
  void dispose() {
    _parentBlController.dispose();
    _splitBlController.dispose();
    _skuController.dispose();
    _qtyController.dispose();
    _customsPoolController.dispose();
    _freightPoolController.dispose();
    super.dispose();
  }

  void _handleSubmit() {
    if (!_formKey.currentState!.validate()) return;

    final allocatedQty = double.tryParse(_qtyController.text.trim()) ?? 0.0;
    final totalQty = widget.maxQuantity ?? allocatedQty;

    widget.onConfirmSplit({
      'parent_bl_number': _parentBlController.text.trim().toUpperCase(),
      'split_bl_number': _splitBlController.text.trim().toUpperCase(),
      'item_sku': _skuController.text.trim(),
      'allocated_quantity': allocatedQty,
      'total_item_quantity': totalQty > 0 ? totalQty : allocatedQty,
      'customs_cost_pool': double.tryParse(_customsPoolController.text.trim()) ?? 0.0,
      'freight_cost_pool': double.tryParse(_freightPoolController.text.trim()) ?? 0.0,
      'currency': 'EGP',
    });
  }

  Widget _responsivePair(bool narrow, double gap, Widget first, Widget second) {
    if (narrow) {
      return Column(
        mainAxisSize: MainAxisSize.min,
        children: [first, SizedBox(height: gap), second],
      );
    }
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(child: first),
        SizedBox(width: gap),
        Expanded(child: second),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final gap = density.byDensity(12.0, 8.0, 6.0);

    return Card(
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: BorderSide(color: AppTheme.border.withValues(alpha: 0.3)),
      ),
      child: SingleChildScrollView(
        padding: density.cardPadding,
        child: LayoutBuilder(
          builder: (context, constraints) {
            final narrow = constraints.maxWidth < 520;
            return Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Row(
                    children: [
                      Icon(Icons.call_split, color: AppTheme.cobalt, size: density.headerIconSize),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          l10n.splitShipmentsSplitterCardTitle,
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
                            color: AppTheme.charcoal,
                          ),
                        ),
                      ),
                    ],
                  ),
                  SizedBox(height: density.byDensity(16.0, 12.0, 8.0)),
                  _responsivePair(
                    narrow,
                    gap,
                    TextFormField(
                      controller: _parentBlController,
                      decoration: InputDecoration(labelText: l10n.splitShipmentsParentBlLabel),
                      validator: (v) => v == null || v.trim().isEmpty ? l10n.requiredField : null,
                    ),
                    TextFormField(
                      controller: _splitBlController,
                      decoration: InputDecoration(labelText: l10n.splitShipmentsTargetBlLabel),
                      validator: (v) => v == null || v.trim().isEmpty ? l10n.requiredField : null,
                    ),
                  ),
                  SizedBox(height: gap),
                  _responsivePair(
                    narrow,
                    gap,
                    TextFormField(
                      controller: _skuController,
                      decoration: InputDecoration(labelText: l10n.splitShipmentsItemSkuLabel),
                      validator: (v) => v == null || v.trim().isEmpty ? l10n.requiredField : null,
                    ),
                    TextFormField(
                      controller: _qtyController,
                      keyboardType: TextInputType.number,
                      decoration: InputDecoration(
                        labelText: l10n.splitShipmentsAllocatedQtyLabel,
                        helperText: widget.maxQuantity != null
                            ? l10n.splitShipmentsMaxAvailableHelper(widget.maxQuantity!.toStringAsFixed(0))
                            : null,
                      ),
                      validator: (v) {
                        final val = double.tryParse(v ?? '');
                        if (val == null || val <= 0) return l10n.splitShipmentsInvalidQtyError;
                        if (widget.maxQuantity != null && val > widget.maxQuantity!) {
                          return l10n.splitShipmentsExceedsMaxQtyError;
                        }
                        return null;
                      },
                    ),
                  ),
                  SizedBox(height: gap),
                  _responsivePair(
                    narrow,
                    gap,
                    TextFormField(
                      controller: _customsPoolController,
                      keyboardType: TextInputType.number,
                      decoration: InputDecoration(labelText: l10n.splitShipmentsCustomsPoolEgpLabel),
                    ),
                    TextFormField(
                      controller: _freightPoolController,
                      keyboardType: TextInputType.number,
                      decoration: InputDecoration(labelText: l10n.splitShipmentsFreightPoolEgpLabel),
                    ),
                  ),
                  SizedBox(height: density.byDensity(20.0, 14.0, 10.0)),
                  Align(
                    alignment: AlignmentDirectional.centerEnd,
                    child: Wrap(
                      alignment: WrapAlignment.end,
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        AppButton(
                          label: l10n.cancel,
                          variant: AppButtonVariant.secondary,
                          onPressed: widget.onCancel,
                        ),
                        AppButton(
                          label: l10n.splitShipmentsConfirmSplitBtn,
                          icon: Icons.check,
                          variant: AppButtonVariant.primary,
                          onPressed: _handleSubmit,
                        ),
                      ],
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
