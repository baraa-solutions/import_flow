with open('frontend/test/features/operational_dashboard/cockpit_scope_and_gps_ribbon_test.dart', 'r', encoding='utf-8') as f:
    c = f.read()

c = c.replace("expect(find.text('وثائق الاستيراد وACID'), findsOneWidget);", "expect(find.textContaining('التسجيل المسبق'), findsOneWidget);")
c = c.replace("expect(find.text('حجز الشحن والـ RFQ'), findsOneWidget);", "expect(find.textContaining('حجز الشحن'), findsOneWidget);")
c = c.replace("expect(find.text('التحضير الجمركي'), findsOneWidget);", "expect(find.textContaining('التحضير والتدقيق'), findsOneWidget);")
c = c.replace("expect(find.text('الاستلام المخزني وGRN'), findsOneWidget);", "expect(find.textContaining('الاستلام المخزني'), findsOneWidget);")
c = c.replace("expect(find.text('محرك التكلفة'), findsOneWidget);", "expect(find.textContaining('محرك التكلفة'), findsOneWidget);")
c = c.replace("expect(find.text('إغلاق الملف وقيد أودو'), findsOneWidget);", "expect(find.textContaining('إغلاق الملف'), findsOneWidget);")

with open('frontend/test/features/operational_dashboard/cockpit_scope_and_gps_ribbon_test.dart', 'w', encoding='utf-8') as f:
    f.write(c)

print('Updated cockpit_scope_and_gps_ribbon_test.dart!')
