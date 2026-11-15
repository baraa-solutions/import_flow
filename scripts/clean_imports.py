files_to_fix = [
    ('frontend/lib/features/lifecycle_board/widgets/step_action/step_action_dialog_handlers.dart', ["import '../../../../core/widgets/copyable_data_helper.dart';"]),
    ('frontend/lib/features/lifecycle_board/widgets/step_config_access_denied_view.dart', ["import '../../../core/theme/app_theme.dart';"]),
    ('frontend/lib/features/operational_dashboard/widgets/drilldown/drilldown_record_card.dart', ["import '../../../../core/widgets/copyable_data_helper.dart';"]),
    ('frontend/lib/features/operational_dashboard/widgets/operational_dashboard_shipments_sliver.dart', ["import '../models/operational_dashboard_model.dart';"]),
    ('frontend/lib/features/operational_dashboard/widgets/operational_dashboard_sliver_content.dart', ["import '../../../core/localization/app_localizations.dart';", "import '../models/operational_dashboard_model.dart';"]),
]

for path, targets in files_to_fix:
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    for target in targets:
        content = content.replace(target + '\n', '').replace(target + '\r\n', '')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
print('Fixed unused imports!')
