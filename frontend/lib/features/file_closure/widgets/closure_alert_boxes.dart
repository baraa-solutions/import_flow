import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';

/// Alert box for blocking items or warnings in the file closure dialog
class ClosureAlertBox extends StatelessWidget {
  final String title;
  final List<String> items;
  final bool isError;

  const ClosureAlertBox({
    super.key,
    required this.title,
    required this.items,
    required this.isError,
  });

  @override
  Widget build(BuildContext context) {
    final color = isError ? AppTheme.flatCrimson : AppTheme.flatOrange;
    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: color.withValues(alpha: 0.4)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(isError ? Icons.error_outline_rounded : Icons.warning_amber_rounded, color: color, size: 18),
              const SizedBox(width: 6),
              Flexible(child: Text(title, style: TextStyle(color: color, fontWeight: FontWeight.bold, fontSize: 12))),
            ],
          ),
          const SizedBox(height: 6),
          ...items.map(
            (it) => Padding(
              padding: const EdgeInsetsDirectional.only(end: 18, top: 2),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('• ', style: TextStyle(color: color, fontWeight: FontWeight.bold)),
                  Expanded(
                    child: Text(
                      it,
                      style: TextStyle(fontSize: 11.5, color: isError ? AppTheme.flatCrimson : AppTheme.textPrimaryOf(context)),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
