class ContactModel {
  const ContactModel({
    required this.id,
    required this.name,
    required this.phone,
  });

  final String id;
  final String name;
  final String phone;

  factory ContactModel.fromJson(Map<String, dynamic> json) {
    return ContactModel(
      id: json['id'] as String? ?? '',
      name: json['name'] as String? ?? '',
      phone: json['phone'] as String? ?? '',
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'name': name,
    'phone': phone,
  };

  @override
  bool operator ==(Object other) =>
      identical(this, other) || other is ContactModel && other.id == id;

  @override
  int get hashCode => id.hashCode;
}
