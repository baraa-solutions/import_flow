with open('frontend/lib/features/operational_dashboard/widgets/cockpit/cockpit_lifecycle_gps_ribbon.dart', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, line in enumerate(lines):
    if 'مراحل تشغيلية' in line:
        lines[i] = "                    'مسار دورة حياة الشحنة (10 مراحل تشغيلية)',\n"
    if 'كابينة الشحنة' in line:
        lines[i] = "                    'كابينة الشحنة: ${focusedShipment.importFileCode}',\n"

with open('frontend/lib/features/operational_dashboard/widgets/cockpit/cockpit_lifecycle_gps_ribbon.dart', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Updated lines in cockpit_lifecycle_gps_ribbon.dart')
