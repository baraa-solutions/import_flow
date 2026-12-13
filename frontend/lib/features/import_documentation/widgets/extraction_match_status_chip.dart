import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';

/// Status chip shown in the draft-vs-system comparison matrices
/// (COO review and inspection review tabs).
///
/// [severity] is the raw `severity` value from the backend row; it is
/// compared by equality only, so any type is accepted.
class ExtractionMatchStatusChip extends StatelessWidget {
  const ExtractionMatchStatusChip({
    super.key,
    required this.matchStatus,
    required this.severity,
  });

  final String matchStatus;
  final Object? severity;

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final norm = matchStatus.toUpperCase();

    late final String label;
    late final Color bg;
    late final IconData icon;

    if (norm == 'MATCH') {
      label = isAr ? 'مطابق' : context.l10n.idocBMatched;
      bg = AppTheme.emerald;
      icon = Icons.check_circle_outline;
    } else if (norm == 'MISSING' || norm == 'MISSING_IN_DRAFT' || norm == 'EXTRACTION_FAILED') {
      label = isAr ? 'ناقص' : (norm == 'EXTRACTION_FAILED' ? context.l10n.idocBNotExtracted : 'Missing');
      bg = severity == 'BLOCKING' ? AppTheme.crimson : AppTheme.charcoal;
      icon = Icons.help_outline;
    } else if (severity == 'BLOCKING' || norm == 'MISMATCH_CRITICAL' || norm == 'CRITICAL_MISMATCH') {
      label = isAr ? 'مختلف (جوهري - يمنع الاعتماد)' : 'Different (Material - Blocked)';
      bg = AppTheme.crimson;
      icon = Icons.block;
    } else {
      label = isAr ? 'مختلف (غير جوهري)' : 'Different (Minor)';
      bg = AppTheme.orange;
      icon = Icons.warning_amber_rounded;
    }

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: AppTheme.white),
          const SizedBox(width: 5),
          Flexible(
            child: Text(
              label,
              style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppTheme.white),
            ),
          ),
        ],
      ),
    );
  }
}
