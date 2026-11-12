/// Container allocation and individual container models for freight bookings.
class SingleContainerItemModel {
  String containerNumber;
  String sealNumber;
  double vgmWeightKg;

  SingleContainerItemModel({
    this.containerNumber = '',
    this.sealNumber = '',
    this.vgmWeightKg = 0.0,
  });

  factory SingleContainerItemModel.fromJson(Map<String, dynamic> json) {
    return SingleContainerItemModel(
      containerNumber: json['container_number'] ?? '',
      sealNumber: json['seal_number'] ?? '',
      vgmWeightKg: (json['vgm_weight_kg'] as num?)?.toDouble() ?? 0.0,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'container_number': containerNumber,
      'seal_number': sealNumber,
      'vgm_weight_kg': vgmWeightKg,
    };
  }
}

class ContainerAllocationModel {
  final String containerType;
  final int quantity;
  final List<String> containerNumbers;
  final List<String> sealNumbers;
  final double vgmWeightKg;
  final List<SingleContainerItemModel> individualContainers;

  ContainerAllocationModel({
    required this.containerType,
    this.quantity = 1,
    this.containerNumbers = const [],
    this.sealNumbers = const [],
    this.vgmWeightKg = 0.0,
    List<SingleContainerItemModel>? individualContainers,
  }) : individualContainers = individualContainers ??
            _buildInitialContainers(quantity, containerNumbers, sealNumbers, vgmWeightKg);

  static List<SingleContainerItemModel> _buildInitialContainers(
      int qty, List<String> cNos, List<String> sNos, double vgm) {
    final List<SingleContainerItemModel> list = [];
    for (int i = 0; i < qty; i++) {
      list.add(SingleContainerItemModel(
        containerNumber: i < cNos.length ? cNos[i] : '',
        sealNumber: i < sNos.length ? sNos[i] : '',
        vgmWeightKg: vgm > 0 ? (vgm / (qty > 0 ? qty : 1)) : 0.0,
      ));
    }
    return list;
  }

  factory ContainerAllocationModel.fromJson(Map<String, dynamic> json) {
    var rawCNo = json['container_numbers'] as List<dynamic>? ?? [];
    var rawSNo = json['seal_numbers'] as List<dynamic>? ?? [];
    var rawIndiv = json['individual_containers'] as List<dynamic>? ?? [];
    final cNos = rawCNo.map((e) => e.toString()).toList();
    final sNos = rawSNo.map((e) => e.toString()).toList();
    final int qty = json['quantity'] ?? 1;
    final double vgm = (json['vgm_weight_kg'] as num?)?.toDouble() ?? 0.0;

    List<SingleContainerItemModel> indivList = [];
    if (rawIndiv.isNotEmpty) {
      indivList = rawIndiv.map((c) => SingleContainerItemModel.fromJson(c)).toList();
    } else {
      indivList = _buildInitialContainers(qty, cNos, sNos, vgm);
    }

    return ContainerAllocationModel(
      containerType: json['container_type'] ?? '40HC',
      quantity: qty,
      containerNumbers: cNos,
      sealNumbers: sNos,
      vgmWeightKg: vgm,
      individualContainers: indivList,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'container_type': containerType,
      'quantity': quantity,
      'container_numbers': individualContainers.map((c) => c.containerNumber).toList(),
      'seal_numbers': individualContainers.map((c) => c.sealNumber).toList(),
      'vgm_weight_kg': vgmWeightKg,
      'individual_containers': individualContainers.map((c) => c.toJson()).toList(),
    };
  }
}
