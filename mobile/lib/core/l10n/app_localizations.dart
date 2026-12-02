import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

class AppLocalizations {
  AppLocalizations(this.locale, this._strings);

  factory AppLocalizations.of(BuildContext context) {
    final res = maybeOf(context);
    if (res == null) {
      return AppLocalizations(const Locale('en'), _fallbackEn);
    }
    return res;
  }

  final Locale locale;
  final Map<String, String> _strings;

  static const List<Locale> supportedLocales = [Locale('en'), Locale('am')];

  static AppLocalizations? maybeOf(BuildContext context) =>
      Localizations.of<AppLocalizations>(context, AppLocalizations);

  String t(String key, [Map<String, String>? params]) {
    var value = _strings[key] ?? _fallbackEn[key] ?? key;
    if (params != null) {
      for (final entry in params.entries) {
        value = value.replaceAll('{${entry.key}}', entry.value);
      }
    }
    return value;
  }

  static Map<String, String> _flatten(Map<String, dynamic> map, [String prefix = '']) {
    final out = <String, String>{};
    for (final entry in map.entries) {
      final key = prefix.isEmpty ? entry.key : '$prefix.${entry.key}';
      final val = entry.value;
      if (val is Map<String, dynamic>) {
        out.addAll(_flatten(val, key));
      } else {
        out[key] = val.toString();
      }
    }
    return out;
  }

  static Future<AppLocalizations> load(Locale locale) async {
    final code = locale.languageCode == 'am' ? 'am' : 'en';
    final merged = Map<String, String>.from(code == 'am' ? _fallbackAm : _fallbackEn);
    try {
      final raw = await rootBundle.loadString('../packages/i18n/$code.json');
      final decoded = jsonDecode(raw) as Map<String, dynamic>;
      merged.addAll(_flatten(decoded));
    } on Object catch (_) {
      // Fallback map covers runtime if asset bundle path differs in widget tests.
    }
    return AppLocalizations(Locale(code), merged);
  }

  static const Map<String, String> _fallbackEn = {
    'app.name': 'Equb',
    'common.offlineBanner': 'You are offline. Some features are unavailable.',
    'common.actionRequiresOnline': 'This action requires an internet connection.',
    'common.queuedOffline': 'Saved. Will sync when online.',
    'common.retry': 'Retry',
    'common.cancel': 'Cancel',
    'common.confirm': 'Confirm',
    'nav.dashboard': 'Home',
    'nav.rounds': 'Rounds',
    'nav.payments': 'Payments',
    'nav.approvals': 'Approvals',
    'nav.more': 'More',
  };

  static const Map<String, String> _fallbackAm = {
    'app.name': 'እቁብ',
    'common.offlineBanner': 'ከመስመር ውጭ ነዎት። አንዳንድ አገልግሎቶች አይገኙም።',
    'common.actionRequiresOnline': 'ይህ ተግባር የበይነመረብ ግንኙነት ይፈልጋል።',
    'common.queuedOffline': 'ተቀምጧል። በይነመረብ ሲገኝ ይላካል።',
    'common.retry': 'እንደገና ሞክር',
    'common.cancel': 'ሰርዝ',
    'common.confirm': 'አረጋግጥ',
    'nav.dashboard': 'መነሻ',
    'nav.rounds': 'ዙሮች',
    'nav.payments': 'ክፍያዎች',
    'nav.approvals': 'ማጽደቂያዎች',
    'nav.more': 'ተጨማሪ',
  };
}

class AppLocalizationsDelegate extends LocalizationsDelegate<AppLocalizations> {
  const AppLocalizationsDelegate();

  @override
  bool isSupported(Locale locale) =>
      locale.languageCode == 'en' || locale.languageCode == 'am';

  @override
  Future<AppLocalizations> load(Locale locale) => AppLocalizations.load(locale);

  @override
  bool shouldReload(AppLocalizationsDelegate old) => false;
}
