"""Preview the historical Form 4 patch. Never write to a checkout."""
from difflib import unified_diff
from pathlib import Path

TARGET = "frontend/lib/features/import_documentation/screens/import_documentation_screen.dart"


def preview(original: str) -> str:
    code = original
    if "_buildForm4DocsChecklist()," in original:
        return ""
    if 'int _matrixViewMode' not in code:
        code = code.replace(
            'class _ImportDocumentationScreenState extends ConsumerState<ImportDocumentationScreen>\n    with SingleTickerProviderStateMixin {\n  late TabController _tabController;',
            '''class _ImportDocumentationScreenState extends ConsumerState<ImportDocumentationScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;
  int _matrixViewMode = 0;
  String _comparisonAuditSearch = '';
  final Map<String, bool> _form4DocsChecklist = {
    'proforma_invoice': true,
    'packing_list': true,
    'certificate_of_origin': true,
    'bill_of_lading': true,
    'acid_notice': true,
    'marine_insurance': true,
    'bank_application': true,
    'admin_fee_receipt': true,
  };'''
        )

    old_notes_field = '''                        controller: _form4NotesCtrl,
                        maxLines: 2,
                        decoration: const InputDecoration(
                          labelText: 'ملاحظات طلب نموذج 4 والتعليمات المصرفية',
                          border: OutlineInputBorder(),
                          prefixIcon: Icon(Icons.notes),
                        ),
                      ),
                    ),'''

    new_notes_field = old_notes_field + "\n                    const SizedBox(height: 16),\n                    _buildForm4DocsChecklist(),"
    if code.count(old_notes_field) != 1 or "int _matrixViewMode" not in code:
        return ""
    code = code.replace(old_notes_field, new_notes_field, 1)

    return "".join(unified_diff(original.splitlines(True), code.splitlines(True), TARGET, TARGET))


if __name__ == "__main__":
    source = Path(__file__).resolve().parents[2] / TARGET
    print(preview(source.read_text(encoding="utf-8")) or "No applicable changes.")
