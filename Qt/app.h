#pragma once

#include <QtCore/QString>
#include <QtCore/QStringList>
#include <QtCore/QVector>
#include <QtCore/QMap>
#include <QtCore/QSet>
#include <QtCore/QDate>
#include <QtCore/QDateTime>
#include <QtCore/QObject>
#include <QtCore/QThread>
#include <QtCore/QMetaType>
#include <QtCore/QList>
#include <QtCore/QSize>
#include <QtCore/QPointF>
#include <QtCore/QMutex>
#include <QtGui/QFont>
#include <QtWidgets/QDialog>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QFrame>
#include <QtWidgets/QWidget>
#include <QtWidgets/QComboBox>
#include <QtWidgets/QSpinBox>
#include <QtWidgets/QDoubleSpinBox>
#include <functional>
#include <optional>
#include <stdexcept>

struct sqlite3;
class QSettings;
class QApplication;
class QScrollArea;
class QVBoxLayout;
class QFormLayout;
class QLayout;
class QLabel;
class QComboBox;
class QTableWidget;
class QTextEdit;
class QLineEdit;
class QCheckBox;
class QSpinBox;
class QDoubleSpinBox;
class QDateEdit;
class QPushButton;
class QListWidget;
class QListWidgetItem;
class QTreeWidget;
class QTreeWidgetItem;
class QSplitter;
class QStackedWidget;
class QToolBar;
class QAction;
class QCloseEvent;
class QShowEvent;
class QEvent;
class QMouseEvent;
class QPaintEvent;
class QWheelEvent;
class QButtonGroup;
class QTimer;
class QScrollBar;
class QAbstractScrollArea;

// --------------------------------------------------------------------------
// config / models
// --------------------------------------------------------------------------

inline const QString APP_NAME = QStringLiteral("MyDiary");
inline const QString APP_TITLE = QStringLiteral("MyDiary");
inline const QString APP_VERSION = QStringLiteral("1.0.0");
inline const QString DRIVE_FOLDER_NAME = QStringLiteral("MyDiary");
inline const QString DB_FILENAME = QStringLiteral("mydiary.db");
inline const QString TOKEN_FILENAME = QStringLiteral("token.json");
inline const QString CREDENTIALS_HINT = QStringLiteral("client_secrets.json");
inline const QString DRIVE_FOLDER_STATE = QStringLiteral("drive_folder.json");
inline const QString SYNC_MARKER_FILENAME = QStringLiteral("drive_sync.json");

QString appDir();
QString dataDir();
QString dbPathDefault();
QString tokenPathDefault();
QString findClientSecrets();

QString nowIso();
QString todayStr();
int countWords(const QString &text);
bool parseDateValid(const QString &value, QDate *out = nullptr);
int isoToEpochMs(const QString &value);

struct DiaryEntry {
    QString id;
    QString date;
    QString title;
    QString body;
    QString createdAt;
    QString updatedAt;

    DiaryEntry();
    explicit DiaryEntry(const QString &dateStr);

    int wordCount() const;
    QString displayTitle() const;
    QString listText() const;
    bool isEmpty() const;
    bool matches(const QString &needle) const;
    DiaryEntry clone() const;
};

Q_DECLARE_METATYPE(DiaryEntry)

// --------------------------------------------------------------------------
// crypto
// --------------------------------------------------------------------------

inline constexpr int SCRYPT_N = 32768;
inline constexpr int SCRYPT_R = 8;
inline constexpr int SCRYPT_P = 1;
inline constexpr int DEK_LENGTH = 32;
inline constexpr int SALT_LENGTH = 16;
inline constexpr int NONCE_LENGTH = 12;
inline constexpr int TAG_LENGTH = 16;
inline constexpr int MIN_PASSWORD_LENGTH = 12;

inline const QString SETTING_SALT = QStringLiteral("crypto_salt");
inline const QString SETTING_WRAPPED_DEK = QStringLiteral("crypto_wrapped_dek");
inline const QString SETTING_KDF = QStringLiteral("crypto_kdf");
inline const QString SETTING_CIPHER = QStringLiteral("crypto_cipher");
inline const QString SETTING_DEK_CHECK = QStringLiteral("crypto_dek_check");
inline const QString CIPHER_NAME = QStringLiteral("AES-256-GCM");
inline const QString LEGACY_CIPHER_NAME = QStringLiteral("AES-128-CBC + HMAC-SHA256 (Fernet)");

class WrongPasswordError : public std::runtime_error { public: using std::runtime_error::runtime_error; };
class NotEncryptedError : public std::runtime_error { public: using std::runtime_error::runtime_error; };
class PasswordTooShortError : public std::runtime_error { public: using std::runtime_error::runtime_error; };
class AlreadyUnlockedError : public std::runtime_error { public: using std::runtime_error::runtime_error; };
class InvalidDatabaseError : public std::runtime_error { public: using std::runtime_error::runtime_error; };

struct EncryptionInfo {
    bool enabled = false;
    bool hasPassword = false;
    bool locked = false;
    QString cipher = CIPHER_NAME;
    QString summary() const;
};

void validatePassword(const QString &password);
QByteArray deriveKey(const QString &password, const QByteArray &salt);
QByteArray sealValue(const QByteArray &key, const QByteArray &plaintext, const QByteArray &aad = QByteArray(), bool hasAad = false);
QByteArray openValue(const QByteArray &key, const QByteArray &blob, const QByteArray &aad = QByteArray(), bool hasAad = false);
QString valueCipher(const QByteArray &blob);

class SettingsStore {
public:
    explicit SettingsStore(sqlite3 *db = nullptr);
    sqlite3 *db() const { return db_; }
    std::optional<QString> get(const QString &key) const;
    void set(const QString &key, const QString &value);
    void remove(const QString &key);
    QMap<QString, QString> all() const;
private:
    sqlite3 *db_;
};

class CryptoBox {
public:
    explicit CryptoBox(SettingsStore *settings = nullptr);
    bool enabled() const;
    bool hasPassword() const;
    bool isUnlocked() const;
    std::optional<QByteArray> dek() const;
    EncryptionInfo info() const;
    QString cipherName() const;
    bool needsUpgrade() const;
    void unlock(const QString &password);
    void lock();
    void adoptDek(const QByteArray &dek);
    QByteArray unwrap(const QString &password) const;
    bool verify(const QString &password) const;
    bool encryptField(const QString &value, const QByteArray &aad, bool hasAad, QByteArray &outBlob, QString &outText) const;
    QString decrypt(bool isBlob, const QByteArray &blob, const QString &text, const QByteArray &aad, bool hasAad, bool allowPlaintext = false) const;
    std::optional<bool> verifyDek(const QByteArray &dek) const;
    void storeDekCheck(const QByteArray &dek);
    bool setPassword(const QString &password);
    void changePassword(const QString &oldPassword, const QString &newPassword);
    void forgetPassword();
private:
    void storeWrapper(const QString &password, const QByteArray &dek);
    SettingsStore *settings_;
    QByteArray dek_;
    bool hasDek_ = false;
};

// --------------------------------------------------------------------------
// storage
// --------------------------------------------------------------------------

class LocalStorage {
public:
    explicit LocalStorage(const QString &root = QString());
    ~LocalStorage();

    QString root;
    QString dbPath;

    void ensure();
    void close();
    bool isOpen() const { return db_ != nullptr; }

    void snapshot(const QString &target);
    void replaceDatabase(const QString &source, const QString &backup = QString());

    std::optional<QString> getSetting(const QString &key);
    void setSetting(const QString &key, const QString &value);

    QMap<QString, DiaryEntry> loadAll();
    int count();
    int totalWords();
    std::optional<DiaryEntry> get(const QString &entryId);

    void save(const DiaryEntry &entry);
    void upsert(const DiaryEntry &entry);
    void saveMany(const QVector<DiaryEntry> &entries);
    void deleteEntry(const QString &entryId);
    void hardDelete(const QString &entryId);

    QMap<QString, QString> loadTrash();
    QMap<QString, QString> mergeTrash(const QMap<QString, QString> &remote);
    void replaceTrash(const QMap<QString, QString> &trash);

    EncryptionInfo encryption();
    bool isEncrypted();
    bool isLocked();
    void unlock(const QString &password);
    void lock();
    void setPassword(const QString &password);
    void changePassword(const QString &oldPassword, const QString &newPassword);
    void removePassword(const QString &password);

    void backup(const QString &target = QString());
    void vacuum();
    qint64 fileSize();

    sqlite3 *rawDb();
    SettingsStore *settingsStore();
    CryptoBox *cryptoBox();

private:
    void writeRow(const DiaryEntry &entry, CryptoBox &box);
    int upgradeCipher();
    void purgeFreePages();
    void reencryptAll();
    void decryptAll();
    bool carryKey(const QByteArray &dek);
    void ensureOpen();

    sqlite3 *db_ = nullptr;
    SettingsStore settings_;
    CryptoBox crypto_;
    QRecursiveMutex *mutex_;
};

void validateDatabaseFile(const QString &path);

// --------------------------------------------------------------------------
// analysis
// --------------------------------------------------------------------------

inline const QString YEAR = QStringLiteral("year");
inline const QString MONTH = QStringLiteral("month");
inline const QString DAY = QStringLiteral("day");
inline const QString ALL_PERIODS = QStringLiteral("all");

inline const QMap<QString, QString> GRANULARITY_LABELS = {
    {YEAR, QStringLiteral("By year")},
    {MONTH, QStringLiteral("By month")},
    {DAY, QStringLiteral("By day")},
};

struct Bucket {
    QString key;
    QString label;
    int words = 0;
    int entries = 0;
    QSet<QString> days;
    double averagePerEntry() const { return entries ? double(words) / entries : 0.0; }
};

struct Stats {
    QString granularity;
    QString label;
    QVector<Bucket> buckets;
    int totalWords = 0;
    int totalEntries = 0;
    int activeDays = 0;
    int calendarDays = 0;
    QString firstDate;
    QString lastDate;
    QString spanLabel;
    double averagePerEntry() const { return totalEntries ? double(totalWords) / totalEntries : 0.0; }
    double averagePerActiveDay() const { return activeDays ? double(totalWords) / activeDays : 0.0; }
    double averagePerCalendarDay() const { return calendarDays ? double(totalWords) / calendarDays : 0.0; }
    int entriesPerDay() const { return activeDays ? totalEntries / activeDays : 0; }
    const Bucket *bestBucket() const;
};

QStringList availablePeriods(const QMap<QString, DiaryEntry> &entries);
Stats analyse(const QMap<QString, DiaryEntry> &entries, const QString &granularity = YEAR, const QString &period = ALL_PERIODS);

// --------------------------------------------------------------------------
// drive sync
// --------------------------------------------------------------------------

inline const QStringList DRIVE_SCOPES = {QStringLiteral("https://www.googleapis.com/auth/drive.file")};
inline const QString FOLDER_MIME = QStringLiteral("application/vnd.google-apps.folder");
inline const QString FOLDER_STATE_FILENAME = QStringLiteral("drive_folder.json");
inline const QString DB_MIME = QStringLiteral("application/x-sqlite3");
inline const QString CREDENTIALS_URL = QStringLiteral("https://console.cloud.google.com/apis/credentials");
inline constexpr qint64 MAX_REMOTE_DB_BYTES = 256LL * 1024 * 1024;

class DriveAuthError : public std::runtime_error { public: using std::runtime_error::runtime_error; DriveAuthError(const QString &m) : std::runtime_error(m.toStdString()) {} };
class DriveSyncError : public std::runtime_error { public: using std::runtime_error::runtime_error; DriveSyncError(const QString &m) : std::runtime_error(m.toStdString()) {} };

struct SyncReport {
    QString direction;
    QStringList uploaded;
    QStringList downloaded;
    QStringList deleted;
    QStringList conflicts;
    QStringList errors;
    QStringList notes;
    int changed() const { return uploaded.size() + downloaded.size() + deleted.size(); }
    bool ok() const { return errors.isEmpty(); }
    QString summary() const;
    QString details() const;
};
Q_DECLARE_METATYPE(SyncReport)

class DriveSync {
public:
    explicit DriveSync(LocalStorage *storage);
    bool loadCredentials();
    bool isAuthenticated();
    void connect();
    bool connectFromSaved();
    void disconnect();
    void openFolderInBrowser();
    SyncReport upload(std::function<void(const QString &)> progress = {});
    SyncReport download(std::function<void(const QString &)> progress = {});
    std::optional<QMap<QString, QString>> remoteDbStatus();
    QMap<QString, QString> lastTransfer();

    LocalStorage *storage;
private:
    QString tokenPath() const;
    QString folderStateFile() const;
    QString markerPath() const;
    QString remoteFolderId();
    bool folderExists(const QString &folderId);
    QString findOrCreateFolder();
    std::optional<QMap<QString, QString>> remoteDbMeta(const QString &folderId);
    void downloadDb(const QString &fileId, const QString &target);
    QMap<QString, QString> uploadDb(const QString &name, const QString &source, const QString &parent);
    QMap<QString, QString> replaceDb(const QString &fileId, const QString &source);
    QString loadMarker();
    void recordTransfer(const QString &direction, const QMap<QString, QString> &meta);
    void refreshAccessToken();
    void ensureAccessToken();
    void saveToken();

    QString accessToken_;
    QString refreshToken_;
    QString tokenUri_;
    QString clientId_;
    QString clientSecret_;
    QString expiry_;
    QString folderId_;
    bool serviceReady_ = false;
};

// --------------------------------------------------------------------------
// word import
// --------------------------------------------------------------------------

inline const QString SKIP_EXISTING = QStringLiteral("skip");
inline const QString IMPORT_ALL = QStringLiteral("import_all");

class WordImportError : public std::runtime_error { public: using std::runtime_error::runtime_error; };
class WrongWordPasswordError : public WordImportError { public: using WordImportError::WordImportError; };
class NotAWordFileError : public WordImportError { public: using WordImportError::WordImportError; };
class NoEntriesFoundError : public WordImportError { public: using WordImportError::WordImportError; };

struct ImportPlan {
    QVector<DiaryEntry> added;
    QVector<DiaryEntry> skipped;
    int totalWords = 0;
    QString source;
    int parsed() const { return added.size() + skipped.size(); }
    int duplicateCount() const { return skipped.size(); }
    int toAdd() const { return added.size(); }
};

bool isEncryptedWordFile(const QString &path);
bool isEncryptedBytes(const QByteArray &raw);
QByteArray decryptWordBytes(const QByteArray &raw, const QString &password);
QVector<DiaryEntry> parseDocxBytes(const QByteArray &zipBytes, const QString &name);
QVector<DiaryEntry> readEntries(const QString &path, const QString &password = QString());
ImportPlan planImport(LocalStorage &storage, const QVector<DiaryEntry> &entries, const QString &policy = SKIP_EXISTING, const QString &source = QString());
int runImport(LocalStorage &storage, const ImportPlan &plan);
ImportPlan readAndPlan(LocalStorage &storage, const QString &path, const QString &password = QString(), const QString &policy = SKIP_EXISTING);

// --------------------------------------------------------------------------
// export
// --------------------------------------------------------------------------

inline const QString FORMAT_DOCX = QStringLiteral("docx");
inline const QString FORMAT_PDF = QStringLiteral("pdf");
inline const QString FORMAT_CSV = QStringLiteral("csv");
inline const QStringList FORMATS = {FORMAT_DOCX, FORMAT_PDF, FORMAT_CSV};
inline const QMap<QString, QString> FORMAT_LABELS = {
    {FORMAT_DOCX, QStringLiteral("Word document (.docx)")},
    {FORMAT_PDF, QStringLiteral("PDF document (.pdf)")},
    {FORMAT_CSV, QStringLiteral("CSV spreadsheet (.csv)")},
};
inline const QMap<QString, QString> FORMAT_EXTENSIONS = {
    {FORMAT_DOCX, QStringLiteral(".docx")},
    {FORMAT_PDF, QStringLiteral(".pdf")},
    {FORMAT_CSV, QStringLiteral(".csv")},
};

inline const QString SCOPE_ALL = QStringLiteral("all");
inline const QString SCOPE_FILTERED = QStringLiteral("filtered");
inline const QString SCOPE_RANGE = QStringLiteral("range");
inline const QStringList EXPORT_SCOPES = {SCOPE_ALL, SCOPE_FILTERED, SCOPE_RANGE};

inline const QString EXPORT_SORT_DATE_ASC = QStringLiteral("date_asc");
inline const QString EXPORT_SORT_DATE_DESC = QStringLiteral("date_desc");
inline const QString EXPORT_SORT_TITLE_ASC = QStringLiteral("title_asc");
inline const QString EXPORT_SORT_TITLE_DESC = QStringLiteral("title_desc");
inline const QString EXPORT_SORT_WORDS_ASC = QStringLiteral("words_asc");
inline const QString EXPORT_SORT_WORDS_DESC = QStringLiteral("words_desc");
inline const QStringList EXPORT_SORTS = {
    EXPORT_SORT_DATE_ASC, EXPORT_SORT_DATE_DESC, EXPORT_SORT_TITLE_ASC,
    EXPORT_SORT_TITLE_DESC, EXPORT_SORT_WORDS_ASC, EXPORT_SORT_WORDS_DESC,
};

inline const QString PAGE_A4 = QStringLiteral("a4");
inline const QString PAGE_LETTER = QStringLiteral("letter");
inline const QStringList PAGE_SIZES = {PAGE_A4, PAGE_LETTER};

inline const QString CSV_DATE = QStringLiteral("date");
inline const QString CSV_TITLE = QStringLiteral("title");
inline const QString CSV_BODY = QStringLiteral("body");
inline const QString CSV_WORDS = QStringLiteral("words");
inline const QString CSV_CREATED = QStringLiteral("created_at");
inline const QString CSV_UPDATED = QStringLiteral("updated_at");
inline const QStringList CSV_COLUMNS = {CSV_DATE, CSV_TITLE, CSV_BODY, CSV_WORDS, CSV_CREATED, CSV_UPDATED};
inline const QMap<QString, QString> CSV_LABELS = {
    {CSV_DATE, QStringLiteral("Date")}, {CSV_TITLE, QStringLiteral("Title")},
    {CSV_BODY, QStringLiteral("Body")}, {CSV_WORDS, QStringLiteral("Words")},
    {CSV_CREATED, QStringLiteral("Created")}, {CSV_UPDATED, QStringLiteral("Updated")},
};
inline const QStringList DEFAULT_CSV_COLUMNS = {CSV_DATE, CSV_TITLE, CSV_BODY, CSV_WORDS};
inline const QString CSV_COMMA = QStringLiteral(",");
inline const QString CSV_SEMICOLON = QStringLiteral(";");
inline const QString CSV_TAB = QStringLiteral("\t");
inline const QStringList CSV_DELIMITERS = {CSV_COMMA, CSV_SEMICOLON, CSV_TAB};

inline const QStringList DEFAULT_FONT_FAMILIES = {
    QStringLiteral("Arial"), QStringLiteral("Helvetica"), QStringLiteral("Liberation Sans"),
    QStringLiteral("Segoe UI"), QStringLiteral("DejaVu Sans"), QStringLiteral("Microsoft YaHei"),
    QStringLiteral("PingFang SC"), QStringLiteral("Noto Sans CJK SC"),
    QStringLiteral("Source Han Sans SC"), QStringLiteral("SimSun"),
};
inline constexpr int DEFAULT_FONT_SIZE = 11;
inline constexpr int MIN_FONT_SIZE = 8;
inline constexpr int MAX_FONT_SIZE = 24;
inline constexpr double DEFAULT_MARGIN_MM = 18.0;
inline constexpr double MAX_MARGIN_MM = 60.0;

class ExportError : public std::runtime_error { public: using std::runtime_error::runtime_error; };

struct ExportOptions {
    QString fmt = FORMAT_DOCX;
    QString scope = SCOPE_ALL;
    QSet<QString> entryIds;
    bool hasEntryIds = false;
    QString dateFrom;
    QString dateTo;
    QString sort = EXPORT_SORT_DATE_ASC;
    bool includeEmpty = false;
    QString documentTitle = APP_NAME;
    bool includeSummary = true;
    QStringList fontFamilies = DEFAULT_FONT_FAMILIES;
    int fontSize = DEFAULT_FONT_SIZE;
    QString pageSize = PAGE_A4;
    double marginMm = DEFAULT_MARGIN_MM;
    bool pageBreak = false;
    bool showWordCount = false;
    bool showMetadata = false;
    QString delimiter = CSV_COMMA;
    bool header = true;
    QStringList columns = DEFAULT_CSV_COLUMNS;
};

struct ExportResult {
    QString path;
    QString fmt;
    int entries = 0;
    int words = 0;
};

QVector<DiaryEntry> selectEntries(const QVector<DiaryEntry> &entries, const ExportOptions &options = ExportOptions());
ExportResult exportDiary(const QString &path, const QVector<DiaryEntry> &entries, const ExportOptions &options = ExportOptions());

// --------------------------------------------------------------------------
// theme helpers
// --------------------------------------------------------------------------

inline const QString BACKGROUND_COLOR = QStringLiteral("#ffffff");
inline const QString SURFACE_COLOR = QStringLiteral("#f7f7f7");
inline const QString SURFACE_ALT_COLOR = QStringLiteral("#efefef");
inline const QString SELECTION_COLOR = QStringLiteral("#e4e4e4");
inline const QString HOVER_COLOR = QStringLiteral("#f0f0f0");
inline const QString BORDER_COLOR = QStringLiteral("#dcdcdc");
inline const QString BORDER_STRONG_COLOR = QStringLiteral("#b4b4b4");
inline const QString TEXT_COLOR = QStringLiteral("#000000");
inline const QString TEXT_MUTED_COLOR = QStringLiteral("#5a5a5a");
inline const QString TEXT_ON_DARK_COLOR = QStringLiteral("#ffffff");
inline const QString AXIS_COLOR = QStringLiteral("#b4b4b4");

inline const QString THEME_LIGHT = QStringLiteral("light");
inline const QString THEME_DARK = QStringLiteral("dark");
inline const QString THEME_SETTING_KEY = QStringLiteral("appearance/theme");

inline const QString DARK_BACKGROUND_COLOR = QStringLiteral("#25262b");
inline const QString DARK_SURFACE_COLOR = QStringLiteral("#1c1d21");
inline const QString DARK_SURFACE_ALT_COLOR = QStringLiteral("#2f3137");
inline const QString DARK_SELECTION_COLOR = QStringLiteral("#3e424b");
inline const QString DARK_HOVER_COLOR = QStringLiteral("#34373f");
inline const QString DARK_BORDER_COLOR = QStringLiteral("#383a42");
inline const QString DARK_BORDER_STRONG_COLOR = QStringLiteral("#505460");
inline const QString DARK_TEXT_COLOR = QStringLiteral("#e6e8ec");
inline const QString DARK_TEXT_MUTED_COLOR = QStringLiteral("#9ba0aa");
inline const QString DARK_ACCENT_COLOR = QStringLiteral("#d8dce3");
inline const QString DARK_TEXT_ON_ACCENT_COLOR = QStringLiteral("#1c1d21");

inline const QString QT_DATE_FORMAT = QStringLiteral("yyyy-MM-dd");
inline const QString APP_LOCALE = QStringLiteral("en_US");

inline constexpr int BODY_FONT_SIZE = 9;
inline constexpr int WRITING_FONT_SIZE = 10;
inline constexpr int MIN_STYLE_SIZE = 8;
inline constexpr int MAX_STYLE_SIZE = 28;
inline constexpr double DEFAULT_LINE_SPACING = 1.0;
inline constexpr double MIN_LINE_SPACING = 0.8;
inline constexpr double MAX_LINE_SPACING = 3.0;
inline constexpr double LINE_SPACING_STEP = 0.1;
inline constexpr int MIN_LINE_HEIGHT_PX = 8;
inline const QString TITLE_STYLE_PREFIX = QStringLiteral("style/title");
inline const QString BODY_STYLE_PREFIX = QStringLiteral("style/body");

QString currentTheme();
void setCurrentTheme(const QString &theme);
QString loadTheme(QSettings *settings);
void saveTheme(QSettings *settings, const QString &theme);
QMap<QString, QString> themeColors(const QString &theme = QString());
void applyLocale();
void applyRoleFonts(QWidget *root);
void applyTheme(QApplication *app, const QString &theme = QString());
QString formatNumber(int value);
QString formatDecimal(double value);

QDate strToQDate(const QString &text);
QString qdateToStr(const QDate &value);

QStringList resolveFontStack();
QString pickFontFamily();
QFont buildFont(int size = BODY_FONT_SIZE, bool bold = false);

struct TextStyle {
    QString family;
    int size = 0;
    double lineSpacing = 0.0;
    QFont font(int defaultSize, bool bold = false) const;
    int lineHeightPx(int defaultSize) const;
    bool isDefault() const { return family.isEmpty() && size == 0 && lineSpacing == 0.0; }
};

void setTextStyles(const TextStyle &title, const TextStyle &body);
TextStyle titleStyle();
TextStyle bodyStyle();
void resetTextStyles();
std::pair<TextStyle, TextStyle> loadTextStyles(QSettings *settings);
void saveTextStyles(QSettings *settings, const TextStyle &title, const TextStyle &body);
void applyLineHeight(QTextEdit *editor, int lineHeight);
QString buildStyleSheet(const QMap<QString, QString> &c);
const QString STYLE_SHEET();
const QString DARK_STYLE_SHEET();

// --------------------------------------------------------------------------
// UI
// --------------------------------------------------------------------------

inline const QString MODE_SET = QStringLiteral("set");
inline const QString MODE_CHANGE = QStringLiteral("change");
inline const QString MODE_REMOVE = QStringLiteral("remove");
inline const QString MODE_UNLOCK = QStringLiteral("unlock");

class ScrollableDialog : public QDialog {
    Q_OBJECT
public:
    explicit ScrollableDialog(QWidget *parent = nullptr);
    QVBoxLayout *bodyLayout() const { return bodyLayout_; }
    void pinFooter(QWidget *footer);
    void pinFooter(QLayout *footer);
    void finishBody();
    void fitToContent();
    QScrollArea *scrollArea() const { return scroll_; }
    QWidget *contentWidget() const { return content_; }

protected:
    void showEvent(QShowEvent *event) override;
    bool eventFilter(QObject *obj, QEvent *event) override;

private:
    void watchChildren();
    void relaxStretching();
    static QPair<int, int> availableSize();
    QScrollBar *innerScroller(QWidget *obj, int *low, int *high);
    bool scrollBody(int delta);

    QScrollArea *scroll_;
    QWidget *content_;
    QVBoxLayout *bodyLayout_;
    QWidget *filteredWidget_ = nullptr;
    bool watched_ = false;
};

class PasswordDialog : public ScrollableDialog {
    Q_OBJECT
public:
    explicit PasswordDialog(QWidget *parent, const QString &mode = MODE_SET);
    QString mode;
    std::optional<QString> resultPassword;
    std::optional<QString> currentPassword;

private:
    void toggleVisibility(bool visible);
    void onAccept();
    QList<QLineEdit *> passwordEdits() const;
    QLineEdit *firstEdit() const;
    void showError(const QString &message);
    QLineEdit *addPasswordRow(QFormLayout *form, const QString &label);

    QLineEdit *currentEdit = nullptr;
    QLineEdit *passwordEdit = nullptr;
    QLineEdit *confirmEdit = nullptr;
    QCheckBox *showBox = nullptr;
    QLabel *errorLabel = nullptr;
};

std::pair<std::optional<QString>, std::optional<QString>> runPasswordDialog(QWidget *parent, const QString &mode);
std::optional<QString> askOldPassword(QWidget *parent, const QString &title = QStringLiteral("Password Required"));

class SettingsDialog : public ScrollableDialog {
    Q_OBJECT
public:
    explicit SettingsDialog(QWidget *parent, QSettings *settings);
    QSettings *settings;
    QComboBox *themeCombo = nullptr;
    QLabel *previewTitle = nullptr;
    QTextEdit *previewBody = nullptr;
    QPushButton *resetBtn = nullptr;

    struct StyleControls {
        QComboBox *family = nullptr;
        QSpinBox *size = nullptr;
        QDoubleSpinBox *lineSpacing = nullptr;
        int defaultSize = 0;
        void populateFamilies();
        TextStyle current() const;
        void load(const TextStyle &style);
        template<typename Slot>
        void connect(Slot slot) {
            QObject::connect(family, &QComboBox::currentIndexChanged, family, [slot](int){ slot(); });
            QObject::connect(size, &QSpinBox::valueChanged, size, [slot](int){ slot(); });
            QObject::connect(lineSpacing, &QDoubleSpinBox::valueChanged, lineSpacing, [slot](double){ slot(); });
        }
    };
    StyleControls styleTitle;
    StyleControls styleBody;

    std::pair<TextStyle, TextStyle> styles() const;
    void updatePreview();
    void reset();
    void accept() override;

private:
    void buildUi();
    QWidget *buildThemeGroup();
    QWidget *buildGroup(const QString &caption, StyleControls &controls);
    QWidget *buildPreview();
};

bool runSettingsDialog(QWidget *parent, QSettings *settings);

class SyncThread : public QThread {
    Q_OBJECT
public:
    explicit SyncThread(LocalStorage *storage, const QString &direction = QStringLiteral("upload"), QObject *parent = nullptr, bool autoConnect = true);
    LocalStorage *storage;
    QString direction;
    bool autoConnect;
    std::optional<SyncReport> report;

signals:
    void progress(const QString &message);
    void finishedOk(SyncReport report);
    void failed(const QString &message);

protected:
    void run() override;
};

class SyncDialog : public ScrollableDialog {
    Q_OBJECT
public:
    explicit SyncDialog(QWidget *parent, LocalStorage *storage);
    LocalStorage *storage;
    QString statusMessage;
    QLabel *statusLabel = nullptr;
    QLabel *localPathLabel = nullptr;
    QLabel *localCountLabel = nullptr;
    QLabel *remoteLabel = nullptr;
    QLabel *lastTransferLabel = nullptr;
    QLabel *hintLabel = nullptr;
    QPushButton *connectBtn = nullptr;
    QPushButton *disconnectBtn = nullptr;
    QPushButton *openBtn = nullptr;

    void refreshStatus();

private:
    void buildUi();
    QWidget *buildLocalGroup();
    QWidget *buildRemoteGroup();
    QString lastTransferText();
    void connectDrive();
    void disconnectDrive();
    void openFolder();
};

class AnalysisWindow;

class BarChartWidget : public QWidget {
    Q_OBJECT
public:
    explicit BarChartWidget(QWidget *parent = nullptr);
    void setBuckets(const QVector<Bucket> &bucketsDescending, bool noData);
    void clearHover();
    QSize sizeHint() const override { return QSize(600, 300); }

protected:
    void paintEvent(QPaintEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void leaveEvent(QEvent *event) override;

private:
    QVector<Bucket> ordered_;
    bool noData_ = true;
    int hoverIndex_ = -1;
    double hoverWords_ = 0;
    QString hoverLabel_;
};

class AnalysisWindow : public ScrollableDialog {
    Q_OBJECT
public:
    explicit AnalysisWindow(QWidget *parent, std::function<QVector<DiaryEntry>()> entriesProvider);
    std::function<QVector<DiaryEntry>()> entriesProvider;
    QComboBox *periodCombo = nullptr;
    QComboBox *granularityCombo = nullptr;
    QLabel *spanLabel = nullptr;
    QTableWidget *table = nullptr;
    BarChartWidget *chart = nullptr;
    QMap<QString, QLabel *> statLabels;

    void refresh();
    QComboBox *granularityComboWidget() const { return granularityCombo; }

protected:
    void showEvent(QShowEvent *event) override;

private:
    QLabel *hint(const QString &text);
    void buildUi();
    QWidget *buildStatCards();
    QWidget *buildChart();
    QWidget *buildTable();
    void syncPeriodCombo(const QVector<DiaryEntry> &entries);
    void updateChart(const Stats &stats);
    void updateTable(const Stats &stats);
    void rememberSort(int section, Qt::SortOrder order);
    void restoreTableHeight();

    int sortSection_ = 2;
    Qt::SortOrder sortOrder_ = Qt::DescendingOrder;
};

inline const QString IMPORT_WINDOW_TITLE = QStringLiteral("Import from Word");
inline const QString IMPORT_FILE_FILTER = QStringLiteral("Word documents (*.docx *.docm);;All files (*)");
inline constexpr qint64 MAX_WORD_FILE_BYTES = 50LL * 1024 * 1024;
inline constexpr int MAX_PREVIEW_ROWS = 500;

class ReadThread : public QThread {
    Q_OBJECT
public:
    explicit ReadThread(const QString &path, const QString &password, QObject *parent = nullptr);
    QString path;
    QString password;
    QVector<DiaryEntry> entries;

signals:
    void readOk();
    void failed(const QString &message);

protected:
    void run() override;
};

class ImportWindow : public ScrollableDialog {
    Q_OBJECT
public:
    explicit ImportWindow(QWidget *parent, LocalStorage *storage);
    LocalStorage *storage;
    QVector<DiaryEntry> entries;
    std::optional<ImportPlan> plan;
    int imported = 0;
    QString statusMessage;
    bool fileReady = false;
    ReadThread *thread = nullptr;

    QLineEdit *pathEdit = nullptr;
    QLineEdit *passwordEdit = nullptr;
    QCheckBox *showBox = nullptr;
    QPushButton *browseBtn = nullptr;
    QPushButton *previewBtn = nullptr;
    QPushButton *importBtn = nullptr;
    QPushButton *cancelBtn = nullptr;
    QComboBox *policyCombo = nullptr;
    QTableWidget *table = nullptr;
    QLabel *previewLabel = nullptr;
    QLabel *statusLabel = nullptr;
    QLabel *fileHint = nullptr;

    void chooseFile();
    void setPath(const QString &path);
    void preview();
    void runImport();
    void replan();

private:
    void buildUi();
    QWidget *buildFileGroup();
    QWidget *buildPreviewGroup();
    void toggleVisibility(bool visible);
    void describeEncryption(const QString &path);
    void onReadOk();
    void onReadFailed(const QString &message);
    void onReadFinished();
    QString planText() const;
    QString chosenPath() const;
    void fillTable(const QVector<DiaryEntry> &entries);
    void setBusy(bool busy, const QString &message = QString());
    void updateButtons();
};

inline const QString EXPORT_WINDOW_TITLE = QStringLiteral("Export Diary");
inline constexpr int EXPORT_MIN_WIDTH = 680;
inline const QString ENCRYPTED_WARNING = QStringLiteral(
    "Exported files are not encrypted. Anyone who can open the file can read "
    "the diary, even when the diary itself is password protected.");

class ExportThread : public QThread {
    Q_OBJECT
public:
    explicit ExportThread(const QString &path, const QVector<DiaryEntry> &entries, const ExportOptions &options, QObject *parent = nullptr);
    QString path;
    QVector<DiaryEntry> entries;
    ExportOptions options;
    std::optional<ExportResult> result;

signals:
    void exported();
    void failed(const QString &message);

protected:
    void run() override;
};

class ExportDialog : public ScrollableDialog {
    Q_OBJECT
public:
    explicit ExportDialog(QWidget *parent, const QMap<QString, DiaryEntry> &entries, const QSet<QString> &visibleIds, bool encrypted, QSettings *settings);
    QMap<QString, DiaryEntry> entries;
    QSet<QString> visibleIds;
    bool encrypted = false;
    QSettings *settings = nullptr;
    std::optional<ExportResult> result;
    ExportThread *thread = nullptr;

    QComboBox *formatCombo = nullptr;
    QComboBox *scopeCombo = nullptr;
    QWidget *rangeWidget = nullptr;
    QDateEdit *fromEdit = nullptr;
    QDateEdit *toEdit = nullptr;
    QComboBox *sortCombo = nullptr;
    QCheckBox *includeEmptyCheck = nullptr;
    QLineEdit *titleEdit = nullptr;
    QComboBox *fontCombo = nullptr;
    QSpinBox *sizeSpin = nullptr;
    QCheckBox *summaryCheck = nullptr;
    QCheckBox *wordCountCheck = nullptr;
    QCheckBox *metadataCheck = nullptr;
    QComboBox *pageCombo = nullptr;
    QDoubleSpinBox *marginSpin = nullptr;
    QCheckBox *pageBreakCheck = nullptr;
    QCheckBox *headerCheck = nullptr;
    QComboBox *delimiterCombo = nullptr;
    QMap<QString, QCheckBox *> columnBoxes;
    QLineEdit *pathEdit = nullptr;
    QPushButton *browseBtn = nullptr;
    QPushButton *exportBtn = nullptr;
    QPushButton *closeBtn = nullptr;
    QLabel *summaryLabel = nullptr;

    QString firstDate;
    QString lastDate;
    bool autoPath = true;
    bool summaryOk = false;

    void onFormatChanged();
    void onScopeChanged();
    void onPathEdited(const QString &text);
    void updateSummary();
    void updateButtons();
    void choosePath();
    std::optional<QString> targetPath();
    void startExport();
    void onExported();
    void onFailed(const QString &message);
    void onThreadDone();
    void loadPreferences();
    void savePreferences(const ExportOptions &options, const QString &path);
    void reject() override;
    void closeEvent(QCloseEvent *event) override;

private:
    void buildUi();
    QWidget *buildFormatGroup();
    QWidget *buildEntriesGroup();
    QWidget *buildDocumentGroup();
    QWidget *buildPageGroup();
    QWidget *buildCsvGroup();
    QWidget *buildOutputGroup();
    QString defaultPath(const QString &fmt) const;
    ExportOptions options() const;

    QWidget *documentGroup_ = nullptr;
    QWidget *pageGroup_ = nullptr;
    QWidget *csvGroup_ = nullptr;
};

class CalendarGrid : public QWidget {
    Q_OBJECT
public:
    explicit CalendarGrid(QWidget *parent = nullptr);
    static constexpr int HEADER_HEIGHT = 18;
    static constexpr int ROW_HEIGHT = 23;
    static constexpr int ROWS = 6;
    static constexpr int COLS = 7;

    int year;
    int month;
    QDate selectedDate;
    QSet<QString> entryDates;
    int hoverIndex = -1;

    void setMonth(int year, int month);
    void setSelectedDate(const QDate &dateVal);
    void setEntryDates(const QSet<QString> &dates);
    QDate startDate() const;
    QDate cellDate(int index) const;
    int indexAt(const QPointF &pos) const;
    QSize sizeHint() const override;

signals:
    void dateClicked(const QDate &date);
    void dateDoubleClicked(const QDate &date);

protected:
    void mouseMoveEvent(QMouseEvent *event) override;
    void leaveEvent(QEvent *event) override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseDoubleClickEvent(QMouseEvent *event) override;
    void paintEvent(QPaintEvent *event) override;
};

class DiaryCalendarWidget : public QFrame {
    Q_OBJECT
public:
    explicit DiaryCalendarWidget(QWidget *parent = nullptr);
    int year;
    int month;
    QLabel *monthLabel = nullptr;
    QPushButton *prevBtn = nullptr;
    QPushButton *todayBtn = nullptr;
    QPushButton *nextBtn = nullptr;
    CalendarGrid *grid = nullptr;

    void updateHeader();
    void prevMonth();
    void nextMonth();
    void goToday();
    void setEntryDates(const QSet<QString> &dates);
    void setSelectedDate(const QString &dateStr);
    QPair<int, int> displayedYearMonth() const { return {year, month}; }
    QString selectedDateStr() const;

signals:
    void dateSelected(const QString &dateStr);
    void dateDoubleClicked(const QString &dateStr);

private:
    void onGridClicked(const QDate &clicked);
    void onGridDoubleClicked(const QDate &clicked);
};

class MainWindow : public QMainWindow {
    Q_OBJECT
public:
    explicit MainWindow(LocalStorage *storage = nullptr);
    LocalStorage *storage;
    QSettings *settings;
    QMap<QString, DiaryEntry> entries;
    QString currentId;
    bool dirty = false;
    bool loading = false;
    bool syncing = false;
    QString savedTitle;
    QString savedBody;
    QString savedDate;
    std::optional<DiaryEntry> baseline;
    bool refreshQueued = false;
    bool applyingLineHeight = false;
    QSet<QString> expandedGroups;
    bool treeInitialized = false;
    QString currentIdRestore;

    DiaryCalendarWidget *calendar = nullptr;
    QLineEdit *searchEdit = nullptr;
    QComboBox *sortCombo = nullptr;
    QPushButton *expandAllBtn = nullptr;
    QPushButton *viewToggleBtn = nullptr;
    QStackedWidget *dirStack = nullptr;
    QTreeWidget *treeWidget = nullptr;
    QListWidget *listWidget = nullptr;
    QLabel *countLabel = nullptr;
    QDateEdit *dateEdit = nullptr;
    QLineEdit *titleEdit = nullptr;
    QLabel *saveButton = nullptr;
    QPushButton *saveBtn = nullptr;
    QPushButton *deleteBtn = nullptr;
    QTextEdit *editor = nullptr;
    QLabel *wordCountLabel = nullptr;
    QLabel *statusLeft = nullptr;
    QLabel *statusRight = nullptr;
    QLabel *toolbarHint = nullptr;
    QSplitter *splitter = nullptr;
    QWidget *listPanel = nullptr;
    QToolBar *toolbar = nullptr;
    QAction *actionNew = nullptr;
    QAction *actionAnalysis = nullptr;
    QAction *actionExport = nullptr;
    QAction *actionRandom = nullptr;
    QAction *actionSettings = nullptr;
    QAction *actionUpload = nullptr;
    QAction *actionDownload = nullptr;
    QAction *actionSyncSettings = nullptr;
    QAction *actionSecurity = nullptr;
    SyncThread *syncThread = nullptr;
    AnalysisWindow *analysisWindow = nullptr;

    void newEntry();
    bool saveCurrent();
    void openAnalysis();
    AnalysisWindow *analysisWindowPtr() const { return analysisWindow; }
    void openExportDialog();
    void openSettingsDialog();
    void openSecurityDialog();
    void openSyncDialog();
    void startTransfer(const QString &direction);
    void applyTextStyles();

protected:
    void closeEvent(QCloseEvent *event) override;
    void showEvent(QShowEvent *event) override;

private:
    void buildToolbar();
    void buildCentral();
    QWidget *buildListPanel();
    QWidget *buildEditorPanel();
    void buildStatusbar();
    void buildShortcuts();
    void restoreState();
    void restoreSidebarWidth();
    void saveSidebarWidth();
    void setDirectoryView(const QString &mode);
    void toggleDirectoryView();
    void toggleExpandAll();
    QVector<DiaryEntry> visibleEntries();
    void refreshList();
    void rebuildTree(const QVector<DiaryEntry> &visible, const QString &previousId);
    void onTreeItemExpanded(QTreeWidgetItem *item);
    void onTreeItemCollapsed(QTreeWidgetItem *item);
    void onTreeSelectionChanged(QTreeWidgetItem *current, QTreeWidgetItem *previous);
    void onTreeDoubleClicked(QTreeWidgetItem *item, int column);
    void onCalendarDateSelected(const QString &dateStr);
    void onCalendarDateDoubleClicked(const QString &dateStr);
    void onSortChanged();
    void onSelectionChanged(QListWidgetItem *current, QListWidgetItem *previous);
    void selectListOnly(const QString &entryId);
    void selectTreeOnly(const QString &entryId);
    void selectItem(const QString &entryId);
    void openInitialEntry();
    void snapshotBaseline(const DiaryEntry &entry);
    void setEditorText(const QString &text);
    void loadEntry(const QString &entryId);
    DiaryEntry *currentEntry();
    void onDateEdited();
    void onTitleEdited();
    void onBodyChanged();
    static bool composing();
    void applyBodyLineHeight();
    void markDirty(bool refreshList = false, bool updateFooter = true);
    void updateCurrentRow();
    void queueRefresh();
    void runQueuedRefresh();
    void deleteCurrent();
    void randomEntry();
    void clearEditor();
    void discardIfBlank();
    bool confirmDiscard();
    void revertUnsaved();
    void dropUnsavedEntry(const QString &entryId);
    void updateWordCount();
    void updateFooter();
    void focusEditor();
    void setStatus(const QString &message);
    void setPassword();
    void changePassword();
    void removePassword();
    void reloadAfterEncryptionChange();
    void showEncryptionInfo();
    bool confirmDownload();
    void setTransferEnabled(bool enabled);
    void onSyncDone(const SyncReport &report);
    bool openDownloadedDiary(const SyncReport &report);
    void onSyncFailed(const QString &message);
    void onSyncThreadDone();
    QTimer *listRefreshTimer = nullptr;
    QTimer *wordCountTimer = nullptr;
    QTimer *lineHeightTimer = nullptr;
};

bool unlockStorage(LocalStorage &storage, QWidget *parent = nullptr);

// Screenshot entry (implemented in main.cpp)
int screenshotMain(const QStringList &args);
