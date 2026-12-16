"""Read-only preview of a historical purchase-order experiment."""
from difflib import unified_diff
from pathlib import Path

TARGET = "frontend/lib/features/purchase_orders/widgets/po_form_dialog.dart"
WARNING = """
                                       // Unregistered HS Code Warning Banner per Item
                                       if (item.tariffId == null || !tariffs.any((t) => t.tariffId == item.tariffId))
                                         Container(
                                           margin: const EdgeInsets.only(top: 8),
                                           padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                                           decoration: BoxDecoration(
                                             color: Colors.amber.shade50,
                                             borderRadius: BorderRadius.circular(6),
                                             border: Border.all(color: Colors.amber.shade400),
                                           ),
                                           child: Row(
                                             children: [
                                               Icon(Icons.warning_amber_rounded, color: Colors.amber.shade900, size: 16),
                                               const SizedBox(width: 6),
                                               Expanded(
                                                 child: Text(
                                                   '⚠️ بند التعريفة الجمركية (HS Code) غير مسجل في جدول التعريفة المعتمد — يرجى اختياره لتطبيق الرسوم الجمركية وضريبة الوارد بدقة.',
                                                   style: TextStyle(
                                                     color: Colors.amber.shade900,
                                                     fontSize: 11,
                                                     fontWeight: FontWeight.w600,
                                                   ),
                                                 ),
                                               ),
                                             ],
                                           ),
                                         ),
"""


def preview(original: str) -> str:
    if "Unregistered HS Code Warning Banner per Item" in original:
        return ""
    lines = original.splitlines(True)
    matches = [i for i in range(1051, min(1120, len(lines))) if "Line Total" in lines[i]]
    if len(matches) != 1:
        return ""
    for end in range(matches[0] + 1, min(1150, len(lines))):
        if lines[end].rstrip() == " " * 39 + "),":
            updated = lines[:end + 1] + WARNING.splitlines(True) + lines[end + 1:]
            return "".join(unified_diff(lines, updated, TARGET, TARGET))
    return ""


if __name__ == "__main__":
    source = Path(__file__).resolve().parents[5] / TARGET
    print(preview(source.read_text(encoding="utf-8")) or "No applicable changes.")
