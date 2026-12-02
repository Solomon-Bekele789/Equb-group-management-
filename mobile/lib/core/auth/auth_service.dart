import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:local_auth/local_auth.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../cache/app_database.dart';

class AuthService {
  AuthService({
    required AppDatabase database,
    FlutterSecureStorage? secureStorage,
    LocalAuthentication? localAuth,
  })  : _database = database,
        _secureStorage = secureStorage ?? const FlutterSecureStorage(),
        _localAuth = localAuth ?? LocalAuthentication();

  static const String _tokenKey = 'equb.access_token';
  static const String _biometricKey = 'equb.biometric_enabled';

  final AppDatabase _database;
  final FlutterSecureStorage _secureStorage;
  final LocalAuthentication _localAuth;
  String? _cachedToken;
  int _biometricFailures = 0;

  String? get currentAccessToken => _cachedToken;

  Future<String?> loadAccessToken() async {
    _cachedToken ??= await _secureStorage.read(key: _tokenKey);
    return _cachedToken;
  }

  Future<void> saveAccessToken(String token) async {
    _cachedToken = token;
    await _secureStorage.write(key: _tokenKey, value: token);
  }

  Future<String?> refreshSession() async {
    try {
      final res = await Supabase.instance.client.auth.refreshSession();
      final token = res.session?.accessToken;
      if (token != null) {
        await saveAccessToken(token);
      }
      return token;
    } on Object catch (_) {
      return null;
    }
  }

  Future<bool> isBiometricAvailable() async {
    try {
      return await _localAuth.canCheckBiometrics &&
          await _localAuth.isDeviceSupported();
    } on Object catch (_) {
      return false;
    }
  }

  Future<bool> isBiometricEnabled() async {
    final flag = await _secureStorage.read(key: _biometricKey);
    return flag == 'true';
  }

  Future<void> setBiometricEnabled(bool enabled) async {
    await _secureStorage.write(
      key: _biometricKey,
      value: enabled ? 'true' : 'false',
    );
  }

  Future<bool> authenticateWithBiometrics() async {
    if (_biometricFailures >= 3) return false;
    try {
      final ok = await _localAuth.authenticate(
        localizedReason: 'Unlock your Equb account',
        options: const AuthenticationOptions(),
      );
      if (ok) {
        _biometricFailures = 0;
        return true;
      }
      _biometricFailures++;
      return false;
    } on Object catch (_) {
      _biometricFailures++;
      return false;
    }
  }

  Future<void> signOut() async {
    _cachedToken = null;
    _biometricFailures = 0;
    await _secureStorage.delete(key: _tokenKey);
    await _database.wipeAllOnSignOut();
  }
}
