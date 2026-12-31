import 'package:flutter/material.dart';
import '../localization/app_localizations.dart';

/// The API classifies saved parties. This check previews unsaved country edits.
bool isForeignDomicile(String country, [String code = '']) {
  final value = code.trim().isEmpty ? country.trim() : code.trim();
  return !const {
    'eg', 'egy', 'egypt', 'مصر', 'جمهورية مصر العربية', 'arab republic of egypt',
  }.contains(value.toLowerCase());
}

class WhtSubjectField extends StatelessWidget {
  const WhtSubjectField({
    super.key,
    required this.value,
    required this.isForeign,
    required this.onChanged,
    this.lockedReason,
  });
  final bool value;
  final bool isForeign;
  final ValueChanged<bool>? onChanged;
  final String? lockedReason;

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context);
    return CheckboxListTile(
      contentPadding: EdgeInsets.zero,
      dense: true,
      controlAffinity: ListTileControlAffinity.leading,
      title: Text(l.whtSubjectQuestion),
      subtitle: isForeign
          ? Text(
              lockedReason ?? l.whtForeignLockedHint,
              style: const TextStyle(fontSize: 11),
            )
          : null,
      value: !isForeign && value,
      onChanged: isForeign || onChanged == null
          ? null
          : (checked) => onChanged!(checked ?? false),
    );
  }
}

class WhtProfileField extends StatelessWidget {
  const WhtProfileField({
    super.key,
    required this.subject,
    required this.country,
    this.code,
  });
  final ValueNotifier<bool> subject;
  final TextEditingController country;
  final TextEditingController? code;

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: Listenable.merge([country, code, subject]),
    builder: (context, _) => WhtSubjectField(
      value: subject.value,
      isForeign: isForeignDomicile(country.text, code?.text ?? ''),
      onChanged: (value) => subject.value = value,
    ),
  );
}
