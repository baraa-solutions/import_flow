import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';

/// Always shown because a shipment may not yet have a verified cargo type.
class HazardousStorageWarning extends StatelessWidget {
  const HazardousStorageWarning({super.key});

  @override
  Widget build(BuildContext context) {
    return ColoredBox(
      color: AppTheme.orange.withValues(alpha: 0.1),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Icon(Icons.warning_amber_rounded, color: AppTheme.orange, size: 20),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                context.l10n.hazardousStorageWarning,
                style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                      fontWeight: FontWeight.w600,
                    ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
