import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';

/// Top header banner for SupplierFormDialog
class SupplierFormHeader extends StatelessWidget {
  final bool isEditing;

  const SupplierFormHeader({super.key, required this.isEditing});

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 24, vertical: 18),
      decoration: const BoxDecoration(
        color: AppTheme.charcoal,
        borderRadius: BorderRadiusDirectional.only(
          topStart: Radius.circular(16),
          topEnd: Radius.circular(16),
        ),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Row(
            children: [
              Icon(isEditing ? Icons.edit : Icons.public, color: AppTheme.cloudWhite, size: 22),
              const SizedBox(width: 12),
              Text(
                isEditing ? l10n.editSupplierDialogTitle : l10n.addSupplierDialogTitle,
                style: const TextStyle(color: AppTheme.cloudWhite, fontSize: 18, fontWeight: FontWeight.bold),
              ),
            ],
          ),
          IconButton(
            icon: const Icon(Icons.close, color: AppTheme.cloudWhite),
            tooltip: l10n.closeDialogTooltip,
            onPressed: () => Navigator.pop(context),
          ),
        ],
      ),
    );
  }
}
