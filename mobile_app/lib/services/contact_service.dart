import 'package:flutter_contacts/flutter_contacts.dart';

import '../models/contact_model.dart';

class ContactsPermissionDeniedException implements Exception {
  const ContactsPermissionDeniedException();

  @override
  String toString() => 'Contacts permission was denied.';
}

class ContactService {
  Future<List<ContactModel>> getContacts({
    bool requirePhoneNumber = true,
  }) async {
    final List<ContactModel> contacts = [];

    final permission = await FlutterContacts.requestPermission(readonly: true);

    if (!permission) {
      throw const ContactsPermissionDeniedException();
    }

    final phoneContacts = await FlutterContacts.getContacts(
      withProperties: true,
      withPhoto: false,
    );

    for (final contact in phoneContacts) {
      if (!requirePhoneNumber || contact.phones.isNotEmpty) {
        contacts.add(
          ContactModel(
            id: contact.id,
            name: contact.displayName,
            phone: contact.phones.isEmpty ? "" : contact.phones.first.number,
          ),
        );
      }
    }

    return contacts;
  }
}
