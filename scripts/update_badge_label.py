with open('frontend/lib/features/operational_dashboard/widgets/operational_sla_kpi_badge.dart', 'r', encoding='utf-8') as f:
    c = f.read()

for line in c.splitlines():
    if '72h Tracking SLA' in line:
        c = c.replace(line.strip(), "isArabic ? 'متابعة الـ 72 ساعة' : '72h Tracking SLA',")

with open('frontend/lib/features/operational_dashboard/widgets/operational_sla_kpi_badge.dart', 'w', encoding='utf-8') as f:
    f.write(c)

print('Updated operational_sla_kpi_badge.dart!')
