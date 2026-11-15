import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../models/file_closure_model.dart';

/// View displayed when the file has been successfully officially closed
class ClosureSuccessView extends StatelessWidget {
  final OfficialClosureCertificateResponseModel certificate;
  final VoidCallback onExportCertificate;
  final VoidCallback onOpenLessonDialog;

  const ClosureSuccessView({
    super.key,
    required this.certificate,
    required this.onExportCertificate,
    required this.onOpenLessonDialog,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final cert = certificate;

    return Center(
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.check_circle, color: AppTheme.emerald, size: 56),
            const SizedBox(height: 12),
            Text(
              l10n.closureOfficialSuccess(cert.importFileCode, cert.closureCode),
              textAlign: TextAlign.center,
              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
            ),
            const SizedBox(height: 16),
            Wrap(
              spacing: 12,
              runSpacing: 8,
              alignment: WrapAlignment.center,
              children: [
                AppButton(
                  key: const Key('exportClosureCertificateBtn'),
                  label: l10n.closureExportCertificateBtn,
                  icon: Icons.download_rounded,
                  onPressed: onExportCertificate,
                ),
                AppButton(
                  key: const Key('closureDocumentLessonBtn'),
                  label: l10n.closureLessonBtn,
                  variant: AppButtonVariant.ghost,
                  icon: Icons.add_comment_outlined,
                  onPressed: onOpenLessonDialog,
                ),
              ],
            ),
            const SizedBox(height: 12),
            Text(l10n.closureLessonPrompt, textAlign: TextAlign.center, style: const TextStyle(fontSize: 12, height: 1.4)),
          ],
        ),
      ),
    );
  }
}
