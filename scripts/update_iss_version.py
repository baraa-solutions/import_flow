with open('installer/importflow_setup.iss', 'r', encoding='utf-8-sig') as f:
    c = f.read()

c = c.replace('OutputBaseFilename=Sorour_Logistics_Setup_v2.5.7', 'OutputBaseFilename=Sorour_Logistics_Setup_v2.5.8')

with open('installer/importflow_setup.iss', 'w', encoding='utf-8-sig') as f:
    f.write(c)

print('Updated OutputBaseFilename to Sorour_Logistics_Setup_v2.5.8 with BOM!')
