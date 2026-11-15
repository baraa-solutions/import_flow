import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';

/// Form fields for auditor name, archive location, and archival notes
class ClosureArchivalFormFields extends StatelessWidget {
  final TextEditingController auditorController;
  final TextEditingController archiveLocationController;
  final TextEditingController notesController;

  const ClosureArchivalFormFields({
    super.key,
    required this.auditorController,
    required this.archiveLocationController,
    required this.notesController,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(l10n.closureArchivalSectionTitle, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
        const SizedBox(height: 10),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: TextFormField(
                key: const Key('closureAuditorNameField'),
                controller: auditorController,
                decoration: InputDecoration(
                  labelText: l10n.closureAuditorLabel,
                  border: const OutlineInputBorder(),
                  isDense: true,
                  prefixIcon: const Icon(Icons.person_outline, size: 18),
                ),
                validator: (val) => val == null || val.trim().isEmpty ? l10n.closureAuditorRequired : null,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: TextFormField(
                key: const Key('closureArchiveLocationField'),
                controller: archiveLocationController,
                decoration: InputDecoration(
                  labelText: l10n.closureArchiveLocationLabel,
                  border: const OutlineInputBorder(),
                  isDense: true,
                  prefixIcon: const Icon(Icons.inventory_2_outlined, size: 18),
                ),
                validator: (val) => val == null || val.trim().isEmpty ? l10n.closureArchiveLocationRequired : null,
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        TextFormField(
          key: const Key('closureArchivalNotesField'),
          controller: notesController,
          decoration: InputDecoration(
            labelText: l10n.closureNotesLabel,
            border: const OutlineInputBorder(),
            isDense: true,
            prefixIcon: const Icon(Icons.note_alt_outlined, size: 18),
          ),
          maxLines: 2,
        ),
      ],
    );
  }
}
