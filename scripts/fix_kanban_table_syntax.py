with open('frontend/lib/features/lifecycle_board/widgets/kanban_shipments_table.dart', 'r', encoding='utf-8') as f:
    c = f.read()

c = c.replace('''              ),
            ],
          ),
          );
        },
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'previousStep',''', '''              ),
            ],
          );
        },
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'previousStep',''')

with open('frontend/lib/features/lifecycle_board/widgets/kanban_shipments_table.dart', 'w', encoding='utf-8') as f:
    f.write(c)

print('Cleaned up line 132!')
