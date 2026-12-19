import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/customs_abandonment_model.dart';
import '../services/customs_abandonment_service.dart';

class WarehouseTransferDialog extends ConsumerStatefulWidget {
  final CustomsAbandonmentRadarModel item;

  const WarehouseTransferDialog({super.key, required this.item});

  @override
  ConsumerState<WarehouseTransferDialog> createState() => _WarehouseTransferDialogState();
}

class _WarehouseTransferDialogState extends ConsumerState<WarehouseTransferDialog> {
  final _number = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _number.dispose();
    super.dispose();
  }

  Future<void> _record() async {
    if (_busy || _number.text.trim().isEmpty) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(customsAbandonmentServiceProvider)
          .recordTransfer(widget.item.radarId, _number.text);
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _error = ApiErrorText.of(context.l10n, error);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return PopScope(
      canPop: !_busy,
      child: AppDialogLayout(
        title: '${l10n.warehouseTransfer} — ${widget.item.importFileCode}',
        icon: Icons.inventory_2_outlined,
        iconColor: AppTheme.cobalt,
        maxWidth: 480,
        actions: [
          AppButton(
            label: l10n.cancel,
            variant: AppButtonVariant.ghost,
            onPressed: _busy ? null : () => Navigator.of(context).pop(false),
          ),
          ValueListenableBuilder<TextEditingValue>(
            valueListenable: _number,
            builder: (_, value, child) => AppButton(
              label: l10n.confirm,
              onPressed: _busy || value.text.trim().isEmpty ? null : _record,
            ),
          ),
        ],
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(l10n.warehouseTransferHelp),
            const SizedBox(height: 12),
            CustomTextField(controller: _number, label: l10n.cargoxDocNumberField),
            if (_error != null) Text(_error!, style: const TextStyle(color: AppTheme.crimson)),
          ],
        ),
      ),
    );
  }
}
