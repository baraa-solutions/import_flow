import 'dart:convert';

class WhiteListDistributionCenter {
  final String name;
  final String? country;
  final String? address;

  const WhiteListDistributionCenter({
    required this.name,
    this.country,
    this.address,
  });

  factory WhiteListDistributionCenter.fromJson(Map<String, dynamic> json) {
    final rawName =
        json['name'] ?? json['center_name'] ?? json['warehouse'] ?? '';
    final rawCountry = json['country']?.toString().trim();
    final rawAddress = json['address']?.toString().trim();
    return WhiteListDistributionCenter(
      name: rawName.toString().trim(),
      country: (rawCountry == null || rawCountry.isEmpty) ? null : rawCountry,
      address: (rawAddress == null || rawAddress.isEmpty) ? null : rawAddress,
    );
  }

  Map<String, dynamic> toJson() => {
        'name': name.trim(),
        if (country != null && country!.trim().isNotEmpty)
          'country': country!.trim(),
        if (address != null && address!.trim().isNotEmpty)
          'address': address!.trim(),
      };

  static List<WhiteListDistributionCenter> parseList(dynamic raw) {
    final items = _decodeRawList(raw);
    final result = <WhiteListDistributionCenter>[];
    for (final item in items) {
      if (item is Map<String, dynamic>) {
        final model = WhiteListDistributionCenter.fromJson(item);
        if (model.name.isNotEmpty) result.add(model);
      } else if (item is Map) {
        final model = WhiteListDistributionCenter.fromJson(
            Map<String, dynamic>.from(item));
        if (model.name.isNotEmpty) result.add(model);
      } else if (item is String && item.trim().isNotEmpty) {
        result.add(WhiteListDistributionCenter(name: item.trim()));
      }
    }
    return result;
  }
}

class WhiteListRegisteredIndustry {
  final String factory;
  final String? country;
  final String? industry;
  final List<String> hsCodes;

  const WhiteListRegisteredIndustry({
    required this.factory,
    this.country,
    this.industry,
    this.hsCodes = const [],
  });

  factory WhiteListRegisteredIndustry.fromJson(Map<String, dynamic> json) {
    final rawFactory = json['factory'] ??
        json['factory_name'] ??
        json['manufacturer'] ??
        json['name'] ??
        '';
    final rawCountry = json['country']?.toString().trim();
    final rawIndustry = json['industry']?.toString().trim();
    final rawHs = json['hs_codes'] ?? json['approved_hs_codes'];

    final List<String> hsCodes;
    if (rawHs is List) {
      hsCodes = rawHs
          .map((e) => e.toString().trim())
          .where((e) => e.isNotEmpty)
          .toList();
    } else if (rawHs is String) {
      hsCodes = parseHsCodesText(rawHs);
    } else {
      hsCodes = const [];
    }

    return WhiteListRegisteredIndustry(
      factory: rawFactory.toString().trim(),
      country: (rawCountry == null || rawCountry.isEmpty) ? null : rawCountry,
      industry:
          (rawIndustry == null || rawIndustry.isEmpty) ? null : rawIndustry,
      hsCodes: hsCodes,
    );
  }

  Map<String, dynamic> toJson() => {
        'factory': factory.trim(),
        if (country != null && country!.trim().isNotEmpty)
          'country': country!.trim(),
        if (industry != null && industry!.trim().isNotEmpty)
          'industry': industry!.trim(),
        'hs_codes': hsCodes,
      };

  static List<String> parseHsCodesText(String text) {
    return text
        .split(RegExp(r'[,\n;]+'))
        .map((c) => c.trim())
        .where((c) => c.isNotEmpty)
        .toList();
  }

  static List<WhiteListRegisteredIndustry> parseList(dynamic raw) {
    final items = _decodeRawList(raw);
    final result = <WhiteListRegisteredIndustry>[];
    for (final item in items) {
      if (item is Map<String, dynamic>) {
        final model = WhiteListRegisteredIndustry.fromJson(item);
        if (model.factory.isNotEmpty || model.hsCodes.isNotEmpty) {
          result.add(model);
        }
      } else if (item is Map) {
        final model = WhiteListRegisteredIndustry.fromJson(
            Map<String, dynamic>.from(item));
        if (model.factory.isNotEmpty || model.hsCodes.isNotEmpty) {
          result.add(model);
        }
      } else if (item is String && item.trim().isNotEmpty) {
        result.add(WhiteListRegisteredIndustry(factory: item.trim()));
      }
    }
    return result;
  }
}

List<dynamic> _decodeRawList(dynamic raw) {
  if (raw == null) return const [];
  if (raw is List) return raw;
  if (raw is Map) return [raw];
  if (raw is String) {
    final trimmed = raw.trim();
    if (trimmed.isEmpty) return const [];
    try {
      final decoded = jsonDecode(trimmed);
      if (decoded is List) return decoded;
      if (decoded is Map) return [decoded];
      return [decoded.toString()];
    } catch (_) {
      return trimmed
          .split(',')
          .map((e) => e.trim())
          .where((e) => e.isNotEmpty)
          .toList();
    }
  }
  return const [];
}
