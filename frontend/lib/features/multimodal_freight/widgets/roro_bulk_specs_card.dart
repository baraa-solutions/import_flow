import 'package:flutter/material.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../multimodal_freight_provider.dart';

/// Card managing Ro-Ro (Roll-on/Roll-off) vehicle specs and Bulk cargo parameters.
class RoroBulkSpecsCard extends StatefulWidget {
  final MultimodalFreightRecord? record;
  final Function(Map<String, dynamic> payload) onSave;

  const RoroBulkSpecsCard({
    super.key,
    this.record,
    required this.onSave,
  });

  @override
  State<RoroBulkSpecsCard> createState() => _RoroBulkSpecsCardState();
}

class _RoroBulkSpecsCardState extends State<RoroBulkSpecsCard> {
  bool _isRoroMode = true;

  late final TextEditingController _roroVehicleTypeController;
  late final TextEditingController _roroDimensionsController;
  late final TextEditingController _bulkCargoTypeController;
  late final TextEditingController _bulkTonnageController;
  late final TextEditingController _notesController;
  final _formKey = GlobalKey<FormState>();

  @override
  void initState() {
    super.initState();
    _isRoroMode = widget.record?.transportMode != 'BULK';

    _roroVehicleTypeController = TextEditingController(text: widget.record?.roroVehicleType ?? '');
    _roroDimensionsController = TextEditingController(
      text: widget.record != null && widget.record!.roroDimensionsCbm > 0
          ? widget.record!.roroDimensionsCbm.toStringAsFixed(2)
          : '',
    );
    _bulkCargoTypeController = TextEditingController(text: widget.record?.bulkCargoType ?? '');
    _bulkTonnageController = TextEditingController(
      text: widget.record != null && widget.record!.bulkTonnage > 0
          ? widget.record!.bulkTonnage.toStringAsFixed(2)
          : '',
    );
    _notesController = TextEditingController(text: widget.record?.specialHandlingNotes ?? '');
  }

  @override
  void dispose() {
    _roroVehicleTypeController.dispose();
    _roroDimensionsController.dispose();
    _bulkCargoTypeController.dispose();
    _bulkTonnageController.dispose();
    _notesController.dispose();
    super.dispose();
  }

  void _handleSubmit() {
    if (!_formKey.currentState!.validate()) return;

    if (_isRoroMode) {
      widget.onSave({
        'transport_mode': 'RORO',
        'roro_vehicle_type': _roroVehicleTypeController.text.trim().toUpperCase(),
        'roro_dimensions_cbm': double.tryParse(_roroDimensionsController.text.trim()) ?? 0.0,
        'special_handling_notes': _notesController.text.trim(),
      });
    } else {
      widget.onSave({
        'transport_mode': 'BULK',
        'bulk_cargo_type': _bulkCargoTypeController.text.trim().toUpperCase(),
        'bulk_tonnage': double.tryParse(_bulkTonnageController.text.trim()) ?? 0.0,
        'special_handling_notes': _notesController.text.trim(),
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Card(
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: BorderSide(color: AppTheme.border.withValues(alpha: 0.3)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(20.0),
        child: Form(
          key: _formKey,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Row(
                    children: [
                      Icon(
                        _isRoroMode ? Icons.directions_car : Icons.scatter_plot,
                        color: AppTheme.cobalt,
                        size: 24,
                      ),
                      const SizedBox(width: 8),
                      Text(
                        _isRoroMode ? l10n.multimodalRoroTitle : l10n.multimodalBulkTitle,
                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: AppTheme.charcoal),
                      ),
                    ],
                  ),
                  Row(
                    children: [
                      ChoiceChip(
                        label: Text(l10n.multimodalChipRoro),
                        selected: _isRoroMode,
                        onSelected: (sel) => setState(() => _isRoroMode = true),
                      ),
                      const SizedBox(width: 8),
                      ChoiceChip(
                        label: Text(l10n.multimodalChipBulk),
                        selected: !_isRoroMode,
                        onSelected: (sel) => setState(() => _isRoroMode = false),
                      ),
                    ],
                  ),
                ],
              ),
              const SizedBox(height: 16),

              if (_isRoroMode) ...[
                Row(
                  children: [
                    Expanded(
                      flex: 2,
                      child: TextFormField(
                        controller: _roroVehicleTypeController,
                        decoration: InputDecoration(labelText: l10n.multimodalRoroVehicleTypeLabel),
                        validator: (v) => _isRoroMode && (v == null || v.trim().isEmpty) ? l10n.multimodalFieldRequired : null,
                      ),
                    ),
                    const SizedBox(width: 16),
                    Expanded(
                      child: TextFormField(
                        controller: _roroDimensionsController,
                        keyboardType: TextInputType.number,
                        decoration: InputDecoration(labelText: l10n.multimodalRoroDimensionsLabel),
                        validator: (v) {
                          if (!_isRoroMode) return null;
                          final val = double.tryParse(v ?? '');
                          if (val == null || val <= 0) return l10n.multimodalMustBeGreaterThanZero;
                          return null;
                        },
                      ),
                    ),
                  ],
                ),
              ] else ...[
                Row(
                  children: [
                    Expanded(
                      flex: 2,
                      child: TextFormField(
                        controller: _bulkCargoTypeController,
                        decoration: InputDecoration(labelText: l10n.multimodalBulkTypeLabel),
                        validator: (v) => !_isRoroMode && (v == null || v.trim().isEmpty) ? l10n.multimodalFieldRequired : null,
                      ),
                    ),
                    const SizedBox(width: 16),
                    Expanded(
                      child: TextFormField(
                        controller: _bulkTonnageController,
                        keyboardType: TextInputType.number,
                        decoration: InputDecoration(labelText: l10n.multimodalBulkTonnageLabel),
                        validator: (v) {
                          if (_isRoroMode) return null;
                          final val = double.tryParse(v ?? '');
                          if (val == null || val <= 0) return l10n.multimodalMustBeGreaterThanZero;
                          return null;
                        },
                      ),
                    ),
                  ],
                ),
              ],

              const SizedBox(height: 12),
              TextFormField(
                controller: _notesController,
                maxLines: 2,
                decoration: InputDecoration(labelText: l10n.multimodalHandlingNotesLabel),
              ),
              const SizedBox(height: 20),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  AppButton(
                    label: _isRoroMode ? l10n.multimodalRoroSaveBtn : l10n.multimodalBulkSaveBtn,
                    icon: Icons.check,
                    variant: AppButtonVariant.primary,
                    onPressed: _handleSubmit,
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
