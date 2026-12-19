#include "app.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QDir>
#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QJsonArray>
#include <QtCore/QRegularExpression>
#include <QtCore/QLocale>
#include <QtCore/QMutex>
#include <QtCore/QVariant>
#include <QtCore/QStringConverter>
#include <QtCore/QUuid>
#include <QtCore/QRandomGenerator>
#include <QtCore/QUrl>
#include <QtCore/QUrlQuery>
#include <QtCore/QEventLoop>
#include <QtCore/QTimer>
#include <QtCore/QTemporaryDir>
#include <QtCore/QTextStream>
#include <QtCore/QXmlStreamReader>
#include <QtXml/QDomDocument>
#include <QtGui/QDesktopServices>
#include <QtGui/QPdfWriter>
#include <QtGui/QPageSize>
#include <QtGui/QPageLayout>
#include <QtGui/QTextDocument>
#include <QtGui/QTextBlock>
#include <QtGui/QTextBlockFormat>
#include <QtGui/QTextCursor>
#include <QtGui/QTextFormat>
#include <QtGui/QFont>
#include <QtGui/QFontDatabase>
#include <QtGui/QImage>
#include <QtNetwork/QNetworkAccessManager>
#include <QtNetwork/QNetworkRequest>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QTcpServer>
#include <QtNetwork/QTcpSocket>
#include <QtWidgets/QApplication>
#include <QtWidgets/QMessageBox>
#include <QtWidgets/QComboBox>

#include <sqlite3.h>
#include <zlib.h>
#include <openssl/evp.h>
#include <openssl/rand.h>
#include <openssl/crypto.h>
#include <openssl/err.h>

#include <algorithm>
#include <cmath>
#include <cstring>

// --------------------------------------------------------------------------
// config
// --------------------------------------------------------------------------

QString appDir() {
    return QCoreApplication::applicationDirPath();
}

QString dataDir() {
    const QString env = qEnvironmentVariable("MYDIARY_HOME");
    if (!env.isEmpty()) return QDir(env).absolutePath();
    return appDir();
}

QString dbPathDefault() { return dataDir() + "/" + DB_FILENAME; }
QString tokenPathDefault() { return dataDir() + "/" + TOKEN_FILENAME; }

QString findClientSecrets() {
    if (!qEnvironmentVariableIsEmpty("GOOGLE_CLIENT_SECRET")) return QString();
    QStringList candidates = {appDir() + "/" + CREDENTIALS_HINT, dataDir() + "/" + CREDENTIALS_HINT};
    for (const QString &p : candidates) {
        if (QFileInfo(p).isFile()) return p;
    }
    return QString();
}

QString nowIso() {
    QDateTime now = QDateTime::currentDateTime();
    int offset = now.offsetFromUtc();
    QString sign = offset >= 0 ? "+" : "-";
    int absOff = qAbs(offset);
    int hh = absOff / 3600;
    int mm = (absOff % 3600) / 60;
    return now.toString("yyyy-MM-ddTHH:mm:ss") + QString("%1%2:%3").arg(sign).arg(hh, 2, 10, QChar('0')).arg(mm, 2, 10, QChar('0'));
}

QString todayStr() {
    return QDate::currentDate().toString(QT_DATE_FORMAT);
}

bool parseDateValid(const QString &value, QDate *out) {
    if (value.size() != 10) return false;
    QDate d = QDate::fromString(value, QT_DATE_FORMAT);
    if (!d.isValid()) return false;
    if (d.toString(QT_DATE_FORMAT) != value) return false;
    if (out) *out = d;
    return true;
}

int isoToEpochMs(const QString &value) {
    QDateTime dt = QDateTime::fromString(value, Qt::ISODate);
    if (!dt.isValid()) {
        // Python fromisoformat also accepts a space instead of T
        dt = QDateTime::fromString(value, "yyyy-MM-dd HH:mm:ss");
    }
    if (!dt.isValid()) return 0;
    return int(dt.toMSecsSinceEpoch());
}

int countWords(const QString &text) {
    if (text.isEmpty()) return 0;
    int total = 0;
    auto isCjk = [](QChar ch) -> bool {
        ushort u = ch.unicode();
        return (u >= 0x3040 && u <= 0x30ff) || (u >= 0x3400 && u <= 0x4dbf) ||
               (u >= 0x4e00 && u <= 0x9fff) || (u >= 0xf900 && u <= 0xfaff) ||
               (u >= 0xac00 && u <= 0xd7af);
    };
    auto isCjkPunct = [](QChar ch) -> bool {
        ushort u = ch.unicode();
        return (u >= 0x3000 && u <= 0x303f) || (u >= 0xff00 && u <= 0xffef);
    };
    auto isLatin = [](QChar ch) -> bool {
        ushort u = ch.unicode();
        if (u >= 'A' && u <= 'Z') return true;
        if (u >= 'a' && u <= 'z') return true;
        if (u >= '0' && u <= '9') return true;
        if (u >= 0x00c0 && u <= 0x024f) return true;
        return ch == '\'';
    };
    auto isSpace = [](QChar ch) -> bool { return ch.isSpace(); };

    QString normalized = text;
    normalized.replace("\r\n", "\n");
    normalized.replace('\r', '\n');
    const QStringList lines = normalized.split('\n');
    for (const QString &line : lines) {
        // split on whitespace runs
        int n = line.size();
        int i = 0;
        while (i < n) {
            while (i < n && isSpace(line[i])) ++i;
            int start = i;
            while (i < n && !isSpace(line[i])) ++i;
            if (i <= start) continue;
            QString cleaned;
            cleaned.reserve(i - start);
            for (int k = start; k < i; ++k) {
                if (!isCjkPunct(line[k])) cleaned.append(line[k]);
            }
            for (QChar ch : cleaned) if (isCjk(ch)) ++total;
            int k = 0;
            while (k < cleaned.size()) {
                if (isLatin(cleaned[k])) {
                    ++total;
                    while (k < cleaned.size() && isLatin(cleaned[k])) ++k;
                } else {
                    ++k;
                }
            }
        }
    }
    return total;
}

static QString generateId() {
    return QUuid::createUuid().toString(QUuid::Id128).left(12);
}

DiaryEntry::DiaryEntry()
    : id(generateId()), date(todayStr()), createdAt(nowIso()), updatedAt(nowIso()) {}

DiaryEntry::DiaryEntry(const QString &dateStr) : DiaryEntry() { date = dateStr; }

int DiaryEntry::wordCount() const { return countWords(body); }
QString DiaryEntry::displayTitle() const { return title.trimmed().isEmpty() ? QStringLiteral("(Untitled)") : title.trimmed(); }
QString DiaryEntry::listText() const { return date + " - " + displayTitle(); }
bool DiaryEntry::isEmpty() const { return title.trimmed().isEmpty() && body.trimmed().isEmpty(); }
bool DiaryEntry::matches(const QString &needle) const {
    const QString n = needle.toCaseFolded();
    return date.toCaseFolded().contains(n) || title.toCaseFolded().contains(n) || body.toCaseFolded().contains(n);
}
DiaryEntry DiaryEntry::clone() const { return *this; }

// --------------------------------------------------------------------------
// crypto
// --------------------------------------------------------------------------

static QByteArray randomBytes(int n) {
    QByteArray out(n, Qt::Uninitialized);
    if (n > 0 && RAND_bytes(reinterpret_cast<unsigned char *>(out.data()), n) != 1) {
        throw std::runtime_error("Could not obtain random bytes");
    }
    return out;
}

static QByteArray digestBytes(const QByteArray &alg, const QByteArray &data) {
    const EVP_MD *md = EVP_get_digestbyname(alg.constData());
    if (!md) md = EVP_sha1();
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    unsigned char out[EVP_MAX_MD_SIZE];
    unsigned int len = 0;
    EVP_DigestInit_ex(ctx, md, nullptr);
    if (!data.isEmpty()) EVP_DigestUpdate(ctx, data.constData(), size_t(data.size()));
    EVP_DigestFinal_ex(ctx, out, &len);
    EVP_MD_CTX_free(ctx);
    return QByteArray(reinterpret_cast<char *>(out), int(len));
}

QString EncryptionInfo::summary() const {
    if (!enabled) return QStringLiteral("Not encrypted");
    if (locked) return QStringLiteral("Encrypted - locked (%1)").arg(cipher);
    return QStringLiteral("Encrypted (%1)").arg(cipher);
}

void validatePassword(const QString &password) {
    if (password.size() < MIN_PASSWORD_LENGTH) {
        throw PasswordTooShortError(QStringLiteral("Password must be at least %1 characters").arg(MIN_PASSWORD_LENGTH).toStdString());
    }
}

QByteArray deriveKey(const QString &password, const QByteArray &salt) {
    QByteArray pwd = password.toUtf8();
    QByteArray out(DEK_LENGTH, Qt::Uninitialized);
    const quint64 maxmem = 128ULL * 2 * SCRYPT_N * SCRYPT_R + 1024 * 1024;
    if (EVP_PBE_scrypt(pwd.constData(), size_t(pwd.size()),
                       reinterpret_cast<const unsigned char *>(salt.constData()), size_t(salt.size()),
                       SCRYPT_N, SCRYPT_R, SCRYPT_P, maxmem,
                       reinterpret_cast<unsigned char *>(out.data()), size_t(out.size())) != 1) {
        throw std::runtime_error("scrypt key derivation failed");
    }
    return out;
}

static QByteArray aesGcmEncrypt(const QByteArray &key, const QByteArray &nonce, const QByteArray &plaintext, const QByteArray &aad, bool hasAad) {
    EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
    QByteArray out(plaintext.size() + TAG_LENGTH, Qt::Uninitialized);
    int len = 0, total = 0;
    try {
        if (EVP_EncryptInit_ex(ctx, EVP_aes_256_gcm(), nullptr, nullptr, nullptr) != 1) throw std::runtime_error("gcm init");
        if (EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_IVLEN, nonce.size(), nullptr) != 1) throw std::runtime_error("gcm ivlen");
        if (EVP_EncryptInit_ex(ctx, nullptr, nullptr, reinterpret_cast<const unsigned char *>(key.constData()), reinterpret_cast<const unsigned char *>(nonce.constData())) != 1) throw std::runtime_error("gcm key");
        if (hasAad && !aad.isEmpty()) {
            if (EVP_EncryptUpdate(ctx, nullptr, &len, reinterpret_cast<const unsigned char *>(aad.constData()), aad.size()) != 1) throw std::runtime_error("gcm aad");
        }
        if (!plaintext.isEmpty()) {
            if (EVP_EncryptUpdate(ctx, reinterpret_cast<unsigned char *>(out.data()), &len, reinterpret_cast<const unsigned char *>(plaintext.constData()), plaintext.size()) != 1) throw std::runtime_error("gcm encrypt");
            total = len;
        }
        if (EVP_EncryptFinal_ex(ctx, reinterpret_cast<unsigned char *>(out.data()) + total, &len) != 1) throw std::runtime_error("gcm final");
        total += len;
        if (EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_GET_TAG, TAG_LENGTH, out.data() + total) != 1) throw std::runtime_error("gcm tag");
        out.truncate(total + TAG_LENGTH);
    } catch (...) {
        EVP_CIPHER_CTX_free(ctx);
        throw;
    }
    EVP_CIPHER_CTX_free(ctx);
    return out;
}

static QByteArray aesGcmDecrypt(const QByteArray &key, const QByteArray &nonce, const QByteArray &ciphertext, const QByteArray &aad, bool hasAad) {
    if (ciphertext.size() < TAG_LENGTH) throw NotEncryptedError("This entry cannot be decrypted with the current key");
    const int ctLen = ciphertext.size() - TAG_LENGTH;
    EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
    QByteArray out(ctLen, Qt::Uninitialized);
    int len = 0, total = 0;
    bool ok = true;
    if (EVP_DecryptInit_ex(ctx, EVP_aes_256_gcm(), nullptr, nullptr, nullptr) != 1) ok = false;
    if (ok && EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_IVLEN, nonce.size(), nullptr) != 1) ok = false;
    if (ok && EVP_DecryptInit_ex(ctx, nullptr, nullptr, reinterpret_cast<const unsigned char *>(key.constData()), reinterpret_cast<const unsigned char *>(nonce.constData())) != 1) ok = false;
    if (ok && hasAad && !aad.isEmpty()) {
        if (EVP_DecryptUpdate(ctx, nullptr, &len, reinterpret_cast<const unsigned char *>(aad.constData()), aad.size()) != 1) ok = false;
    }
    if (ok && ctLen > 0) {
        if (EVP_DecryptUpdate(ctx, reinterpret_cast<unsigned char *>(out.data()), &len, reinterpret_cast<const unsigned char *>(ciphertext.constData()), ctLen) != 1) ok = false;
        else total = len;
    }
    if (ok) {
        if (EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_TAG, TAG_LENGTH, const_cast<char *>(ciphertext.constData() + ctLen)) != 1) ok = false;
    }
    if (ok) {
        if (EVP_DecryptFinal_ex(ctx, reinterpret_cast<unsigned char *>(out.data()) + total, &len) != 1) ok = false;
        else total += len;
    }
    EVP_CIPHER_CTX_free(ctx);
    if (!ok) throw NotEncryptedError("This entry cannot be decrypted with the current key");
    out.truncate(total);
    return out;
}

static QByteArray aesCbcNoPad(const QByteArray &key, const QByteArray &iv, const QByteArray &data, bool encrypt) {
    EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
    QByteArray out(data.size() + 32, Qt::Uninitialized);
    int len = 0, total = 0;
    const EVP_CIPHER *cipher = key.size() == 32 ? EVP_aes_256_cbc() : (key.size() == 24 ? EVP_aes_192_cbc() : EVP_aes_128_cbc());
    const unsigned char *k = reinterpret_cast<const unsigned char *>(key.constData());
    const unsigned char *ivp = reinterpret_cast<const unsigned char *>(iv.constData());
    bool ok = true;
    if (encrypt) {
        if (EVP_EncryptInit_ex(ctx, cipher, nullptr, k, ivp) != 1) ok = false;
        if (ok && EVP_CIPHER_CTX_set_padding(ctx, 0) != 1) ok = false;
        if (ok && EVP_EncryptUpdate(ctx, reinterpret_cast<unsigned char *>(out.data()), &len, reinterpret_cast<const unsigned char *>(data.constData()), data.size()) != 1) ok = false;
        total = len;
        if (ok && EVP_EncryptFinal_ex(ctx, reinterpret_cast<unsigned char *>(out.data()) + total, &len) != 1) ok = false;
        total += len;
    } else {
        if (EVP_DecryptInit_ex(ctx, cipher, nullptr, k, ivp) != 1) ok = false;
        if (ok && EVP_CIPHER_CTX_set_padding(ctx, 0) != 1) ok = false;
        if (ok && EVP_DecryptUpdate(ctx, reinterpret_cast<unsigned char *>(out.data()), &len, reinterpret_cast<const unsigned char *>(data.constData()), data.size()) != 1) ok = false;
        total = len;
        if (ok && EVP_DecryptFinal_ex(ctx, reinterpret_cast<unsigned char *>(out.data()) + total, &len) != 1) ok = false;
        total += len;
    }
    EVP_CIPHER_CTX_free(ctx);
    if (!ok) throw std::runtime_error("AES-CBC operation failed");
    out.truncate(total);
    return out;
}

static QByteArray hmacSha256(const QByteArray &key, const QByteArray &data) {
    EVP_MAC *mac = EVP_MAC_fetch(nullptr, "HMAC", nullptr);
    EVP_MAC_CTX *ctx = EVP_MAC_CTX_new(mac);
    OSSL_PARAM params[2];
    char digest[] = "SHA256";
    params[0] = OSSL_PARAM_construct_utf8_string("digest", digest, 0);
    params[1] = OSSL_PARAM_construct_end();
    unsigned char out[EVP_MAX_MD_SIZE];
    size_t outLen = 0;
    QByteArray result;
    if (EVP_MAC_init(ctx, reinterpret_cast<const unsigned char *>(key.constData()), key.size(), params) == 1 &&
        EVP_MAC_update(ctx, reinterpret_cast<const unsigned char *>(data.constData()), data.size()) == 1 &&
        EVP_MAC_final(ctx, out, &outLen, sizeof(out)) == 1) {
        result = QByteArray(reinterpret_cast<char *>(out), int(outLen));
    }
    EVP_MAC_CTX_free(ctx);
    EVP_MAC_free(mac);
    return result;
}

static QByteArray b64UrlDecode(const QByteArray &in) {
    QByteArray s = in;
    while (s.size() % 4 != 0) s.append('=');
    return QByteArray::fromBase64(s, QByteArray::Base64UrlEncoding);
}

static QByteArray fernetDecrypt(const QByteArray &key, const QByteArray &token) {
    if (key.size() != 32) throw NotEncryptedError("This entry cannot be decrypted with the current key");
    QByteArray raw = b64UrlDecode(token);
    if (raw.size() < 1 + 8 + 16 + 16 + 32) throw NotEncryptedError("This entry cannot be decrypted with the current key");
    if (static_cast<unsigned char>(raw[0]) != 0x80) throw NotEncryptedError("This entry cannot be decrypted with the current key");
    QByteArray signedPart = raw.left(raw.size() - 32);
    QByteArray tag = raw.right(32);
    QByteArray expected = hmacSha256(key.left(16), signedPart);
    if (expected.size() != tag.size() || CRYPTO_memcmp(expected.constData(), tag.constData(), size_t(tag.size())) != 0) {
        throw NotEncryptedError("This entry cannot be decrypted with the current key");
    }
    QByteArray iv = raw.mid(9, 16);
    QByteArray ciphertext = raw.mid(25, raw.size() - 25 - 32);
    QByteArray encKey = key.mid(16, 16);
    EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
    QByteArray out(ciphertext.size() + 16, Qt::Uninitialized);
    int len = 0, total = 0;
    bool ok = true;
    if (EVP_DecryptInit_ex(ctx, EVP_aes_128_cbc(), nullptr,
                           reinterpret_cast<const unsigned char *>(encKey.constData()),
                           reinterpret_cast<const unsigned char *>(iv.constData())) != 1) ok = false;
    if (ok && EVP_DecryptUpdate(ctx, reinterpret_cast<unsigned char *>(out.data()), &len, reinterpret_cast<const unsigned char *>(ciphertext.constData()), ciphertext.size()) != 1) ok = false;
    else if (ok) total = len;
    if (ok && EVP_DecryptFinal_ex(ctx, reinterpret_cast<unsigned char *>(out.data()) + total, &len) != 1) ok = false;
    else if (ok) total += len;
    EVP_CIPHER_CTX_free(ctx);
    if (!ok) throw NotEncryptedError("This entry cannot be decrypted with the current key");
    out.truncate(total);
    return out;
}

QByteArray sealValue(const QByteArray &key, const QByteArray &plaintext, const QByteArray &aad, bool hasAad) {
    QByteArray nonce = randomBytes(NONCE_LENGTH);
    unsigned char version = hasAad ? 0x02 : 0x01;
    QByteArray out;
    out.append(char(version));
    out.append(nonce);
    out.append(aesGcmEncrypt(key, nonce, plaintext, aad, hasAad));
    return out;
}

QByteArray openValue(const QByteArray &key, const QByteArray &blob, const QByteArray &aad, bool hasAad) {
    if (blob.isEmpty()) throw NotEncryptedError("This entry cannot be decrypted with the current key");
    unsigned char version = static_cast<unsigned char>(blob[0]);
    QByteArray body = blob.mid(1);
    if (version == 0x01 || version == 0x02) {
        if (body.size() < NONCE_LENGTH + TAG_LENGTH) throw NotEncryptedError("This entry cannot be decrypted with the current key");
        if (version == 0x02 && !hasAad) throw NotEncryptedError("This entry cannot be decrypted with the current key");
        QByteArray nonce = body.left(NONCE_LENGTH);
        QByteArray ciphertext = body.mid(NONCE_LENGTH);
        bool useAad = (version == 0x02);
        return aesGcmDecrypt(key, nonce, ciphertext, useAad ? aad : QByteArray(), useAad);
    }
    if (version == 'g') {
        return fernetDecrypt(key, blob);
    }
    throw NotEncryptedError("This entry cannot be decrypted with the current key");
}

QString valueCipher(const QByteArray &blob) {
    if (blob.isEmpty()) return QStringLiteral("plain text");
    unsigned char head = static_cast<unsigned char>(blob[0]);
    if (head == 0x01 || head == 0x02) return CIPHER_NAME;
    if (head == 'g') return LEGACY_CIPHER_NAME;
    return QStringLiteral("unknown");
}

SettingsStore::SettingsStore(sqlite3 *db) : db_(db) {}

std::optional<QString> SettingsStore::get(const QString &key) const {
    if (!db_) return std::nullopt;
    sqlite3_stmt *stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "SELECT value FROM app_settings WHERE key = ?", -1, &stmt, nullptr) != SQLITE_OK) return std::nullopt;
    QByteArray k = key.toUtf8();
    sqlite3_bind_text(stmt, 1, k.constData(), k.size(), SQLITE_TRANSIENT);
    std::optional<QString> out;
    if (sqlite3_step(stmt) == SQLITE_ROW) {
        const unsigned char *txt = sqlite3_column_text(stmt, 0);
        int len = sqlite3_column_bytes(stmt, 0);
        out = QString::fromUtf8(reinterpret_cast<const char *>(txt), len);
    }
    sqlite3_finalize(stmt);
    return out;
}

void SettingsStore::set(const QString &key, const QString &value) {
    if (!db_) return;
    sqlite3_stmt *stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "INSERT INTO app_settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", -1, &stmt, nullptr) != SQLITE_OK) return;
    QByteArray k = key.toUtf8(), v = value.toUtf8();
    sqlite3_bind_text(stmt, 1, k.constData(), k.size(), SQLITE_TRANSIENT);
    sqlite3_bind_text(stmt, 2, v.constData(), v.size(), SQLITE_TRANSIENT);
    sqlite3_step(stmt);
    sqlite3_finalize(stmt);
}

void SettingsStore::remove(const QString &key) {
    if (!db_) return;
    sqlite3_stmt *stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "DELETE FROM app_settings WHERE key = ?", -1, &stmt, nullptr) != SQLITE_OK) return;
    QByteArray k = key.toUtf8();
    sqlite3_bind_text(stmt, 1, k.constData(), k.size(), SQLITE_TRANSIENT);
    sqlite3_step(stmt);
    sqlite3_finalize(stmt);
}

QMap<QString, QString> SettingsStore::all() const {
    QMap<QString, QString> out;
    if (!db_) return out;
    sqlite3_stmt *stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "SELECT key, value FROM app_settings", -1, &stmt, nullptr) != SQLITE_OK) return out;
    while (sqlite3_step(stmt) == SQLITE_ROW) {
        out[QString::fromUtf8(reinterpret_cast<const char *>(sqlite3_column_text(stmt, 0)))] =
            QString::fromUtf8(reinterpret_cast<const char *>(sqlite3_column_text(stmt, 1)));
    }
    sqlite3_finalize(stmt);
    return out;
}

static QByteArray entryAad(const QString &id, const QString &field) {
    return QStringLiteral("entry:%1:%2").arg(id, field).toUtf8();
}

CryptoBox::CryptoBox(SettingsStore *settings) : settings_(settings) {}

bool CryptoBox::enabled() const {
    if (!settings_) return false;
    auto v = settings_->get(SETTING_WRAPPED_DEK);
    return v.has_value() && !v->isEmpty();
}

bool CryptoBox::hasPassword() const {
    if (!settings_) return false;
    auto v = settings_->get(SETTING_SALT);
    return v.has_value() && !v->isEmpty();
}

bool CryptoBox::isUnlocked() const { return !enabled() || hasDek_; }
std::optional<QByteArray> CryptoBox::dek() const { if (!hasDek_) return std::nullopt; return dek_; }

EncryptionInfo CryptoBox::info() const {
    EncryptionInfo i;
    i.enabled = enabled();
    i.hasPassword = hasPassword();
    i.locked = !isUnlocked();
    i.cipher = cipherName();
    return i;
}

QString CryptoBox::cipherName() const {
    if (!enabled()) return QStringLiteral("plain text");
    auto stored = settings_ ? settings_->get(SETTING_CIPHER) : std::nullopt;
    if (stored && *stored == CIPHER_NAME) return CIPHER_NAME;
    return LEGACY_CIPHER_NAME;
}

bool CryptoBox::needsUpgrade() const {
    if (!enabled() || !settings_) return false;
    auto stored = settings_->get(SETTING_CIPHER);
    return !stored || *stored != CIPHER_NAME;
}

void CryptoBox::unlock(const QString &password) {
    if (!enabled()) throw WrongPasswordError("This diary has no password");
    QByteArray d = unwrap(password);
    dek_ = d;
    hasDek_ = true;
    if (needsUpgrade()) storeWrapper(password, dek_);
}

void CryptoBox::lock() { dek_.clear(); hasDek_ = false; }

void CryptoBox::adoptDek(const QByteArray &dek) { dek_ = dek; hasDek_ = true; }

QByteArray CryptoBox::unwrap(const QString &password) const {
    auto wrapped = settings_ ? settings_->get(SETTING_WRAPPED_DEK) : std::nullopt;
    auto saltB64 = settings_ ? settings_->get(SETTING_SALT) : std::nullopt;
    if (!wrapped || wrapped->isEmpty() || !saltB64 || saltB64->isEmpty()) {
        throw WrongPasswordError("No password has been set");
    }
    try {
        QByteArray salt = QByteArray::fromBase64(saltB64->toLatin1());
        QByteArray kek = deriveKey(password, salt);
        auto cipher = settings_->get(SETTING_CIPHER);
        if (cipher && *cipher == CIPHER_NAME) {
            QByteArray raw = b64UrlDecode(wrapped->toLatin1());
            return openValue(kek, raw);
        }
        return fernetDecrypt(kek, wrapped->toLatin1());
    } catch (const WrongPasswordError &) {
        throw;
    } catch (...) {
        throw WrongPasswordError("Incorrect password");
    }
}

bool CryptoBox::verify(const QString &password) const {
    try { (void)unwrap(password); return true; } catch (...) { return false; }
}

bool CryptoBox::encryptField(const QString &value, const QByteArray &aad, bool hasAad, QByteArray &outBlob, QString &outText) const {
    if (!enabled()) {
        outText = value;
        outBlob.clear();
        return false;
    }
    if (!hasDek_) throw NotEncryptedError("The diary is locked");
    outBlob = sealValue(dek_, value.toUtf8(), aad, hasAad);
    outText.clear();
    return true;
}

QString CryptoBox::decrypt(bool isBlob, const QByteArray &blob, const QString &text, const QByteArray &aad, bool hasAad, bool allowPlaintext) const {
    if (!isBlob) {
        if (enabled() && !allowPlaintext) throw NotEncryptedError("Plaintext entry found in an encrypted diary");
        return text;
    }
    if (!hasDek_) throw NotEncryptedError("The diary is locked");
    return QString::fromUtf8(openValue(dek_, blob, aad, hasAad));
}

std::optional<bool> CryptoBox::verifyDek(const QByteArray &dek) const {
    auto encoded = settings_ ? settings_->get(SETTING_DEK_CHECK) : std::nullopt;
    if (!encoded || encoded->isEmpty()) return std::nullopt;
    try {
        QByteArray raw = b64UrlDecode(encoded->toLatin1());
        QByteArray plain = openValue(dek, raw, QByteArrayLiteral("settings:dek_check"), true);
        return plain == QByteArrayLiteral("mydiary-dek-check-v1");
    } catch (...) {
        return false;
    }
}

void CryptoBox::storeDekCheck(const QByteArray &dek) {
    QByteArray sealed = sealValue(dek, QByteArrayLiteral("mydiary-dek-check-v1"), QByteArrayLiteral("settings:dek_check"), true);
    if (settings_) settings_->set(SETTING_DEK_CHECK, QString::fromLatin1(sealed.toBase64(QByteArray::Base64UrlEncoding)));
}

bool CryptoBox::setPassword(const QString &password) {
    validatePassword(password);
    bool created = false;
    if (!hasDek_) {
        dek_ = randomBytes(DEK_LENGTH);
        hasDek_ = true;
        created = true;
    }
    storeWrapper(password, dek_);
    return created;
}

void CryptoBox::changePassword(const QString &oldPassword, const QString &newPassword) {
    validatePassword(newPassword);
    QByteArray d = unwrap(oldPassword);
    dek_ = d;
    hasDek_ = true;
    storeWrapper(newPassword, dek_);
}

void CryptoBox::forgetPassword() {
    if (settings_) {
        settings_->remove(SETTING_SALT);
        settings_->remove(SETTING_WRAPPED_DEK);
        settings_->remove(SETTING_KDF);
        settings_->remove(SETTING_CIPHER);
        settings_->remove(SETTING_DEK_CHECK);
    }
    lock();
}

void CryptoBox::storeWrapper(const QString &password, const QByteArray &dek) {
    if (!settings_) return;
    QByteArray salt = randomBytes(SALT_LENGTH);
    QByteArray kek = deriveKey(password, salt);
    QByteArray sealed = sealValue(kek, dek);
    settings_->set(SETTING_SALT, QString::fromLatin1(salt.toBase64()));
    settings_->set(SETTING_KDF, QStringLiteral("scrypt-n%1-r%2-p%3").arg(SCRYPT_N).arg(SCRYPT_R).arg(SCRYPT_P));
    settings_->set(SETTING_CIPHER, CIPHER_NAME);
    settings_->set(SETTING_WRAPPED_DEK, QString::fromLatin1(sealed.toBase64(QByteArray::Base64UrlEncoding)));
    storeDekCheck(dek);
}

// --------------------------------------------------------------------------
// storage
// --------------------------------------------------------------------------

#include <QtCore/QRecursiveMutex>
#include <QtCore/QMutexLocker>

static QString colText(sqlite3_stmt *stmt, int i) {
    const unsigned char *p = sqlite3_column_text(stmt, i);
    if (!p) return QString();
    return QString::fromUtf8(reinterpret_cast<const char *>(p), sqlite3_column_bytes(stmt, i));
}

static QByteArray colBlob(sqlite3_stmt *stmt, int i) {
    const void *p = sqlite3_column_blob(stmt, i);
    int n = sqlite3_column_bytes(stmt, i);
    if (!p || n <= 0) return QByteArray();
    return QByteArray(reinterpret_cast<const char *>(p), n);
}

static void execSql(sqlite3 *db, const char *sql) {
    char *err = nullptr;
    int rc = sqlite3_exec(db, sql, nullptr, nullptr, &err);
    if (rc != SQLITE_OK) {
        QString msg = err ? QString::fromUtf8(err) : QString::fromUtf8(sqlite3_errmsg(db));
        if (err) sqlite3_free(err);
        throw std::runtime_error(msg.toStdString());
    }
}

static const char *SCHEMA_SQL =
    "CREATE TABLE IF NOT EXISTS entries ("
    "    id         TEXT PRIMARY KEY,"
    "    date       TEXT NOT NULL,"
    "    title      NOT NULL,"
    "    body       NOT NULL,"
    "    created_at TEXT NOT NULL,"
    "    updated_at TEXT NOT NULL"
    ");"
    "CREATE INDEX IF NOT EXISTS idx_entries_date ON entries(date);"
    "CREATE INDEX IF NOT EXISTS idx_entries_updated ON entries(updated_at);"
    "CREATE TABLE IF NOT EXISTS trash ("
    "    id         TEXT PRIMARY KEY,"
    "    deleted_at TEXT NOT NULL"
    ");"
    "CREATE TABLE IF NOT EXISTS app_settings ("
    "    key   TEXT PRIMARY KEY,"
    "    value TEXT NOT NULL"
    ");";

void validateDatabaseFile(const QString &path) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly)) {
        throw InvalidDatabaseError(QStringLiteral("the file could not be read: %1").arg(file.errorString()).toStdString());
    }
    QByteArray magic = file.read(16);
    file.close();
    static const QByteArray SQLITE_MAGIC = QByteArrayLiteral("SQLite format 3\0");
    if (magic.size() < SQLITE_MAGIC.size() || !magic.startsWith(SQLITE_MAGIC)) {
        throw InvalidDatabaseError("the file is not a SQLite database");
    }
    sqlite3 *conn = nullptr;
    QByteArray p = path.toUtf8();
    int rc = sqlite3_open_v2(p.constData(), &conn, SQLITE_OPEN_READONLY, nullptr);
    if (rc != SQLITE_OK) {
        QString msg = conn ? QString::fromUtf8(sqlite3_errmsg(conn)) : QStringLiteral("unable to open database file");
        if (conn) sqlite3_close(conn);
        throw InvalidDatabaseError(QStringLiteral("the database would not open: %1").arg(msg).toStdString());
    }
    try {
        struct Obj { QString type; QString name; };
        QVector<Obj> objects;
        sqlite3_stmt *stmt = nullptr;
        if (sqlite3_prepare_v2(conn, "SELECT type, name FROM sqlite_master", -1, &stmt, nullptr) != SQLITE_OK) {
            throw std::runtime_error(sqlite3_errmsg(conn));
        }
        while (sqlite3_step(stmt) == SQLITE_ROW) {
            objects.append({colText(stmt, 0), colText(stmt, 1)});
        }
        sqlite3_finalize(stmt);
        QSet<QString> tables;
        for (const auto &o : objects) {
            if (o.type == QLatin1String("trigger") || o.type == QLatin1String("view")) {
                throw InvalidDatabaseError(QStringLiteral("the database contains disallowed %1: %2").arg(o.type, o.name).toStdString());
            }
            if (o.type == QLatin1String("table")) tables.insert(o.name);
        }
        if (!tables.contains(QStringLiteral("entries"))) {
            throw InvalidDatabaseError("the database has no entries table");
        }
        QSet<QString> cols;
        if (sqlite3_prepare_v2(conn, "PRAGMA table_info(entries)", -1, &stmt, nullptr) != SQLITE_OK) {
            throw std::runtime_error(sqlite3_errmsg(conn));
        }
        while (sqlite3_step(stmt) == SQLITE_ROW) cols.insert(colText(stmt, 1));
        sqlite3_finalize(stmt);
        const QSet<QString> expected = {
            QStringLiteral("id"), QStringLiteral("date"), QStringLiteral("title"),
            QStringLiteral("body"), QStringLiteral("created_at"), QStringLiteral("updated_at"),
        };
        for (const QString &c : expected) {
            if (!cols.contains(c)) throw InvalidDatabaseError("the entries table schema is invalid");
        }
        if (sqlite3_prepare_v2(conn, "PRAGMA integrity_check", -1, &stmt, nullptr) != SQLITE_OK) {
            throw std::runtime_error(sqlite3_errmsg(conn));
        }
        bool hasRow = false;
        QString result;
        if (sqlite3_step(stmt) == SQLITE_ROW) {
            hasRow = true;
            result = colText(stmt, 0);
        }
        sqlite3_finalize(stmt);
        if (hasRow && result.toLower() != QLatin1String("ok")) {
            throw InvalidDatabaseError(QStringLiteral("the database is damaged: %1").arg(result).toStdString());
        }
    } catch (const InvalidDatabaseError &) {
        sqlite3_close(conn);
        throw;
    } catch (const std::exception &exc) {
        QString msg = QString::fromUtf8(exc.what());
        sqlite3_close(conn);
        throw InvalidDatabaseError(QStringLiteral("the database is damaged: %1").arg(msg).toStdString());
    }
    sqlite3_close(conn);
}

LocalStorage::LocalStorage(const QString &root)
    : root(root.isEmpty() ? dataDir() : root),
      dbPath((root.isEmpty() ? dataDir() : root) + "/" + DB_FILENAME),
      mutex_(new QRecursiveMutex()) {}

LocalStorage::~LocalStorage() {
    close();
    delete mutex_;
}

void LocalStorage::ensure() {
    QMutexLocker locker(mutex_);
    if (db_) return;
    QDir().mkpath(root);
    QByteArray pathBytes = dbPath.toUtf8();
    sqlite3 *db = nullptr;
    if (sqlite3_open(pathBytes.constData(), &db) != SQLITE_OK) {
        QString msg = db ? QString::fromUtf8(sqlite3_errmsg(db)) : QStringLiteral("unable to open database file");
        if (db) sqlite3_close(db);
        throw std::runtime_error(msg.toStdString());
    }
    try {
        execSql(db, "PRAGMA journal_mode = WAL");
        execSql(db, "PRAGMA foreign_keys = ON");
        execSql(db, SCHEMA_SQL);
    } catch (...) {
        sqlite3_close(db);
        throw;
    }
    db_ = db;
    settings_ = SettingsStore(db_);
    crypto_ = CryptoBox(&settings_);
}

void LocalStorage::ensureOpen() { ensure(); }

void LocalStorage::close() {
    QMutexLocker locker(mutex_);
    if (db_) {
        sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
        sqlite3_close(db_);
        db_ = nullptr;
        settings_ = SettingsStore(nullptr);
        crypto_ = CryptoBox(nullptr);
    }
}

sqlite3 *LocalStorage::rawDb() { ensure(); return db_; }
SettingsStore *LocalStorage::settingsStore() { ensure(); return &settings_; }
CryptoBox *LocalStorage::cryptoBox() { ensure(); return &crypto_; }

void LocalStorage::backup(const QString &targetIn) {
    QMutexLocker locker(mutex_);
    ensure();
    QString target = targetIn;
    if (target.isEmpty()) target = root + "/mydiary-backup-" + nowIso().left(10) + ".db";
    QFileInfo ti(target);
    QDir().mkpath(ti.absolutePath());
    if (QFile::exists(target)) QFile::remove(target);
    sqlite3 *dest = nullptr;
    QByteArray tb = target.toUtf8();
    if (sqlite3_open(tb.constData(), &dest) != SQLITE_OK) {
        QString msg = dest ? QString::fromUtf8(sqlite3_errmsg(dest)) : QStringLiteral("unable to open target");
        if (dest) sqlite3_close(dest);
        throw std::runtime_error(msg.toStdString());
    }
    sqlite3_backup *bk = sqlite3_backup_init(dest, "main", db_, "main");
    if (!bk) {
        QString msg = QString::fromUtf8(sqlite3_errmsg(dest));
        sqlite3_close(dest);
        throw std::runtime_error(msg.toStdString());
    }
    sqlite3_backup_step(bk, -1);
    sqlite3_backup_finish(bk);
    sqlite3_close(dest);
}

void LocalStorage::snapshot(const QString &target) { backup(target); }

void LocalStorage::replaceDatabase(const QString &source, const QString &backupPath) {
    validateDatabaseFile(source);
    QMutexLocker locker(mutex_);
    ensure();
    auto carried = crypto_.dek();
    if (!backupPath.isEmpty() && QFile::exists(dbPath)) {
        backup(backupPath);
    }
    close();
    if (QFile::exists(dbPath)) QFile::remove(dbPath);
    for (const char *suffix : {"-wal", "-shm"}) {
        QString side = dbPath + QString::fromLatin1(suffix);
        if (QFile::exists(side)) QFile::remove(side);
    }
    if (!QFile::copy(source, dbPath)) {
        throw std::runtime_error("Could not replace the database file");
    }
    ensure();
    if (carried.has_value()) {
        carryKey(*carried);
    }
}

bool LocalStorage::carryKey(const QByteArray &dek) {
    ensure();
    if (!crypto_.enabled()) return true;
    auto verified = crypto_.verifyDek(dek);
    if (verified.has_value() && !*verified) {
        crypto_.lock();
        return false;
    }
    crypto_.adoptDek(dek);
    try {
        sqlite3_stmt *stmt = nullptr;
        if (sqlite3_prepare_v2(db_, "SELECT id, title, body FROM entries", -1, &stmt, nullptr) != SQLITE_OK) {
            crypto_.lock();
            return false;
        }
        int rows = 0;
        while (sqlite3_step(stmt) == SQLITE_ROW) {
            ++rows;
            QString id = colText(stmt, 0);
            bool titleBlob = sqlite3_column_type(stmt, 1) == SQLITE_BLOB;
            bool bodyBlob = sqlite3_column_type(stmt, 2) == SQLITE_BLOB;
            QByteArray titleB = titleBlob ? colBlob(stmt, 1) : QByteArray();
            QString titleT = titleBlob ? QString() : colText(stmt, 1);
            QByteArray bodyB = bodyBlob ? colBlob(stmt, 2) : QByteArray();
            QString bodyT = bodyBlob ? QString() : colText(stmt, 2);
            (void)crypto_.decrypt(titleBlob, titleB, titleT, entryAad(id, "title"), true, false);
            (void)crypto_.decrypt(bodyBlob, bodyB, bodyT, entryAad(id, "body"), true, false);
        }
        sqlite3_finalize(stmt);
        if (!verified.has_value() && rows == 0) {
            crypto_.lock();
            return false;
        }
    } catch (...) {
        crypto_.lock();
        return false;
    }
    return true;
}

std::optional<QString> LocalStorage::getSetting(const QString &key) {
    QMutexLocker locker(mutex_);
    ensure();
    return settings_.get(key);
}

void LocalStorage::setSetting(const QString &key, const QString &value) {
    QMutexLocker locker(mutex_);
    ensure();
    settings_.set(key, value);
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
}

QMap<QString, DiaryEntry> LocalStorage::loadAll() {
    QMutexLocker locker(mutex_);
    ensure();
    QMap<QString, DiaryEntry> out;
    sqlite3_stmt *stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "SELECT id, date, title, body, created_at, updated_at FROM entries", -1, &stmt, nullptr) != SQLITE_OK) return out;
    while (sqlite3_step(stmt) == SQLITE_ROW) {
        QString id = colText(stmt, 0);
        try {
            DiaryEntry e;
            e.id = id;
            e.date = colText(stmt, 1);
            bool tb = sqlite3_column_type(stmt, 2) == SQLITE_BLOB;
            bool bb = sqlite3_column_type(stmt, 3) == SQLITE_BLOB;
            QByteArray tBlob = tb ? colBlob(stmt, 2) : QByteArray();
            QString tText = tb ? QString() : colText(stmt, 2);
            QByteArray bBlob = bb ? colBlob(stmt, 3) : QByteArray();
            QString bText = bb ? QString() : colText(stmt, 3);
            e.title = crypto_.decrypt(tb, tBlob, tText, entryAad(id, "title"), true);
            e.body = crypto_.decrypt(bb, bBlob, bText, entryAad(id, "body"), true);
            e.createdAt = colText(stmt, 4);
            e.updatedAt = colText(stmt, 5);
            out.insert(id, e);
        } catch (const NotEncryptedError &) {
            // an unreadable row must not hide the rest of the diary
            continue;
        } catch (const std::exception &) {
            continue;
        }
    }
    sqlite3_finalize(stmt);
    return out;
}

int LocalStorage::count() {
    QMutexLocker locker(mutex_);
    ensure();
    sqlite3_stmt *stmt = nullptr;
    int n = 0;
    if (sqlite3_prepare_v2(db_, "SELECT COUNT(*) FROM entries", -1, &stmt, nullptr) == SQLITE_OK) {
        if (sqlite3_step(stmt) == SQLITE_ROW) n = sqlite3_column_int(stmt, 0);
    }
    sqlite3_finalize(stmt);
    return n;
}

int LocalStorage::totalWords() {
    int total = 0;
    const auto entries = loadAll();
    for (const auto &e : entries) total += e.wordCount();
    return total;
}

std::optional<DiaryEntry> LocalStorage::get(const QString &entryId) {
    auto all = loadAll();
    auto it = all.find(entryId);
    if (it == all.end()) return std::nullopt;
    return it.value();
}

void LocalStorage::writeRow(const DiaryEntry &entry, CryptoBox &box) {
    QByteArray titleBlob, bodyBlob;
    QString titleText, bodyText;
    box.encryptField(entry.title, entryAad(entry.id, "title"), true, titleBlob, titleText);
    box.encryptField(entry.body, entryAad(entry.id, "body"), true, bodyBlob, bodyText);
    sqlite3_stmt *stmt = nullptr;
    const char *sql =
        "INSERT INTO entries(id, date, title, body, created_at, updated_at) "
        "VALUES(?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET "
        "  date = excluded.date, title = excluded.title, "
        "  body = excluded.body, updated_at = excluded.updated_at";
    if (sqlite3_prepare_v2(db_, sql, -1, &stmt, nullptr) != SQLITE_OK) {
        throw std::runtime_error(sqlite3_errmsg(db_));
    }
    QByteArray idB = entry.id.toUtf8(), dateB = entry.date.toUtf8();
    QByteArray createdB = entry.createdAt.toUtf8(), updatedB = entry.updatedAt.toUtf8();
    sqlite3_bind_text(stmt, 1, idB.constData(), idB.size(), SQLITE_TRANSIENT);
    sqlite3_bind_text(stmt, 2, dateB.constData(), dateB.size(), SQLITE_TRANSIENT);
    if (!titleBlob.isEmpty() || box.enabled()) {
        sqlite3_bind_blob(stmt, 3, titleBlob.constData(), titleBlob.size(), SQLITE_TRANSIENT);
    } else {
        QByteArray tb = titleText.toUtf8();
        sqlite3_bind_text(stmt, 3, tb.constData(), tb.size(), SQLITE_TRANSIENT);
    }
    if (!bodyBlob.isEmpty() || box.enabled()) {
        sqlite3_bind_blob(stmt, 4, bodyBlob.constData(), bodyBlob.size(), SQLITE_TRANSIENT);
    } else {
        QByteArray bb = bodyText.toUtf8();
        sqlite3_bind_text(stmt, 4, bb.constData(), bb.size(), SQLITE_TRANSIENT);
    }
    sqlite3_bind_text(stmt, 5, createdB.constData(), createdB.size(), SQLITE_TRANSIENT);
    sqlite3_bind_text(stmt, 6, updatedB.constData(), updatedB.size(), SQLITE_TRANSIENT);
    int rc = sqlite3_step(stmt);
    sqlite3_finalize(stmt);
    if (rc != SQLITE_DONE) throw std::runtime_error(sqlite3_errmsg(db_));
}

void LocalStorage::save(const DiaryEntry &entry) {
    ensure();
    QMutexLocker locker(mutex_);
    writeRow(entry, crypto_);
    sqlite3_stmt *stmt = nullptr;
    QByteArray idB = entry.id.toUtf8();
    if (sqlite3_prepare_v2(db_, "DELETE FROM trash WHERE id = ?", -1, &stmt, nullptr) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, idB.constData(), idB.size(), SQLITE_TRANSIENT);
        sqlite3_step(stmt);
    }
    sqlite3_finalize(stmt);
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
}

void LocalStorage::upsert(const DiaryEntry &entry) {
    ensure();
    QMutexLocker locker(mutex_);
    writeRow(entry, crypto_);
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
}

void LocalStorage::saveMany(const QVector<DiaryEntry> &entries) {
    ensure();
    QMutexLocker locker(mutex_);
    for (const auto &e : entries) writeRow(e, crypto_);
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
}

void LocalStorage::deleteEntry(const QString &entryId) {
    ensure();
    QMutexLocker locker(mutex_);
    QByteArray idB = entryId.toUtf8();
    sqlite3_stmt *stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "DELETE FROM entries WHERE id = ?", -1, &stmt, nullptr) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, idB.constData(), idB.size(), SQLITE_TRANSIENT);
        sqlite3_step(stmt);
    }
    sqlite3_finalize(stmt);
    stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "INSERT INTO trash(id, deleted_at) VALUES(?, ?) ON CONFLICT(id) DO UPDATE SET deleted_at = excluded.deleted_at", -1, &stmt, nullptr) == SQLITE_OK) {
        QByteArray nowB = nowIso().toUtf8();
        sqlite3_bind_text(stmt, 1, idB.constData(), idB.size(), SQLITE_TRANSIENT);
        sqlite3_bind_text(stmt, 2, nowB.constData(), nowB.size(), SQLITE_TRANSIENT);
        sqlite3_step(stmt);
    }
    sqlite3_finalize(stmt);
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
}

void LocalStorage::hardDelete(const QString &entryId) {
    ensure();
    QMutexLocker locker(mutex_);
    QByteArray idB = entryId.toUtf8();
    for (const char *sql : {"DELETE FROM entries WHERE id = ?", "DELETE FROM trash WHERE id = ?"}) {
        sqlite3_stmt *stmt = nullptr;
        if (sqlite3_prepare_v2(db_, sql, -1, &stmt, nullptr) == SQLITE_OK) {
            sqlite3_bind_text(stmt, 1, idB.constData(), idB.size(), SQLITE_TRANSIENT);
            sqlite3_step(stmt);
        }
        sqlite3_finalize(stmt);
    }
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
}

QMap<QString, QString> LocalStorage::loadTrash() {
    QMutexLocker locker(mutex_);
    ensure();
    QMap<QString, QString> out;
    sqlite3_stmt *stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "SELECT id, deleted_at FROM trash", -1, &stmt, nullptr) == SQLITE_OK) {
        while (sqlite3_step(stmt) == SQLITE_ROW) out.insert(colText(stmt, 0), colText(stmt, 1));
    }
    sqlite3_finalize(stmt);
    return out;
}

QMap<QString, QString> LocalStorage::mergeTrash(const QMap<QString, QString> &remote) {
    QMap<QString, QString> merged = loadTrash();
    for (auto it = remote.begin(); it != remote.end(); ++it) merged.insert(it.key(), it.value());
    return merged;
}

void LocalStorage::replaceTrash(const QMap<QString, QString> &trash) {
    ensure();
    QMutexLocker locker(mutex_);
    sqlite3_exec(db_, "DELETE FROM trash", nullptr, nullptr, nullptr);
    sqlite3_stmt *stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "INSERT INTO trash(id, deleted_at) VALUES(?, ?)", -1, &stmt, nullptr) == SQLITE_OK) {
        for (auto it = trash.begin(); it != trash.end(); ++it) {
            QByteArray idB = it.key().toUtf8(), d = it.value().toUtf8();
            sqlite3_reset(stmt);
            sqlite3_clear_bindings(stmt);
            sqlite3_bind_text(stmt, 1, idB.constData(), idB.size(), SQLITE_TRANSIENT);
            sqlite3_bind_text(stmt, 2, d.constData(), d.size(), SQLITE_TRANSIENT);
            sqlite3_step(stmt);
        }
    }
    sqlite3_finalize(stmt);
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
}

EncryptionInfo LocalStorage::encryption() {
    ensure();
    QMutexLocker locker(mutex_);
    return crypto_.info();
}

bool LocalStorage::isEncrypted() {
    ensure();
    QMutexLocker locker(mutex_);
    return crypto_.enabled();
}

bool LocalStorage::isLocked() {
    ensure();
    QMutexLocker locker(mutex_);
    return !crypto_.isUnlocked();
}

void LocalStorage::unlock(const QString &password) {
    QMutexLocker locker(mutex_);
    ensure();
    crypto_.unlock(password);
    auto dek = crypto_.dek();
    if (dek.has_value() && !crypto_.verifyDek(*dek).has_value()) {
        crypto_.storeDekCheck(*dek);
        sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
    }
    upgradeCipher();
}

void LocalStorage::lock() {
    QMutexLocker locker(mutex_);
    ensure();
    crypto_.lock();
}

void LocalStorage::purgeFreePages() {
    sqlite3_exec(db_, "PRAGMA wal_checkpoint(TRUNCATE)", nullptr, nullptr, nullptr);
    sqlite3_exec(db_, "VACUUM", nullptr, nullptr, nullptr);
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
}

int LocalStorage::upgradeCipher() {
    QMutexLocker locker(mutex_);
    ensure();
    if (!crypto_.isUnlocked()) return 0;
    struct Row { QString id; bool titleBlob; QByteArray titleB; QString titleT; bool bodyBlob; QByteArray bodyB; QString bodyT; };
    QVector<Row> stale;
    sqlite3_stmt *stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "SELECT id, title, body FROM entries", -1, &stmt, nullptr) != SQLITE_OK) return 0;
    while (sqlite3_step(stmt) == SQLITE_ROW) {
        Row r;
        r.id = colText(stmt, 0);
        r.titleBlob = sqlite3_column_type(stmt, 1) == SQLITE_BLOB;
        r.titleB = r.titleBlob ? colBlob(stmt, 1) : QByteArray();
        r.titleT = r.titleBlob ? QString() : colText(stmt, 1);
        r.bodyBlob = sqlite3_column_type(stmt, 2) == SQLITE_BLOB;
        r.bodyB = r.bodyBlob ? colBlob(stmt, 2) : QByteArray();
        r.bodyT = r.bodyBlob ? QString() : colText(stmt, 2);
        bool staleTitle = r.titleBlob && (r.titleB.isEmpty() || static_cast<unsigned char>(r.titleB[0]) != 0x02);
        bool staleBody = r.bodyBlob && (r.bodyB.isEmpty() || static_cast<unsigned char>(r.bodyB[0]) != 0x02);
        if (staleTitle || staleBody) stale.append(r);
    }
    sqlite3_finalize(stmt);
    if (stale.isEmpty()) return 0;
    sqlite3_stmt *upd = nullptr;
    if (sqlite3_prepare_v2(db_, "UPDATE entries SET title = ?, body = ? WHERE id = ?", -1, &upd, nullptr) != SQLITE_OK) return 0;
    for (const Row &r : stale) {
        QByteArray titleAad = entryAad(r.id, "title"), bodyAad = entryAad(r.id, "body");
        QString title = crypto_.decrypt(r.titleBlob, r.titleB, r.titleT, titleAad, true);
        QString body = crypto_.decrypt(r.bodyBlob, r.bodyB, r.bodyT, bodyAad, true);
        QByteArray ntB, nbB; QString ntT, nbT;
        crypto_.encryptField(title, titleAad, true, ntB, ntT);
        crypto_.encryptField(body, bodyAad, true, nbB, nbT);
        QByteArray idB = r.id.toUtf8();
        sqlite3_reset(upd);
        sqlite3_clear_bindings(upd);
        sqlite3_bind_blob(upd, 1, ntB.constData(), ntB.size(), SQLITE_TRANSIENT);
        sqlite3_bind_blob(upd, 2, nbB.constData(), nbB.size(), SQLITE_TRANSIENT);
        sqlite3_bind_text(upd, 3, idB.constData(), idB.size(), SQLITE_TRANSIENT);
        sqlite3_step(upd);
    }
    sqlite3_finalize(upd);
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
    purgeFreePages();
    return stale.size();
}

void LocalStorage::setPassword(const QString &password) {
    validatePassword(password);
    QMutexLocker locker(mutex_);
    ensure();
    bool created = crypto_.setPassword(password);
    if (created) reencryptAll();
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
    if (created) purgeFreePages();
}

void LocalStorage::changePassword(const QString &oldPassword, const QString &newPassword) {
    QMutexLocker locker(mutex_);
    ensure();
    crypto_.changePassword(oldPassword, newPassword);
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
}

void LocalStorage::removePassword(const QString &password) {
    QMutexLocker locker(mutex_);
    ensure();
    crypto_.unwrap(password);
    decryptAll();
    crypto_.forgetPassword();
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
}

void LocalStorage::reencryptAll() {
    sqlite3_stmt *stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "SELECT id, date, title, body, created_at, updated_at FROM entries", -1, &stmt, nullptr) != SQLITE_OK) return;
    struct Row { QString id; bool tb; QByteArray tB; QString tT; bool bb; QByteArray bB; QString bT; };
    QVector<Row> rows;
    while (sqlite3_step(stmt) == SQLITE_ROW) {
        Row r;
        r.id = colText(stmt, 0);
        r.tb = sqlite3_column_type(stmt, 2) == SQLITE_BLOB;
        r.tB = r.tb ? colBlob(stmt, 2) : QByteArray();
        r.tT = r.tb ? QString() : colText(stmt, 2);
        r.bb = sqlite3_column_type(stmt, 3) == SQLITE_BLOB;
        r.bB = r.bb ? colBlob(stmt, 3) : QByteArray();
        r.bT = r.bb ? QString() : colText(stmt, 3);
        rows.append(r);
    }
    sqlite3_finalize(stmt);
    sqlite3_stmt *upd = nullptr;
    if (sqlite3_prepare_v2(db_, "UPDATE entries SET title = ?, body = ? WHERE id = ?", -1, &upd, nullptr) != SQLITE_OK) return;
    for (const Row &r : rows) {
        QByteArray ta = entryAad(r.id, "title"), ba = entryAad(r.id, "body");
        QString title = crypto_.decrypt(r.tb, r.tB, r.tT, ta, true, true);
        QString body = crypto_.decrypt(r.bb, r.bB, r.bT, ba, true, true);
        QByteArray ntB, nbB; QString ntT, nbT;
        crypto_.encryptField(title, ta, true, ntB, ntT);
        crypto_.encryptField(body, ba, true, nbB, nbT);
        QByteArray idB = r.id.toUtf8();
        sqlite3_reset(upd);
        sqlite3_clear_bindings(upd);
        sqlite3_bind_blob(upd, 1, ntB.constData(), ntB.size(), SQLITE_TRANSIENT);
        sqlite3_bind_blob(upd, 2, nbB.constData(), nbB.size(), SQLITE_TRANSIENT);
        sqlite3_bind_text(upd, 3, idB.constData(), idB.size(), SQLITE_TRANSIENT);
        sqlite3_step(upd);
    }
    sqlite3_finalize(upd);
}

void LocalStorage::decryptAll() {
    sqlite3_stmt *stmt = nullptr;
    if (sqlite3_prepare_v2(db_, "SELECT id, title, body FROM entries", -1, &stmt, nullptr) != SQLITE_OK) return;
    struct Row { QString id; bool tb; QByteArray tB; QString tT; bool bb; QByteArray bB; QString bT; };
    QVector<Row> rows;
    while (sqlite3_step(stmt) == SQLITE_ROW) {
        Row r;
        r.id = colText(stmt, 0);
        r.tb = sqlite3_column_type(stmt, 1) == SQLITE_BLOB;
        r.tB = r.tb ? colBlob(stmt, 1) : QByteArray();
        r.tT = r.tb ? QString() : colText(stmt, 1);
        r.bb = sqlite3_column_type(stmt, 2) == SQLITE_BLOB;
        r.bB = r.bb ? colBlob(stmt, 2) : QByteArray();
        r.bT = r.bb ? QString() : colText(stmt, 2);
        rows.append(r);
    }
    sqlite3_finalize(stmt);
    sqlite3_stmt *upd = nullptr;
    if (sqlite3_prepare_v2(db_, "UPDATE entries SET title = ?, body = ? WHERE id = ?", -1, &upd, nullptr) != SQLITE_OK) return;
    for (const Row &r : rows) {
        QString title = crypto_.decrypt(r.tb, r.tB, r.tT, entryAad(r.id, "title"), true);
        QString body = crypto_.decrypt(r.bb, r.bB, r.bT, entryAad(r.id, "body"), true);
        QByteArray idB = r.id.toUtf8(), tB = title.toUtf8(), bB = body.toUtf8();
        sqlite3_reset(upd);
        sqlite3_clear_bindings(upd);
        sqlite3_bind_text(upd, 1, tB.constData(), tB.size(), SQLITE_TRANSIENT);
        sqlite3_bind_text(upd, 2, bB.constData(), bB.size(), SQLITE_TRANSIENT);
        sqlite3_bind_text(upd, 3, idB.constData(), idB.size(), SQLITE_TRANSIENT);
        sqlite3_step(upd);
    }
    sqlite3_finalize(upd);
}

void LocalStorage::vacuum() {
    QMutexLocker locker(mutex_);
    ensure();
    sqlite3_exec(db_, "VACUUM", nullptr, nullptr, nullptr);
    sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr);
}

qint64 LocalStorage::fileSize() {
    QFileInfo fi(dbPath);
    return fi.isFile() ? fi.size() : 0;
}

// --------------------------------------------------------------------------
// analysis
// --------------------------------------------------------------------------

const Bucket *Stats::bestBucket() const {
    if (buckets.isEmpty()) return nullptr;
    const Bucket *best = &buckets[0];
    for (int i = 1; i < buckets.size(); ++i) {
        if (buckets[i].words > best->words) best = &buckets[i];
    }
    return best;
}

QStringList availablePeriods(const QMap<QString, DiaryEntry> &entries) {
    QSet<QString> years;
    for (const auto &e : entries) {
        if (parseDateValid(e.date)) years.insert(e.date.left(4));
    }
    QStringList list(years.begin(), years.end());
    std::sort(list.begin(), list.end(), std::greater<QString>());
    return QStringList{ALL_PERIODS} + list;
}

static QString bucketKeyLabel(const QString &dateStr, const QString &granularity, QString *label) {
    QDate d;
    if (!parseDateValid(dateStr, &d)) {
        *label = dateStr;
        return dateStr;
    }
    QLocale en(QStringLiteral("en_US"));
    if (granularity == YEAR) {
        *label = QString::number(d.year());
        return d.toString("yyyy");
    }
    if (granularity == MONTH) {
        *label = en.monthName(d.month()) + " " + QString::number(d.year());
        return d.toString("yyyy-MM");
    }
    *label = d.toString("MM-dd");
    return d.toString(QT_DATE_FORMAT);
}

static QString spanLabel(const QDate &first, const QDate &last) {
    if (!first.isValid() || !last.isValid()) return QStringLiteral("No data");
    if (first == last) return first.toString(QT_DATE_FORMAT);
    return first.toString(QT_DATE_FORMAT) + " ~ " + last.toString(QT_DATE_FORMAT);
}

Stats analyse(const QMap<QString, DiaryEntry> &entries, const QString &granularity, const QString &period) {
    QMap<QString, Bucket> grouped;
    QSet<QString> activeDays;
    bool haveDate = false;
    QDate first, last;
    for (const auto &e : entries) {
        QDate d;
        if (!parseDateValid(e.date, &d)) continue;
        if (period != ALL_PERIODS && !e.date.startsWith(period)) continue;
        QString label;
        QString key = bucketKeyLabel(e.date, granularity, &label);
        if (!grouped.contains(key)) {
            Bucket b;
            b.key = key;
            b.label = label;
            grouped.insert(key, b);
        }
        Bucket &b = grouped[key];
        b.words += e.wordCount();
        b.entries += 1;
        b.days.insert(e.date);
        activeDays.insert(e.date);
        if (!haveDate) { first = d; last = d; haveDate = true; }
        else {
            if (d < first) first = d;
            if (d > last) last = d;
        }
    }
    QVector<Bucket> buckets;
    for (auto it = grouped.begin(); it != grouped.end(); ++it) buckets.append(it.value());
    std::sort(buckets.begin(), buckets.end(), [](const Bucket &a, const Bucket &b) { return a.key > b.key; });
    Stats s;
    s.granularity = granularity;
    s.label = spanLabel(first, last);
    s.buckets = buckets;
    for (const auto &b : buckets) {
        s.totalWords += b.words;
        s.totalEntries += b.entries;
    }
    s.activeDays = activeDays.size();
    s.calendarDays = haveDate ? int(first.daysTo(last)) + 1 : 0;
    s.firstDate = haveDate ? first.toString(QT_DATE_FORMAT) : QString();
    s.lastDate = haveDate ? last.toString(QT_DATE_FORMAT) : QString();
    s.spanLabel = s.label;
    return s;
}

// --------------------------------------------------------------------------
// drive sync
// --------------------------------------------------------------------------

struct HttpResult {
    int status = 0;
    QByteArray body;
    QMap<QString, QString> headers;
    QString error;
    bool ok() const { return error.isEmpty() && status >= 200 && status < 300; }
    QString header(const QString &name) const {
        return headers.value(name.toLower());
    }
};

static HttpResult httpRequest(const QString &method, const QString &urlStr,
                              const QMap<QString, QString> &extraHeaders = {},
                              const QByteArray &body = QByteArray(),
                              int timeoutMs = 120000) {
    HttpResult res;
    QNetworkAccessManager mgr;
    QNetworkRequest req{QUrl(urlStr)};
    req.setAttribute(QNetworkRequest::RedirectPolicyAttribute, QNetworkRequest::NoLessSafeRedirectPolicy);
    for (auto it = extraHeaders.begin(); it != extraHeaders.end(); ++it) {
        req.setRawHeader(it.key().toUtf8(), it.value().toUtf8());
    }
    QByteArray m = method.toUpper().toUtf8();
    QNetworkReply *reply = nullptr;
    if (m == "GET" && body.isEmpty()) {
        reply = mgr.get(req);
    } else {
        reply = mgr.sendCustomRequest(req, m, body);
    }
    QEventLoop loop;
    QTimer timer;
    timer.setSingleShot(true);
    QObject::connect(&timer, &QTimer::timeout, &loop, &QEventLoop::quit);
    QObject::connect(reply, &QNetworkReply::finished, &loop, &QEventLoop::quit);
    timer.start(timeoutMs);
    if (!reply->isFinished()) loop.exec();
    if (!reply->isFinished()) {
        reply->abort();
        res.error = QStringLiteral("Request timed out");
    } else {
        res.status = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        for (const QByteArray &h : reply->rawHeaderList()) {
            res.headers.insert(QString::fromLatin1(h).toLower(), QString::fromUtf8(reply->rawHeader(h)));
        }
        res.body = reply->readAll();
        if (reply->error() != QNetworkReply::NoError && res.status == 0) {
            res.error = reply->errorString();
        }
    }
    reply->deleteLater();
    return res;
}

static QString driveErrorText(const QByteArray &body, const QString &fallback) {
    QJsonParseError err;
    QJsonDocument doc = QJsonDocument::fromJson(body, &err);
    if (err.error == QJsonParseError::NoError && doc.isObject()) {
        QJsonObject obj = doc.object();
        QJsonValue ev = obj.value(QStringLiteral("error"));
        if (ev.isObject()) {
            QString msg = ev.toObject().value(QStringLiteral("message")).toString();
            if (!msg.isEmpty()) return msg;
        } else if (ev.isString() && !ev.toString().isEmpty()) {
            QString msg = ev.toString();
            QString desc = obj.value(QStringLiteral("error_description")).toString();
            if (!desc.isEmpty()) msg += ": " + desc;
            return msg;
        }
    }
    QString t = QString::fromUtf8(body).trimmed();
    return t.isEmpty() ? fallback : t;
}

static double parseDriveTime(const QString &value) {
    if (value.isEmpty()) return 0.0;
    QDateTime dt = QDateTime::fromString(value, Qt::ISODateWithMs);
    if (!dt.isValid()) dt = QDateTime::fromString(value, Qt::ISODate);
    if (!dt.isValid()) return 0.0;
    return double(dt.toMSecsSinceEpoch()) / 1000.0;
}

static QString isoFromUtc(const QDateTime &dt) {
    return dt.toUTC().toString("yyyy-MM-ddTHH:mm:ssZ");
}

static QDateTime parseExpiry(const QString &value) {
    if (value.isEmpty()) return QDateTime();
    QDateTime dt = QDateTime::fromString(value, Qt::ISODateWithMs);
    if (!dt.isValid()) dt = QDateTime::fromString(value, Qt::ISODate);
    if (dt.isValid() && dt.timeSpec() == Qt::LocalTime) dt = dt.toUTC();
    return dt;
}

QString SyncReport::summary() const {
    if (!errors.isEmpty() && changed() == 0) return QStringLiteral("Sync failed");
    if (!errors.isEmpty()) {
        return QStringLiteral("Sync problem: %1 did not finish, %2 error(s)").arg(direction).arg(errors.size());
    }
    if (!uploaded.isEmpty()) return QStringLiteral("Uploaded %1 to the cloud folder").arg(DB_FILENAME);
    if (!downloaded.isEmpty()) return QStringLiteral("Downloaded %1 from the cloud folder").arg(DB_FILENAME);
    return QStringLiteral("Nothing to transfer");
}

QString SyncReport::details() const {
    QStringList lines = notes;
    for (int i = 0; i < errors.size() && i < 10; ++i) lines << "- " + errors[i];
    if (lines.isEmpty()) return QString();
    return lines.mid(0, 12).join("\n");
}

DriveSync::DriveSync(LocalStorage *storage) : storage(storage) {}

QString DriveSync::tokenPath() const { return storage->root + "/" + TOKEN_FILENAME; }
QString DriveSync::folderStateFile() const { return storage->root + "/" + FOLDER_STATE_FILENAME; }
QString DriveSync::markerPath() const { return storage->root + "/" + SYNC_MARKER_FILENAME; }

void DriveSync::saveToken() {
    QJsonObject obj;
    obj.insert("token", accessToken_);
    obj.insert("refresh_token", refreshToken_);
    obj.insert("token_uri", tokenUri_);
    obj.insert("client_id", clientId_);
    obj.insert("client_secret", clientSecret_);
    QJsonArray scopes;
    for (const QString &s : DRIVE_SCOPES) scopes.append(s);
    obj.insert("scopes", scopes);
    obj.insert("universe_domain", "googleapis.com");
    obj.insert("account", "");
    if (!expiry_.isEmpty()) obj.insert("expiry", expiry_);
    obj.insert("type", "authorized_user");
    QDir().mkpath(storage->root);
    QFile f(tokenPath());
    if (f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        f.write(QJsonDocument(obj).toJson(QJsonDocument::Indented));
        f.close();
    }
}

void DriveSync::refreshAccessToken() {
    if (refreshToken_.isEmpty()) throw DriveAuthError("The saved Google Drive token has expired.");
    QString tokenUri = tokenUri_.isEmpty() ? QStringLiteral("https://oauth2.googleapis.com/token") : tokenUri_;
    QUrlQuery form;
    form.addQueryItem("client_id", clientId_);
    form.addQueryItem("client_secret", clientSecret_);
    form.addQueryItem("refresh_token", refreshToken_);
    form.addQueryItem("grant_type", "refresh_token");
    QByteArray body = form.toString(QUrl::FullyEncoded).toUtf8();
    HttpResult res = httpRequest("POST", tokenUri,
                                 {{"Content-Type", "application/x-www-form-urlencoded"}}, body);
    if (!res.ok()) {
        throw DriveAuthError(QStringLiteral("Could not refresh the saved token: %1")
                                 .arg(driveErrorText(res.body, res.error.isEmpty() ? QString::number(res.status) : res.error)));
    }
    QJsonParseError err;
    QJsonDocument doc = QJsonDocument::fromJson(res.body, &err);
    if (err.error != QJsonParseError::NoError || !doc.isObject()) {
        throw DriveAuthError("Could not refresh the saved token: invalid response");
    }
    QJsonObject o = doc.object();
    QString tok = o.value("access_token").toString();
    if (tok.isEmpty()) throw DriveAuthError("Could not refresh the saved token: no access token");
    accessToken_ = tok;
    if (o.contains("refresh_token") && !o.value("refresh_token").toString().isEmpty()) {
        refreshToken_ = o.value("refresh_token").toString();
    }
    int expiresIn = o.value("expires_in").toInt(3600);
    expiry_ = isoFromUtc(QDateTime::currentDateTimeUtc().addSecs(expiresIn));
    saveToken();
}

void DriveSync::ensureAccessToken() {
    if (!serviceReady_) throw DriveSyncError("Not connected to Google Drive yet");
    if (accessToken_.isEmpty()) {
        if (!refreshToken_.isEmpty()) refreshAccessToken();
        else throw DriveAuthError("Not signed in to Google Drive");
        return;
    }
    if (!expiry_.isEmpty()) {
        QDateTime exp = parseExpiry(expiry_);
        if (exp.isValid() && exp <= QDateTime::currentDateTimeUtc().addSecs(30) && !refreshToken_.isEmpty()) {
            refreshAccessToken();
        }
    }
}

bool DriveSync::loadCredentials() {
    QString path = tokenPath();
    if (!QFileInfo(path).isFile()) return false;
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly)) {
        throw DriveAuthError(QStringLiteral("Could not read the saved token: %1").arg(f.errorString()));
    }
    QByteArray raw = f.readAll();
    f.close();
    QJsonParseError err;
    QJsonDocument doc = QJsonDocument::fromJson(raw, &err);
    if (err.error != QJsonParseError::NoError || !doc.isObject()) {
        throw DriveAuthError(QStringLiteral("Could not read the saved token: %1")
                                 .arg(err.error != QJsonParseError::NoError ? err.errorString() : QStringLiteral("not a JSON object")));
    }
    QJsonObject o = doc.object();
    QString refresh = o.value("refresh_token").toString();
    QString clientId = o.value("client_id").toString();
    QString clientSecret = o.value("client_secret").toString();
    if (refresh.isEmpty()) {
        throw DriveAuthError("Could not read the saved token: missing refresh_token");
    }
    accessToken_ = o.value("token").toString();
    refreshToken_ = refresh;
    tokenUri_ = o.value("token_uri").toString(QStringLiteral("https://oauth2.googleapis.com/token"));
    clientId_ = clientId;
    clientSecret_ = clientSecret;
    expiry_ = o.value("expiry").toString();
    if (!expiry_.isEmpty()) {
        QDateTime exp = parseExpiry(expiry_);
        if (exp.isValid() && exp <= QDateTime::currentDateTimeUtc()) {
            refreshAccessToken();
        }
    }
    return true;
}

bool DriveSync::isAuthenticated() {
    try {
        return loadCredentials();
    } catch (...) {
        return false;
    }
}

void DriveSync::connect() {
    QString clientId, clientSecret, authUri, tokenUri;
    QStringList redirectUris;
    QString envId = qEnvironmentVariable("GOOGLE_CLIENT_ID");
    QString envSecret = qEnvironmentVariable("GOOGLE_CLIENT_SECRET");
    if (!envId.isEmpty() && !envSecret.isEmpty()) {
        clientId = envId;
        clientSecret = envSecret;
        authUri = "https://accounts.google.com/o/oauth2/auth";
        tokenUri = "https://oauth2.googleapis.com/token";
        redirectUris = {"http://localhost"};
    } else {
        QString path = findClientSecrets();
        if (path.isEmpty()) {
            throw DriveAuthError(QStringLiteral(
                "No Google API credentials found.\n\n"
                "Create an OAuth 2.0 client ID (Desktop app) in the Google Cloud "
                "Console, download the JSON and save it as client_secrets.json "
                "in this folder.\n"
                "Or set the GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET "
                "environment variables.\n\n"
                "Credentials page: %1").arg(CREDENTIALS_URL).toStdString());
        }
        QFile f(path);
        if (!f.open(QIODevice::ReadOnly)) {
            throw DriveAuthError(QStringLiteral("client_secrets.json is not valid: %1").arg(f.errorString()).toStdString());
        }
        QJsonParseError err;
        QJsonDocument doc = QJsonDocument::fromJson(f.readAll(), &err);
        f.close();
        if (err.error != QJsonParseError::NoError || !doc.isObject()) {
            throw DriveAuthError(QStringLiteral("client_secrets.json is not valid: %1")
                                     .arg(err.error != QJsonParseError::NoError ? err.errorString() : QStringLiteral("not a JSON object")).toStdString());
        }
        QJsonObject root = doc.object();
        QJsonObject cfg;
        bool found = false;
        for (const QString &key : {"installed", "web"}) {
            if (root.contains(key) && root.value(key).isObject()) {
                cfg = root.value(key).toObject();
                found = true;
                break;
            }
        }
        if (!found) {
            throw DriveAuthError("client_secrets.json must be a Desktop app (installed) credential");
        }
        clientId = cfg.value("client_id").toString();
        clientSecret = cfg.value("client_secret").toString();
        authUri = cfg.value("auth_uri").toString(QStringLiteral("https://accounts.google.com/o/oauth2/auth"));
        tokenUri = cfg.value("token_uri").toString(QStringLiteral("https://oauth2.googleapis.com/token"));
        for (const QJsonValue &v : cfg.value("redirect_uris").toArray()) redirectUris << v.toString();
        if (redirectUris.isEmpty()) redirectUris << "http://localhost";
    }
    clientId_ = clientId;
    clientSecret_ = clientSecret;
    tokenUri_ = tokenUri;
    if (authUri.isEmpty()) authUri = "https://accounts.google.com/o/oauth2/auth";

    QTcpServer server;
    if (!server.listen(QHostAddress::LocalHost, 0)) {
        throw DriveAuthError(QStringLiteral("Could not start the local sign-in listener: %1").arg(server.errorString()).toStdString());
    }
    QString redirectUri = QStringLiteral("http://localhost:%1/").arg(server.serverPort());
    QByteArray verifierBytes = randomBytes(64);
    QString codeVerifier = QString::fromLatin1(verifierBytes.toBase64(QByteArray::Base64UrlEncoding | QByteArray::OmitTrailingEquals));
    QString codeChallenge = QString::fromLatin1(digestBytes("SHA256", codeVerifier.toLatin1()).toBase64(QByteArray::Base64UrlEncoding | QByteArray::OmitTrailingEquals));

    QUrl authUrl(authUri);
    QUrlQuery q;
    q.addQueryItem("response_type", "code");
    q.addQueryItem("client_id", clientId_);
    q.addQueryItem("redirect_uri", redirectUri);
    q.addQueryItem("scope", DRIVE_SCOPES.join(" "));
    q.addQueryItem("code_challenge", codeChallenge);
    q.addQueryItem("code_challenge_method", "S256");
    q.addQueryItem("access_type", "offline");
    q.addQueryItem("include_granted_scopes", "true");
    q.addQueryItem("prompt", "consent");
    authUrl.setQuery(q);

    QString code, authError, authErrorDesc;
    QEventLoop loop;
    QByteArray buffer;
    QObject::connect(&server, &QTcpServer::newConnection, &loop, [&]() {
        while (server.hasPendingConnections()) {
            QTcpSocket *sock = server.nextPendingConnection();
            QObject::connect(sock, &QTcpSocket::readyRead, sock, [&, sock]() {
                buffer.append(sock->readAll());
                if (!buffer.contains("\r\n\r\n")) return;
                QByteArray firstLine = buffer.split('\n').value(0).trimmed();
                // GET /?code=... HTTP/1.1
                QList<QByteArray> parts = firstLine.split(' ');
                QString target = parts.size() >= 2 ? QString::fromUtf8(parts[1]) : QStringLiteral("/");
                QUrl u(QStringLiteral("http://localhost") + target);
                QUrlQuery uq(u);
                bool done = false;
                if (uq.hasQueryItem("code")) {
                    code = uq.queryItemValue("code", QUrl::FullyDecoded);
                    done = true;
                } else if (uq.hasQueryItem("error")) {
                    authError = uq.queryItemValue("error", QUrl::FullyDecoded);
                    authErrorDesc = uq.queryItemValue("error_description", QUrl::FullyDecoded);
                    done = true;
                }
                QByteArray htmlBody;
                QByteArray statusLine;
                if (done) {
                    statusLine = "HTTP/1.1 200 OK\r\n";
                    htmlBody = code.isEmpty()
                        ? "<html><body><h1>Sign-in failed</h1><p>You may close this window.</p></body></html>"
                        : "<html><body><h1>MyDiary</h1><p>The authentication flow has completed. You may close this window.</p></body></html>";
                } else {
                    statusLine = "HTTP/1.1 404 Not Found\r\n";
                    htmlBody = "<html><body>Not found</body></html>";
                }
                QByteArray response = statusLine + "Content-Type: text/html; charset=utf-8\r\nConnection: close\r\nContent-Length: "
                    + QByteArray::number(htmlBody.size()) + "\r\n\r\n" + htmlBody;
                sock->write(response);
                sock->flush();
                sock->disconnectFromHost();
                if (done) {
                    buffer.clear();
                    loop.quit();
                }
            });
            QObject::connect(sock, &QTcpSocket::disconnected, sock, &QObject::deleteLater);
        }
    });
    QTimer timeout;
    timeout.setSingleShot(true);
    QObject::connect(&timeout, &QTimer::timeout, &loop, &QEventLoop::quit);
    timeout.start(300000);
    QDesktopServices::openUrl(authUrl);
    loop.exec();
    timeout.stop();
    server.close();
    if (code.isEmpty()) {
        if (!authError.isEmpty()) {
            QString msg = authError;
            if (!authErrorDesc.isEmpty()) msg += ": " + authErrorDesc;
            throw DriveAuthError(QStringLiteral("Authentication failed: %1").arg(msg).toStdString());
        }
        throw DriveAuthError("Authentication was cancelled or timed out.");
    }
    QUrlQuery form;
    form.addQueryItem("code", code);
    form.addQueryItem("client_id", clientId_);
    form.addQueryItem("client_secret", clientSecret_);
    form.addQueryItem("redirect_uri", redirectUri);
    form.addQueryItem("grant_type", "authorization_code");
    form.addQueryItem("code_verifier", codeVerifier);
    QByteArray body = form.toString(QUrl::FullyEncoded).toUtf8();
    HttpResult res = httpRequest("POST", tokenUri_,
                                 {{"Content-Type", "application/x-www-form-urlencoded"}}, body);
    if (!res.ok()) {
        throw DriveAuthError(QStringLiteral("Could not exchange the authorization code: %1")
                                 .arg(driveErrorText(res.body, res.error.isEmpty() ? QString::number(res.status) : res.error)).toStdString());
    }
    QJsonParseError err;
    QJsonDocument doc = QJsonDocument::fromJson(res.body, &err);
    if (err.error != QJsonParseError::NoError || !doc.isObject()) {
        throw DriveAuthError("Could not exchange the authorization code: invalid response");
    }
    QJsonObject o = doc.object();
    accessToken_ = o.value("access_token").toString();
    refreshToken_ = o.value("refresh_token").toString();
    int expiresIn = o.value("expires_in").toInt(3600);
    expiry_ = isoFromUtc(QDateTime::currentDateTimeUtc().addSecs(expiresIn));
    if (accessToken_.isEmpty()) throw DriveAuthError("Could not exchange the authorization code: no access token");
    saveToken();
    serviceReady_ = true;
}

bool DriveSync::connectFromSaved() {
    if (!loadCredentials()) return false;
    serviceReady_ = true;
    return true;
}

void DriveSync::disconnect() {
    serviceReady_ = false;
    folderId_.clear();
    for (const QString &p : {tokenPath(), folderStateFile(), markerPath()}) {
        if (QFileInfo(p).isFile()) QFile::remove(p);
    }
}

bool DriveSync::folderExists(const QString &fid) {
    if (fid.isEmpty()) return false;
    ensureAccessToken();
    QString url = QStringLiteral("https://www.googleapis.com/drive/v3/files/%1?fields=id&supportsAllDrives=true").arg(QString::fromLatin1(QUrl::toPercentEncoding(fid)));
    HttpResult res = httpRequest("GET", url, {{"Authorization", "Bearer " + accessToken_}});
    return res.ok();
}

QString DriveSync::findOrCreateFolder() {
    ensureAccessToken();
    QUrl url(QStringLiteral("https://www.googleapis.com/drive/v3/files"));
    QUrlQuery q;
    q.addQueryItem("q", QStringLiteral("mimeType='%1' and name='%2' and trashed=false").arg(FOLDER_MIME, DRIVE_FOLDER_NAME));
    q.addQueryItem("spaces", "drive");
    q.addQueryItem("fields", "files(id,name)");
    q.addQueryItem("includeItemsFromAllDrives", "true");
    q.addQueryItem("supportsAllDrives", "true");
    q.addQueryItem("corpora", "user");
    url.setQuery(q);
    HttpResult res = httpRequest("GET", url.toString(), {{"Authorization", "Bearer " + accessToken_}});
    if (!res.ok()) throw DriveSyncError(driveErrorText(res.body, res.error.isEmpty() ? QString::number(res.status) : res.error).toStdString());
    QJsonDocument doc = QJsonDocument::fromJson(res.body);
    QJsonArray files = doc.object().value("files").toArray();
    if (!files.isEmpty() && files.first().isObject()) {
        QString id = files.first().toObject().value("id").toString();
        if (!id.isEmpty()) return id;
    }
    QJsonObject bodyObj;
    bodyObj.insert("name", DRIVE_FOLDER_NAME);
    bodyObj.insert("mimeType", FOLDER_MIME);
    QUrl createUrl(QStringLiteral("https://www.googleapis.com/drive/v3/files"));
    QUrlQuery cq;
    cq.addQueryItem("fields", "id");
    cq.addQueryItem("supportsAllDrives", "true");
    createUrl.setQuery(cq);
    HttpResult cres = httpRequest("POST", createUrl.toString(),
                                  {{"Authorization", "Bearer " + accessToken_}, {"Content-Type", "application/json"}},
                                  QJsonDocument(bodyObj).toJson(QJsonDocument::Compact));
    if (!cres.ok()) throw DriveSyncError(driveErrorText(cres.body, cres.error.isEmpty() ? QString::number(cres.status) : cres.error).toStdString());
    QString id = QJsonDocument::fromJson(cres.body).object().value("id").toString();
    if (id.isEmpty()) throw DriveSyncError("Could not create the MyDiary folder on Google Drive");
    return id;
}

QString DriveSync::remoteFolderId() {
    if (!folderId_.isEmpty()) return folderId_;
    QString state = folderStateFile();
    if (QFileInfo(state).isFile()) {
        QFile f(state);
        if (f.open(QIODevice::ReadOnly)) {
            QJsonParseError err;
            QJsonDocument doc = QJsonDocument::fromJson(f.readAll(), &err);
            f.close();
            if (err.error == QJsonParseError::NoError && doc.isObject()) {
                QString fid = doc.object().value("folder_id").toString();
                if (!fid.isEmpty() && folderExists(fid)) {
                    folderId_ = fid;
                    return fid;
                }
            }
        }
    }
    QString fid = findOrCreateFolder();
    QJsonObject obj;
    obj.insert("folder_id", fid);
    obj.insert("name", DRIVE_FOLDER_NAME);
    QFile f(state);
    if (f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        f.write(QJsonDocument(obj).toJson(QJsonDocument::Compact));
        f.close();
    }
    folderId_ = fid;
    return fid;
}

void DriveSync::openFolderInBrowser() {
    QDesktopServices::openUrl(QUrl(QStringLiteral("https://drive.google.com/drive/folders/") + remoteFolderId()));
}

static QMap<QString, QString> metaFromJson(const QJsonObject &o) {
    QMap<QString, QString> m;
    if (o.contains("id")) m.insert("id", o.value("id").toString());
    if (o.contains("name")) m.insert("name", o.value("name").toString());
    if (o.contains("modifiedTime")) m.insert("modifiedTime", o.value("modifiedTime").toString());
    if (o.contains("size")) {
        QJsonValue s = o.value("size");
        if (s.isString()) m.insert("size", s.toString());
        else if (s.isDouble()) m.insert("size", QString::number(qint64(s.toDouble())));
    }
    return m;
}

std::optional<QMap<QString, QString>> DriveSync::remoteDbMeta(const QString &fid) {
    ensureAccessToken();
    QString safe = fid;
    safe.replace("\\", "\\\\");
    safe.replace("'", "\\'");
    QString pageToken;
    std::optional<QMap<QString, QString>> found;
    double foundTime = 0;
    while (true) {
        QUrl url(QStringLiteral("https://www.googleapis.com/drive/v3/files"));
        QUrlQuery q;
        q.addQueryItem("q", QStringLiteral("'%1' in parents and trashed=false and name='%2'").arg(safe, DB_FILENAME));
        q.addQueryItem("spaces", "drive");
        q.addQueryItem("fields", "nextPageToken,files(id,name,modifiedTime,size)");
        q.addQueryItem("includeItemsFromAllDrives", "true");
        q.addQueryItem("supportsAllDrives", "true");
        q.addQueryItem("corpora", "user");
        if (!pageToken.isEmpty()) q.addQueryItem("pageToken", pageToken);
        url.setQuery(q);
        HttpResult res = httpRequest("GET", url.toString(), {{"Authorization", "Bearer " + accessToken_}});
        if (!res.ok()) throw DriveSyncError(driveErrorText(res.body, res.error.isEmpty() ? QString::number(res.status) : res.error).toStdString());
        QJsonParseError err;
        QJsonDocument doc = QJsonDocument::fromJson(res.body, &err);
        if (err.error != QJsonParseError::NoError || !doc.isObject()) throw DriveSyncError("Google Drive returned an invalid response");
        QJsonObject o = doc.object();
        for (const QJsonValue &v : o.value("files").toArray()) {
            if (!v.isObject()) continue;
            QJsonObject meta = v.toObject();
            if (meta.value("name").toString() != DB_FILENAME) continue;
            double t = parseDriveTime(meta.value("modifiedTime").toString());
            if (!found.has_value() || t >= foundTime) {
                found = metaFromJson(meta);
                foundTime = t;
            }
        }
        pageToken = o.value("nextPageToken").toString();
        if (pageToken.isEmpty()) break;
    }
    return found;
}

void DriveSync::downloadDb(const QString &fileId, const QString &target) {
    ensureAccessToken();
    QString url = QStringLiteral("https://www.googleapis.com/drive/v3/files/%1?alt=media&supportsAllDrives=true")
                      .arg(QString::fromLatin1(QUrl::toPercentEncoding(fileId)));
    HttpResult res = httpRequest("GET", url, {{"Authorization", "Bearer " + accessToken_}}, QByteArray(), 300000);
    if (!res.ok()) throw DriveSyncError(driveErrorText(res.body, res.error.isEmpty() ? QString::number(res.status) : res.error).toStdString());
    if (res.body.size() > MAX_REMOTE_DB_BYTES) {
        throw DriveSyncError("The cloud database exceeds the maximum allowed size.");
    }
    QFile f(target);
    if (!f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        throw DriveSyncError(QStringLiteral("Could not write the downloaded file: %1").arg(f.errorString()).toStdString());
    }
    if (f.write(res.body) != res.body.size()) {
        throw DriveSyncError(QStringLiteral("Could not write the downloaded file: %1").arg(f.errorString()).toStdString());
    }
    f.close();
}

QMap<QString, QString> DriveSync::uploadDb(const QString &name, const QString &source, const QString &parent) {
    ensureAccessToken();
    QFile f(source);
    if (!f.open(QIODevice::ReadOnly)) throw DriveSyncError(QStringLiteral("Could not read the database: %1").arg(f.errorString()).toStdString());
    QByteArray data = f.readAll();
    f.close();
    QJsonObject bodyObj;
    bodyObj.insert("name", name);
    QJsonArray parents;
    parents.append(parent);
    bodyObj.insert("parents", parents);
    QUrl initUrl(QStringLiteral("https://www.googleapis.com/upload/drive/v3/files"));
    QUrlQuery q;
    q.addQueryItem("uploadType", "resumable");
    q.addQueryItem("fields", "id,name,modifiedTime,size");
    q.addQueryItem("supportsAllDrives", "true");
    initUrl.setQuery(q);
    HttpResult init = httpRequest("POST", initUrl.toString(),
                                  {{"Authorization", "Bearer " + accessToken_},
                                   {"Content-Type", "application/json; charset=UTF-8"},
                                   {"X-Upload-Content-Type", DB_MIME},
                                   {"X-Upload-Content-Length", QString::number(data.size())}},
                                  QJsonDocument(bodyObj).toJson(QJsonDocument::Compact));
    if (!init.ok()) throw DriveSyncError(driveErrorText(init.body, init.error.isEmpty() ? QString::number(init.status) : init.error).toStdString());
    QString location = init.header("location");
    if (location.isEmpty()) throw DriveSyncError("Google Drive did not return an upload location");
    HttpResult put = httpRequest("PUT", location,
                                 {{"Authorization", "Bearer " + accessToken_}, {"Content-Type", DB_MIME}},
                                 data, 300000);
    if (!put.ok()) throw DriveSyncError(driveErrorText(put.body, put.error.isEmpty() ? QString::number(put.status) : put.error).toStdString());
    return metaFromJson(QJsonDocument::fromJson(put.body).object());
}

QMap<QString, QString> DriveSync::replaceDb(const QString &fileId, const QString &source) {
    ensureAccessToken();
    QFile f(source);
    if (!f.open(QIODevice::ReadOnly)) throw DriveSyncError(QStringLiteral("Could not read the database: %1").arg(f.errorString()).toStdString());
    QByteArray data = f.readAll();
    f.close();
    QUrl initUrl(QStringLiteral("https://www.googleapis.com/upload/drive/v3/files/%1")
                     .arg(QString::fromLatin1(QUrl::toPercentEncoding(fileId))));
    QUrlQuery q;
    q.addQueryItem("uploadType", "resumable");
    q.addQueryItem("fields", "id,name,modifiedTime,size");
    q.addQueryItem("supportsAllDrives", "true");
    initUrl.setQuery(q);
    HttpResult init = httpRequest("PATCH", initUrl.toString(),
                                  {{"Authorization", "Bearer " + accessToken_},
                                   {"Content-Type", "application/json; charset=UTF-8"},
                                   {"X-Upload-Content-Type", DB_MIME},
                                   {"X-Upload-Content-Length", QString::number(data.size())}},
                                  QByteArray("{}"));
    if (!init.ok()) throw DriveSyncError(driveErrorText(init.body, init.error.isEmpty() ? QString::number(init.status) : init.error).toStdString());
    QString location = init.header("location");
    if (location.isEmpty()) throw DriveSyncError("Google Drive did not return an upload location");
    HttpResult put = httpRequest("PUT", location,
                                 {{"Authorization", "Bearer " + accessToken_}, {"Content-Type", DB_MIME}},
                                 data, 300000);
    if (!put.ok()) throw DriveSyncError(driveErrorText(put.body, put.error.isEmpty() ? QString::number(put.status) : put.error).toStdString());
    return metaFromJson(QJsonDocument::fromJson(put.body).object());
}

QString DriveSync::loadMarker() {
    QString path = markerPath();
    if (!QFileInfo(path).isFile()) return QString();
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly)) return QString();
    QByteArray raw = f.readAll();
    f.close();
    return QString::fromUtf8(raw);
}

void DriveSync::recordTransfer(const QString &direction, const QMap<QString, QString> &meta) {
    QJsonObject state;
    QString prev = loadMarker();
    if (!prev.isEmpty()) {
        QJsonDocument pd = QJsonDocument::fromJson(prev.toUtf8());
        if (pd.isObject()) state = pd.object();
    }
    state.insert("remote_file_id", meta.value("id"));
    state.insert("remote_size", meta.value("size"));
    state.insert("remote_modified", parseDriveTime(meta.value("modifiedTime")));
    state.insert("last_" + direction, nowIso());
    QFile f(markerPath());
    if (f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        f.write(QJsonDocument(state).toJson(QJsonDocument::Indented));
        f.close();
    }
}

SyncReport DriveSync::upload(std::function<void(const QString &)> progress) {
    SyncReport report;
    report.direction = "Upload";
    storage->ensure();
    auto step = [&](const QString &m) { if (progress) progress(m); };
    step("Reading the local database...");
    QString fid = remoteFolderId();
    QTemporaryDir tmp(QDir::tempPath() + "/mydiary-sync-XXXXXX");
    if (!tmp.isValid()) throw DriveSyncError("Could not create a temporary folder for the upload");
    QString snapshotPath = tmp.path() + "/" + DB_FILENAME;
    storage->snapshot(snapshotPath);
    step("Checking the cloud folder...");
    auto remote = remoteDbMeta(fid);
    step(QStringLiteral("Uploading %1...").arg(DB_FILENAME));
    QMap<QString, QString> meta;
    if (!remote.has_value()) {
        meta = uploadDb(DB_FILENAME, snapshotPath, fid);
        report.notes.append(QStringLiteral("%1 created in the cloud folder.").arg(DB_FILENAME));
    } else {
        meta = replaceDb(remote->value("id"), snapshotPath);
        report.notes.append("The cloud copy was replaced.");
    }
    report.uploaded.append(DB_FILENAME);
    recordTransfer("upload", meta);
    step("Upload complete");
    return report;
}

SyncReport DriveSync::download(std::function<void(const QString &)> progress) {
    SyncReport report;
    report.direction = "Download";
    storage->ensure();
    auto step = [&](const QString &m) { if (progress) progress(m); };
    QString fid = remoteFolderId();
    step("Checking the cloud folder...");
    auto remote = remoteDbMeta(fid);
    if (!remote.has_value()) {
        throw DriveSyncError(QStringLiteral(
            "There is no %1 in the \"%2\" folder yet, so there is nothing to download. "
            "Use Upload to put this device's database there first.").arg(DB_FILENAME, DRIVE_FOLDER_NAME).toStdString());
    }
    QString sizeStr = remote->value("size");
    if (!sizeStr.isEmpty()) {
        bool ok = false;
        qint64 sz = sizeStr.toLongLong(&ok);
        if (ok && sz > MAX_REMOTE_DB_BYTES) {
            throw DriveSyncError("The cloud database exceeds the maximum allowed size.");
        }
    }
    QTemporaryDir tmp(QDir::tempPath() + "/mydiary-sync-XXXXXX");
    if (!tmp.isValid()) throw DriveSyncError("Could not create a temporary folder for the download");
    step(QStringLiteral("Downloading %1...").arg(DB_FILENAME));
    QString incoming = tmp.path() + "/incoming.db";
    try {
        downloadDb(remote->value("id"), incoming);
        validateDatabaseFile(incoming);
    } catch (const std::exception &exc) {
        throw DriveSyncError(QStringLiteral("The cloud copy of %1 was rejected, and the database on this device was left alone: %2")
                                 .arg(DB_FILENAME, QString::fromUtf8(exc.what())).toStdString());
    }
    storage->replaceDatabase(incoming);
    report.downloaded.append(DB_FILENAME);
    report.notes.append(QStringLiteral("The diary on this device is now the cloud copy of %1.").arg(DB_FILENAME));
    recordTransfer("download", *remote);
    step("Download complete");
    return report;
}

std::optional<QMap<QString, QString>> DriveSync::remoteDbStatus() {
    try {
        return remoteDbMeta(remoteFolderId());
    } catch (...) {
        return std::nullopt;
    }
}

QMap<QString, QString> DriveSync::lastTransfer() {
    QMap<QString, QString> out;
    QString raw = loadMarker();
    if (raw.isEmpty()) return out;
    QJsonDocument doc = QJsonDocument::fromJson(raw.toUtf8());
    if (!doc.isObject()) return out;
    QJsonObject o = doc.object();
    for (auto it = o.begin(); it != o.end(); ++it) {
        if (it.value().isString()) out.insert(it.key(), it.value().toString());
        else if (it.value().isDouble()) out.insert(it.key(), QString::number(it.value().toDouble()));
        else if (it.value().isBool()) out.insert(it.key(), it.value().toBool() ? "true" : "false");
    }
    return out;
}

// --------------------------------------------------------------------------
// word import
// --------------------------------------------------------------------------

static quint16 rd16(const QByteArray &b, int off) {
    if (off < 0 || off + 2 > b.size()) return 0;
    const unsigned char *p = reinterpret_cast<const unsigned char *>(b.constData() + off);
    return quint16(p[0]) | (quint16(p[1]) << 8);
}
static quint32 rd32(const QByteArray &b, int off) {
    if (off < 0 || off + 4 > b.size()) return 0;
    const unsigned char *p = reinterpret_cast<const unsigned char *>(b.constData() + off);
    return quint32(p[0]) | (quint32(p[1]) << 8) | (quint32(p[2]) << 16) | (quint32(p[3]) << 24);
}
static quint64 rd64(const QByteArray &b, int off) {
    if (off < 0 || off + 8 > b.size()) return 0;
    quint64 lo = rd32(b, off), hi = rd32(b, off + 4);
    return lo | (hi << 32);
}
static void ap16(QByteArray &b, quint16 v) { b.append(char(v & 0xff)); b.append(char((v >> 8) & 0xff)); }
static void ap32(QByteArray &b, quint32 v) {
    b.append(char(v & 0xff)); b.append(char((v >> 8) & 0xff));
    b.append(char((v >> 16) & 0xff)); b.append(char((v >> 24) & 0xff));
}

struct ZipEntry {
    QString name;
    quint16 method = 0;
    quint32 compSize = 0;
    quint32 uncompSize = 0;
    quint32 localOffset = 0;
};

static bool readZipDirectory(const QByteArray &data, QMap<QString, ZipEntry> &entries) {
    entries.clear();
    int n = data.size();
    if (n < 22) return false;
    int searchStart = qMax(0, n - 65557);
    int eocd = -1;
    for (int i = n - 22; i >= searchStart; --i) {
        if (static_cast<unsigned char>(data[i]) == 0x50 && static_cast<unsigned char>(data[i + 1]) == 0x4b &&
            static_cast<unsigned char>(data[i + 2]) == 0x05 && static_cast<unsigned char>(data[i + 3]) == 0x06) {
            int commentLen = rd16(data, i + 20);
            if (i + 22 + commentLen <= n) { eocd = i; break; }
        }
    }
    if (eocd < 0) return false;
    quint32 total = rd16(data, eocd + 10);
    quint32 cdSize = rd32(data, eocd + 12);
    quint32 cdOffset = rd32(data, eocd + 16);
    if (qint64(cdOffset) + cdSize > n || cdOffset > quint32(n)) return false;
    int pos = int(cdOffset);
    for (quint32 i = 0; i < total; ++i) {
        if (pos + 46 > n) return false;
        if (rd32(data, pos) != 0x02014b50u) return false;
        ZipEntry e;
        e.method = rd16(data, pos + 10);
        e.compSize = rd32(data, pos + 20);
        e.uncompSize = rd32(data, pos + 24);
        int fnLen = rd16(data, pos + 28);
        int exLen = rd16(data, pos + 30);
        int cmLen = rd16(data, pos + 32);
        e.localOffset = rd32(data, pos + 42);
        if (pos + 46 + fnLen + exLen + cmLen > n) return false;
        QByteArray nameBytes = data.mid(pos + 46, fnLen);
        e.name = QString::fromUtf8(nameBytes);
        entries.insert(e.name, e);
        pos += 46 + fnLen + exLen + cmLen;
    }
    return true;
}

static bool zipExtract(const QByteArray &data, const ZipEntry &e, QByteArray &out) {
    int off = int(e.localOffset);
    if (off < 0 || off + 30 > data.size()) return false;
    if (rd32(data, off) != 0x04034b50u) return false;
    int fnLen = rd16(data, off + 26);
    int exLen = rd16(data, off + 28);
    int dataStart = off + 30 + fnLen + exLen;
    if (dataStart + int(e.compSize) > data.size()) return false;
    QByteArray comp = data.mid(dataStart, int(e.compSize));
    if (e.method == 0) {
        out = comp;
        return true;
    }
    if (e.method != 8) return false;
    z_stream strm;
    memset(&strm, 0, sizeof(strm));
    if (inflateInit2(&strm, -MAX_WBITS) != Z_OK) return false;
    strm.next_in = reinterpret_cast<Bytef *>(comp.data());
    strm.avail_in = uInt(comp.size());
    out.clear();
    char buf[65536];
    int rc = Z_OK;
    while (true) {
        strm.next_out = reinterpret_cast<Bytef *>(buf);
        strm.avail_out = sizeof(buf);
        rc = inflate(&strm, Z_NO_FLUSH);
        if (rc != Z_OK && rc != Z_STREAM_END) break;
        int produced = int(sizeof(buf) - strm.avail_out);
        if (produced > 0) out.append(buf, produced);
        if (rc == Z_STREAM_END) break;
        if (strm.avail_in == 0 && produced == 0) break;
    }
    inflateEnd(&strm);
    return rc == Z_STREAM_END;
}

static bool zipReadFile(const QByteArray &zip, const QString &name, QByteArray &out) {
    QMap<QString, ZipEntry> entries;
    if (!readZipDirectory(zip, entries)) return false;
    auto it = entries.find(name);
    if (it == entries.end()) return false;
    return zipExtract(zip, it.value(), out);
}

// ---- OLE Compound File Binary reader ----

static bool isOleMagic(const QByteArray &raw) {
    static const unsigned char magic[8] = {0xD0, 0xCF, 0x11, 0xE0, 0xA1, 0xB1, 0x1A, 0xE1};
    if (raw.size() < 8) return false;
    return memcmp(raw.constData(), magic, 8) == 0;
}

struct CfbFile {
    QMap<QString, QByteArray> streams;
};

static bool readCfb(const QByteArray &raw, CfbFile &out) {
    out.streams.clear();
    if (!isOleMagic(raw) || raw.size() < 512) return false;
    int sectorShift = rd16(raw, 0x1E);
    int miniShift = rd16(raw, 0x20);
    if (sectorShift < 7 || sectorShift > 16 || miniShift < 3 || miniShift > sectorShift) return false;
    int majorVersion = rd16(raw, 0x1A);
    int sectorSize = 1 << sectorShift;
    int miniSize = 1 << miniShift;
    quint32 numFat = rd32(raw, 0x2C);
    quint32 firstDir = rd32(raw, 0x30);
    quint32 miniCutoff = rd32(raw, 0x38);
    quint32 firstMiniFat = rd32(raw, 0x3C);
    quint32 numMiniFat = rd32(raw, 0x40);
    quint32 firstDifat = rd32(raw, 0x44);
    quint32 numDifat = rd32(raw, 0x48);
    auto sectorOffset = [&](quint32 sec) -> qint64 {
        qint64 off = (qint64(sec) + 1) * sectorSize;
        if (off < 0 || off + sectorSize > raw.size()) return -1;
        return off;
    };
    auto readSector = [&](quint32 sec, QByteArray *dst) -> bool {
        qint64 off = sectorOffset(sec);
        if (off < 0) return false;
        if (dst) dst->append(raw.mid(int(off), sectorSize));
        return true;
    };
    // collect FAT sector ids from DIFAT
    QVector<quint32> fatSectors;
    for (int i = 0; i < 109 && fatSectors.size() < int(numFat); ++i) {
        quint32 v = rd32(raw, 0x4C + i * 4);
        if (v < 0xFFFFFFFCu) fatSectors.append(v);
    }
    quint32 difatSec = firstDifat;
    int difatGuard = 0;
    while (fatSectors.size() < int(numFat) && difatSec < 0xFFFFFFFCu) {
        if (++difatGuard > 100000) return false;
        qint64 off = sectorOffset(difatSec);
        if (off < 0) return false;
        int per = sectorSize / 4;
        for (int i = 0; i < per - 1 && fatSectors.size() < int(numFat); ++i) {
            quint32 v = rd32(raw, int(off) + i * 4);
            if (v < 0xFFFFFFFCu) fatSectors.append(v);
        }
        difatSec = rd32(raw, int(off) + (per - 1) * 4);
        Q_UNUSED(numDifat);
    }
    QVector<quint32> fat;
    for (quint32 fs : fatSectors) {
        qint64 off = sectorOffset(fs);
        if (off < 0) return false;
        int per = sectorSize / 4;
        for (int i = 0; i < per; ++i) fat.append(rd32(raw, int(off) + i * 4));
    }
    auto readChain = [&](quint32 start, QByteArray &dst) -> bool {
        dst.clear();
        quint32 sec = start;
        int guard = 0;
        QSet<quint32> seen;
        while (sec < 0xFFFFFFFAu) {
            if (++guard > 1000000 || seen.contains(sec)) return false;
            seen.insert(sec);
            qint64 off = sectorOffset(sec);
            if (off < 0) return false;
            dst.append(raw.mid(int(off), sectorSize));
            if (sec >= quint32(fat.size())) return false;
            sec = fat[int(sec)];
        }
        return sec == 0xFFFFFFFEu || sec == 0xFFFFFFFFu || sec >= 0xFFFFFFFAu;
    };
    QByteArray dirStream;
    if (!readChain(firstDir, dirStream)) return false;
    struct DirEntry {
        QString name;
        int type = 0;
        quint32 start = 0;
        quint64 size = 0;
    };
    QVector<DirEntry> dirs;
    for (int off = 0; off + 128 <= dirStream.size(); off += 128) {
        int nameLen = rd16(dirStream, off + 64);
        int type = static_cast<unsigned char>(dirStream[off + 66]);
        if (type == 0) continue;
        QString name;
        if (nameLen >= 2) {
            int chars = (nameLen - 2) / 2;
            name.reserve(chars);
            for (int i = 0; i < chars; ++i) {
                ushort u = rd16(dirStream, off + i * 2);
                name.append(QChar(u));
            }
        }
        DirEntry de;
        de.name = name;
        de.type = type;
        de.start = rd32(dirStream, off + 116);
        de.size = (majorVersion == 3) ? quint64(rd32(dirStream, off + 120)) : rd64(dirStream, off + 120);
        dirs.append(de);
    }
    if (dirs.isEmpty()) return false;
    // root entry is the first directory entry
    const DirEntry *root = nullptr;
    for (const auto &d : dirs) if (d.type == 5) { root = &d; break; }
    if (!root) return false;
    QByteArray miniStream;
    if (!readChain(root->start, miniStream)) {
        // empty root chain (start ENDOFCHAIN) is acceptable
        miniStream.clear();
    }
    if (quint64(miniStream.size()) > root->size) miniStream.truncate(int(root->size));
    QVector<quint32> miniFat;
    if (numMiniFat > 0 && firstMiniFat < 0xFFFFFFFCu) {
        QByteArray mf;
        if (!readChain(firstMiniFat, mf)) return false;
        int per = sectorSize / 4;
        for (int i = 0; i + 4 <= mf.size(); i += 4) miniFat.append(rd32(mf, i));
        Q_UNUSED(per);
    }
    for (const auto &d : dirs) {
        if (d.type != 2) continue;
        QByteArray content;
        if (d.size == 0) {
            content.clear();
        } else if (d.size < miniCutoff) {
            quint32 sec = d.start;
            int guard = 0;
            QSet<quint32> seen;
            while (sec < 0xFFFFFFFAu && content.size() < int(d.size)) {
                if (++guard > 1000000 || seen.contains(sec)) return false;
                seen.insert(sec);
                qint64 off = qint64(sec) * miniSize;
                if (off < 0 || off + miniSize > miniStream.size()) return false;
                content.append(miniStream.mid(int(off), miniSize));
                if (sec >= quint32(miniFat.size())) break;
                sec = miniFat[int(sec)];
            }
        } else {
            if (!readChain(d.start, content)) return false;
        }
        if (quint64(content.size()) > d.size) content.truncate(int(d.size));
        out.streams.insert(d.name, content);
    }
    return true;
}

// ---- Office Agile decryption ----

static void collectByLocalName(const QDomElement &el, const QString &name, QList<QDomElement> &out) {
    if (el.localName() == name || el.tagName() == name) out.append(el);
    for (QDomNode n = el.firstChild(); !n.isNull(); n = n.nextSibling()) {
        if (n.isElement()) collectByLocalName(n.toElement(), name, out);
    }
}

static QString attrLocal(const QDomElement &el, const QString &name) {
    QDomNamedNodeMap attrs = el.attributes();
    for (int i = 0; i < attrs.count(); ++i) {
        QDomAttr a = attrs.item(i).toAttr();
        if (a.localName() == name || a.name() == name || a.name().endsWith(":" + name)) return a.value();
    }
    return QString();
}

static QDomElement firstChildLocal(const QDomElement &el, const QString &name) {
    for (QDomNode n = el.firstChild(); !n.isNull(); n = n.nextSibling()) {
        if (!n.isElement()) continue;
        QDomElement c = n.toElement();
        if (c.localName() == name || c.tagName() == name || c.tagName().endsWith(":" + name)) return c;
    }
    return QDomElement();
}

static QVector<QDomElement> childElementsLocal(const QDomElement &el, const QString &name) {
    QVector<QDomElement> out;
    for (QDomNode n = el.firstChild(); !n.isNull(); n = n.nextSibling()) {
        if (!n.isElement()) continue;
        QDomElement c = n.toElement();
        if (c.localName() == name || c.tagName() == name || c.tagName().endsWith(":" + name)) out.append(c);
    }
    return out;
}

static QByteArray hashByAlg(const QString &alg, const QByteArray &data) {
    QByteArray a = alg.toUpper().toLatin1();
    if (a != "SHA1" && a != "SHA256" && a != "SHA384" && a != "SHA512") a = "SHA1";
    return digestBytes(a, data);
}

static QByteArray iteratedPasswordHash(const QString &password, const QByteArray &salt,
                                       const QString &hashAlg, int spinCount) {
    QByteArray a = hashAlg.toUpper().toLatin1();
    if (a != "SHA1" && a != "SHA256" && a != "SHA384" && a != "SHA512") a = "SHA1";
    const EVP_MD *md = EVP_get_digestbyname(a.constData());
    if (!md) md = EVP_sha1();
    QByteArray pwdUtf16;
    for (int i = 0; i < password.size(); ++i) {
        ushort u = password.at(i).unicode();
        pwdUtf16.append(char(u & 0xff));
        pwdUtf16.append(char((u >> 8) & 0xff));
    }
    QByteArray input = salt + pwdUtf16;
    unsigned char out[EVP_MAX_MD_SIZE];
    unsigned int len = 0;
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    EVP_DigestInit_ex(ctx, md, nullptr);
    if (!input.isEmpty()) EVP_DigestUpdate(ctx, input.constData(), size_t(input.size()));
    EVP_DigestFinal_ex(ctx, out, &len);
    QByteArray h(reinterpret_cast<char *>(out), int(len));
    QByteArray iter;
    iter.resize(4 + len);
    for (int i = 0; i < spinCount; ++i) {
        iter[0] = char(i & 0xff);
        iter[1] = char((i >> 8) & 0xff);
        iter[2] = char((i >> 16) & 0xff);
        iter[3] = char((i >> 24) & 0xff);
        memcpy(iter.data() + 4, h.constData(), size_t(h.size()));
        EVP_DigestInit_ex(ctx, md, nullptr);
        EVP_DigestUpdate(ctx, iter.constData(), size_t(iter.size()));
        EVP_DigestFinal_ex(ctx, out, &len);
        h = QByteArray(reinterpret_cast<char *>(out), int(len));
    }
    EVP_MD_CTX_free(ctx);
    return h;
}

static QByteArray deriveAgileKey(const QByteArray &h, const QByteArray &blockKey,
                                 const QString &hashAlg, int keyBits) {
    QByteArray finalHash = hashByAlg(hashAlg, h + blockKey);
    return finalHash.left(keyBits / 8);
}

static const unsigned char BLK_VERIFIER_INPUT[8] = {0xFE, 0xA7, 0xD2, 0x76, 0x3B, 0x4B, 0x9E, 0x79};
static const unsigned char BLK_VERIFIER_HASH[8] = {0xD7, 0xAA, 0x0F, 0x6D, 0x30, 0x61, 0x34, 0x4E};
static const unsigned char BLK_KEY_VALUE[8] = {0x14, 0x6E, 0x0B, 0xE7, 0xAB, 0xAC, 0xD0, 0xD6};

static QByteArray agileCbcNoPad(const QByteArray &key, const QByteArray &iv, const QByteArray &data) {
    if (data.isEmpty()) return QByteArray();
    QByteArray iv16 = iv.left(16);
    while (iv16.size() < 16) iv16.append('\0');
    QByteArray padded = data;
    while (padded.size() % 16 != 0) padded.append('\0');
    return aesCbcNoPad(key, iv16, padded, false);
}

static QByteArray agileDecryptPayload(const QByteArray &secretKey, const QByteArray &keyDataSalt,
                                      const QString &hashAlg, const QByteArray &stream) {
    if (stream.size() < 8) return QByteArray();
    quint64 totalSize = rd64(stream, 0);
    if (totalSize == 0 || totalSize > 512ULL * 1024 * 1024) return QByteArray();
    QByteArray out;
    out.reserve(int(totalSize));
    quint64 remaining = totalSize;
    int pos = 8;
    int index = 0;
    while (pos < stream.size() && remaining > 0) {
        QByteArray chunk = stream.mid(pos, 4096);
        pos += chunk.size();
        if (chunk.isEmpty()) break;
        QByteArray saltBlock = keyDataSalt;
        ap32(saltBlock, quint32(index));
        QByteArray iv = hashByAlg(hashAlg, saltBlock).left(16);
        QByteArray dec = agileCbcNoPad(secretKey, iv, chunk);
        if (quint64(dec.size()) > remaining) dec.truncate(int(remaining));
        out.append(dec);
        remaining -= quint64(dec.size());
        ++index;
    }
    if (remaining != 0) return QByteArray();
    return out;
}

static QByteArray decryptAgile(const QByteArray &infoBytes, const QByteArray &package,
                               const QString &password) {
    if (infoBytes.size() < 8) throw NotAWordFileError("This file is not a Word document MyDiary can open.");
    int major = rd16(infoBytes, 0), minor = rd16(infoBytes, 2);
    if (!(major == 4 && minor == 4)) {
        // Unsupported EncryptionInfo version (or standard encryption, which is not used by Word here)
        throw WrongWordPasswordError("That password is not correct.");
    }
    QByteArray xmlBytes = infoBytes.mid(8);
    QDomDocument doc;
    if (!static_cast<bool>(doc.setContent(xmlBytes, QDomDocument::ParseOption::UseNamespaceProcessing))) {
        throw NotAWordFileError("This file is not a Word document MyDiary can open.");
    }
    QDomElement root = doc.documentElement();
    QList<QDomElement> keyDataList, keyValueList;
    collectByLocalName(root, "keyData", keyDataList);
    collectByLocalName(root, "encryptedKey", keyValueList);
    if (keyDataList.isEmpty() || keyValueList.isEmpty()) {
        throw NotAWordFileError("This file is not a Word document MyDiary can open.");
    }
    QDomElement keyData = keyDataList.first();
    QString keyDataHashAlg = attrLocal(keyData, "hashAlgorithm");
    QByteArray keyDataSalt = QByteArray::fromBase64(attrLocal(keyData, "saltValue").toLatin1());
    QString pwHashAlg = attrLocal(keyValueList.first(), "hashAlgorithm");
    int spin = attrLocal(keyValueList.first(), "spinCount").toInt();
    int keyBits = attrLocal(keyValueList.first(), "keyBits").toInt();
    if (keyBits <= 0) keyBits = 256;
    QByteArray pwSalt = QByteArray::fromBase64(attrLocal(keyValueList.first(), "saltValue").toLatin1());
    QByteArray encKeyValue = QByteArray::fromBase64(attrLocal(keyValueList.first(), "encryptedKeyValue").toLatin1());
    if (pwSalt.size() != 16 || encKeyValue.isEmpty()) {
        throw NotAWordFileError("This file is not a Word document MyDiary can open.");
    }
    QByteArray h = iteratedPasswordHash(password, pwSalt, pwHashAlg, spin);
    QByteArray key3 = deriveAgileKey(h, QByteArray(reinterpret_cast<const char *>(BLK_KEY_VALUE), 8), pwHashAlg, keyBits);
    QByteArray secretKey;
    try {
        secretKey = agileCbcNoPad(key3, pwSalt, encKeyValue);
    } catch (...) {
        throw WrongWordPasswordError("That password is not correct.");
    }
    if (secretKey.size() * 8 != keyBits) secretKey.truncate(keyBits / 8);
    if (secretKey.size() != keyBits / 8) throw WrongWordPasswordError("That password is not correct.");
    QByteArray decrypted;
    try {
        decrypted = agileDecryptPayload(secretKey, keyDataSalt, keyDataHashAlg, package);
    } catch (...) {
        throw WrongWordPasswordError("That password is not correct.");
    }
    QMap<QString, ZipEntry> entries;
    if (decrypted.isEmpty() || !readZipDirectory(decrypted, entries)) {
        throw WrongWordPasswordError("That password is not correct.");
    }
    return decrypted;
}

static QByteArray readWordFile(const QString &path) {
    QFileInfo fi(path);
    if (!fi.isFile()) throw NotAWordFileError((QStringLiteral("No such file: ") + path).toStdString());
    if (fi.size() > MAX_WORD_FILE_BYTES) {
        throw NotAWordFileError("The Word document exceeds the 50 MB size limit.");
    }
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly)) {
        throw NotAWordFileError((QStringLiteral("No such file: ") + path).toStdString());
    }
    QByteArray raw = f.readAll();
    f.close();
    return raw;
}

bool isEncryptedBytes(const QByteArray &raw) {
    if (isOleMagic(raw)) {
        CfbFile cfb;
        if (!readCfb(raw, cfb)) {
            throw NotAWordFileError("This file is not a Word document MyDiary can open.");
        }
        if (cfb.streams.contains(QStringLiteral("EncryptionInfo"))) return true;
        if (cfb.streams.contains(QStringLiteral("wordDocument")) ||
            cfb.streams.contains(QStringLiteral("Workbook")) ||
            cfb.streams.contains(QStringLiteral("PowerPoint Document"))) return false;
        throw NotAWordFileError("This file is not a Word document MyDiary can open.");
    }
    QMap<QString, ZipEntry> entries;
    if (readZipDirectory(raw, entries)) {
        auto ct = entries.find(QStringLiteral("[Content_Types].xml"));
        if (ct == entries.end()) {
            throw NotAWordFileError("This file is not a Word document MyDiary can open.");
        }
        QByteArray ctBytes;
        if (!zipExtract(raw, ct.value(), ctBytes)) {
            throw NotAWordFileError("This file is not a Word document MyDiary can open.");
        }
        QDomDocument doc;
        if (!static_cast<bool>(doc.setContent(ctBytes, QDomDocument::ParseOption::UseNamespaceProcessing))) {
            throw NotAWordFileError("This file is not a Word document MyDiary can open.");
        }
        QDomElement root = doc.documentElement();
        if (root.tagName() != QLatin1String("Types") ||
            root.namespaceURI() != QLatin1String("http://schemas.openxmlformats.org/package/2006/content-types")) {
            throw NotAWordFileError("This file is not a Word document MyDiary can open.");
        }
        return false;
    }
    throw NotAWordFileError("This file is not a Word document MyDiary can open.");
}

bool isEncryptedWordFile(const QString &path) {
    return isEncryptedBytes(readWordFile(path));
}

QByteArray decryptWordBytes(const QByteArray &raw, const QString &password) {
    if (password.isEmpty()) {
        throw WrongWordPasswordError("This document is encrypted, so a password is required.");
    }
    if (!isOleMagic(raw)) {
        // A plain document cannot be decrypted with a password.
        if (isEncryptedBytes(raw)) {
            throw WrongWordPasswordError("That password is not correct.");
        }
        throw WrongWordPasswordError("That password is not correct.");
    }
    CfbFile cfb;
    if (!readCfb(raw, cfb)) {
        throw NotAWordFileError("This file is not a Word document MyDiary can open.");
    }
    auto infoIt = cfb.streams.find(QStringLiteral("EncryptionInfo"));
    auto pkgIt = cfb.streams.find(QStringLiteral("EncryptedPackage"));
    if (infoIt == cfb.streams.end() || pkgIt == cfb.streams.end()) {
        throw NotAWordFileError("This file is not a Word document MyDiary can open.");
    }
    return decryptAgile(infoIt.value(), pkgIt.value(), password);
}

// ---- DOCX XML parsing ----

static void appendTextNodes(const QDomNode &node, QString &out) {
    for (QDomNode n = node.firstChild(); !n.isNull(); n = n.nextSibling()) {
        if (n.isText() || n.isCDATASection()) out.append(n.nodeValue());
        else if (n.isElement()) appendTextNodes(n, out);
    }
}

static void collectParagraphText(const QDomElement &el, QString &out) {
    for (QDomNode n = el.firstChild(); !n.isNull(); n = n.nextSibling()) {
        if (!n.isElement()) continue;
        QDomElement c = n.toElement();
        QString ln = c.localName().isEmpty() ? c.tagName() : c.localName();
        if (ln == QLatin1String("pPr")) continue;
        if (ln == QLatin1String("t")) {
            appendTextNodes(c, out);
        } else if (ln == QLatin1String("tab")) {
            out.append('\t');
        } else if (ln == QLatin1String("br") || ln == QLatin1String("cr")) {
            out.append('\n');
        } else if (ln == QLatin1String("noBreakHyphen")) {
            out.append('-');
        } else if (ln == QLatin1String("instrText") || ln == QLatin1String("delText")) {
            // not visible text
        } else {
            collectParagraphText(c, out);
        }
    }
}

static QString paragraphText(const QDomElement &p) {
    QString out;
    collectParagraphText(p, out);
    return out;
}

static int headingLevelForParagraph(const QDomElement &p, const QMap<QString, QString> &styleNames,
                                    const QString &defaultStyleId) {
    QDomElement pPr = firstChildLocal(p, "pPr");
    QString styleId;
    if (!pPr.isNull()) {
        QDomElement pStyle = firstChildLocal(pPr, "pStyle");
        if (!pStyle.isNull()) styleId = attrLocal(pStyle, "val");
    }
    if (styleId.isEmpty()) styleId = defaultStyleId;
    QString styleName = styleNames.value(styleId, QString());
    QRegularExpression re(QStringLiteral("^(?:heading|標題|標头|标题|見出し)?\\s*(\\d+)$"),
                          QRegularExpression::CaseInsensitiveOption);
    for (const QString &value : {styleName, styleId}) {
        QString v = value.trimmed();
        if (v.isEmpty()) continue;
        auto m = re.match(v);
        if (m.hasMatch()) return m.captured(1).toInt();
        bool allDigits = !v.isEmpty();
        for (QChar ch : v) if (!ch.isDigit()) { allDigits = false; break; }
        if (allDigits) return v.toInt();
    }
    if (!pPr.isNull()) {
        QDomElement outline = firstChildLocal(pPr, "outlineLvl");
        if (!outline.isNull()) {
            QString raw = attrLocal(outline, "val");
            bool ok = false;
            int v = raw.toInt(&ok);
            if (ok) return v + 1;
        }
    }
    return 0;
}

static QString tidyTitle(const QString &titleIn) {
    QStringList parts = titleIn.split(QRegularExpression(QStringLiteral("\\s+")), Qt::SkipEmptyParts);
    QString title = parts.join(" ");
    if (title.size() > 80) {
        title = title.left(77);
        int end = title.size();
        while (end > 0 && title.at(end - 1).isSpace()) --end;
        title = title.left(end) + "...";
    }
    return title;
}

QVector<DiaryEntry> parseDocxBytes(const QByteArray &zipBytes, const QString &name) {
    QString errName = name.isEmpty() ? QStringLiteral("the document") : name;
    auto unreadable = [&]() {
        return NotAWordFileError((errName + QStringLiteral(" could not be read as a Word document.")).toStdString());
    };
    QMap<QString, ZipEntry> entriesMap;
    if (!readZipDirectory(zipBytes, entriesMap)) throw unreadable();
    auto docIt = entriesMap.find(QStringLiteral("word/document.xml"));
    if (docIt == entriesMap.end()) throw unreadable();
    QByteArray docXml;
    if (!zipExtract(zipBytes, docIt.value(), docXml)) throw unreadable();

    QMap<QString, QString> styleNames;
    QString defaultStyleId;
    auto stylesIt = entriesMap.find(QStringLiteral("word/styles.xml"));
    if (stylesIt != entriesMap.end()) {
        QByteArray stylesXml;
        if (zipExtract(zipBytes, stylesIt.value(), stylesXml)) {
            QDomDocument sdoc;
            if (static_cast<bool>(sdoc.setContent(stylesXml, QDomDocument::ParseOption::UseNamespaceProcessing))) {
                QList<QDomElement> styles;
                collectByLocalName(sdoc.documentElement(), QStringLiteral("style"), styles);
                for (const QDomElement &s : styles) {
                    QString styleId = attrLocal(s, "styleId");
                    QString type = attrLocal(s, "type");
                    QString def = attrLocal(s, "default");
                    if (styleId.isEmpty()) continue;
                    QDomElement nameEl = firstChildLocal(s, "name");
                    QString nm = nameEl.isNull() ? QString() : attrLocal(nameEl, "val");
                    styleNames.insert(styleId, nm);
                    if ((type.isEmpty() || type == QLatin1String("paragraph")) &&
                        (def == QLatin1String("1") || def.toLower() == QLatin1String("true"))) {
                        defaultStyleId = styleId;
                    }
                }
            }
        }
    }
    QDomDocument doc;
    if (!static_cast<bool>(doc.setContent(docXml, QDomDocument::ParseOption::UseNamespaceProcessing))) throw unreadable();
    QDomElement docRoot = doc.documentElement();
    QList<QDomElement> bodies;
    collectByLocalName(docRoot, QStringLiteral("body"), bodies);
    if (bodies.isEmpty()) throw unreadable();
    QDomElement body = bodies.first();

    QRegularExpression dateRe(QStringLiteral("^([0-9]{4}-[0-9]{2}-[0-9]{2})(?:\\s+(.*))?$"));
    QVector<DiaryEntry> out;
    bool haveCurrent = false;
    DiaryEntry current;
    QStringList currentLines;

    auto finishCurrent = [&]() {
        if (!haveCurrent) return;
        current.body = currentLines.join("\n");
        out.append(current);
        haveCurrent = false;
        current = DiaryEntry();
        currentLines.clear();
    };
    auto addBody = [&](const QString &textIn) {
        if (!haveCurrent) return;
        QString t = textIn.trimmed();
        if (!t.isEmpty()) currentLines.append(t);
    };

    for (QDomNode bn = body.firstChild(); !bn.isNull(); bn = bn.nextSibling()) {
        if (!bn.isElement()) continue;
        QDomElement block = bn.toElement();
        QString tag = block.localName().isEmpty() ? block.tagName() : block.localName();
        if (tag == QLatin1String("p")) {
            QString text = paragraphText(block);
            QStringList lines = text.split('\n');
            for (const QString &line : lines) {
                int level = 0;
                QRegularExpressionMatch m;
                bool isDated = false;
                if (headingLevelForParagraph(block, styleNames, defaultStyleId) == 2) {
                    m = dateRe.match(line.trimmed());
                    if (m.hasMatch()) isDated = true;
                }
                if (isDated) {
                    finishCurrent();
                    current = DiaryEntry();
                    current.date = m.captured(1);
                    QString rawTitle = m.captured(2);
                    current.title = tidyTitle(rawTitle);
                    haveCurrent = true;
                } else if (haveCurrent) {
                    addBody(line);
                }
                Q_UNUSED(level);
            }
        } else if (tag == QLatin1String("tbl")) {
            for (const QDomElement &tr : childElementsLocal(block, QStringLiteral("tr"))) {
                for (const QDomElement &tc : childElementsLocal(tr, QStringLiteral("tc"))) {
                    for (const QDomElement &p : childElementsLocal(tc, QStringLiteral("p"))) {
                        addBody(paragraphText(p));
                    }
                }
            }
        }
    }
    finishCurrent();
    return out;
}

QVector<DiaryEntry> readEntries(const QString &path, const QString &password) {
    QByteArray raw = readWordFile(path);
    if (isEncryptedBytes(raw)) {
        raw = decryptWordBytes(raw, password);
    }
    QVector<DiaryEntry> entries = parseDocxBytes(raw, QFileInfo(path).fileName());
    if (entries.isEmpty()) {
        throw NoEntriesFoundError(
            "No entries were found. Each entry has to start with a Heading 2 "
            "paragraph reading YYYY-MM-DD, optionally followed by a title.");
    }
    return entries;
}

static QString policyRepr(const QString &policy) {
    return QStringLiteral("'") + QString(policy).replace("\\", "\\\\").replace("'", "\\'") + QStringLiteral("'");
}

ImportPlan planImport(LocalStorage &storage, const QVector<DiaryEntry> &entries,
                      const QString &policy, const QString &source) {
    if (policy != SKIP_EXISTING && policy != IMPORT_ALL) {
        throw std::invalid_argument(QStringLiteral("Unknown duplicate policy: %1").arg(policyRepr(policy)).toStdString());
    }
    QSet<QString> existing;
    if (policy != IMPORT_ALL) {
        for (const auto &e : storage.loadAll()) {
            existing.insert(e.date + QStringLiteral("\x1f") + e.title.trimmed());
        }
    }
    ImportPlan plan;
    for (const auto &entry : entries) {
        QString key = entry.date + QStringLiteral("\x1f") + entry.title.trimmed();
        if (existing.contains(key)) plan.skipped.append(entry);
        else plan.added.append(entry);
    }
    for (const auto &e : plan.added) plan.totalWords += e.wordCount();
    plan.source = source;
    return plan;
}

int runImport(LocalStorage &storage, const ImportPlan &plan) {
    if (plan.added.isEmpty()) return 0;
    storage.saveMany(plan.added);
    return plan.added.size();
}

ImportPlan readAndPlan(LocalStorage &storage, const QString &path, const QString &password,
                       const QString &policy) {
    QVector<DiaryEntry> entries = readEntries(path, password);
    return planImport(storage, entries, policy, path);
}

// --------------------------------------------------------------------------
// export
// --------------------------------------------------------------------------

static QString formatCommas(qint64 value) {
    QString s = QString::number(value);
    bool neg = s.startsWith('-');
    if (neg) s = s.mid(1);
    QString out;
    for (int i = 0; i < s.size(); ++i) {
        if (i > 0 && (s.size() - i) % 3 == 0) out.append(',');
        out.append(s.at(i));
    }
    return neg ? "-" + out : out;
}

static QString rangeBoundary(const QString &value, const QString &which, QDate *out) {
    if (value.isEmpty()) { *out = QDate(); return QString(); }
    QDate d;
    if (!parseDateValid(value, &d)) {
        return QStringLiteral("The %1 date is not a valid YYYY-MM-DD date.").arg(which);
    }
    *out = d;
    return QString();
}

QVector<DiaryEntry> selectEntries(const QVector<DiaryEntry> &entries, const ExportOptions &options) {
    if (!EXPORT_SCOPES.contains(options.scope)) {
        throw ExportError(QStringLiteral("Unknown export scope: %1").arg(policyRepr(options.scope)).toStdString());
    }
    QVector<DiaryEntry> values = entries;
    if (options.scope == SCOPE_FILTERED) {
        QSet<QString> allowed = options.hasEntryIds ? options.entryIds : QSet<QString>();
        QVector<DiaryEntry> filtered;
        for (const auto &e : values) if (allowed.contains(e.id)) filtered.append(e);
        values = filtered;
    } else if (options.scope == SCOPE_RANGE) {
        QDate start, end;
        QString e1 = rangeBoundary(options.dateFrom, "start", &start);
        if (!e1.isEmpty()) throw ExportError(e1.toStdString());
        QString e2 = rangeBoundary(options.dateTo, "end", &end);
        if (!e2.isEmpty()) throw ExportError(e2.toStdString());
        if (start.isValid() && end.isValid() && start > end) {
            throw ExportError("The start date is after the end date.");
        }
        QVector<DiaryEntry> filtered;
        for (const auto &e : values) {
            QDate d;
            if (!parseDateValid(e.date, &d)) continue;
            if (start.isValid() && d < start) continue;
            if (end.isValid() && d > end) continue;
            filtered.append(e);
        }
        values = filtered;
    }
    if (!options.includeEmpty) {
        QVector<DiaryEntry> filtered;
        for (const auto &e : values) if (!e.isEmpty()) filtered.append(e);
        values = filtered;
    }
    if (!EXPORT_SORTS.contains(options.sort)) {
        throw ExportError(QStringLiteral("Unknown export sort: %1").arg(policyRepr(options.sort)).toStdString());
    }
    const QString &order = options.sort;
    if (order == EXPORT_SORT_DATE_DESC) {
        std::stable_sort(values.begin(), values.end(), [](const DiaryEntry &a, const DiaryEntry &b) {
            if (a.date != b.date) return a.date > b.date;
            return a.createdAt > b.createdAt;
        });
    } else if (order == EXPORT_SORT_TITLE_ASC) {
        std::stable_sort(values.begin(), values.end(), [](const DiaryEntry &a, const DiaryEntry &b) {
            QString ta = a.displayTitle().toCaseFolded(), tb = b.displayTitle().toCaseFolded();
            if (ta != tb) return ta < tb;
            return a.date < b.date;
        });
    } else if (order == EXPORT_SORT_TITLE_DESC) {
        std::stable_sort(values.begin(), values.end(), [](const DiaryEntry &a, const DiaryEntry &b) {
            QString ta = a.displayTitle().toCaseFolded(), tb = b.displayTitle().toCaseFolded();
            if (ta != tb) return ta > tb;
            return a.date > b.date;
        });
    } else if (order == EXPORT_SORT_WORDS_ASC) {
        std::stable_sort(values.begin(), values.end(), [](const DiaryEntry &a, const DiaryEntry &b) {
            int wa = a.wordCount(), wb = b.wordCount();
            if (wa != wb) return wa < wb;
            return a.date < b.date;
        });
    } else if (order == EXPORT_SORT_WORDS_DESC) {
        std::stable_sort(values.begin(), values.end(), [](const DiaryEntry &a, const DiaryEntry &b) {
            int wa = a.wordCount(), wb = b.wordCount();
            if (wa != wb) return wa > wb;
            return a.date < b.date;
        });
    } else {
        std::stable_sort(values.begin(), values.end(), [](const DiaryEntry &a, const DiaryEntry &b) {
            if (a.date != b.date) return a.date < b.date;
            return a.createdAt < b.createdAt;
        });
    }
    return values;
}

static QString documentTitle(const ExportOptions &options) {
    QString t = options.documentTitle.trimmed();
    return t.isEmpty() ? APP_NAME : t;
}

static QString summaryText(const QVector<DiaryEntry> &entries) {
    int words = 0;
    for (const auto &e : entries) words += e.wordCount();
    return QStringLiteral("Exported %1 - %2 %3 - %4 words")
        .arg(todayStr())
        .arg(formatCommas(entries.size()))
        .arg(entries.size() == 1 ? QStringLiteral("entry") : QStringLiteral("entries"))
        .arg(formatCommas(words));
}

static QString metadataText(const DiaryEntry &entry) {
    QString created = entry.createdAt.left(19);
    created.replace('T', ' ');
    QString updated = entry.updatedAt.left(19);
    updated.replace('T', ' ');
    return QStringLiteral("Created %1    Updated %2").arg(created, updated);
}

static QStringList exportFontStack(const ExportOptions &options) {
    QStringList out;
    for (const QString &f : options.fontFamilies) if (!f.isEmpty()) out.append(f);
    if (out.isEmpty()) out = DEFAULT_FONT_FAMILIES;
    return out;
}

static int exportFontSize(const ExportOptions &options) {
    return qBound(MIN_FONT_SIZE, options.fontSize, MAX_FONT_SIZE);
}

static QString csvValue(const DiaryEntry &entry, const QString &column) {
    if (column == CSV_DATE) return entry.date;
    if (column == CSV_TITLE) return entry.title;
    if (column == CSV_BODY) return entry.body;
    if (column == CSV_WORDS) return QString::number(entry.wordCount());
    if (column == CSV_CREATED) return entry.createdAt;
    return entry.updatedAt;
}

static QString sanitizeCsvCell(const QString &value) {
    if (!value.isEmpty()) {
        QChar c = value.at(0);
        if (c == '=' || c == '+' || c == '-' || c == '@' || c == '\t' || c == '\r') return "'" + value;
    }
    return value;
}

static QString csvEscape(const QString &field, QChar delim) {
    bool needQuote = field.contains(delim) || field.contains('"') || field.contains('\r') || field.contains('\n');
    if (!needQuote) return field;
    QString s = field;
    s.replace("\"", "\"\"");
    return "\"" + s + "\"";
}

static void writeFileOrThrow(const QString &path, const QByteArray &data) {
    QFile f(path);
    if (!f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        throw ExportError(QStringLiteral("The file could not be written: %1").arg(f.errorString()).toStdString());
    }
    qint64 written = f.write(data);
    f.close();
    if (written != data.size()) {
        throw ExportError(QStringLiteral("The file could not be written: %1").arg(f.errorString()).toStdString());
    }
}

static void writeCsvFile(const QString &path, const QVector<DiaryEntry> &entries, const ExportOptions &options) {
    if (!CSV_DELIMITERS.contains(options.delimiter)) {
        throw ExportError(QStringLiteral("Unknown CSV delimiter: %1").arg(policyRepr(options.delimiter)).toStdString());
    }
    QSet<QString> chosen(options.columns.begin(), options.columns.end());
    QStringList columns;
    for (const QString &c : CSV_COLUMNS) if (chosen.contains(c)) columns.append(c);
    if (columns.isEmpty()) throw ExportError("Choose at least one column to export.");
    QChar delim = options.delimiter.isEmpty() ? QChar(',') : options.delimiter.at(0);
    QByteArray out;
    out.append("\xEF\xBB\xBF", 3);
    if (options.header) {
        QStringList cells;
        for (const QString &c : columns) cells << CSV_LABELS.value(c);
        for (int i = 0; i < cells.size(); ++i) {
            if (i) out.append(delim.toLatin1());
            out.append(csvEscape(cells[i], delim).toUtf8());
        }
        out.append("\r\n");
    }
    for (const DiaryEntry &entry : entries) {
        for (int i = 0; i < columns.size(); ++i) {
            if (i) out.append(delim.toLatin1());
            QString val = csvValue(entry, columns[i]);
            if (columns[i] != CSV_WORDS) val = sanitizeCsvCell(val);
            out.append(csvEscape(val, delim).toUtf8());
        }
        out.append("\r\n");
    }
    writeFileOrThrow(path, out);
}

static QString xmlEscape(const QString &text) {
    QString out;
    out.reserve(text.size());
    for (QChar c : text) {
        switch (c.unicode()) {
        case '&': out += "&amp;"; break;
        case '<': out += "&lt;"; break;
        case '>': out += "&gt;"; break;
        case '"': out += "&quot;"; break;
        case '\'': out += "&apos;"; break;
        default: out += c; break;
        }
    }
    return out;
}

static QString entryHeading(const DiaryEntry &entry) {
    QString title = entry.title.trimmed();
    return title.isEmpty() ? entry.date : entry.date + " " + title;
}

static void zipAddStored(QByteArray &zip, QVector<QByteArray> &central, const QString &name, const QByteArray &data) {
    quint32 offset = quint32(zip.size());
    QByteArray nameB = name.toUtf8();
    uLong c = crc32(0L, Z_NULL, 0);
    if (!data.isEmpty()) c = crc32(c, reinterpret_cast<const Bytef *>(data.constData()), uInt(data.size()));
    quint32 crc = quint32(c);
    QDateTime now = QDateTime::currentDateTime();
    quint16 dosTime = quint16((now.time().hour() << 11) | (now.time().minute() << 5) | (now.time().second() / 2));
    quint16 dosDate = quint16(((qMax(1980, now.date().year()) - 1980) << 9) | (now.date().month() << 5) | now.date().day());
    // local header
    ap32(zip, 0x04034b50u);
    ap16(zip, 20);
    ap16(zip, 0);
    ap16(zip, 0); // stored
    ap16(zip, dosTime);
    ap16(zip, dosDate);
    ap32(zip, crc);
    ap32(zip, quint32(data.size()));
    ap32(zip, quint32(data.size()));
    ap16(zip, quint16(nameB.size()));
    ap16(zip, 0);
    zip.append(nameB);
    zip.append(data);
    // central directory entry
    QByteArray cdir;
    ap32(cdir, 0x02014b50u);
    ap16(cdir, 20);
    ap16(cdir, 20);
    ap16(cdir, 0);
    ap16(cdir, 0);
    ap16(cdir, dosTime);
    ap16(cdir, dosDate);
    ap32(cdir, crc);
    ap32(cdir, quint32(data.size()));
    ap32(cdir, quint32(data.size()));
    ap16(cdir, quint16(nameB.size()));
    ap16(cdir, 0);
    ap16(cdir, 0);
    ap16(cdir, 0);
    ap16(cdir, 0);
    ap32(cdir, 0);
    ap32(cdir, offset);
    cdir.append(nameB);
    central.append(cdir);
}

static void zipFinish(QByteArray &zip, const QVector<QByteArray> &central) {
    quint32 cdOffset = quint32(zip.size());
    for (const QByteArray &c : central) zip.append(c);
    quint32 cdSize = quint32(zip.size()) - cdOffset;
    ap32(zip, 0x06054b50u);
    ap16(zip, 0);
    ap16(zip, 0);
    ap16(zip, quint16(central.size()));
    ap16(zip, quint16(central.size()));
    ap32(zip, cdSize);
    ap32(zip, cdOffset);
    ap16(zip, 0);
}

static int pyRoundInt(double v) {
    double fl = std::floor(v);
    double diff = v - fl;
    if (diff > 0.5) return int(fl) + 1;
    if (diff < 0.5) return int(fl);
    int n = int(fl);
    return (n % 2 == 0) ? n : n + 1;
}

static QString docxNoteParagraph(const QString &text, int fontSize) {
    int noteSize = qMax(MIN_FONT_SIZE, fontSize - 1);
    return QStringLiteral(
        "<w:p><w:r><w:rPr><w:i/><w:color w:val=\"5A5A5A\"/><w:sz w:val=\"%1\"/><w:szCs w:val=\"%1\"/></w:rPr>"
        "<w:t xml:space=\"preserve\">%2</w:t></w:r></w:p>").arg(noteSize * 2).arg(xmlEscape(text));
}

static void writeDocxFile(const QString &path, const QVector<DiaryEntry> &entries, const ExportOptions &options) {
    QStringList stack = exportFontStack(options);
    QString family = stack.first();
    int size = exportFontSize(options);
    QString famAttr = xmlEscape(family);
    int titleSize = pyRoundInt(size * 1.8);
    int headingSize = pyRoundInt(size * 1.3);

    QByteArray stylesXml;
    {
        QString s = QStringLiteral(
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
            "<w:styles xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">"
            "<w:style w:type=\"paragraph\" w:default=\"1\" w:styleId=\"Normal\">"
            "<w:name w:val=\"Normal\"/><w:qFormat/>"
            "<w:rPr><w:rFonts w:ascii=\"%1\" w:hAnsi=\"%1\" w:eastAsia=\"%1\" w:cs=\"%1\"/>"
            "<w:sz w:val=\"%2\"/><w:szCs w:val=\"%2\"/></w:rPr></w:style>"
            "<w:style w:type=\"paragraph\" w:styleId=\"Title\">"
            "<w:name w:val=\"Title\"/><w:basedOn w:val=\"Normal\"/><w:next w:val=\"Normal\"/><w:qFormat/>"
            "<w:rPr><w:rFonts w:ascii=\"%1\" w:hAnsi=\"%1\" w:eastAsia=\"%1\" w:cs=\"%1\"/><w:b/>"
            "<w:sz w:val=\"%3\"/><w:szCs w:val=\"%3\"/></w:rPr></w:style>"
            "<w:style w:type=\"paragraph\" w:styleId=\"Heading2\">"
            "<w:name w:val=\"heading 2\"/><w:basedOn w:val=\"Normal\"/><w:next w:val=\"Normal\"/><w:qFormat/>"
            "<w:pPr><w:outlineLvl w:val=\"1\"/></w:pPr>"
            "<w:rPr><w:rFonts w:ascii=\"%1\" w:hAnsi=\"%1\" w:eastAsia=\"%1\" w:cs=\"%1\"/><w:b/>"
            "<w:sz w:val=\"%4\"/><w:szCs w:val=\"%4\"/></w:rPr></w:style>"
            "</w:styles>")
            .arg(famAttr).arg(size * 2).arg(titleSize * 2).arg(headingSize * 2);
        stylesXml = s.toUtf8();
    }

    QStringList paras;
    QString title = documentTitle(options);
    if (!title.isEmpty()) {
        paras << QStringLiteral("<w:p><w:pPr><w:pStyle w:val=\"Title\"/></w:pPr><w:r><w:t xml:space=\"preserve\">%1</w:t></w:r></w:p>").arg(xmlEscape(title));
    }
    if (options.includeSummary) {
        paras << docxNoteParagraph(summaryText(entries), size);
    }
    for (int index = 0; index < entries.size(); ++index) {
        const DiaryEntry &entry = entries[index];
        QString ppr = QStringLiteral("<w:pStyle w:val=\"Heading2\"/>");
        if (options.pageBreak && index > 0) ppr += QStringLiteral("<w:pageBreakBefore/>");
        paras << QStringLiteral("<w:p><w:pPr>%1</w:pPr><w:r><w:t xml:space=\"preserve\">%2</w:t></w:r></w:p>")
                     .arg(ppr, xmlEscape(entryHeading(entry)));
        if (options.showWordCount) {
            int wc = entry.wordCount();
            paras << docxNoteParagraph(QStringLiteral("%1 %2").arg(formatCommas(wc), wc == 1 ? QStringLiteral("word") : QStringLiteral("words")), size);
        }
        if (options.showMetadata) {
            paras << docxNoteParagraph(metadataText(entry), size);
        }
        QString body = entry.body;
        while (body.endsWith('\n')) body.chop(1);
        if (!body.isEmpty()) {
            const QStringList lines = body.split('\n');
            for (const QString &line : lines) {
                if (line.isEmpty()) {
                    paras << QStringLiteral("<w:p><w:pPr><w:spacing w:after=\"0\"/></w:pPr></w:p>");
                } else {
                    paras << QStringLiteral("<w:p><w:pPr><w:spacing w:after=\"0\"/></w:pPr><w:r><w:t xml:space=\"preserve\">%1</w:t></w:r></w:p>")
                                 .arg(xmlEscape(line));
                }
            }
        }
    }
    double margin = qBound(0.0, options.marginMm, MAX_MARGIN_MM);
    int marginTwips = qRound(margin / 25.4 * 1440.0);
    int pw = 11906, ph = 16838;
    if (options.pageSize == PAGE_LETTER) { pw = 12240; ph = 15840; }
    QByteArray documentXml = QStringLiteral(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\"><w:body>"
        "%1"
        "<w:sectPr><w:pgSz w:w=\"%2\" w:h=\"%3\"/>"
        "<w:pgMar w:top=\"%4\" w:right=\"%4\" w:bottom=\"%4\" w:left=\"%4\" w:header=\"720\" w:footer=\"720\" w:gutter=\"0\"/>"
        "</w:sectPr></w:body></w:document>")
        .arg(paras.join(""), QString::number(pw), QString::number(ph), QString::number(marginTwips)).toUtf8();

    QByteArray contentTypes = QByteArrayLiteral(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">"
        "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>"
        "<Default Extension=\"xml\" ContentType=\"application/xml\"/>"
        "<Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/>"
        "<Override PartName=\"/word/styles.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml\"/>"
        "</Types>");
    QByteArray rootRels = QByteArrayLiteral(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
        "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/>"
        "</Relationships>");
    QByteArray docRels = QByteArrayLiteral(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
        "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles\" Target=\"styles.xml\"/>"
        "</Relationships>");
    QByteArray zip;
    QVector<QByteArray> central;
    zipAddStored(zip, central, QStringLiteral("[Content_Types].xml"), contentTypes);
    zipAddStored(zip, central, QStringLiteral("_rels/.rels"), rootRels);
    zipAddStored(zip, central, QStringLiteral("word/document.xml"), documentXml);
    zipAddStored(zip, central, QStringLiteral("word/styles.xml"), stylesXml);
    zipAddStored(zip, central, QStringLiteral("word/_rels/document.xml.rels"), docRels);
    zipFinish(zip, central);
    writeFileOrThrow(path, zip);
}

static QString htmlEscape(const QString &text) {
    QString out;
    out.reserve(text.size());
    for (QChar c : text) {
        switch (c.unicode()) {
        case '&': out += "&amp;"; break;
        case '<': out += "&lt;"; break;
        case '>': out += "&gt;"; break;
        case '"': out += "&quot;"; break;
        case '\'': out += "&#x27;"; break;
        default: out += c; break;
        }
    }
    return out;
}

static QString pdfHtml(const QVector<DiaryEntry> &entries, const ExportOptions &options) {
    QStringList parts;
    parts << QStringLiteral("<h1>%1</h1>").arg(htmlEscape(documentTitle(options)));
    if (options.includeSummary) {
        parts << QStringLiteral("<p><i>%1</i></p>").arg(htmlEscape(summaryText(entries)));
    }
    for (const DiaryEntry &entry : entries) {
        parts << QStringLiteral("<h2>%1</h2>").arg(htmlEscape(entryHeading(entry)));
        if (options.showWordCount) {
            int wc = entry.wordCount();
            QString label = wc == 1 ? QStringLiteral("word") : QStringLiteral("words");
            parts << QStringLiteral("<p><i>%1 %2</i></p>").arg(formatCommas(wc), label);
        }
        if (options.showMetadata) {
            parts << QStringLiteral("<p><i>%1</i></p>").arg(htmlEscape(metadataText(entry)));
        }
        QString body = entry.body;
        while (body.endsWith('\n')) body.chop(1);
        if (!body.isEmpty()) {
            const QStringList lines = body.split('\n');
            for (const QString &line : lines) {
                if (line.isEmpty()) parts << QStringLiteral("<p>&nbsp;</p>");
                else parts << QStringLiteral("<p>%1</p>").arg(htmlEscape(line));
            }
        }
    }
    return parts.join("\n");
}

static void writePdfFile(const QString &path, const QVector<DiaryEntry> &entries, const ExportOptions &options) {
    QPdfWriter writer(path);
    writer.setResolution(300);
    writer.setCreator(APP_NAME);
    writer.setTitle(documentTitle(options));
    writer.setPageSize(QPageSize(options.pageSize == PAGE_LETTER ? QPageSize::Letter : QPageSize::A4));
    double margin = qBound(0.0, options.marginMm, MAX_MARGIN_MM);
    writer.setPageMargins(QMarginsF(margin, margin, margin, margin), QPageLayout::Millimeter);
    int size = exportFontSize(options);
    QFont font;
    font.setFamilies(exportFontStack(options));
    font.setPointSize(size);
    QTextDocument document;
    document.setDefaultFont(font);
    document.setDefaultStyleSheet(QStringLiteral("h1 { font-size: %1pt; }h2 { font-size: %2pt; }")
                                      .arg(pyRoundInt(size * 1.8)).arg(pyRoundInt(size * 1.3)));
    document.setHtml(pdfHtml(entries, options));
    if (options.pageBreak) {
        QTextBlock block = document.begin();
        bool seenHeading = false;
        while (block.isValid()) {
            if (block.blockFormat().headingLevel() >= 2) {
                if (seenHeading) {
                    QTextBlockFormat fmt = block.blockFormat();
                    fmt.setPageBreakPolicy(QTextFormat::PageBreak_AlwaysBefore);
                    QTextCursor cursor(block);
                    cursor.setBlockFormat(fmt);
                } else {
                    seenHeading = true;
                }
            }
            block = block.next();
        }
    }
    document.print(&writer);
    QFileInfo fi(path);
    if (!fi.exists() || fi.size() == 0) {
        throw ExportError("The file could not be written: could not create the PDF file");
    }
}

ExportResult exportDiary(const QString &path, const QVector<DiaryEntry> &entries, const ExportOptions &options) {
    if (!FORMATS.contains(options.fmt)) {
        throw ExportError(QStringLiteral("Unknown export format: %1").arg(policyRepr(options.fmt)).toStdString());
    }
    QVector<DiaryEntry> selected = selectEntries(entries, options);
    if (selected.isEmpty()) throw ExportError("There is nothing to export.");
    QFileInfo fi(path);
    QDir().mkpath(fi.absolutePath());
    try {
        if (options.fmt == FORMAT_DOCX) writeDocxFile(path, selected, options);
        else if (options.fmt == FORMAT_PDF) writePdfFile(path, selected, options);
        else writeCsvFile(path, selected, options);
    } catch (const ExportError &) {
        throw;
    } catch (const std::exception &exc) {
        throw ExportError(QStringLiteral("Exception: %1").arg(QString::fromUtf8(exc.what())).toStdString());
    }
    ExportResult result;
    result.path = path;
    result.fmt = options.fmt;
    result.entries = selected.size();
    int words = 0;
    for (const auto &e : selected) words += e.wordCount();
    result.words = words;
    return result;
}

// --------------------------------------------------------------------------
// screenshot entry and main
// --------------------------------------------------------------------------

int screenshotMain(const QStringList &argsIn) {
    QStringList args = argsIn;
    if (!args.isEmpty() && args.first() == QLatin1String("--screenshot")) args.removeFirst();
    QString outDir = args.isEmpty() ? appDir() : QDir(args.first()).absolutePath();
    QDir().mkpath(outDir);
    QApplication *app = qobject_cast<QApplication *>(QCoreApplication::instance());
    if (!app) return 1;
    applyLocale();
    applyTheme(app);
    QTemporaryDir root(QDir::tempPath() + "/mydiary-shot-XXXXXX");
    LocalStorage storage(root.path());
    struct Sample { const char *date; const char *title; const char *body; };
    const Sample samples[] = {
        {"2026-09-26", "A rainy afternoon",
         "It started raining without warning, so I stayed in with a hot coffee and finally finished the last chapter of the novel.\n\nStrangely calm mood today."},
        {"2026-09-20", "First day at work",
         "New environment, plenty of people and processes to learn. My colleagues seem easy to get along with."},
        {"2026-09-14", "An old friend I had not seen in ages",
         "Dinner with my university roommate, and we ended up talking about all those late nights writing reports.\nTime really flies."},
        {"2026-08-30", "End of the summer",
         "The wind by the sea was cool. Back to the city tomorrow."},
        {"2026-08-02", "Report deadline",
         "Left it until the last day again. Should start earlier next time.\nStressful, but it is done."},
        {"2025-12-31", "Last day of the year",
         "Still at the studio wrapping things up. Hope next year goes smoothly."},
        {"2025-06-18", "Moving house",
         "Three days of sorting boxes, and every book finally has a shelf."},
    };
    for (const Sample &s : samples) {
        DiaryEntry e(QString::fromUtf8(s.date));
        e.title = QString::fromUtf8(s.title);
        e.body = QString::fromUtf8(s.body);
        storage.save(e);
    }
    MainWindow window(&storage);
    window.show();
    QCoreApplication::processEvents();
    QString p1 = outDir + "/main_window.png";
    window.grab().save(p1);
    QTextStream out(stdout);
    out << "wrote " << p1 << "\n";
    out.flush();
    window.openAnalysis();
    AnalysisWindow *analysis = window.analysisWindowPtr();
    if (analysis) {
        analysis->show();
        QCoreApplication::processEvents();
        QString p2 = outDir + "/analysis_year.png";
        analysis->grab().save(p2);
        out << "wrote " << p2 << "\n";
        out.flush();
        if (analysis->granularityCombo) {
            int idx = analysis->granularityCombo->findData(QStringLiteral("day"));
            if (idx >= 0) analysis->granularityCombo->setCurrentIndex(idx);
        }
        QCoreApplication::processEvents();
        QString p3 = outDir + "/analysis_day.png";
        analysis->grab().save(p3);
        out << "wrote " << p3 << "\n";
        out.flush();
        analysis->close();
    }
    window.close();
    return 0;
}

#ifndef MYDIARY_IMPORT_WORD_NO_MAIN
int main(int argc, char *argv[]) {
    applyLocale();
    QCoreApplication::setAttribute(Qt::AA_DontUseNativeMenuBar, true);
    QApplication app(argc, argv);
    app.setApplicationName(APP_NAME);
    app.setApplicationDisplayName(APP_TITLE);
    app.setApplicationVersion(APP_VERSION);
    bool shot = false;
    QStringList shotArgs;
    for (int i = 1; i < argc; ++i) {
        shotArgs << QString::fromLocal8Bit(argv[i]);
        if (QString::fromLocal8Bit(argv[i]) == QLatin1String("--screenshot")) shot = true;
    }
    if (shot) {
        return screenshotMain(shotArgs);
    }
    applyTheme(&app);
    LocalStorage storage;
    try {
        storage.ensure();
    } catch (const std::exception &exc) {
        QMessageBox::critical(nullptr, QStringLiteral("MyDiary"), QString::fromUtf8(exc.what()));
        return 1;
    }
    if (storage.isLocked() && !unlockStorage(storage)) {
        return 0;
    }
    MainWindow window(&storage);
    window.show();
    return app.exec();
}
#endif
