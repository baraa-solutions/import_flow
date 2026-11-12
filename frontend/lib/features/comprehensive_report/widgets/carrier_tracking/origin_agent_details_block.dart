import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../models/carrier_booking_dossier_model.dart';

/// Origin shipping agent information block.
class OriginAgentDetailsBlock extends StatelessWidget {
  final OriginAgentModel agent;

  const OriginAgentDetailsBlock({
    super.key,
    required this.agent,
  });

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final textPrimary = AppTheme.textPrimaryOf(context);
    final textSecondary = AppTheme.textSecondaryOf(context);
    final borderColor = AppTheme.borderOf(context);

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: borderColor, width: 0.8),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.business_outlined, size: 15, color: AppTheme.cobalt),
              const SizedBox(width: 6),
              Text(
                isAr ? 'وكيل الشحن في بلد المنشأ' : 'Origin Shipping Agent',
                style: TextStyle(
                  fontSize: DisplayDensityMode.clampFontSize(12),
                  fontWeight: FontWeight.bold,
                  color: textPrimary,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          LayoutBuilder(
            builder: (context, constraints) {
              final isCompact = constraints.maxWidth < 650;
              final tiles = [
                _buildFieldPair(
                  isAr ? 'اسم الشركة' : 'Company Name',
                  agent.companyName.isNotEmpty ? agent.companyName : '—',
                  textSecondary,
                  textPrimary,
                ),
                _buildFieldPair(
                  isAr ? 'المسؤول' : 'Contact Person',
                  agent.contactPerson.isNotEmpty ? agent.contactPerson : '—',
                  textSecondary,
                  textPrimary,
                ),
                _buildFieldPair(
                  isAr ? 'البريد الإلكتروني' : 'Email Address',
                  agent.email.isNotEmpty ? agent.email : '—',
                  textSecondary,
                  textPrimary,
                  isLtr: true,
                ),
                _buildFieldPair(
                  isAr ? 'الهاتف' : 'Phone Number',
                  agent.phone.isNotEmpty ? agent.phone : '—',
                  textSecondary,
                  textPrimary,
                  isLtr: true,
                ),
                _buildFieldPair(
                  isAr ? 'مستودع صرف الفارغ' : 'Empty Pickup Depot',
                  agent.emptyPickupDepot.isNotEmpty ? agent.emptyPickupDepot : '—',
                  textSecondary,
                  textPrimary,
                ),
              ];

              if (isCompact) {
                return Column(
                  children: tiles
                      .map((t) => Padding(
                            padding: const EdgeInsetsDirectional.only(bottom: 6),
                            child: t,
                          ))
                      .toList(),
                );
              }

              return Wrap(
                spacing: 16,
                runSpacing: 8,
                children: tiles
                    .map((t) => SizedBox(
                          width: (constraints.maxWidth - 32) / 2,
                          child: t,
                        ))
                    .toList(),
              );
            },
          ),
        ],
      ),
    );
  }

  Widget _buildFieldPair(
    String label,
    String value,
    Color labelColor,
    Color valueColor, {
    bool isLtr = false,
  }) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 130,
          child: Text(
            label,
            style: TextStyle(
              fontSize: DisplayDensityMode.clampFontSize(11.5),
              color: labelColor,
              fontWeight: FontWeight.w500,
            ),
          ),
        ),
        const SizedBox(width: 4),
        Expanded(
          child: isLtr
              ? Directionality(
                  textDirection: TextDirection.ltr,
                  child: Text(
                    value,
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(12),
                      color: valueColor,
                      fontWeight: FontWeight.w600,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                )
              : Text(
                  value,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(12),
                    color: valueColor,
                    fontWeight: FontWeight.w600,
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
        ),
      ],
    );
  }
}
