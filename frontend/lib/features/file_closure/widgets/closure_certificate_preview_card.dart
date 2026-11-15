import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../models/file_closure_model.dart';

/// Preview card displaying the generated closure certificate code and landed cost summary
class ClosureCertificatePreviewCard extends StatelessWidget {
  final ClosurePrecheckResponseModel precheck;

  const ClosureCertificatePreviewCard({
    super.key,
    required this.precheck,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Container(
      padding: const EdgeInsetsDirectional.all(14),
      decoration: BoxDecoration(
        color: AppTheme.flatCobalt.withValues(alpha: 0.06),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.flatCobalt.withValues(alpha: 0.25)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 6,
            runSpacing: 4,
            children: [
              const Icon(Icons.card_membership_rounded, size: 18, color: AppTheme.flatCobalt),
              Text(l10n.closureCertPreviewLabel, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 2),
                decoration: BoxDecoration(color: AppTheme.flatCobalt, borderRadius: BorderRadius.circular(4)),
                child: Text(
                  precheck.certificateCodePreview,
                  style: const TextStyle(color: AppTheme.white, fontWeight: FontWeight.bold, fontSize: 12, letterSpacing: 0.8),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            l10n.closureLandedCostLine(
              precheck.actualLandedCostEgp.toStringAsFixed(2),
              precheck.actualMarkupFactor != null
                  ? precheck.actualMarkupFactor!.toStringAsFixed(3)
                  : '—',
            ).replaceAll('—x', '—'),
            style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w500),
          ),
          const SizedBox(height: 4),
          Text(l10n.closureExportAfterCloseHint, style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context))),
        ],
      ),
    );
  }
}
