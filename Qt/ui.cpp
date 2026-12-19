#include "app.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QDir>
#include <QtCore/QFileInfo>
#include <QtCore/QMetaObject>
#include <QtCore/QMimeData>
#include <QtCore/QPoint>
#include <QtCore/QRandomGenerator>
#include <QtCore/QSettings>
#include <QtCore/QSignalBlocker>
#include <QtCore/QSize>
#include <QtCore/QStandardPaths>
#include <QtCore/QTimer>
#include <QtCore/QVariant>
#include <QtGui/QAction>
#include <QtGui/QCloseEvent>
#include <QtGui/QColor>
#include <QtGui/QFontDatabase>
#include <QtGui/QFontMetrics>
#include <QtGui/QGuiApplication>
#include <QtGui/QInputMethod>
#include <QtGui/QKeySequence>
#include <QtGui/QMouseEvent>
#include <QtGui/QPainter>
#include <QtGui/QPalette>
#include <QtGui/QPaintEvent>
#include <QtGui/QPen>
#include <QtGui/QScreen>
#include <QtGui/QShowEvent>
#include <QtGui/QTextBlock>
#include <QtGui/QTextBlockFormat>
#include <QtGui/QTextCursor>
#include <QtGui/QTextDocument>
#include <QtGui/QWheelEvent>
#include <QtWidgets/QAbstractItemView>
#include <QtWidgets/QAbstractScrollArea>
#include <QtWidgets/QApplication>
#include <QtWidgets/QCheckBox>
#include <QtWidgets/QComboBox>
#include <QtWidgets/QDateEdit>
#include <QtWidgets/QDialogButtonBox>
#include <QtWidgets/QDoubleSpinBox>
#include <QtWidgets/QFileDialog>
#include <QtWidgets/QFormLayout>
#include <QtWidgets/QFrame>
#include <QtWidgets/QGridLayout>
#include <QtWidgets/QGroupBox>
#include <QtWidgets/QHBoxLayout>
#include <QtWidgets/QHeaderView>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QListWidget>
#include <QtWidgets/QListWidgetItem>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QMessageBox>
#include <QtWidgets/QPushButton>
#include <QtWidgets/QScrollArea>
#include <QtWidgets/QScrollBar>
#include <QtWidgets/QSizePolicy>
#include <QtWidgets/QSpinBox>
#include <QtWidgets/QSplitter>
#include <QtWidgets/QStackedWidget>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QStyle>
#include <QtWidgets/QTableWidget>
#include <QtWidgets/QTableWidgetItem>
#include <QtWidgets/QTextEdit>
#include <QtWidgets/QToolBar>
#include <QtWidgets/QTreeWidget>
#include <QtWidgets/QTreeWidgetItem>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <algorithm>
#include <cmath>
#include <functional>

// --------------------------------------------------------------------------
// theme helpers
// --------------------------------------------------------------------------

static const QMap<QString, QString> &themeLabels() {
    static const QMap<QString, QString> labels = {
        {THEME_LIGHT, QStringLiteral("Light")},
        {THEME_DARK, QStringLiteral("Dark")},
    };
    return labels;
}

static const QMap<QString, int> &roleSizes() {
    static const QMap<QString, int> sizes = {
        {QStringLiteral("title"), 14},
        {QStringLiteral("subtitle"), 9},
        {QStringLiteral("statValue"), 14},
        {QStringLiteral("heading"), 12},
    };
    return sizes;
}

static QString g_currentTheme = THEME_LIGHT;

QString currentTheme() { return g_currentTheme; }

void setCurrentTheme(const QString &theme) {
    g_currentTheme = (theme == THEME_DARK) ? THEME_DARK : THEME_LIGHT;
}

QString loadTheme(QSettings *settings) {
    if (!settings) return THEME_LIGHT;
    QString val = settings->value(THEME_SETTING_KEY, THEME_LIGHT).toString().trimmed().toLower();
    if (val.isEmpty()) val = THEME_LIGHT;
    return val == THEME_DARK ? THEME_DARK : THEME_LIGHT;
}

void saveTheme(QSettings *settings, const QString &theme) {
    if (!settings) return;
    settings->setValue(THEME_SETTING_KEY, theme == THEME_DARK ? THEME_DARK : THEME_LIGHT);
    settings->sync();
}

QMap<QString, QString> themeColors(const QString &theme) {
    QString active = theme.isEmpty() ? g_currentTheme : theme;
    if (active == THEME_DARK) {
        return {
            {QStringLiteral("bg"), DARK_BACKGROUND_COLOR},
            {QStringLiteral("surface"), DARK_SURFACE_COLOR},
            {QStringLiteral("surface_alt"), DARK_SURFACE_ALT_COLOR},
            {QStringLiteral("selection"), DARK_SELECTION_COLOR},
            {QStringLiteral("hover"), DARK_HOVER_COLOR},
            {QStringLiteral("border"), DARK_BORDER_COLOR},
            {QStringLiteral("border_strong"), DARK_BORDER_STRONG_COLOR},
            {QStringLiteral("text"), DARK_TEXT_COLOR},
            {QStringLiteral("text_muted"), DARK_TEXT_MUTED_COLOR},
            {QStringLiteral("accent"), DARK_ACCENT_COLOR},
            {QStringLiteral("text_on_accent"), DARK_TEXT_ON_ACCENT_COLOR},
            {QStringLiteral("btn_hover"), QStringLiteral("#c5cad3")},
            {QStringLiteral("btn_pressed"), QStringLiteral("#b3b8c2")},
        };
    }
    return {
        {QStringLiteral("bg"), BACKGROUND_COLOR},
        {QStringLiteral("surface"), SURFACE_COLOR},
        {QStringLiteral("surface_alt"), SURFACE_ALT_COLOR},
        {QStringLiteral("selection"), SELECTION_COLOR},
        {QStringLiteral("hover"), HOVER_COLOR},
        {QStringLiteral("border"), BORDER_COLOR},
        {QStringLiteral("border_strong"), BORDER_STRONG_COLOR},
        {QStringLiteral("text"), TEXT_COLOR},
        {QStringLiteral("text_muted"), TEXT_MUTED_COLOR},
        {QStringLiteral("accent"), TEXT_COLOR},
        {QStringLiteral("text_on_accent"), TEXT_ON_DARK_COLOR},
        {QStringLiteral("btn_hover"), QStringLiteral("#242424")},
        {QStringLiteral("btn_pressed"), QStringLiteral("#3d3d3d")},
    };
}

void applyLocale() {
    QLocale::setDefault(QLocale(APP_LOCALE));
}

QDate strToQDate(const QString &text) {
    return QDate::fromString(text, Qt::ISODate);
}

QString qdateToStr(const QDate &value) {
    return value.toString(Qt::ISODate);
}

static QStringList resolveFontStackImpl() {
    static QStringList stack;
    static bool resolved = false;
    if (resolved) return stack;
    const QString forced = qEnvironmentVariable("MYDIARY_FONT").trimmed();
    if (!forced.isEmpty()) {
        resolved = true;
        stack = {forced};
        return stack;
    }
    const QStringList preferred = {
        QStringLiteral("Arial"), QStringLiteral("Helvetica"), QStringLiteral("Liberation Sans"),
        QStringLiteral("Segoe UI"), QStringLiteral("DejaVu Sans"), QStringLiteral("Times New Roman"),
    };
    const QStringList cjk = {
        QStringLiteral("Microsoft YaHei UI"), QStringLiteral("Microsoft YaHei"),
        QStringLiteral("PingFang SC"), QStringLiteral("Noto Sans CJK SC"),
        QStringLiteral("Source Han Sans SC"), QStringLiteral("Hiragino Sans GB"),
        QStringLiteral("SimHei"), QStringLiteral("SimSun"), QStringLiteral("Songti SC"),
    };
    const QStringList wanted = preferred + cjk;
    if (!qobject_cast<QApplication *>(QCoreApplication::instance())) {
        return wanted;
    }
    const QStringList installedList = QFontDatabase::families();
    if (installedList.isEmpty()) return wanted;
    const QSet<QString> installed(installedList.begin(), installedList.end());
    QStringList filtered;
    for (const QString &name : wanted) {
        if (installed.contains(name)) filtered << name;
    }
    if (filtered.isEmpty()) {
        QString def = QFont().defaultFamily();
        if (def.isEmpty()) def = QStringLiteral("Arial");
        filtered << def;
    }
    resolved = true;
    stack = filtered;
    return stack;
}

QStringList resolveFontStack() { return resolveFontStackImpl(); }

QString pickFontFamily() { return resolveFontStackImpl().first(); }

QFont buildFont(int size, bool bold) {
    QFont font;
    font.setFamilies(resolveFontStackImpl());
    font.setPointSize(size);
    font.setBold(bold);
    return font;
}

QFont TextStyle::font(int defaultSize, bool bold) const {
    QFont f = buildFont(size ? size : defaultSize, bold);
    if (!family.isEmpty()) {
        QStringList families;
        families << family << resolveFontStackImpl();
        f.setFamilies(families);
    }
    return f;
}

int TextStyle::lineHeightPx(int defaultSize) const {
    if (lineSpacing <= 0) return 0;
    QFont f = font(defaultSize);
    QFontMetrics metrics(f);
    int value = int(std::llround(metrics.lineSpacing() * lineSpacing));
    return std::max(MIN_LINE_HEIGHT_PX, value);
}

static TextStyle g_titleStyle;
static TextStyle g_bodyStyle;

void setTextStyles(const TextStyle &title, const TextStyle &body) {
    g_titleStyle = title;
    g_bodyStyle = body;
}

TextStyle titleStyle() { return g_titleStyle; }
TextStyle bodyStyle() { return g_bodyStyle; }
void resetTextStyles() { setTextStyles(TextStyle(), TextStyle()); }

static int styleIntValue(const QVariant &value, int fallback) {
    if (!value.isValid() || value.isNull()) return fallback;
    bool ok = false;
    int i = value.toString().trimmed().toInt(&ok);
    if (ok) return i;
    double d = value.toString().trimmed().toDouble(&ok);
    if (ok) return int(d);
    return fallback;
}

static double styleDoubleValue(const QVariant &value, double fallback) {
    if (!value.isValid() || value.isNull()) return fallback;
    bool ok = false;
    double d = value.toString().trimmed().toDouble(&ok);
    if (ok) return d;
    return fallback;
}

std::pair<TextStyle, TextStyle> loadTextStyles(QSettings *settings) {
    auto read = [settings](const QString &prefix) {
        TextStyle style;
        if (!settings) return style;
        style.family = settings->value(prefix + QStringLiteral("/family"), QString()).toString();
        style.size = styleIntValue(settings->value(prefix + QStringLiteral("/size")), 0);
        style.lineSpacing = styleDoubleValue(settings->value(prefix + QStringLiteral("/line_spacing")), 0.0);
        return style;
    };
    TextStyle title = read(TITLE_STYLE_PREFIX);
    TextStyle body = read(BODY_STYLE_PREFIX);
    title.size = std::min(std::max(title.size, 0), MAX_STYLE_SIZE);
    title.lineSpacing = std::min(std::max(title.lineSpacing, 0.0), MAX_LINE_SPACING);
    body.size = std::min(std::max(body.size, 0), MAX_STYLE_SIZE);
    body.lineSpacing = std::min(std::max(body.lineSpacing, 0.0), MAX_LINE_SPACING);
    return {title, body};
}

void saveTextStyles(QSettings *settings, const TextStyle &title, const TextStyle &body) {
    if (!settings) return;
    const QList<QPair<QString, TextStyle>> pairs = {
        {TITLE_STYLE_PREFIX, title},
        {BODY_STYLE_PREFIX, body},
    };
    for (const auto &pair : pairs) {
        settings->setValue(pair.first + QStringLiteral("/family"), pair.second.family);
        settings->setValue(pair.first + QStringLiteral("/size"), pair.second.size);
        settings->setValue(pair.first + QStringLiteral("/line_spacing"), pair.second.lineSpacing);
    }
    settings->sync();
}

void applyLineHeight(QTextEdit *editor, int lineHeight) {
    if (!editor) return;
    const qreal height = lineHeight ? qreal(lineHeight) : 0.0;
    const int mode = lineHeight ? int(QTextBlockFormat::FixedHeight) : int(QTextBlockFormat::SingleHeight);
    QTextDocument *document = editor->document();
    QTextBlock block = document->begin();
    while (block.isValid()) {
        QTextBlockFormat current = block.blockFormat();
        if (int(current.lineHeightType()) != mode || std::abs(current.lineHeight() - height) > 0.01) {
            QTextCursor cursor(block);
            QTextBlockFormat fmt = current;
            fmt.setLineHeight(height, mode);
            cursor.setBlockFormat(fmt);
        }
        block = block.next();
    }
}

static QString groupDigits(const QString &digits) {
    QString out;
    int count = 0;
    for (int i = digits.size() - 1; i >= 0; --i) {
        out.prepend(digits.at(i));
        ++count;
        if (count % 3 == 0 && i > 0) out.prepend(QLatin1Char(','));
    }
    return out;
}

QString formatNumber(int value) {
    const qint64 v = value;
    const QString digits = groupDigits(QString::number(v < 0 ? -v : v));
    return v < 0 ? QStringLiteral("-") + digits : digits;
}

QString formatDecimal(double value) {
    QString text = QString::number(value, 'f', 1);
    bool negative = text.startsWith(QLatin1Char('-'));
    if (negative) text.remove(0, 1);
    const int dot = text.indexOf(QLatin1Char('.'));
    QString whole = dot >= 0 ? text.left(dot) : text;
    QString frac = dot >= 0 ? text.mid(dot) : QStringLiteral(".0");
    return (negative ? QStringLiteral("-") : QString()) + groupDigits(whole) + frac;
}

QString buildStyleSheet(const QMap<QString, QString> &c) {
    QString sheet = QString::fromUtf8(R"QSS(
QMainWindow, QDialog {
    background: {surface}; color: {text};
}
QWidget {
    color: {text};
    font-size: {BODY_FONT_SIZE}pt;
}

/* --- toolbar --- */
QToolBar {
    background: {bg};
    border: none;
    border-bottom: 1px solid {border};
    padding: 6px 12px;
    spacing: 6px;
}
QToolBar QToolButton {
    background: {bg};
    color: {text};
    border: 1px solid {border};
    border-radius: 6px;
    padding: 5px 12px;
    margin: 0 1px;
    font-weight: 500;
}
QToolBar QToolButton:hover {
    background: {hover}; border-color: {border_strong};
}
QToolBar QToolButton:pressed { background: {selection}; }
QToolBar QToolButton:disabled {
    background: {surface}; color: {text_muted};
    border-color: {border};
}
QToolBar::separator {
    background: {border}; width: 1px; margin: 4px 6px;
}

/* --- text inputs ---
   QTextEdit appears in the selector list because the body editor is one, and
   the role rules below set point sizes in code rather than here, so that a
   size chosen in Settings is not overwritten by the style sheet. */
QLineEdit, QDateEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: {bg};
    color: {text};
    border: 1px solid {border};
    border-radius: 6px;
    padding: 4px 8px;
    selection-background-color: {selection};
    selection-color: {text};
}
QLineEdit:hover, QDateEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {
    border-color: {border_strong};
}
QLineEdit:focus, QDateEdit:focus, QPlainTextEdit:focus,
QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid {accent};
}
QLineEdit:disabled, QDateEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    background: {surface}; color: {text_muted};
}
/* The entry title reads as a document heading rather than a form field. The
   family, size and weight come from apply_role_fonts() so Settings can change
   them; only the padding and border are decided here. */
QLineEdit[role="heading"] {
    font-weight: bold;
    padding: 5px 8px;
    border-radius: 6px;
}
/* Diary text gets a touch more size, since it is what gets read. */
QPlainTextEdit[role="writing"], QTextEdit[role="writing"] {
    padding: 12px 14px;
    border-radius: 8px;
}
QComboBox::drop-down { border: none; width: 18px; }
QComboBox::down-arrow {
    width: 0; height: 0;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {text};
    margin-right: 7px;
}
QComboBox QAbstractItemView {
    background: {bg};
    color: {text};
    border: 1px solid {border_strong};
    border-radius: 6px;
    padding: 4px;
    outline: none;
    selection-background-color: {selection};
    selection-color: {text};
}

/* --- entry list & directory tree --- */
QListWidget, QTreeWidget {
    background: {bg};
    color: {text};
    border: 1px solid {border};
    border-radius: 8px;
    outline: none;
    padding: 3px;
}
QTreeWidget {
    show-decoration-selected: 1;
}
QListWidget::item {
    padding: 4px 7px;
    border-radius: 5px;
    color: {text};
    border-left: 2px solid transparent;
}
QTreeWidget::item {
    padding: 3px 4px;
    border-radius: 4px;
    color: {text};
}
QListWidget::item:hover, QTreeWidget::item:hover {
    background: {hover}; color: {text};
}
QTreeWidget::branch:hover {
    background: {hover};
}
QListWidget::item:selected {
    background: {selection};
    color: {text};
    border-left: 2px solid {accent};
}
QTreeWidget::item:selected {
    background: {selection};
    color: {text};
}
QTreeWidget::branch:selected {
    background: {selection};
}
QListWidget::item:selected:hover, QTreeWidget::item:selected:hover {
    background: {selection}; color: {text};
}

/* --- cards & dividers --- */
QFrame[role="card"] {
    background: {bg};
    border: 1px solid {border};
    border-radius: 8px;
}
QFrame[role="divider"] {
    background: {border};
    border: none;
}

/* --- buttons --- */
QPushButton {
    background: {accent};
    color: {text_on_accent};
    border: 1px solid {accent};
    border-radius: 6px;
    padding: 5px 14px;
    font-weight: 600;
}
QPushButton:hover { background: {btn_hover}; border-color: {btn_hover}; }
QPushButton:pressed { background: {btn_pressed}; }
QPushButton:disabled {
    background: {surface};
    color: {text_muted};
    border-color: {border};
}
QPushButton[flat="true"] {
    background: {bg};
    color: {text};
    border: 1px solid {border_strong};
    font-weight: 600;
}
QPushButton[flat="true"]:hover {
    background: {hover}; border-color: {accent};
}
QPushButton[danger="true"] {
    background: {bg};
    color: {text};
    border: 1px solid {accent};
}
QPushButton[danger="true"]:hover { background: {accent}; color: {text_on_accent}; }
QPushButton[role="iconBtn"] {
    background: {bg};
    color: {text};
    border: 1px solid {border};
    border-radius: 5px;
    padding: 2px 7px;
    font-weight: 600;
}
QPushButton[role="iconBtn"]:hover {
    background: {hover}; border-color: {border_strong};
}
QPushButton[role="iconBtn"]:pressed {
    background: {selection};
}

/* --- containers --- */
QGroupBox {
    background: {bg};
    color: {text};
    border: 1px solid {border};
    border-radius: 8px;
    margin-top: 11px;
    padding: 10px 9px 9px 9px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 9px;
    padding: 1px 6px;
    color: {text};
    font-weight: 600;
}
QTabWidget::pane {
    border: 1px solid {border};
    border-radius: 8px;
    background: {bg};
    top: -1px;
}
QTabBar::tab {
    background: {surface};
    color: {text_muted};
    padding: 5px 13px;
    border: 1px solid {border};
    border-bottom: 2px solid transparent;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background: {bg};
    color: {text};
    border-bottom: 2px solid {accent};
}
QTabBar::tab:hover:!selected { background: {hover}; }

/* --- tables --- */
QTableWidget {
    background: {bg};
    color: {text};
    border: 1px solid {border};
    border-radius: 8px;
    gridline-color: {surface_alt};
    alternate-background-color: {surface};
    selection-background-color: {selection};
    selection-color: {text};
}
QHeaderView::section {
    background: {surface_alt};
    color: {text};
    border: none;
    border-bottom: 2px solid {accent};
    padding: 5px 8px;
    font-weight: 600;
}

/* --- labels ---
   Point sizes per role are applied by apply_role_fonts() because the font
   database cannot be queried while this module is imported. */
QLabel { background: transparent; color: {text}; }
QLabel[role="title"] { font-weight: bold; color: {text}; }
QLabel[role="subtitle"] { color: {text_muted}; font-weight: 600; }
QLabel[role="hint"] { color: {text_muted}; }
QLabel[role="error"] { color: {text}; font-weight: 600; }
QLabel[role="statValue"] { font-weight: bold; color: {text}; }
QLabel[role="statLabel"] { color: {text_muted}; }
QLabel[role="badge"] {
    background: {surface_alt}; color: {text};
    border: 1px solid {border};
    border-radius: 5px; padding: 2px 8px;
}

/* --- status / progress --- */
QStatusBar {
    background: {surface};
    color: {text_muted};
    border-top: 1px solid {border};
}
QStatusBar::item { border: none; }
QProgressBar {
    border: 1px solid {border};
    border-radius: 6px;
    background: {bg};
    color: {text};
    text-align: center;
    font-weight: 600;
}
QProgressBar::chunk {
    background: {accent}; border-radius: 4px;
}

/* --- misc --- */
QCheckBox, QRadioButton { color: {text}; background: transparent; }
QCheckBox::indicator, QRadioButton::indicator { width: 13px; height: 13px; }
QMenu {
    background: {bg};
    color: {text};
    border: 1px solid {border_strong};
    border-radius: 6px;
    padding: 4px;
}
QMenu::item { padding: 5px 18px; border-radius: 4px; }
QMenu::item:selected { background: {selection}; color: {text}; }
QMenu::separator { height: 1px; background: {border}; margin: 3px 6px; }
QScrollBar:vertical { background: transparent; width: 7px; margin: 2px; }
QScrollBar::handle:vertical {
    background: {border_strong}; border-radius: 3px; min-height: 24px;
}
QScrollBar::handle:vertical:hover { background: {text_muted}; }
QScrollBar:horizontal { background: transparent; height: 7px; margin: 2px; }
QScrollBar::handle:horizontal {
    background: {border_strong}; border-radius: 3px; min-width: 24px;
}
QScrollBar::handle:horizontal:hover { background: {text_muted}; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip {
    background: {accent}; color: {text_on_accent};
    border: none; border-radius: 4px; padding: 4px 8px;
}
QSplitter::handle { background: {border}; }
QSplitter::handle:horizontal { width: 2px; }
QSplitter::handle:vertical { height: 2px; }
)QSS");
    for (auto it = c.constBegin(); it != c.constEnd(); ++it) {
        sheet.replace(QStringLiteral("{") + it.key() + QStringLiteral("}"), it.value());
    }
    sheet.replace(QStringLiteral("{BODY_FONT_SIZE}"), QString::number(BODY_FONT_SIZE));
    return sheet;
}

const QString STYLE_SHEET() {
    static const QString sheet = buildStyleSheet(themeColors(THEME_LIGHT));
    return sheet;
}

const QString DARK_STYLE_SHEET() {
    static const QString sheet = buildStyleSheet(themeColors(THEME_DARK));
    return sheet;
}

void applyRoleFonts(QWidget *root) {
    if (!root) return;
    const bool usesUserStyle = !(titleStyle().isDefault() && bodyStyle().isDefault());
    const QList<QWidget *> widgets = root->findChildren<QWidget *>();
    for (QWidget *widget : widgets) {
        const QString role = widget->property("role").toString();
        int size = 0;
        bool bold = false;
        if (role == QLatin1String("writing")) {
            size = WRITING_FONT_SIZE;
            bold = false;
        } else if (roleSizes().contains(role)) {
            size = roleSizes().value(role);
            bold = role != QLatin1String("subtitle");
        } else {
            continue;
        }
        if (usesUserStyle && (role == QLatin1String("writing") || role == QLatin1String("heading"))) {
            const TextStyle style = role == QLatin1String("writing") ? bodyStyle() : titleStyle();
            widget->setFont(style.font(size, bold));
        } else {
            widget->setFont(buildFont(size, bold));
        }
    }
    const QStringList stack = resolveFontStackImpl();
    for (QWidget *widget : widgets) {
        const QString role = widget->property("role").toString();
        if (roleSizes().contains(role) || role == QLatin1String("writing")) continue;
        QFont font = widget->font();
        if (font.families() == stack) continue;
        font.setFamilies(stack);
        widget->setFont(font);
    }
    QFont font = root->font();
    font.setFamilies(stack);
    root->setFont(font);
}

void applyTheme(QApplication *app, const QString &theme) {
    applyLocale();
    if (!theme.isEmpty()) setCurrentTheme(theme);
    if (!app) return;
    const QString active = currentTheme();
    const QMap<QString, QString> c = themeColors(active);
    app->setFont(buildFont(BODY_FONT_SIZE));
    app->setStyleSheet(active == THEME_DARK ? DARK_STYLE_SHEET() : STYLE_SHEET());
    QPalette palette = app->palette();
    const QColor muted(c.value(QStringLiteral("text_muted")));
    const QColor bg(c.value(QStringLiteral("bg")));
    const QColor fg(c.value(QStringLiteral("text")));
    const QColor soft(c.value(QStringLiteral("selection")));
    const QColor accent(c.value(QStringLiteral("accent")));
    const QColor onAccent(c.value(QStringLiteral("text_on_accent")));
    palette.setColor(QPalette::Window, QColor(c.value(QStringLiteral("surface"))));
    palette.setColor(QPalette::WindowText, fg);
    palette.setColor(QPalette::Base, bg);
    palette.setColor(QPalette::AlternateBase, QColor(c.value(QStringLiteral("surface"))));
    palette.setColor(QPalette::Text, fg);
    palette.setColor(QPalette::Button, accent);
    palette.setColor(QPalette::ButtonText, onAccent);
    palette.setColor(QPalette::Highlight, soft);
    palette.setColor(QPalette::HighlightedText, fg);
    palette.setColor(QPalette::ToolTipBase, accent);
    palette.setColor(QPalette::ToolTipText, onAccent);
    palette.setColor(QPalette::PlaceholderText, muted);
    palette.setColor(QPalette::Disabled, QPalette::WindowText, muted);
    palette.setColor(QPalette::Disabled, QPalette::Text, muted);
    palette.setColor(QPalette::Disabled, QPalette::ButtonText, muted);
    palette.setColor(QPalette::Disabled, QPalette::HighlightedText, fg);
    app->setPalette(palette);
}

static void repolish(QWidget *widget) {
    if (!widget) return;
    if (widget->style()) {
        widget->style()->unpolish(widget);
        widget->style()->polish(widget);
    }
    widget->update();
}

// --------------------------------------------------------------------------
// ScrollableDialog
// --------------------------------------------------------------------------

ScrollableDialog::ScrollableDialog(QWidget *parent) : QDialog(parent) {
    scroll_ = new QScrollArea(this);
    scroll_->setWidgetResizable(true);
    scroll_->setFrameShape(QFrame::NoFrame);
    scroll_->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);

    content_ = new QWidget();
    bodyLayout_ = new QVBoxLayout(content_);
    bodyLayout_->setContentsMargins(16, 16, 16, 16);
    bodyLayout_->setSpacing(12);
    scroll_->setWidget(content_);

    QVBoxLayout *root = new QVBoxLayout(this);
    root->setContentsMargins(0, 0, 0, 0);
    root->setSpacing(0);
    root->addWidget(scroll_, 1);
}

void ScrollableDialog::pinFooter(QWidget *footer) {
    QVBoxLayout *root = qobject_cast<QVBoxLayout *>(layout());
    if (root) root->addWidget(footer);
}

void ScrollableDialog::pinFooter(QLayout *footer) {
    QVBoxLayout *root = qobject_cast<QVBoxLayout *>(layout());
    if (root) root->addLayout(footer);
}

void ScrollableDialog::finishBody() {
    watchChildren();
    relaxStretching();
    fitToContent();
    QTimer::singleShot(0, this, [this]() { fitToContent(); });
}

void ScrollableDialog::watchChildren() {
    if (watched_) return;
    watched_ = true;
    installEventFilter(this);
    scroll_->viewport()->installEventFilter(this);
    content_->installEventFilter(this);
    const QList<QWidget *> children = content_->findChildren<QWidget *>();
    for (QWidget *widget : children) {
        widget->installEventFilter(this);
        if (QAbstractScrollArea *area = qobject_cast<QAbstractScrollArea *>(widget)) {
            area->viewport()->installEventFilter(this);
        }
    }
}

void ScrollableDialog::relaxStretching() {
    const QList<QWidget *> children = content_->findChildren<QWidget *>();
    for (QWidget *widget : children) {
        QSizePolicy policy = widget->sizePolicy();
        const QSizePolicy::Policy vertical = policy.verticalPolicy();
        if (vertical == QSizePolicy::Expanding || vertical == QSizePolicy::MinimumExpanding) {
            policy.setVerticalPolicy(QSizePolicy::Preferred);
            widget->setSizePolicy(policy);
        }
        widget->updateGeometry();
    }
}

QPair<int, int> ScrollableDialog::availableSize() {
    QScreen *screen = QApplication::primaryScreen();
    if (!screen) return {1600, 1200};
    const QRect area = screen->availableGeometry();
    return {int(area.width() * 0.88), int(area.height() * 0.88)};
}

void ScrollableDialog::fitToContent() {
    for (QLayout *l : {layout(), content_->layout()}) {
        if (l) {
            l->invalidate();
            l->activate();
        }
    }
    content_->adjustSize();
    const QSize hint = content_->sizeHint();
    const QPair<int, int> avail = availableSize();
    resize(std::max(minimumWidth(), std::min(hint.width(), avail.first)),
           std::max(minimumHeight(), std::min(hint.height(), avail.second)));
}

void ScrollableDialog::showEvent(QShowEvent *event) {
    QDialog::showEvent(event);
    fitToContent();
    QTimer::singleShot(0, this, [this]() { fitToContent(); });
}

QScrollBar *ScrollableDialog::innerScroller(QWidget *obj, int *low, int *high) {
    QWidget *node = obj;
    while (node && node != this && node != scroll_) {
        if (QAbstractScrollArea *area = qobject_cast<QAbstractScrollArea *>(node)) {
            QScrollBar *bar = area->verticalScrollBar();
            if (bar && bar->maximum() > bar->minimum()) {
                if (low) *low = bar->minimum();
                if (high) *high = bar->maximum();
                return bar;
            }
        }
        node = node->parentWidget();
    }
    return nullptr;
}

bool ScrollableDialog::scrollBody(int delta) {
    QScrollBar *bar = scroll_->verticalScrollBar();
    const int step = bar->singleStep() ? bar->singleStep() : 20;
    const int before = bar->value();
    bar->setValue(before + delta * step * 3);
    return bar->value() != before;
}

bool ScrollableDialog::eventFilter(QObject *obj, QEvent *event) {
    if (event && event->type() == QEvent::Wheel) {
        QWheelEvent *wheel = static_cast<QWheelEvent *>(event);
        int delta = wheel->angleDelta().y();
        if (!delta) delta = wheel->pixelDelta().y();
        if (delta) {
            int low = 0;
            int high = 0;
            QWidget *widget = qobject_cast<QWidget *>(obj);
            QScrollBar *bar = innerScroller(widget, &low, &high);
            if (bar) {
                const bool atTop = bar->value() <= low;
                const bool atBottom = bar->value() >= high;
                if ((delta < 0 && !atTop) || (delta > 0 && !atBottom)) return false;
            }
            if (scrollBody(delta)) {
                wheel->accept();
                return true;
            }
        }
    }
    return QDialog::eventFilter(obj, event);
}

// --------------------------------------------------------------------------
// PasswordDialog
// --------------------------------------------------------------------------

static const QString MODE_HELP_TEXT =
    QStringLiteral("The password is the only way to decrypt your diary. "
                   "If you forget it, the entries cannot be recovered.");

PasswordDialog::PasswordDialog(QWidget *parent, const QString &mode) : ScrollableDialog(parent) {
    this->mode = mode;
    QString title = QStringLiteral("Password");
    if (mode == MODE_SET) title = QStringLiteral("Set Password");
    else if (mode == MODE_CHANGE) title = QStringLiteral("Change Password");
    else if (mode == MODE_REMOVE) title = QStringLiteral("Remove Password");
    else if (mode == MODE_UNLOCK) title = QStringLiteral("Unlock Diary");
    setWindowTitle(title);
    setModal(true);
    setMinimumWidth(400);

    QVBoxLayout *layout = bodyLayout();
    layout->setSpacing(10);

    QString introText = MODE_HELP_TEXT;
    if (mode == MODE_UNLOCK) introText = QStringLiteral("Enter your password to open the diary.");
    else if (mode == MODE_REMOVE) {
        introText = QStringLiteral("The diary will be stored without encryption. "
                                   "Anyone with access to the database file can read it.");
    }
    QLabel *intro = new QLabel(introText);
    intro->setWordWrap(true);
    intro->setProperty("role", "hint");
    layout->addWidget(intro);

    QFormLayout *form = new QFormLayout();
    form->setSpacing(8);

    if (mode == MODE_CHANGE) {
        currentEdit = addPasswordRow(form, QStringLiteral("Current password"));
    } else if (mode == MODE_UNLOCK || mode == MODE_REMOVE) {
        currentEdit = addPasswordRow(form, QStringLiteral("Password"));
    }

    if (mode == MODE_SET || mode == MODE_CHANGE) {
        passwordEdit = addPasswordRow(form, QStringLiteral("New password"));
        confirmEdit = addPasswordRow(form, QStringLiteral("Confirm password"));
        showBox = new QCheckBox(QStringLiteral("Show password"));
        connect(showBox, &QCheckBox::toggled, this, [this](bool checked) { toggleVisibility(checked); });
        form->addRow(QString(), static_cast<QWidget *>(showBox));
    }

    layout->addLayout(form);

    errorLabel = new QLabel(QString());
    errorLabel->setWordWrap(true);
    errorLabel->setProperty("role", "error");
    errorLabel->setVisible(false);
    layout->addWidget(errorLabel);

    QDialogButtonBox *buttons = new QDialogButtonBox(QDialogButtonBox::Ok | QDialogButtonBox::Cancel);
    connect(buttons, &QDialogButtonBox::accepted, this, [this]() { onAccept(); });
    connect(buttons, &QDialogButtonBox::rejected, this, [this]() { reject(); });
    pinFooter(buttons);

    finishBody();

    if (QLineEdit *first = firstEdit()) first->setFocus();
}

QLineEdit *PasswordDialog::addPasswordRow(QFormLayout *form, const QString &label) {
    QLineEdit *edit = new QLineEdit();
    edit->setEchoMode(QLineEdit::Password);
    edit->setPlaceholderText(QStringLiteral("At least %1 characters").arg(MIN_PASSWORD_LENGTH));
    form->addRow(label, edit);
    return edit;
}

QLineEdit *PasswordDialog::firstEdit() const {
    if (currentEdit) return currentEdit;
    if (passwordEdit) return passwordEdit;
    return nullptr;
}

QList<QLineEdit *> PasswordDialog::passwordEdits() const {
    QList<QLineEdit *> edits;
    if (currentEdit) edits << currentEdit;
    if (passwordEdit) edits << passwordEdit;
    if (confirmEdit) edits << confirmEdit;
    return edits;
}

void PasswordDialog::toggleVisibility(bool visible) {
    const QLineEdit::EchoMode echo = visible ? QLineEdit::Normal : QLineEdit::Password;
    for (QLineEdit *edit : passwordEdits()) edit->setEchoMode(echo);
}

void PasswordDialog::showError(const QString &message) {
    errorLabel->setText(message);
    errorLabel->setVisible(true);
}

void PasswordDialog::onAccept() {
    if (mode == MODE_UNLOCK || mode == MODE_REMOVE) {
        const QString current = currentEdit ? currentEdit->text() : QString();
        currentPassword = current;
        if (current.isEmpty()) {
            showError(QStringLiteral("Please enter your password."));
            return;
        }
        resultPassword = current;
        accept();
        return;
    }

    const QString current = currentEdit ? currentEdit->text() : QString();
    currentPassword = current;
    const QString password = passwordEdit ? passwordEdit->text() : QString();
    if (mode == MODE_CHANGE && current.isEmpty()) {
        showError(QStringLiteral("Please enter your current password."));
        return;
    }
    if (password.isEmpty()) {
        showError(QStringLiteral("Please enter a new password."));
        return;
    }
    if (password != (confirmEdit ? confirmEdit->text() : QString())) {
        showError(QStringLiteral("The two passwords do not match."));
        return;
    }
    try {
        validatePassword(password);
    } catch (const PasswordTooShortError &exc) {
        showError(QString::fromUtf8(exc.what()));
        return;
    }
    resultPassword = password;
    accept();
}

std::pair<std::optional<QString>, std::optional<QString>> runPasswordDialog(QWidget *parent, const QString &mode) {
    PasswordDialog dialog(parent, mode);
    if (dialog.exec() != QDialog::Accepted) return {std::nullopt, std::nullopt};
    if (mode == MODE_UNLOCK || mode == MODE_REMOVE) return {dialog.resultPassword, std::nullopt};
    return {dialog.currentPassword, dialog.resultPassword};
}

std::optional<QString> askOldPassword(QWidget *parent, const QString &title) {
    PasswordDialog dialog(parent, MODE_UNLOCK);
    dialog.setWindowTitle(title);
    if (dialog.exec() != QDialog::Accepted) return std::nullopt;
    return dialog.resultPassword;
}

// --------------------------------------------------------------------------
// SettingsDialog
// --------------------------------------------------------------------------

static const QString PREVIEW_TITLE = QStringLiteral("A quiet afternoon");
static const QString PREVIEW_BODY =
    QStringLiteral("The rain kept up all morning, so I stayed in and finally finished the "
                   "book I started in spring. It is not a book I would recommend, but it was "
                   "good company, and that has turned out to matter more than I expected.");
static constexpr int TITLE_DEFAULT_SIZE = 12;
static constexpr int BODY_DEFAULT_SIZE = WRITING_FONT_SIZE;
static constexpr int PREVIEW_LINES = 5;
static constexpr int PREVIEW_FAMILIES = 40;

void SettingsDialog::StyleControls::populateFamilies() {
    family->clear();
    family->addItem(QStringLiteral("(app default)"), QString());
    for (const QString &name : resolveFontStack()) family->addItem(name, name);
    QSet<QString> seen;
    for (int i = 0; i < family->count(); ++i) seen.insert(family->itemData(i).toString());
    QStringList installed = QFontDatabase::families();
    std::sort(installed.begin(), installed.end());
    for (const QString &name : installed) {
        if (!name.isEmpty() && !seen.contains(name)) {
            family->addItem(name, name);
            seen.insert(name);
        }
    }
}

TextStyle SettingsDialog::StyleControls::current() const {
    TextStyle style;
    style.family = family->currentData().toString();
    style.size = size->value();
    style.lineSpacing = std::round(lineSpacing->value() * 10.0) / 10.0;
    return style;
}

void SettingsDialog::StyleControls::load(const TextStyle &style) {
    int index = family->findData(style.family);
    family->setCurrentIndex(index >= 0 ? index : 0);
    size->setValue(style.size ? style.size : defaultSize);
    lineSpacing->setValue(style.lineSpacing ? style.lineSpacing : DEFAULT_LINE_SPACING);
}

SettingsDialog::SettingsDialog(QWidget *parent, QSettings *settings) : ScrollableDialog(parent) {
    this->settings = settings;
    setWindowTitle(QStringLiteral("Settings"));
    setModal(true);
    setMinimumWidth(560);

    auto setupControls = [](StyleControls &c, int defaultSize) {
        c.defaultSize = defaultSize;
        c.family = new QComboBox();
        c.family->setEditable(false);
        c.family->setMaxVisibleItems(PREVIEW_FAMILIES);
        c.size = new QSpinBox();
        c.size->setRange(MIN_STYLE_SIZE, MAX_STYLE_SIZE);
        c.size->setSuffix(QStringLiteral(" pt"));
        c.lineSpacing = new QDoubleSpinBox();
        c.lineSpacing->setRange(MIN_LINE_SPACING, MAX_LINE_SPACING);
        c.lineSpacing->setDecimals(1);
        c.lineSpacing->setSingleStep(LINE_SPACING_STEP);
        c.lineSpacing->setSuffix(QStringLiteral(" x"));
    };
    setupControls(styleTitle, TITLE_DEFAULT_SIZE);
    setupControls(styleBody, BODY_DEFAULT_SIZE);
    styleTitle.populateFamilies();
    styleBody.populateFamilies();

    buildUi();

    const auto stored = loadTextStyles(settings);
    styleTitle.load(stored.first);
    styleBody.load(stored.second);
    updatePreview();
    finishBody();
}

void SettingsDialog::buildUi() {
    QVBoxLayout *root = bodyLayout();

    QLabel *title = new QLabel(QStringLiteral("Settings"));
    title->setProperty("role", "title");
    root->addWidget(title);

    QLabel *intro = new QLabel(
        QStringLiteral("These settings affect the entry title and the diary text. "
                       "Everything else in the app keeps its own typeface."));
    intro->setWordWrap(true);
    intro->setProperty("role", "hint");
    root->addWidget(intro);

    root->addWidget(buildThemeGroup());
    root->addWidget(buildGroup(QStringLiteral("Entry title"), styleTitle));
    root->addWidget(buildGroup(QStringLiteral("Diary text"), styleBody));

    QLabel *note = new QLabel(
        QStringLiteral("Line spacing applies to the diary text. The title is a single "
                       "line, so its spacing only shows if the text is ever long enough "
                       "to be clipped."));
    note->setWordWrap(true);
    note->setProperty("role", "hint");
    root->addWidget(note);

    root->addWidget(buildPreview());
    root->addStretch(1);

    QHBoxLayout *buttons = new QHBoxLayout();
    buttons->setContentsMargins(16, 0, 16, 12);
    resetBtn = new QPushButton(QStringLiteral("Reset"));
    resetBtn->setProperty("flat", "true");
    connect(resetBtn, &QPushButton::clicked, this, [this]() { reset(); });
    buttons->addWidget(resetBtn);
    buttons->addStretch(1);
    QDialogButtonBox *box = new QDialogButtonBox(QDialogButtonBox::Ok | QDialogButtonBox::Cancel);
    connect(box, &QDialogButtonBox::accepted, this, [this]() { accept(); });
    connect(box, &QDialogButtonBox::rejected, this, [this]() { reject(); });
    buttons->addWidget(box);
    pinFooter(buttons);

    styleTitle.connect([this]() { updatePreview(); });
    styleBody.connect([this]() { updatePreview(); });
}

QWidget *SettingsDialog::buildThemeGroup() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Appearance"));
    QFormLayout *form = new QFormLayout(box);
    form->setSpacing(8);
    form->setLabelAlignment(Qt::AlignRight | Qt::AlignVCenter);
    themeCombo = new QComboBox();
    for (const QString &key : {THEME_LIGHT, THEME_DARK}) {
        themeCombo->addItem(themeLabels().value(key), key);
    }
    const QString storedTheme = loadTheme(settings);
    int idx = themeCombo->findData(storedTheme);
    themeCombo->setCurrentIndex(idx >= 0 ? idx : 0);
    connect(themeCombo, &QComboBox::currentIndexChanged, this, [this](int) { updatePreview(); });
    form->addRow(QStringLiteral("Theme"), themeCombo);
    return box;
}

QWidget *SettingsDialog::buildGroup(const QString &caption, StyleControls &controls) {
    QGroupBox *box = new QGroupBox(caption);
    QFormLayout *form = new QFormLayout(box);
    form->setSpacing(8);
    form->setLabelAlignment(Qt::AlignRight | Qt::AlignVCenter);
    form->addRow(QStringLiteral("Font"), controls.family);
    form->addRow(QStringLiteral("Size"), controls.size);
    form->addRow(QStringLiteral("Line spacing"), controls.lineSpacing);
    return box;
}

QWidget *SettingsDialog::buildPreview() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Preview"));
    QVBoxLayout *layout = new QVBoxLayout(box);
    layout->setSpacing(7);
    previewTitle = new QLabel(PREVIEW_TITLE);
    previewTitle->setProperty("role", "heading");
    previewTitle->setWordWrap(true);
    layout->addWidget(previewTitle);
    previewBody = new QTextEdit();
    previewBody->setReadOnly(true);
    previewBody->setProperty("role", "writing");
    previewBody->setPlainText(PREVIEW_BODY);
    layout->addWidget(previewBody);
    return box;
}

void SettingsDialog::updatePreview() {
    const TextStyle title = styleTitle.current();
    const TextStyle body = styleBody.current();
    previewTitle->setFont(title.font(TITLE_DEFAULT_SIZE, true));
    previewBody->setFont(body.font(BODY_DEFAULT_SIZE));
    const int lineHeight = body.lineHeightPx(BODY_DEFAULT_SIZE);
    applyLineHeight(previewBody, lineHeight);
    const int rendered = lineHeight ? lineHeight : previewBody->fontMetrics().lineSpacing();
    previewBody->setFixedHeight(int(rendered * PREVIEW_LINES) + 16);
    previewBody->viewport()->update();
}

void SettingsDialog::reset() {
    int idx = themeCombo->findData(THEME_LIGHT);
    themeCombo->setCurrentIndex(idx >= 0 ? idx : 0);
    styleTitle.load(TextStyle());
    styleBody.load(TextStyle());
    updatePreview();
}

std::pair<TextStyle, TextStyle> SettingsDialog::styles() const {
    return {styleTitle.current(), styleBody.current()};
}

void SettingsDialog::accept() {
    TextStyle title = styleTitle.current();
    TextStyle body = styleBody.current();
    title = TextStyle{title.family,
                      title.size == TITLE_DEFAULT_SIZE ? 0 : title.size,
                      title.lineSpacing == DEFAULT_LINE_SPACING ? 0.0 : title.lineSpacing};
    body = TextStyle{body.family,
                     body.size == BODY_DEFAULT_SIZE ? 0 : body.size,
                     body.lineSpacing == DEFAULT_LINE_SPACING ? 0.0 : body.lineSpacing};
    saveTextStyles(settings, title, body);
    setTextStyles(title, body);
    const QString chosenTheme = themeCombo->currentData().toString().isEmpty()
                                    ? THEME_LIGHT
                                    : themeCombo->currentData().toString();
    saveTheme(settings, chosenTheme);
    QApplication *app = qobject_cast<QApplication *>(QCoreApplication::instance());
    if (app) applyTheme(app, chosenTheme);
    QDialog::accept();
}

bool runSettingsDialog(QWidget *parent, QSettings *settings) {
    SettingsDialog dialog(parent, settings);
    return dialog.exec() == QDialog::Accepted;
}

// --------------------------------------------------------------------------
// SyncThread / SyncDialog
// --------------------------------------------------------------------------

SyncThread::SyncThread(LocalStorage *storage, const QString &direction, QObject *parent, bool autoConnect)
    : QThread(parent), storage(storage), direction(direction), autoConnect(autoConnect) {
    qRegisterMetaType<SyncReport>("SyncReport");
}

void SyncThread::run() {
    try {
        DriveSync sync(storage);
        if (!sync.connectFromSaved()) {
            if (!autoConnect) {
                emit failed(QStringLiteral("Not connected to Google Drive yet"));
                return;
            }
            emit progress(QStringLiteral("Waiting for browser authorisation..."));
            sync.connect();
        }
        auto progressCb = [this](const QString &message) { emit progress(message); };
        SyncReport rep = (direction == QLatin1String("upload")) ? sync.upload(progressCb) : sync.download(progressCb);
        report = rep;
        emit finishedOk(rep);
    } catch (const DriveAuthError &exc) {
        emit failed(QString::fromUtf8(exc.what()));
    } catch (const DriveSyncError &exc) {
        emit failed(QString::fromUtf8(exc.what()));
    } catch (const std::exception &exc) {
        emit failed(QString::fromUtf8(exc.what()));
    }
}

SyncDialog::SyncDialog(QWidget *parent, LocalStorage *storage) : ScrollableDialog(parent), storage(storage) {
    statusMessage.clear();
    setWindowTitle(QStringLiteral("Google Drive Sync"));
    setMinimumWidth(520);
    buildUi();
    refreshStatus();
    finishBody();
}

void SyncDialog::buildUi() {
    QVBoxLayout *root = bodyLayout();
    root->setSpacing(12);

    QLabel *title = new QLabel(QStringLiteral("Google Drive Sync"));
    title->setProperty("role", "title");
    root->addWidget(title);

    statusLabel = new QLabel(QString());
    statusLabel->setWordWrap(true);
    root->addWidget(statusLabel);

    root->addWidget(buildLocalGroup());
    root->addWidget(buildRemoteGroup());

    hintLabel = new QLabel(QString());
    hintLabel->setWordWrap(true);
    hintLabel->setProperty("role", "hint");
    root->addWidget(hintLabel);
    root->addStretch(1);

    QHBoxLayout *buttons = new QHBoxLayout();
    buttons->setContentsMargins(16, 0, 16, 12);
    connectBtn = new QPushButton(QStringLiteral("Connect Google Drive"));
    connect(connectBtn, &QPushButton::clicked, this, [this]() { connectDrive(); });
    buttons->addWidget(connectBtn);

    disconnectBtn = new QPushButton(QStringLiteral("Disconnect"));
    disconnectBtn->setProperty("flat", "true");
    connect(disconnectBtn, &QPushButton::clicked, this, [this]() { disconnectDrive(); });
    buttons->addWidget(disconnectBtn);

    openBtn = new QPushButton(QStringLiteral("Open cloud folder"));
    openBtn->setProperty("flat", "true");
    connect(openBtn, &QPushButton::clicked, this, [this]() { openFolder(); });
    buttons->addWidget(openBtn);

    buttons->addStretch(1);
    QPushButton *closeBtn = new QPushButton(QStringLiteral("Close"));
    connect(closeBtn, &QPushButton::clicked, this, [this]() { accept(); });
    buttons->addWidget(closeBtn);
    pinFooter(buttons);
}

QWidget *SyncDialog::buildLocalGroup() {
    QGroupBox *box = new QGroupBox(QStringLiteral("This device"));
    QVBoxLayout *layout = new QVBoxLayout(box);
    localPathLabel = new QLabel(QString());
    localPathLabel->setWordWrap(true);
    localPathLabel->setTextInteractionFlags(Qt::TextSelectableByMouse);
    layout->addWidget(localPathLabel);
    localCountLabel = new QLabel(QString());
    layout->addWidget(localCountLabel);
    return box;
}

QWidget *SyncDialog::buildRemoteGroup() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Cloud"));
    QVBoxLayout *layout = new QVBoxLayout(box);
    remoteLabel = new QLabel(QString());
    remoteLabel->setWordWrap(true);
    layout->addWidget(remoteLabel);
    lastTransferLabel = new QLabel(QString());
    lastTransferLabel->setWordWrap(true);
    layout->addWidget(lastTransferLabel);
    return box;
}

QString SyncDialog::lastTransferText() {
    DriveSync sync(storage);
    const QMap<QString, QString> state = sync.lastTransfer();
    QStringList bits;
    const QList<QPair<QString, QString>> keys = {
        {QStringLiteral("last_upload"), QStringLiteral("Uploaded")},
        {QStringLiteral("last_download"), QStringLiteral("Downloaded")},
    };
    for (const auto &pair : keys) {
        const QString stamp = state.value(pair.first);
        if (!stamp.isEmpty()) bits << QStringLiteral("%1: %2").arg(pair.second, stamp);
    }
    if (bits.isEmpty()) {
        return QStringLiteral("Nothing has been uploaded or downloaded from this device yet.");
    }
    return QStringLiteral("This device - ") + bits.join(QStringLiteral(", "));
}

void SyncDialog::refreshStatus() {
    const QMap<QString, DiaryEntry> entries = storage->loadAll();
    localPathLabel->setText(QStringLiteral("Location: ") + storage->dbPath);
    int words = 0;
    for (const DiaryEntry &e : entries) words += e.wordCount();
    localCountLabel->setText(QStringLiteral("%1 entries, %2 words")
                                 .arg(formatNumber(entries.size()))
                                 .arg(formatNumber(words)));

    const QString secrets = findClientSecrets();
    const bool envReady = !qEnvironmentVariable("GOOGLE_CLIENT_ID").isEmpty()
                          && !qEnvironmentVariable("GOOGLE_CLIENT_SECRET").isEmpty();
    DriveSync sync(storage);
    const bool connected = sync.isAuthenticated();

    if (connected) {
        statusLabel->setText(QStringLiteral("Status: connected. Use Sync in the toolbar to upload or download."));
        connectBtn->setEnabled(false);
        disconnectBtn->setEnabled(true);
        openBtn->setEnabled(true);
        hintLabel->setText(QStringLiteral("Cloud folder: \"%1\" at the root of your Google Drive").arg(DRIVE_FOLDER_NAME));
    } else {
        statusLabel->setText(QStringLiteral("Status: not connected to Google Drive."));
        connectBtn->setEnabled(true);
        disconnectBtn->setEnabled(false);
        openBtn->setEnabled(false);
        if (!secrets.isEmpty() || envReady) {
            hintLabel->setText(QStringLiteral(
                "Click \"Connect Google Drive\" and a browser window will open "
                "for authorisation. The token is then stored locally, so you "
                "only sign in once."));
        } else {
            hintLabel->setText(QStringLiteral(
                "OAuth credentials are not set up yet.\n"
                "1. Create a project in Google Cloud Console and enable the Google Drive API\n"
                "2. Create an OAuth 2.0 client ID (Desktop app) and download the JSON\n"
                "3. Save it as client_secrets.json in the python folder, or set the "
                "GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET environment variables\n\n"
                "Credentials page: ") + CREDENTIALS_URL);
        }
    }
    remoteLabel->setText(QStringLiteral(
        "The cloud folder holds one file, %1. Use Upload in the toolbar to put "
        "this device's copy there, and Download to replace this device's copy "
        "with the cloud one.").arg(DB_FILENAME));
    lastTransferLabel->setText(lastTransferText());
}

void SyncDialog::connectDrive() {
    connectBtn->setEnabled(false);
    setCursor(Qt::BlankCursor);
    QString error;
    try {
        DriveSync sync(storage);
        sync.connect();
    } catch (const DriveAuthError &exc) {
        error = QString::fromUtf8(exc.what());
    } catch (const DriveSyncError &exc) {
        error = QString::fromUtf8(exc.what());
    } catch (const std::exception &exc) {
        error = QString::fromUtf8(exc.what());
    } catch (...) {
        error = QStringLiteral("Unknown error");
    }
    unsetCursor();
    if (!error.isEmpty()) QMessageBox::warning(this, QStringLiteral("Connection Failed"), error);
    refreshStatus();
}

void SyncDialog::disconnectDrive() {
    const auto answer = QMessageBox::question(
        this, QStringLiteral("Disconnect"),
        QStringLiteral("Remove the Google credentials stored on this device?\n"
                       "(No diary entries are deleted, on this device or in the cloud)"),
        QMessageBox::Yes | QMessageBox::No, QMessageBox::No);
    if (answer != QMessageBox::Yes) return;
    DriveSync sync(storage);
    sync.disconnect();
    refreshStatus();
    statusMessage = QStringLiteral("Disconnected from Google Drive");
}

void SyncDialog::openFolder() {
    DriveSync sync(storage);
    try {
        if (!sync.connectFromSaved()) {
            QMessageBox::information(this, QStringLiteral("Not Connected"),
                                     QStringLiteral("Connect to Google Drive first."));
            return;
        }
        sync.openFolderInBrowser();
    } catch (const std::exception &exc) {
        QMessageBox::warning(this, QStringLiteral("Cannot Open"), QString::fromUtf8(exc.what()));
    } catch (...) {
        QMessageBox::warning(this, QStringLiteral("Cannot Open"), QStringLiteral("Unknown error"));
    }
}

// --------------------------------------------------------------------------
// BarChartWidget / AnalysisWindow
// --------------------------------------------------------------------------

static constexpr int CHART_HEIGHT = 300;
static constexpr int MAX_TICKS = 24;
static constexpr int TABLE_VISIBLE_ROWS = 6;
static constexpr int TABLE_ROW_HEIGHT = 26;
static constexpr int TABLE_HEADER_HEIGHT = 30;
static constexpr int TABLE_MIN_HEIGHT = TABLE_HEADER_HEIGHT + TABLE_VISIBLE_ROWS * TABLE_ROW_HEIGHT;
static constexpr int SORT_ROLE = Qt::UserRole + 1;

BarChartWidget::BarChartWidget(QWidget *parent) : QWidget(parent) {
    setMouseTracking(true);
    setMinimumHeight(CHART_HEIGHT);
    setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Preferred);
}

void BarChartWidget::setBuckets(const QVector<Bucket> &bucketsDescending, bool noData) {
    ordered_ = bucketsDescending;
    noData_ = noData;
    clearHover();
    update();
}

void BarChartWidget::clearHover() {
    hoverIndex_ = -1;
    hoverWords_ = 0;
    hoverLabel_.clear();
    update();
}

void BarChartWidget::paintEvent(QPaintEvent *event) {
    Q_UNUSED(event);
    QPainter painter(this);
    painter.setRenderHint(QPainter::Antialiasing, true);
    const QMap<QString, QString> c = themeColors();
    const QColor bg(QStringLiteral("#ffffff"));
    painter.fillRect(rect(), bg);

    const int left = 58;
    const int right = 14;
    const int top = 16;
    const int bottom = 34;
    const QRectF plot(left, top, std::max(10, width() - left - right), std::max(10, height() - top - bottom));

    const QColor axisColor(AXIS_COLOR);
    const QColor textMuted(TEXT_MUTED_COLOR);
    const QColor barColor(c.value(QStringLiteral("text")));

    const bool empty = noData_ || ordered_.isEmpty();
    double maxWord = 0;
    if (!empty) {
        for (const Bucket &b : ordered_) maxWord = std::max(maxWord, double(b.words));
    }
    if (maxWord <= 0) maxWord = 1;
    const double yMax = maxWord * 1.1;

    QFont baseFont = font();
    painter.setFont(baseFont);

    // Horizontal grid and y labels.
    const int gridLines = 4;
    for (int i = 0; i <= gridLines; ++i) {
        const double frac = double(i) / gridLines;
        const double y = plot.bottom() - frac * plot.height();
        QColor grid = axisColor;
        grid.setAlphaF(0.25);
        painter.setPen(QPen(grid, 1.0));
        painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y));
        painter.setPen(textMuted);
        const int tickValue = int(std::llround(yMax * frac));
        QRectF labelRect(0, y - 9, plot.left() - 8, 18);
        painter.drawText(labelRect, Qt::AlignRight | Qt::AlignVCenter, formatNumber(tickValue));
    }

    painter.setPen(QPen(axisColor, 1.0));
    painter.drawLine(plot.topLeft(), plot.bottomLeft());
    painter.drawLine(plot.bottomLeft(), plot.bottomRight());

    // Left axis title, rotated.
    painter.save();
    painter.translate(14, plot.center().y());
    painter.rotate(-90);
    painter.setPen(textMuted);
    painter.drawText(QRectF(-60, -10, 120, 20), Qt::AlignCenter, QStringLiteral("Words"));
    painter.restore();

    if (empty) {
        painter.setPen(textMuted);
        painter.drawText(QRectF(plot.left(), plot.bottom() + 6, plot.width(), 20),
                         Qt::AlignCenter, QStringLiteral("No data"));
        return;
    }

    const int n = ordered_.size();
    const double slot = plot.width() / n;
    const double barWidth = std::max(1.0, slot * 0.7);

    painter.setPen(Qt::NoPen);
    painter.setBrush(barColor);
    for (int i = 0; i < n; ++i) {
        const int words = ordered_.at(i).words;
        const double h = (words / yMax) * plot.height();
        const double cx = plot.left() + (i + 0.5) * slot;
        const QRectF barRect(cx - barWidth / 2.0, plot.bottom() - h, barWidth, h);
        painter.drawRect(barRect);
    }

    // X tick labels.
    painter.setPen(textMuted);
    const int step = std::max(1, n / MAX_TICKS);
    for (int i = 0; i < n; ++i) {
        if (!(i % step == 0 || i == n - 1)) continue;
        const double cx = plot.left() + (i + 0.5) * slot;
        const QString label = ordered_.at(i).label;
        QRectF labelRect(cx - 60, plot.bottom() + 5, 120, 18);
        painter.drawText(labelRect, Qt::AlignHCenter | Qt::AlignTop, label);
    }

    if (hoverIndex_ >= 0 && hoverIndex_ < n) {
        const Bucket &bucket = ordered_.at(hoverIndex_);
        const double cx = plot.left() + (hoverIndex_ + 0.5) * slot;
        const double h = (bucket.words / yMax) * plot.height();
        const double y = plot.bottom() - h;
        const QString text = QStringLiteral("%1\n%2 words")
                                 .arg(bucket.label, formatNumber(bucket.words));
        painter.setPen(QColor(TEXT_COLOR));
        QRectF textRect(cx - 80, y - 46, 160, 42);
        if (textRect.left() < 0) textRect.moveLeft(0);
        if (textRect.right() > width()) textRect.moveRight(width());
        if (textRect.top() < 0) textRect.moveTop(0);
        painter.drawText(textRect, Qt::AlignHCenter | Qt::AlignBottom, text);
    }
}

void BarChartWidget::mouseMoveEvent(QMouseEvent *event) {
    if (noData_ || ordered_.isEmpty()) {
        if (hoverIndex_ != -1) clearHover();
        return;
    }
    const int left = 58;
    const int right = 14;
    const int top = 16;
    const int bottom = 34;
    const QRectF plot(left, top, std::max(10, width() - left - right), std::max(10, height() - top - bottom));
    const int n = ordered_.size();
    const double slot = plot.width() / n;
    int idx = -1;
    if (event->position().y() >= plot.top() && event->position().y() <= plot.bottom()) {
        const double rel = event->position().x() - plot.left();
        const int candidate = int(std::floor(rel / slot));
        if (candidate >= 0 && candidate < n) {
            const double center = (candidate + 0.5) * slot;
            if (std::abs(rel - center) <= 0.5 * slot) idx = candidate;
        }
    }
    if (idx != hoverIndex_) {
        hoverIndex_ = idx;
        if (idx >= 0) {
            hoverWords_ = ordered_.at(idx).words;
            hoverLabel_ = ordered_.at(idx).label;
        } else {
            hoverWords_ = 0;
            hoverLabel_.clear();
        }
        update();
    }
}

void BarChartWidget::leaveEvent(QEvent *event) {
    Q_UNUSED(event);
    if (hoverIndex_ != -1) {
        hoverIndex_ = -1;
        hoverWords_ = 0;
        hoverLabel_.clear();
        update();
    }
}

class SortableItem : public QTableWidgetItem {
public:
    SortableItem(const QString &text, const QVariant &key) : QTableWidgetItem(text), sortKey_(key) {
        setData(SORT_ROLE, key);
    }
    bool operator<(const QTableWidgetItem &other) const override {
        const SortableItem *o = dynamic_cast<const SortableItem *>(&other);
        if (!o) return QTableWidgetItem::operator<(other);
        const bool mineStr = sortKey_.typeId() == QMetaType::QString;
        const bool theirsStr = o->sortKey_.typeId() == QMetaType::QString;
        if (mineStr != theirsStr) return mineStr;
        if (!mineStr) return sortKey_.toDouble() < o->sortKey_.toDouble();
        const QString mine = sortKey_.toString();
        const QString theirs = o->sortKey_.toString();
        if (mine != theirs) return mine < theirs;
        return text() < o->text();
    }

private:
    QVariant sortKey_;
};

AnalysisWindow::AnalysisWindow(QWidget *parent, std::function<QVector<DiaryEntry>()> entriesProvider)
    : ScrollableDialog(parent), entriesProvider(entriesProvider) {
    setWindowTitle(QStringLiteral("Statistics"));
    setMinimumWidth(760);
    buildUi();
    applyRoleFonts(this);
    refresh();
    finishBody();
}

void AnalysisWindow::showEvent(QShowEvent *event) {
    ScrollableDialog::showEvent(event);
    restoreTableHeight();
    fitToContent();
}

QLabel *AnalysisWindow::hint(const QString &text) {
    QLabel *label = new QLabel(text);
    label->setProperty("role", "hint");
    return label;
}

void AnalysisWindow::buildUi() {
    QVBoxLayout *root = bodyLayout();

    QHBoxLayout *controls = new QHBoxLayout();
    controls->setSpacing(8);
    controls->addWidget(hint(QStringLiteral("Period")));
    periodCombo = new QComboBox();
    periodCombo->setMinimumWidth(120);
    connect(periodCombo, &QComboBox::currentIndexChanged, this, [this](int) { refresh(); });
    controls->addWidget(periodCombo);
    controls->addSpacing(10);
    controls->addWidget(hint(QStringLiteral("Group by")));
    granularityCombo = new QComboBox();
    for (const QString &key : {YEAR, MONTH, DAY}) {
        granularityCombo->addItem(GRANULARITY_LABELS.value(key), key);
    }
    connect(granularityCombo, &QComboBox::currentIndexChanged, this, [this](int) { refresh(); });
    controls->addWidget(granularityCombo);
    controls->addStretch(1);
    QPushButton *reloadButton = new QPushButton(QStringLiteral("Refresh"));
    connect(reloadButton, &QPushButton::clicked, this, [this]() { refresh(); });
    controls->addWidget(reloadButton);
    root->addLayout(controls);

    spanLabel = new QLabel(QString());
    spanLabel->setProperty("role", "hint");
    root->addWidget(spanLabel);

    root->addWidget(buildStatCards());
    root->addWidget(buildChart());
    root->addWidget(buildTable());
    root->addStretch(1);
}

QWidget *AnalysisWindow::buildStatCards() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Overview"));
    QGridLayout *grid = new QGridLayout(box);
    grid->setContentsMargins(14, 10, 14, 12);
    grid->setHorizontalSpacing(24);
    grid->setVerticalSpacing(8);
    const QList<QPair<QString, QString>> cards = {
        {QStringLiteral("total"), QStringLiteral("Total words")},
        {QStringLiteral("entries"), QStringLiteral("Total entries")},
        {QStringLiteral("avg_entry"), QStringLiteral("Average per entry")},
        {QStringLiteral("avg_active"), QStringLiteral("Average per writing day")},
        {QStringLiteral("avg_calendar"), QStringLiteral("Average per calendar day")},
        {QStringLiteral("active_days"), QStringLiteral("Days with entries")},
        {QStringLiteral("best"), QStringLiteral("Busiest period")},
    };
    for (int index = 0; index < cards.size(); ++index) {
        const auto &card = cards.at(index);
        QLabel *value = new QLabel(QStringLiteral("-"));
        value->setProperty("role", "statValue");
        QLabel *label = new QLabel(card.second);
        label->setProperty("role", "statLabel");
        QVBoxLayout *cell = new QVBoxLayout();
        cell->setSpacing(0);
        cell->addWidget(value);
        cell->addWidget(label);
        QWidget *holder = new QWidget();
        holder->setLayout(cell);
        grid->addWidget(holder, 0, index);
        statLabels[card.first] = value;
    }
    return box;
}

QWidget *AnalysisWindow::buildChart() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Word count distribution"));
    QVBoxLayout *layout = new QVBoxLayout(box);
    layout->setContentsMargins(8, 10, 8, 8);
    chart = new BarChartWidget();
    chart->setMinimumHeight(CHART_HEIGHT);
    layout->addWidget(chart);
    return box;
}

QWidget *AnalysisWindow::buildTable() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Breakdown"));
    QVBoxLayout *layout = new QVBoxLayout(box);
    layout->setContentsMargins(8, 10, 8, 8);
    table = new QTableWidget(0, 5);
    table->setHorizontalHeaderLabels({QStringLiteral("Period"), QStringLiteral("Entries"),
                                      QStringLiteral("Words"), QStringLiteral("Avg per entry"),
                                      QStringLiteral("Share")});
    table->verticalHeader()->setVisible(false);
    table->setAlternatingRowColors(true);
    table->setEditTriggers(QAbstractItemView::NoEditTriggers);
    table->setSelectionBehavior(QAbstractItemView::SelectRows);
    QHeaderView *header = table->horizontalHeader();
    header->setSectionResizeMode(0, QHeaderView::Stretch);
    for (int column = 1; column <= 4; ++column) {
        header->setSectionResizeMode(column, QHeaderView::ResizeToContents);
    }
    table->verticalHeader()->setDefaultSectionSize(TABLE_ROW_HEIGHT);
    table->setSortingEnabled(true);
    sortSection_ = 2;
    sortOrder_ = Qt::DescendingOrder;
    connect(header, &QHeaderView::sortIndicatorChanged, this,
            [this](int section, Qt::SortOrder order) { rememberSort(section, order); });
    table->setMinimumHeight(TABLE_MIN_HEIGHT);
    table->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Preferred);
    layout->addWidget(table);
    return box;
}

void AnalysisWindow::refresh() {
    const QVector<DiaryEntry> entries = entriesProvider ? entriesProvider() : QVector<DiaryEntry>();
    syncPeriodCombo(entries);

    const QString period = periodCombo->currentData().toString().isEmpty()
                               ? ALL_PERIODS
                               : periodCombo->currentData().toString();
    const QString granularity = granularityCombo->currentData().toString().isEmpty()
                                    ? YEAR
                                    : granularityCombo->currentData().toString();
    QMap<QString, DiaryEntry> mapping;
    for (const DiaryEntry &e : entries) mapping.insert(e.id, e);
    const Stats stats = analyse(mapping, granularity, period);

    spanLabel->setText(QStringLiteral("Range: %1  -  %2 calendar days, %3 with entries (%4)")
                           .arg(stats.spanLabel)
                           .arg(formatNumber(stats.calendarDays))
                           .arg(formatNumber(stats.activeDays))
                           .arg(GRANULARITY_LABELS.value(granularity).toLower()));

    statLabels.value(QStringLiteral("total"))->setText(formatNumber(stats.totalWords));
    statLabels.value(QStringLiteral("entries"))->setText(formatNumber(stats.totalEntries));
    statLabels.value(QStringLiteral("avg_entry"))->setText(formatDecimal(stats.averagePerEntry()));
    statLabels.value(QStringLiteral("avg_active"))->setText(formatDecimal(stats.averagePerActiveDay()));
    statLabels.value(QStringLiteral("avg_calendar"))->setText(formatDecimal(stats.averagePerCalendarDay()));
    statLabels.value(QStringLiteral("active_days"))->setText(formatNumber(stats.activeDays));
    const Bucket *best = stats.bestBucket();
    statLabels.value(QStringLiteral("best"))->setText(
        best ? QStringLiteral("%1  %2").arg(best->label, formatNumber(best->words)) : QStringLiteral("-"));

    updateChart(stats);
    updateTable(stats);
}

void AnalysisWindow::syncPeriodCombo(const QVector<DiaryEntry> &entries) {
    const QString current = periodCombo->currentData().toString();
    QStringList years;
    for (const DiaryEntry &e : entries) {
        if (e.date.size() >= 4) years << e.date.left(4);
    }
    years.removeDuplicates();
    QStringList validYears;
    for (const QString &y : years) {
        if (y.size() == 4 && std::all_of(y.begin(), y.end(), [](QChar ch) { return ch.isDigit(); })) {
            validYears << y;
        }
    }
    std::sort(validYears.begin(), validYears.end(), std::greater<QString>());
    QStringList wanted;
    wanted << ALL_PERIODS << validYears;
    QStringList existing;
    for (int i = 0; i < periodCombo->count(); ++i) existing << periodCombo->itemData(i).toString();
    if (existing == wanted) return;
    const QSignalBlocker blocker(periodCombo);
    periodCombo->clear();
    for (const QString &value : wanted) {
        periodCombo->addItem(value == ALL_PERIODS ? QStringLiteral("All years") : value, value);
    }
    int index = periodCombo->findData(wanted.contains(current) ? current : ALL_PERIODS);
    periodCombo->setCurrentIndex(std::max(index, 0));
}

void AnalysisWindow::updateChart(const Stats &stats) {
    if (stats.buckets.isEmpty()) {
        chart->setBuckets(QVector<Bucket>(), true);
        return;
    }
    QVector<Bucket> ordered;
    ordered.reserve(stats.buckets.size());
    for (int i = stats.buckets.size() - 1; i >= 0; --i) ordered.append(stats.buckets.at(i));
    chart->setBuckets(ordered, false);
}

void AnalysisWindow::updateTable(const Stats &stats) {
    table->setRowCount(0);
    if (stats.buckets.isEmpty()) {
        table->setRowCount(1);
        QTableWidgetItem *item = new QTableWidgetItem(QStringLiteral("No entries match the current filter"));
        item->setForeground(Qt::black);
        table->setItem(0, 0, item);
        restoreTableHeight();
        return;
    }

    const int total = stats.totalWords ? stats.totalWords : 1;
    table->setRowCount(stats.buckets.size());
    table->setSortingEnabled(false);
    for (int row = 0; row < stats.buckets.size(); ++row) {
        const Bucket &bucket = stats.buckets.at(row);
        const double share = double(bucket.words) / total * 100.0;
        const QStringList values = {
            bucket.label,
            formatNumber(bucket.entries),
            formatNumber(bucket.words),
            formatDecimal(bucket.averagePerEntry()),
            QStringLiteral("%1%").arg(share, 0, 'f', 1),
        };
        const QVariantList sortKeys = {
            QVariant(bucket.key),
            QVariant(bucket.entries),
            QVariant(bucket.words),
            QVariant(bucket.averagePerEntry()),
            QVariant(share),
        };
        for (int column = 0; column < 5; ++column) {
            SortableItem *cell = new SortableItem(values.at(column), sortKeys.at(column));
            if (column == 2 || column == 4) {
                cell->setTextAlignment(Qt::AlignRight | Qt::AlignVCenter);
            }
            table->setItem(row, column, cell);
        }
    }
    table->setSortingEnabled(true);
    table->sortItems(sortSection_, sortOrder_);
    table->horizontalHeader()->setStretchLastSection(true);
}

void AnalysisWindow::rememberSort(int section, Qt::SortOrder order) {
    sortSection_ = section;
    sortOrder_ = order;
    restoreTableHeight();
}

void AnalysisWindow::restoreTableHeight() {
    const int chrome = std::max(0, table->height() - table->viewport()->height());
    table->setMinimumHeight(TABLE_MIN_HEIGHT + chrome);
    table->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Preferred);
}

// --------------------------------------------------------------------------
// ReadThread / ImportWindow
// --------------------------------------------------------------------------

ReadThread::ReadThread(const QString &path, const QString &password, QObject *parent)
    : QThread(parent), path(path), password(password) {}

void ReadThread::run() {
    try {
        entries = readEntries(path, password);
        emit readOk();
    } catch (const WordImportError &exc) {
        emit failed(QString::fromUtf8(exc.what()));
    } catch (const std::exception &exc) {
        emit failed(QString::fromUtf8(exc.what()));
    } catch (...) {
        emit failed(QStringLiteral("Unknown error"));
    }
}

static const QList<QPair<QString, QString>> &importPolicyLabels() {
    static const QList<QPair<QString, QString>> labels = {
        {SKIP_EXISTING, QStringLiteral("Skip entries already in the diary")},
        {IMPORT_ALL, QStringLiteral("Import every entry (may create duplicates)")},
    };
    return labels;
}

ImportWindow::ImportWindow(QWidget *parent, LocalStorage *storage) : ScrollableDialog(parent), storage(storage) {
    imported = 0;
    fileReady = false;
    thread = nullptr;
    setWindowTitle(IMPORT_WINDOW_TITLE);
    setMinimumWidth(720);
    buildUi();
    applyRoleFonts(this);
    finishBody();
}

void ImportWindow::buildUi() {
    QVBoxLayout *root = bodyLayout();
    root->setSpacing(10);

    QLabel *title = new QLabel(QStringLiteral("Import from Word"));
    title->setProperty("role", "title");
    root->addWidget(title);

    QLabel *intro = new QLabel(
        QStringLiteral("Open a Word diary, unlock it, and add the entries it holds to "
                       "this diary. Existing entries are never changed or deleted."));
    intro->setWordWrap(true);
    intro->setProperty("role", "hint");
    root->addWidget(intro);

    root->addWidget(buildFileGroup());
    root->addWidget(buildPreviewGroup());
    root->addStretch(1);

    statusLabel = new QLabel(QString());
    statusLabel->setWordWrap(true);
    statusLabel->setProperty("role", "hint");
    root->addWidget(statusLabel);

    QHBoxLayout *buttons = new QHBoxLayout();
    buttons->setContentsMargins(16, 0, 16, 12);
    buttons->setSpacing(6);
    buttons->addStretch(1);
    cancelBtn = new QPushButton(QStringLiteral("Close"));
    connect(cancelBtn, &QPushButton::clicked, this, [this]() { reject(); });
    buttons->addWidget(cancelBtn);
    importBtn = new QPushButton(QStringLiteral("Import"));
    importBtn->setDefault(true);
    connect(importBtn, &QPushButton::clicked, this, [this]() { runImport(); });
    buttons->addWidget(importBtn);
    pinFooter(buttons);

    updateButtons();
}

QWidget *ImportWindow::buildFileGroup() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Source"));
    QVBoxLayout *layout = new QVBoxLayout(box);
    layout->setSpacing(7);

    QHBoxLayout *fileRow = new QHBoxLayout();
    fileRow->setSpacing(6);
    pathEdit = new QLineEdit();
    pathEdit->setReadOnly(true);
    pathEdit->setPlaceholderText(QStringLiteral("No file chosen"));
    browseBtn = new QPushButton(QStringLiteral("Choose File..."));
    connect(browseBtn, &QPushButton::clicked, this, [this]() { chooseFile(); });
    fileRow->addWidget(pathEdit, 1);
    fileRow->addWidget(browseBtn);
    layout->addLayout(fileRow);

    QHBoxLayout *passwordRow = new QHBoxLayout();
    passwordRow->setSpacing(6);
    passwordRow->addWidget(new QLabel(QStringLiteral("Password")));
    passwordEdit = new QLineEdit();
    passwordEdit->setEchoMode(QLineEdit::Password);
    passwordEdit->setPlaceholderText(QStringLiteral("Leave empty if not encrypted"));
    connect(passwordEdit, &QLineEdit::returnPressed, this, [this]() { preview(); });
    connect(passwordEdit, &QLineEdit::textChanged, this, [this](const QString &) { updateButtons(); });
    passwordRow->addWidget(passwordEdit, 1);
    showBox = new QCheckBox(QStringLiteral("Show"));
    connect(showBox, &QCheckBox::toggled, this, [this](bool checked) { toggleVisibility(checked); });
    passwordRow->addWidget(showBox);
    layout->addLayout(passwordRow);

    QHBoxLayout *actions = new QHBoxLayout();
    actions->setSpacing(6);
    previewBtn = new QPushButton(QStringLiteral("Preview"));
    connect(previewBtn, &QPushButton::clicked, this, [this]() { preview(); });
    actions->addWidget(previewBtn);
    actions->addStretch(1);
    layout->addLayout(actions);

    fileHint = new QLabel(QString());
    fileHint->setWordWrap(true);
    fileHint->setProperty("role", "hint");
    layout->addWidget(fileHint);

    return box;
}

QWidget *ImportWindow::buildPreviewGroup() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Preview"));
    QVBoxLayout *layout = new QVBoxLayout(box);
    layout->setSpacing(7);

    previewLabel = new QLabel(QStringLiteral("Choose a Word file and press Preview."));
    previewLabel->setWordWrap(true);
    layout->addWidget(previewLabel);

    QHBoxLayout *policyRow = new QHBoxLayout();
    policyRow->setSpacing(6);
    policyRow->addWidget(new QLabel(QStringLiteral("Existing entries")));
    policyCombo = new QComboBox();
    for (const auto &pair : importPolicyLabels()) policyCombo->addItem(pair.second, pair.first);
    connect(policyCombo, &QComboBox::currentIndexChanged, this, [this](int) { replan(); });
    policyRow->addWidget(policyCombo, 1);
    layout->addLayout(policyRow);

    table = new QTableWidget(0, 3);
    table->setHorizontalHeaderLabels({QStringLiteral("Date"), QStringLiteral("Title"), QStringLiteral("Words")});
    table->setEditTriggers(QAbstractItemView::NoEditTriggers);
    table->setSelectionBehavior(QAbstractItemView::SelectRows);
    table->setAlternatingRowColors(true);
    table->verticalHeader()->setVisible(false);
    QHeaderView *header = table->horizontalHeader();
    header->setSectionResizeMode(0, QHeaderView::ResizeToContents);
    header->setSectionResizeMode(1, QHeaderView::Stretch);
    header->setSectionResizeMode(2, QHeaderView::ResizeToContents);
    table->setMinimumHeight(30 + 5 * 26);
    table->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Preferred);
    layout->addWidget(table);

    return box;
}

void ImportWindow::toggleVisibility(bool visible) {
    passwordEdit->setEchoMode(visible ? QLineEdit::Normal : QLineEdit::Password);
}

void ImportWindow::chooseFile() {
    const QString path = QFileDialog::getOpenFileName(this, QStringLiteral("Choose a Word file"),
                                                      QString(), IMPORT_FILE_FILTER);
    if (path.isEmpty()) return;
    setPath(path);
}

void ImportWindow::setPath(const QString &path) {
    pathEdit->setText(path);
    entries.clear();
    plan.reset();
    fillTable(QVector<DiaryEntry>());
    previewLabel->setText(QStringLiteral("Press Preview to read the file."));
    describeEncryption(path);
    updateButtons();
}

void ImportWindow::describeEncryption(const QString &path) {
    const QFileInfo info(path);
    if (!info.isFile()) {
        fileReady = false;
        fileHint->setText(QStringLiteral("That file no longer exists."));
        fileHint->setProperty("role", "error");
        repolish(fileHint);
        passwordEdit->setEnabled(false);
        return;
    }
    bool encrypted = false;
    try {
        encrypted = isEncryptedWordFile(path);
    } catch (const WordImportError &exc) {
        fileReady = false;
        fileHint->setText(QString::fromUtf8(exc.what()));
        fileHint->setProperty("role", "error");
        repolish(fileHint);
        passwordEdit->setEnabled(false);
        return;
    } catch (const std::exception &exc) {
        fileReady = false;
        fileHint->setText(QString::fromUtf8(exc.what()));
        fileHint->setProperty("role", "error");
        repolish(fileHint);
        passwordEdit->setEnabled(false);
        return;
    }
    fileReady = true;
    fileHint->setProperty("role", "hint");
    repolish(fileHint);
    if (encrypted) {
        fileHint->setText(QStringLiteral("This document is encrypted. Enter its password."));
    } else {
        fileHint->setText(QStringLiteral("This document is not encrypted, so the password is ignored."));
    }
    passwordEdit->setEnabled(encrypted);
}

void ImportWindow::preview() {
    if (!fileReady || thread != nullptr) return;
    setBusy(true, QStringLiteral("Reading the file..."));
    thread = new ReadThread(chosenPath(), passwordEdit->text(), this);
    connect(thread, &ReadThread::readOk, this, [this]() { onReadOk(); });
    connect(thread, &ReadThread::failed, this, [this](const QString &message) { onReadFailed(message); });
    connect(thread, &QThread::finished, this, [this]() { onReadFinished(); });
    thread->start();
}

void ImportWindow::onReadOk() {
    if (thread) entries = thread->entries;
    else entries.clear();
    replan();
    fillTable(entries);
    if (entries.size() > MAX_PREVIEW_ROWS) {
        statusLabel->setText(QStringLiteral(
            "Showing the first %1 of %2 entries. All of them are imported.")
            .arg(formatNumber(MAX_PREVIEW_ROWS))
            .arg(formatNumber(entries.size())));
    }
}

void ImportWindow::onReadFailed(const QString &message) {
    entries.clear();
    plan.reset();
    fillTable(QVector<DiaryEntry>());
    previewLabel->setText(QStringLiteral("Could not read the file."));
    statusMessage = QStringLiteral("Read failed");
    QMessageBox::warning(this, QStringLiteral("Cannot Read File"), message);
}

void ImportWindow::onReadFinished() {
    if (thread) {
        thread->deleteLater();
        thread = nullptr;
    }
    setBusy(false);
}

void ImportWindow::replan() {
    if (entries.isEmpty()) {
        plan.reset();
        return;
    }
    plan = planImport(*storage, entries, policyCombo->currentData().toString(), chosenPath());
    previewLabel->setText(planText());
    updateButtons();
}

QString ImportWindow::planText() const {
    if (!plan) return QString();
    QString text = QStringLiteral("%1 entries found, %2 to add")
                       .arg(formatNumber(plan->parsed()))
                       .arg(formatNumber(plan->toAdd()));
    if (plan->duplicateCount()) {
        text += QStringLiteral(", %1 already in the diary").arg(formatNumber(plan->duplicateCount()));
    }
    return text + QStringLiteral(". Total: %1 words.").arg(formatNumber(plan->totalWords));
}

void ImportWindow::runImport() {
    if (!plan || plan->added.isEmpty()) return;
    const auto confirm = QMessageBox::question(
        this, QStringLiteral("Import Entries"),
        QStringLiteral("Add %1 entries to the diary?\n(%2)\n\nExisting entries are left as they are.")
            .arg(formatNumber(plan->toAdd()), storage->dbPath),
        QMessageBox::Yes | QMessageBox::No, QMessageBox::Yes);
    if (confirm != QMessageBox::Yes) return;

    setBusy(true, QStringLiteral("Importing..."));
    try {
        imported = ::runImport(*storage, *plan);
    } catch (const std::exception &exc) {
        setBusy(false);
        QMessageBox::critical(this, QStringLiteral("Import Failed"), QString::fromUtf8(exc.what()));
        return;
    } catch (...) {
        setBusy(false);
        QMessageBox::critical(this, QStringLiteral("Import Failed"), QStringLiteral("Unknown error"));
        return;
    }

    const QString sourceName = plan->source.isEmpty()
                                   ? QStringLiteral("the Word file")
                                   : QFileInfo(plan->source).fileName();
    statusMessage = QStringLiteral("Imported %1 entries from %2").arg(imported).arg(sourceName);
    QMessageBox::information(this, QStringLiteral("Import Complete"), statusMessage + QStringLiteral("."));
    accept();
}

QString ImportWindow::chosenPath() const {
    return pathEdit->text().trimmed();
}

void ImportWindow::fillTable(const QVector<DiaryEntry> &items) {
    const int shown = std::min(int(items.size()), MAX_PREVIEW_ROWS);
    table->setRowCount(shown);
    for (int row = 0; row < shown; ++row) {
        const DiaryEntry &entry = items.at(row);
        const QStringList texts = {entry.date, entry.displayTitle(), formatNumber(entry.wordCount())};
        for (int column = 0; column < 3; ++column) {
            QTableWidgetItem *item = new QTableWidgetItem(texts.at(column));
            if (column == 1) item->setToolTip(entry.displayTitle());
            table->setItem(row, column, item);
        }
    }
    table->resizeRowsToContents();
}

void ImportWindow::setBusy(bool busy, const QString &message) {
    for (QWidget *widget : {static_cast<QWidget *>(browseBtn), static_cast<QWidget *>(previewBtn),
                            static_cast<QWidget *>(showBox), static_cast<QWidget *>(policyCombo)}) {
        widget->setEnabled(!busy);
    }
    if (busy) {
        setCursor(Qt::WaitCursor);
        if (!message.isEmpty()) statusLabel->setText(message);
    } else {
        unsetCursor();
        updateButtons();
    }
}

void ImportWindow::updateButtons() {
    const bool busy = thread != nullptr;
    previewBtn->setEnabled(fileReady && !busy);
    const bool canImport = plan.has_value() && !plan->added.isEmpty() && !busy;
    importBtn->setEnabled(canImport);
    importBtn->setText(!plan.has_value()
                           ? QStringLiteral("Import")
                           : QStringLiteral("Import (%1)").arg(formatNumber(plan->toAdd())));
}

// --------------------------------------------------------------------------
// ExportThread / ExportDialog
// --------------------------------------------------------------------------

static const QMap<QString, QString> &scopeLabels() {
    static const QMap<QString, QString> labels = {
        {SCOPE_ALL, QStringLiteral("All entries")},
        {SCOPE_FILTERED, QStringLiteral("Current search results")},
        {SCOPE_RANGE, QStringLiteral("Date range")},
    };
    return labels;
}

static const QMap<QString, QString> &exportSortLabels() {
    static const QMap<QString, QString> labels = {
        {EXPORT_SORT_DATE_ASC, QStringLiteral("Date (oldest first)")},
        {EXPORT_SORT_DATE_DESC, QStringLiteral("Date (newest first)")},
        {EXPORT_SORT_TITLE_ASC, QStringLiteral("Title (A-Z)")},
        {EXPORT_SORT_TITLE_DESC, QStringLiteral("Title (Z-A)")},
        {EXPORT_SORT_WORDS_ASC, QStringLiteral("Word count (fewest first)")},
        {EXPORT_SORT_WORDS_DESC, QStringLiteral("Word count (most first)")},
    };
    return labels;
}

static const QMap<QString, QString> &pageLabels() {
    static const QMap<QString, QString> labels = {
        {PAGE_A4, QStringLiteral("A4")},
        {PAGE_LETTER, QStringLiteral("Letter")},
    };
    return labels;
}

static const QMap<QString, QString> &delimiterLabels() {
    static const QMap<QString, QString> labels = {
        {CSV_COMMA, QStringLiteral("Comma")},
        {CSV_SEMICOLON, QStringLiteral("Semicolon")},
        {CSV_TAB, QStringLiteral("Tab")},
    };
    return labels;
}

static const QMap<QString, QString> &saveFilters() {
    static const QMap<QString, QString> filters = {
        {FORMAT_DOCX, QStringLiteral("Word documents (*.docx);;All files (*)")},
        {FORMAT_PDF, QStringLiteral("PDF documents (*.pdf);;All files (*)")},
        {FORMAT_CSV, QStringLiteral("CSV files (*.csv);;All files (*)")},
    };
    return filters;
}

static bool settingBool(const QVariant &value, bool fallback) {
    if (!value.isValid() || value.isNull()) return fallback;
    if (value.typeId() == QMetaType::Bool) return value.toBool();
    const QString s = value.toString().trimmed().toLower();
    return s == QLatin1String("1") || s == QLatin1String("true")
           || s == QLatin1String("yes") || s == QLatin1String("on");
}

static int settingInt(const QVariant &value, int fallback) {
    if (!value.isValid() || value.isNull()) return fallback;
    bool ok = false;
    const int i = value.toString().toInt(&ok);
    return ok ? i : fallback;
}

static double settingFloat(const QVariant &value, double fallback) {
    if (!value.isValid() || value.isNull()) return fallback;
    bool ok = false;
    const double d = value.toString().toDouble(&ok);
    return ok ? d : fallback;
}

static QString replaceSuffix(const QString &path, const QString &ext) {
    const int slash = std::max(path.lastIndexOf(QLatin1Char('/')), path.lastIndexOf(QLatin1Char('\\')));
    const int dot = path.lastIndexOf(QLatin1Char('.'));
    if (dot > slash) return path.left(dot) + ext;
    return path + ext;
}

static bool hasKnownExportSuffix(const QString &path) {
    const QString suffix = QFileInfo(path).suffix().toLower();
    if (suffix.isEmpty()) return false;
    const QString dotted = QLatin1Char('.') + suffix;
    for (const QString &value : FORMAT_EXTENSIONS) {
        if (value == dotted) return true;
    }
    return false;
}

ExportThread::ExportThread(const QString &path, const QVector<DiaryEntry> &entries,
                           const ExportOptions &options, QObject *parent)
    : QThread(parent), path(path), entries(entries), options(options) {}

void ExportThread::run() {
    try {
        result = exportDiary(path, entries, options);
        emit exported();
    } catch (const ExportError &exc) {
        emit failed(QString::fromUtf8(exc.what()));
    } catch (const std::exception &exc) {
        emit failed(QString::fromUtf8(exc.what()));
    } catch (...) {
        emit failed(QStringLiteral("Unknown error"));
    }
}

ExportDialog::ExportDialog(QWidget *parent, const QMap<QString, DiaryEntry> &entries,
                           const QSet<QString> &visibleIds, bool encrypted, QSettings *settings)
    : ScrollableDialog(parent), entries(entries), visibleIds(visibleIds), encrypted(encrypted), settings(settings) {
    thread = nullptr;
    autoPath = true;
    summaryOk = false;

    QStringList dates;
    for (const DiaryEntry &entry : this->entries) {
        if (parseDateValid(entry.date)) dates << entry.date;
    }
    std::sort(dates.begin(), dates.end());
    firstDate = dates.isEmpty() ? todayStr() : dates.first();
    lastDate = dates.isEmpty() ? todayStr() : dates.last();

    setWindowTitle(EXPORT_WINDOW_TITLE);
    setMinimumWidth(EXPORT_MIN_WIDTH);
    buildUi();
    applyRoleFonts(this);
    loadPreferences();
    onFormatChanged();
    onScopeChanged();
    updateSummary();
    finishBody();
}

void ExportDialog::buildUi() {
    QVBoxLayout *root = bodyLayout();
    root->setSpacing(10);

    QLabel *title = new QLabel(EXPORT_WINDOW_TITLE);
    title->setProperty("role", "title");
    root->addWidget(title);

    QLabel *intro = new QLabel(
        QStringLiteral("Write the diary to a Word, PDF or CSV file. The export is a "
                       "snapshot of the entries as they are now; the database is not "
                       "changed."));
    intro->setWordWrap(true);
    intro->setProperty("role", "hint");
    root->addWidget(intro);

    if (encrypted) {
        QLabel *warning = new QLabel(ENCRYPTED_WARNING);
        warning->setWordWrap(true);
        warning->setProperty("role", "error");
        root->addWidget(warning);
    }

    root->addWidget(buildFormatGroup());
    root->addWidget(buildEntriesGroup());

    documentGroup_ = buildDocumentGroup();
    pageGroup_ = buildPageGroup();
    csvGroup_ = buildCsvGroup();
    root->addWidget(documentGroup_);
    root->addWidget(pageGroup_);
    root->addWidget(csvGroup_);
    root->addWidget(buildOutputGroup());

    summaryLabel = new QLabel(QString());
    summaryLabel->setWordWrap(true);
    summaryLabel->setProperty("role", "hint");
    root->addWidget(summaryLabel);
    root->addStretch(1);

    QHBoxLayout *buttons = new QHBoxLayout();
    buttons->setContentsMargins(16, 0, 16, 12);
    buttons->setSpacing(6);
    buttons->addStretch(1);
    closeBtn = new QPushButton(QStringLiteral("Close"));
    connect(closeBtn, &QPushButton::clicked, this, [this]() { reject(); });
    buttons->addWidget(closeBtn);
    exportBtn = new QPushButton(QStringLiteral("Export"));
    exportBtn->setDefault(true);
    connect(exportBtn, &QPushButton::clicked, this, [this]() { startExport(); });
    buttons->addWidget(exportBtn);
    pinFooter(buttons);
}

QWidget *ExportDialog::buildFormatGroup() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Format"));
    QFormLayout *form = new QFormLayout(box);
    form->setSpacing(8);
    formatCombo = new QComboBox();
    for (const QString &fmt : FORMATS) formatCombo->addItem(FORMAT_LABELS.value(fmt), fmt);
    connect(formatCombo, &QComboBox::currentIndexChanged, this, [this](int) { onFormatChanged(); });
    form->addRow(QStringLiteral("File type"), formatCombo);
    return box;
}

QWidget *ExportDialog::buildEntriesGroup() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Entries"));
    QFormLayout *form = new QFormLayout(box);
    form->setSpacing(8);

    scopeCombo = new QComboBox();
    for (const QString &scope : EXPORT_SCOPES) scopeCombo->addItem(scopeLabels().value(scope), scope);
    connect(scopeCombo, &QComboBox::currentIndexChanged, this, [this](int) { onScopeChanged(); });
    form->addRow(QStringLiteral("Include"), scopeCombo);

    rangeWidget = new QWidget();
    QHBoxLayout *rangeRow = new QHBoxLayout(rangeWidget);
    rangeRow->setContentsMargins(0, 0, 0, 0);
    rangeRow->setSpacing(6);
    fromEdit = new QDateEdit();
    toEdit = new QDateEdit();
    for (QDateEdit *edit : {fromEdit, toEdit}) {
        edit->setDisplayFormat(QT_DATE_FORMAT);
        edit->setCalendarPopup(true);
        connect(edit, &QDateEdit::dateChanged, this, [this](const QDate &) { updateSummary(); });
    }
    fromEdit->setDate(strToQDate(firstDate));
    toEdit->setDate(strToQDate(lastDate));
    rangeRow->addWidget(fromEdit);
    rangeRow->addWidget(new QLabel(QStringLiteral("to")));
    rangeRow->addWidget(toEdit);
    rangeRow->addStretch(1);
    form->addRow(QStringLiteral("Date range"), rangeWidget);

    sortCombo = new QComboBox();
    for (const QString &order : EXPORT_SORTS) sortCombo->addItem(exportSortLabels().value(order), order);
    connect(sortCombo, &QComboBox::currentIndexChanged, this, [this](int) { updateSummary(); });
    form->addRow(QStringLiteral("Order"), sortCombo);

    includeEmptyCheck = new QCheckBox(QStringLiteral("Include entries with no title or text"));
    connect(includeEmptyCheck, &QCheckBox::toggled, this, [this](bool) { updateSummary(); });
    form->addRow(QString(), includeEmptyCheck);

    return box;
}

QWidget *ExportDialog::buildDocumentGroup() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Document"));
    QFormLayout *form = new QFormLayout(box);
    form->setSpacing(8);

    titleEdit = new QLineEdit(APP_NAME);
    form->addRow(QStringLiteral("Title"), titleEdit);

    fontCombo = new QComboBox();
    QSet<QString> seen;
    for (const QString &name : resolveFontStack()) {
        if (!name.isEmpty() && !seen.contains(name)) {
            fontCombo->addItem(name, name);
            seen.insert(name);
        }
    }
    QStringList installed = QFontDatabase::families();
    std::sort(installed.begin(), installed.end());
    for (const QString &name : installed) {
        if (!name.isEmpty() && !seen.contains(name)) {
            fontCombo->addItem(name, name);
            seen.insert(name);
        }
    }

    sizeSpin = new QSpinBox();
    sizeSpin->setRange(MIN_FONT_SIZE, MAX_FONT_SIZE);
    sizeSpin->setSuffix(QStringLiteral(" pt"));
    sizeSpin->setValue(DEFAULT_FONT_SIZE);
    connect(sizeSpin, &QSpinBox::valueChanged, this, [this](int) { updateSummary(); });

    summaryCheck = new QCheckBox(QStringLiteral("Include a summary under the title"));
    summaryCheck->setChecked(true);
    wordCountCheck = new QCheckBox(QStringLiteral("Show the word count under each heading"));
    metadataCheck = new QCheckBox(QStringLiteral("Show the created and updated times"));
    for (QCheckBox *check : {summaryCheck, wordCountCheck, metadataCheck}) {
        connect(check, &QCheckBox::toggled, this, [this](bool) { updateSummary(); });
    }

    form->addRow(QStringLiteral("Font"), fontCombo);
    form->addRow(QStringLiteral("Size"), sizeSpin);
    form->addRow(QString(), summaryCheck);
    form->addRow(QString(), wordCountCheck);
    form->addRow(QString(), metadataCheck);
    return box;
}

QWidget *ExportDialog::buildPageGroup() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Page"));
    QFormLayout *form = new QFormLayout(box);
    form->setSpacing(8);

    pageCombo = new QComboBox();
    for (const QString &size : PAGE_SIZES) pageCombo->addItem(pageLabels().value(size), size);
    connect(pageCombo, &QComboBox::currentIndexChanged, this, [this](int) { updateSummary(); });

    marginSpin = new QDoubleSpinBox();
    marginSpin->setRange(0.0, MAX_MARGIN_MM);
    marginSpin->setDecimals(0);
    marginSpin->setSuffix(QStringLiteral(" mm"));
    marginSpin->setValue(DEFAULT_MARGIN_MM);
    connect(marginSpin, &QDoubleSpinBox::valueChanged, this, [this](double) { updateSummary(); });

    pageBreakCheck = new QCheckBox(QStringLiteral("Start each entry on a new page"));
    connect(pageBreakCheck, &QCheckBox::toggled, this, [this](bool) { updateSummary(); });

    form->addRow(QStringLiteral("Page size"), pageCombo);
    form->addRow(QStringLiteral("Margin"), marginSpin);
    form->addRow(QString(), pageBreakCheck);
    return box;
}

QWidget *ExportDialog::buildCsvGroup() {
    QGroupBox *box = new QGroupBox(QStringLiteral("CSV columns"));
    QVBoxLayout *layout = new QVBoxLayout(box);
    layout->setSpacing(8);

    QGridLayout *grid = new QGridLayout();
    grid->setSpacing(5);
    for (int index = 0; index < CSV_COLUMNS.size(); ++index) {
        const QString column = CSV_COLUMNS.at(index);
        QCheckBox *check = new QCheckBox(CSV_LABELS.value(column));
        check->setChecked(DEFAULT_CSV_COLUMNS.contains(column));
        connect(check, &QCheckBox::toggled, this, [this](bool) { updateSummary(); });
        grid->addWidget(check, index / 3, index % 3);
        columnBoxes[column] = check;
    }
    layout->addLayout(grid);

    QFormLayout *form = new QFormLayout();
    form->setSpacing(8);
    delimiterCombo = new QComboBox();
    for (const QString &delimiter : CSV_DELIMITERS) {
        delimiterCombo->addItem(delimiterLabels().value(delimiter), delimiter);
    }
    connect(delimiterCombo, &QComboBox::currentIndexChanged, this, [this](int) { updateSummary(); });
    headerCheck = new QCheckBox(QStringLiteral("Include a header row"));
    headerCheck->setChecked(true);
    connect(headerCheck, &QCheckBox::toggled, this, [this](bool) { updateSummary(); });
    form->addRow(QStringLiteral("Separator"), delimiterCombo);
    form->addRow(QString(), headerCheck);
    layout->addLayout(form);
    return box;
}

QWidget *ExportDialog::buildOutputGroup() {
    QGroupBox *box = new QGroupBox(QStringLiteral("Output"));
    QVBoxLayout *layout = new QVBoxLayout(box);
    layout->setSpacing(7);

    QHBoxLayout *row = new QHBoxLayout();
    row->setSpacing(6);
    pathEdit = new QLineEdit();
    connect(pathEdit, &QLineEdit::textEdited, this, [this](const QString &text) { onPathEdited(text); });
    browseBtn = new QPushButton(QStringLiteral("Choose..."));
    connect(browseBtn, &QPushButton::clicked, this, [this]() { choosePath(); });
    row->addWidget(pathEdit, 1);
    row->addWidget(browseBtn);
    layout->addLayout(row);

    QLabel *hintLabel = new QLabel(QStringLiteral("The folder and file name the export will be written to."));
    hintLabel->setProperty("role", "hint");
    hintLabel->setWordWrap(true);
    layout->addWidget(hintLabel);
    return box;
}

void ExportDialog::onPathEdited(const QString &text) {
    Q_UNUSED(text);
    autoPath = false;
    updateButtons();
}

void ExportDialog::onFormatChanged() {
    if (!summaryLabel) return;
    const QString fmt = formatCombo->currentData().toString();
    if (autoPath || pathEdit->text().trimmed().isEmpty()) {
        pathEdit->setText(defaultPath(fmt));
    } else {
        const QString current = pathEdit->text();
        if (hasKnownExportSuffix(current)) {
            pathEdit->setText(replaceSuffix(current, FORMAT_EXTENSIONS.value(fmt)));
        }
    }
    pageGroup_->setVisible(fmt == FORMAT_DOCX || fmt == FORMAT_PDF);
    csvGroup_->setVisible(fmt == FORMAT_CSV);
    updateSummary();
}

void ExportDialog::onScopeChanged() {
    if (!summaryLabel) return;
    rangeWidget->setVisible(scopeCombo->currentData().toString() == SCOPE_RANGE);
    updateSummary();
}

QString ExportDialog::defaultPath(const QString &fmt) const {
    QString directory = QDir::homePath();
    if (settings) {
        const QString saved = settings->value(QStringLiteral("export/last_dir"), QString()).toString();
        if (!saved.isEmpty() && QDir(saved).exists()) directory = saved;
    }
    return QDir(directory).filePath(QStringLiteral("MyDiary-%1%2").arg(todayStr(), FORMAT_EXTENSIONS.value(fmt)));
}

ExportOptions ExportDialog::options() const {
    ExportOptions o;
    const QString scope = scopeCombo->currentData().toString();
    const bool isRange = scope == SCOPE_RANGE;
    QString family = fontCombo->currentData().toString();
    if (family.isEmpty()) family = resolveFontStack().value(0);
    QStringList fallbacks;
    fallbacks << family;
    for (const QString &name : resolveFontStack()) {
        if (name != family) fallbacks << name;
    }
    QStringList columns;
    for (const QString &column : CSV_COLUMNS) {
        if (columnBoxes.value(column) && columnBoxes.value(column)->isChecked()) columns << column;
    }
    o.fmt = formatCombo->currentData().toString();
    o.scope = scope;
    o.entryIds = visibleIds;
    o.hasEntryIds = true;
    o.dateFrom = isRange ? qdateToStr(fromEdit->date()) : QString();
    o.dateTo = isRange ? qdateToStr(toEdit->date()) : QString();
    o.sort = sortCombo->currentData().toString();
    o.includeEmpty = includeEmptyCheck->isChecked();
    o.documentTitle = titleEdit->text().trimmed().isEmpty() ? APP_NAME : titleEdit->text().trimmed();
    o.includeSummary = summaryCheck->isChecked();
    o.fontFamilies = fallbacks;
    o.fontSize = sizeSpin->value();
    o.pageSize = pageCombo->currentData().toString();
    o.marginMm = marginSpin->value();
    o.pageBreak = pageBreakCheck->isChecked();
    o.showWordCount = wordCountCheck->isChecked();
    o.showMetadata = metadataCheck->isChecked();
    o.delimiter = delimiterCombo->currentData().toString();
    o.header = headerCheck->isChecked();
    o.columns = columns;
    return o;
}

void ExportDialog::updateSummary() {
    if (!summaryLabel) return;
    QVector<DiaryEntry> allEntries = entries.values();
    QVector<DiaryEntry> selected;
    try {
        selected = selectEntries(allEntries, options());
    } catch (const ExportError &exc) {
        summaryOk = false;
        summaryLabel->setText(QString::fromUtf8(exc.what()));
        updateButtons();
        return;
    }
    int words = 0;
    for (const DiaryEntry &entry : selected) words += entry.wordCount();
    const QString count = formatNumber(selected.size());
    const QString noun = selected.size() == 1 ? QStringLiteral("entry") : QStringLiteral("entries");
    if (!selected.isEmpty()) {
        summaryLabel->setText(QStringLiteral("%1 %2 - %3 words will be exported")
                                  .arg(count, noun, formatNumber(words)));
    } else {
        summaryLabel->setText(QStringLiteral("There are no entries to export."));
    }
    summaryOk = !selected.isEmpty();
    updateButtons();
}

void ExportDialog::updateButtons() {
    if (!exportBtn) return;
    const bool busy = thread != nullptr;
    bool columnsOk = formatCombo->currentData().toString() != FORMAT_CSV;
    if (!columnsOk) {
        for (QCheckBox *box : columnBoxes) {
            if (box->isChecked()) {
                columnsOk = true;
                break;
            }
        }
    }
    exportBtn->setEnabled(summaryOk && columnsOk && !busy);
    exportBtn->setText(busy ? QStringLiteral("Exporting...") : QStringLiteral("Export"));
    closeBtn->setEnabled(!busy);
    browseBtn->setEnabled(!busy);
}

void ExportDialog::choosePath() {
    const QString fmt = formatCombo->currentData().toString();
    const QString start = pathEdit->text().isEmpty() ? defaultPath(fmt) : pathEdit->text();
    const QString path = QFileDialog::getSaveFileName(this, EXPORT_WINDOW_TITLE, start, saveFilters().value(fmt));
    if (!path.isEmpty()) {
        autoPath = false;
        pathEdit->setText(path);
        updateButtons();
    }
}

std::optional<QString> ExportDialog::targetPath() {
    const QString raw = pathEdit->text().trimmed();
    if (raw.isEmpty()) {
        QMessageBox::information(this, EXPORT_WINDOW_TITLE, QStringLiteral("Choose where to save the export."));
        return std::nullopt;
    }
    QString path = raw;
    if (!hasKnownExportSuffix(path)) {
        path = replaceSuffix(path, FORMAT_EXTENSIONS.value(formatCombo->currentData().toString()));
    }
    pathEdit->setText(path);
    return path;
}

void ExportDialog::startExport() {
    if (thread != nullptr) return;
    const auto pathOpt = targetPath();
    if (!pathOpt) return;
    const QString path = *pathOpt;
    if (QFileInfo::exists(path)) {
        const auto answer = QMessageBox::question(
            this, QStringLiteral("Replace File?"),
            QStringLiteral("%1 already exists.\nReplace it?").arg(QFileInfo(path).fileName()),
            QMessageBox::Yes | QMessageBox::No, QMessageBox::No);
        if (answer != QMessageBox::Yes) return;
    }

    const ExportOptions opts = options();
    const QVector<DiaryEntry> allEntries = entries.values();
    QVector<DiaryEntry> selected;
    try {
        selected = selectEntries(allEntries, opts);
    } catch (const ExportError &exc) {
        QMessageBox::warning(this, QStringLiteral("Export Failed"), QString::fromUtf8(exc.what()));
        return;
    }
    if (selected.isEmpty()) {
        QMessageBox::information(this, EXPORT_WINDOW_TITLE, QStringLiteral("There are no entries to export."));
        return;
    }

    savePreferences(opts, path);
    thread = new ExportThread(path, allEntries, opts, this);
    connect(thread, &ExportThread::exported, this, [this]() { onExported(); });
    connect(thread, &ExportThread::failed, this, [this](const QString &message) { onFailed(message); });
    connect(thread, &QThread::finished, this, [this]() { onThreadDone(); });
    updateButtons();
    thread->start();
}

void ExportDialog::onExported() {
    if (!thread || !thread->result) return;
    result = thread->result;
    summaryLabel->setText(QStringLiteral("Exported %1 entries to %2")
                              .arg(formatNumber(result->entries), result->path));
    QMessageBox::information(this, QStringLiteral("Export Complete"),
                             QStringLiteral("Exported %1 entries to:\n%2")
                                 .arg(formatNumber(result->entries), result->path));
    accept();
}

void ExportDialog::onFailed(const QString &message) {
    summaryLabel->setText(QStringLiteral("The export did not finish."));
    QMessageBox::warning(this, QStringLiteral("Export Failed"), message);
}

void ExportDialog::onThreadDone() {
    if (thread) {
        thread->deleteLater();
        thread = nullptr;
    }
    updateSummary();
    updateButtons();
}

void ExportDialog::loadPreferences() {
    if (!settings) return;

    const QString fmt = settings->value(QStringLiteral("export/format"), FORMAT_DOCX).toString();
    int index = formatCombo->findData(fmt);
    if (index >= 0) formatCombo->setCurrentIndex(index);

    const QString family = settings->value(QStringLiteral("export/font"), QString()).toString();
    index = fontCombo->findData(family);
    if (index >= 0) fontCombo->setCurrentIndex(index);

    sizeSpin->setValue(std::min(std::max(settingInt(settings->value(QStringLiteral("export/font_size"), DEFAULT_FONT_SIZE),
                                                DEFAULT_FONT_SIZE), MIN_FONT_SIZE), MAX_FONT_SIZE));

    const QString page = settings->value(QStringLiteral("export/page_size"), PAGE_A4).toString();
    index = pageCombo->findData(page);
    if (index >= 0) pageCombo->setCurrentIndex(index);

    marginSpin->setValue(std::min(std::max(settingFloat(settings->value(QStringLiteral("export/margin_mm"), DEFAULT_MARGIN_MM),
                                                     DEFAULT_MARGIN_MM), 0.0), MAX_MARGIN_MM));
    pageBreakCheck->setChecked(settingBool(settings->value(QStringLiteral("export/page_break")), false));
    wordCountCheck->setChecked(settingBool(settings->value(QStringLiteral("export/word_count")), false));
    metadataCheck->setChecked(settingBool(settings->value(QStringLiteral("export/metadata")), false));
    summaryCheck->setChecked(settingBool(settings->value(QStringLiteral("export/summary")), true));
    includeEmptyCheck->setChecked(settingBool(settings->value(QStringLiteral("export/include_empty")), false));
    headerCheck->setChecked(settingBool(settings->value(QStringLiteral("export/header")), true));

    const QString delimiter = settings->value(QStringLiteral("export/delimiter"), CSV_COMMA).toString();
    index = delimiterCombo->findData(delimiter);
    if (index >= 0) delimiterCombo->setCurrentIndex(index);

    const QString savedColumns = settings->value(QStringLiteral("export/columns"),
                                                 DEFAULT_CSV_COLUMNS.join(QLatin1Char(','))).toString();
    const QStringList parts = savedColumns.split(QLatin1Char(','), Qt::SkipEmptyParts);
    const QSet<QString> wanted(parts.begin(), parts.end());
    for (auto it = columnBoxes.constBegin(); it != columnBoxes.constEnd(); ++it) {
        it.value()->setChecked(wanted.contains(it.key()));
    }

    const QString sort = settings->value(QStringLiteral("export/sort"), EXPORT_SORT_DATE_ASC).toString();
    index = sortCombo->findData(sort);
    if (index >= 0) sortCombo->setCurrentIndex(index);
}

void ExportDialog::savePreferences(const ExportOptions &options, const QString &path) {
    if (!settings) return;
    settings->setValue(QStringLiteral("export/format"), options.fmt);
    settings->setValue(QStringLiteral("export/last_dir"), QFileInfo(path).path());
    settings->setValue(QStringLiteral("export/font"), options.fontFamilies.value(0));
    settings->setValue(QStringLiteral("export/font_size"), options.fontSize);
    settings->setValue(QStringLiteral("export/page_size"), options.pageSize);
    settings->setValue(QStringLiteral("export/margin_mm"), options.marginMm);
    settings->setValue(QStringLiteral("export/page_break"), options.pageBreak);
    settings->setValue(QStringLiteral("export/word_count"), options.showWordCount);
    settings->setValue(QStringLiteral("export/metadata"), options.showMetadata);
    settings->setValue(QStringLiteral("export/summary"), options.includeSummary);
    settings->setValue(QStringLiteral("export/include_empty"), options.includeEmpty);
    settings->setValue(QStringLiteral("export/delimiter"), options.delimiter);
    settings->setValue(QStringLiteral("export/header"), options.header);
    settings->setValue(QStringLiteral("export/columns"), options.columns.join(QLatin1Char(',')));
    settings->setValue(QStringLiteral("export/sort"), options.sort);
    settings->sync();
}

void ExportDialog::reject() {
    if (thread != nullptr) return;
    QDialog::reject();
}

void ExportDialog::closeEvent(QCloseEvent *event) {
    if (thread != nullptr) {
        event->ignore();
        return;
    }
    QDialog::closeEvent(event);
}

// --------------------------------------------------------------------------
// CalendarGrid / DiaryCalendarWidget
// --------------------------------------------------------------------------

CalendarGrid::CalendarGrid(QWidget *parent) : QWidget(parent) {
    const QDate today = QDate::currentDate();
    year = today.year();
    month = today.month();
    selectedDate = today;
    hoverIndex = -1;
    setMouseTracking(true);
    setCursor(Qt::PointingHandCursor);
    setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed);
    setFixedHeight(HEADER_HEIGHT + ROWS * ROW_HEIGHT + 4);
}

void CalendarGrid::setMonth(int yearVal, int monthVal) {
    if (year == yearVal && month == monthVal) return;
    year = yearVal;
    month = monthVal;
    hoverIndex = -1;
    update();
}

void CalendarGrid::setSelectedDate(const QDate &dateVal) {
    if (!dateVal.isValid()) return;
    selectedDate = dateVal;
    update();
}

void CalendarGrid::setEntryDates(const QSet<QString> &dates) {
    if (dates == entryDates) return;
    entryDates = dates;
    update();
}

QDate CalendarGrid::startDate() const {
    const QDate first(year, month, 1);
    const int offset = first.dayOfWeek() % 7;
    return first.addDays(-offset);
}

QDate CalendarGrid::cellDate(int index) const {
    return startDate().addDays(index);
}

int CalendarGrid::indexAt(const QPointF &pos) const {
    const double y = pos.y() - HEADER_HEIGHT;
    if (y < 0 || y >= ROWS * ROW_HEIGHT) return -1;
    const double colWidth = width() / double(COLS);
    if (colWidth <= 0) return -1;
    const int col = int(pos.x() / colWidth);
    const int row = int(y / ROW_HEIGHT);
    if (col >= 0 && col < COLS && row >= 0 && row < ROWS) return row * COLS + col;
    return -1;
}

QSize CalendarGrid::sizeHint() const {
    return QSize(230, HEADER_HEIGHT + ROWS * ROW_HEIGHT + 4);
}

void CalendarGrid::mouseMoveEvent(QMouseEvent *event) {
    const int idx = indexAt(event->position());
    if (idx != hoverIndex) {
        hoverIndex = idx;
        update();
    }
    QWidget::mouseMoveEvent(event);
}

void CalendarGrid::leaveEvent(QEvent *event) {
    if (hoverIndex != -1) {
        hoverIndex = -1;
        update();
    }
    QWidget::leaveEvent(event);
}

void CalendarGrid::mousePressEvent(QMouseEvent *event) {
    if (event->button() == Qt::LeftButton) {
        const int idx = indexAt(event->position());
        if (idx >= 0) {
            const QDate clicked = cellDate(idx);
            selectedDate = clicked;
            if (clicked.year() != year || clicked.month() != month) {
                year = clicked.year();
                month = clicked.month();
            }
            update();
            emit dateClicked(clicked);
            return;
        }
    }
    QWidget::mousePressEvent(event);
}

void CalendarGrid::mouseDoubleClickEvent(QMouseEvent *event) {
    if (event->button() == Qt::LeftButton) {
        const int idx = indexAt(event->position());
        if (idx >= 0) {
            emit dateDoubleClicked(cellDate(idx));
            return;
        }
    }
    QWidget::mouseDoubleClickEvent(event);
}

void CalendarGrid::paintEvent(QPaintEvent *event) {
    Q_UNUSED(event);
    QPainter painter(this);
    painter.setRenderHint(QPainter::Antialiasing, true);

    const double colWidth = width() / double(COLS);
    const QFont baseFont = font();
    const QMap<QString, QString> c = themeColors();

    QFont headerFont = baseFont;
    const int basePoint = baseFont.pointSize();
    headerFont.setPointSize(std::max(7, basePoint > 0 ? basePoint - 1 : 8));
    headerFont.setBold(false);
    painter.setFont(headerFont);
    painter.setPen(QColor(c.value(QStringLiteral("text_muted"))));
    static const char *weekdays[] = {"Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"};
    for (int col = 0; col < COLS; ++col) {
        const QRectF rect(col * colWidth, 0, colWidth, HEADER_HEIGHT);
        painter.drawText(rect, Qt::AlignCenter, QString::fromLatin1(weekdays[col]));
    }

    const QDate today = QDate::currentDate();
    const QDate start = startDate();

    for (int idx = 0; idx < ROWS * COLS; ++idx) {
        const int row = idx / COLS;
        const int col = idx % COLS;
        const QDate cell = start.addDays(idx);
        const QString dateStr = qdateToStr(cell);
        const bool inMonth = cell.year() == year && cell.month() == month;
        const bool hasEntry = entryDates.contains(dateStr);
        const bool isSelected = cell == selectedDate;
        const bool isToday = cell == today;
        const bool isHovered = idx == hoverIndex;

        const double x = col * colWidth;
        const double y = HEADER_HEIGHT + row * ROW_HEIGHT;
        const double d = std::min({colWidth - 4.0, double(ROW_HEIGHT - 1), 22.0});
        const double cx = x + colWidth / 2.0;
        const double cy = y + ROW_HEIGHT / 2.0;
        const QRectF circleRect(cx - d / 2.0, cy - d / 2.0, d, d);

        if (isSelected) {
            painter.setPen(Qt::NoPen);
            painter.setBrush(QColor(c.value(QStringLiteral("accent"))));
            painter.drawEllipse(circleRect);
        } else if (isHovered) {
            painter.setPen(Qt::NoPen);
            painter.setBrush(QColor(c.value(QStringLiteral("hover"))));
            painter.drawEllipse(circleRect);
        } else if (isToday) {
            painter.setPen(QPen(QColor(c.value(QStringLiteral("border_strong"))), 1.0));
            painter.setBrush(QColor(c.value(QStringLiteral("surface_alt"))));
            painter.drawEllipse(circleRect);
        }

        QFont dayFont = baseFont;
        dayFont.setBold(false);
        painter.setFont(dayFont);

        QColor fg;
        if (isSelected) fg = QColor(c.value(QStringLiteral("text_on_accent")));
        else if (!inMonth) fg = QColor(c.value(QStringLiteral("border_strong")));
        else fg = QColor(c.value(QStringLiteral("text")));
        painter.setPen(fg);

        const QRectF textRect = hasEntry ? circleRect.adjusted(0, -2.0, 0, -2.0) : circleRect;
        painter.drawText(textRect, Qt::AlignCenter, QString::number(cell.day()));

        if (hasEntry) {
            const double dotR = 1.6;
            const double dotY = circleRect.bottom() - 3.6;
            painter.setPen(Qt::NoPen);
            painter.setBrush(fg);
            painter.drawEllipse(QRectF(cx - dotR, dotY - dotR, dotR * 2.0, dotR * 2.0));
        }
    }
}

DiaryCalendarWidget::DiaryCalendarWidget(QWidget *parent) : QFrame(parent) {
    setProperty("role", "card");
    const QDate today = QDate::currentDate();
    year = today.year();
    month = today.month();

    QVBoxLayout *layout = new QVBoxLayout(this);
    layout->setContentsMargins(8, 6, 8, 4);
    layout->setSpacing(3);

    QHBoxLayout *header = new QHBoxLayout();
    header->setSpacing(3);
    monthLabel = new QLabel(QString());
    monthLabel->setProperty("role", "subtitle");
    header->addWidget(monthLabel);
    header->addStretch(1);

    prevBtn = new QPushButton(QStringLiteral("<"));
    prevBtn->setProperty("role", "iconBtn");
    prevBtn->setToolTip(QStringLiteral("Previous month"));
    prevBtn->setFixedWidth(24);
    connect(prevBtn, &QPushButton::clicked, this, [this]() { prevMonth(); });
    header->addWidget(prevBtn);

    todayBtn = new QPushButton(QStringLiteral("Today"));
    todayBtn->setProperty("role", "iconBtn");
    todayBtn->setToolTip(QStringLiteral("Jump to today"));
    connect(todayBtn, &QPushButton::clicked, this, [this]() { goToday(); });
    header->addWidget(todayBtn);

    nextBtn = new QPushButton(QStringLiteral(">"));
    nextBtn->setProperty("role", "iconBtn");
    nextBtn->setToolTip(QStringLiteral("Next month"));
    nextBtn->setFixedWidth(24);
    connect(nextBtn, &QPushButton::clicked, this, [this]() { nextMonth(); });
    header->addWidget(nextBtn);

    layout->addLayout(header);

    grid = new CalendarGrid(this);
    connect(grid, &CalendarGrid::dateClicked, this, [this](const QDate &clicked) { onGridClicked(clicked); });
    connect(grid, &CalendarGrid::dateDoubleClicked, this, [this](const QDate &clicked) { onGridDoubleClicked(clicked); });
    layout->addWidget(grid);

    updateHeader();
}

void DiaryCalendarWidget::updateHeader() {
    monthLabel->setText(QStringLiteral("%1-%2")
                            .arg(year, 4, 10, QLatin1Char('0'))
                            .arg(month, 2, 10, QLatin1Char('0')));
}

void DiaryCalendarWidget::prevMonth() {
    const QDate current(year, month, 1);
    const QDate prev = current.addMonths(-1);
    year = prev.year();
    month = prev.month();
    grid->setMonth(year, month);
    updateHeader();
}

void DiaryCalendarWidget::nextMonth() {
    const QDate current(year, month, 1);
    const QDate next = current.addMonths(1);
    year = next.year();
    month = next.month();
    grid->setMonth(year, month);
    updateHeader();
}

void DiaryCalendarWidget::goToday() {
    const QDate today = QDate::currentDate();
    year = today.year();
    month = today.month();
    grid->setMonth(year, month);
    grid->setSelectedDate(today);
    updateHeader();
    emit dateSelected(qdateToStr(today));
}

void DiaryCalendarWidget::setEntryDates(const QSet<QString> &dates) {
    grid->setEntryDates(dates);
}

void DiaryCalendarWidget::setSelectedDate(const QString &dateStr) {
    const QDate parsed = strToQDate(dateStr);
    if (!parsed.isValid()) return;
    year = parsed.year();
    month = parsed.month();
    grid->setMonth(year, month);
    grid->setSelectedDate(parsed);
    updateHeader();
}

QString DiaryCalendarWidget::selectedDateStr() const {
    return qdateToStr(grid->selectedDate);
}

void DiaryCalendarWidget::onGridClicked(const QDate &clicked) {
    year = clicked.year();
    month = clicked.month();
    updateHeader();
    emit dateSelected(qdateToStr(clicked));
}

void DiaryCalendarWidget::onGridDoubleClicked(const QDate &clicked) {
    year = clicked.year();
    month = clicked.month();
    updateHeader();
    emit dateDoubleClicked(qdateToStr(clicked));
}

// --------------------------------------------------------------------------
// MainWindow
// --------------------------------------------------------------------------

static const QString SORT_DATE_DESC = QStringLiteral("date_desc");
static const QString SORT_DATE_ASC = QStringLiteral("date_asc");
static const QString SORT_WORDS_DESC = QStringLiteral("words_desc");
static const QString SORT_WORDS_ASC = QStringLiteral("words_asc");
static const QString VIEW_TREE = QStringLiteral("tree");
static const QString VIEW_LIST = QStringLiteral("list");
static constexpr int SIDEBAR_MAX_WIDTH = 640;

static const QList<QPair<QString, QString>> &mainSortLabels() {
    static const QList<QPair<QString, QString>> labels = {
        {SORT_DATE_DESC, QStringLiteral("Date (newest first)")},
        {SORT_DATE_ASC, QStringLiteral("Date (oldest first)")},
        {SORT_WORDS_DESC, QStringLiteral("Word count (most first)")},
        {SORT_WORDS_ASC, QStringLiteral("Word count (fewest first)")},
    };
    return labels;
}

static bool digitsOnly4(const QString &text) {
    if (text.size() != 4) return false;
    for (const QChar ch : text) {
        if (!ch.isDigit()) return false;
    }
    return true;
}

MainWindow::MainWindow(LocalStorage *storage) : QMainWindow() {
    this->storage = storage ? storage : new LocalStorage();
    this->storage->ensure();
    settings = new QSettings(APP_NAME, APP_NAME, this);
    const auto loadedStyles = loadTextStyles(settings);
    setTextStyles(loadedStyles.first, loadedStyles.second);
    QApplication *app = qobject_cast<QApplication *>(QCoreApplication::instance());
    if (app) applyTheme(app, loadTheme(settings));

    entries = this->storage->loadAll();
    currentId.clear();
    dirty = false;
    loading = false;
    syncing = false;
    savedTitle.clear();
    savedBody.clear();
    savedDate = todayStr();
    baseline.reset();
    refreshQueued = false;
    applyingLineHeight = false;
    treeInitialized = false;
    currentIdRestore.clear();

    listRefreshTimer = new QTimer(this);
    listRefreshTimer->setSingleShot(true);
    listRefreshTimer->setInterval(250);
    connect(listRefreshTimer, &QTimer::timeout, this, [this]() { runQueuedRefresh(); });

    wordCountTimer = new QTimer(this);
    wordCountTimer->setSingleShot(true);
    wordCountTimer->setInterval(200);
    connect(wordCountTimer, &QTimer::timeout, this, [this]() { updateWordCount(); });

    lineHeightTimer = new QTimer(this);
    lineHeightTimer->setSingleShot(true);
    lineHeightTimer->setInterval(450);
    connect(lineHeightTimer, &QTimer::timeout, this, [this]() { applyBodyLineHeight(); });

    syncThread = nullptr;
    analysisWindow = nullptr;

    setWindowTitle(APP_TITLE);
    resize(1120, 720);
    setMinimumSize(840, 540);

    buildToolbar();
    buildCentral();
    buildStatusbar();
    buildShortcuts();
    restoreState();
    applyTextStyles();

    searchEdit->setText(QString());
    refreshList();
    openInitialEntry();
}

void MainWindow::buildToolbar() {
    QToolBar *bar = new QToolBar(QStringLiteral("Main"), this);
    bar->setMovable(false);
    bar->setToolButtonStyle(Qt::ToolButtonTextOnly);

    actionNew = new QAction(QStringLiteral("New Entry"), this);
    connect(actionNew, &QAction::triggered, this, [this]() { newEntry(); });
    bar->addAction(actionNew);

    actionAnalysis = new QAction(QStringLiteral("Statistics"), this);
    connect(actionAnalysis, &QAction::triggered, this, [this]() { openAnalysis(); });
    bar->addAction(actionAnalysis);

    actionExport = new QAction(QStringLiteral("Export..."), this);
    actionExport->setToolTip(QStringLiteral("Write the diary to a Word, PDF or CSV file"));
    connect(actionExport, &QAction::triggered, this, [this]() { openExportDialog(); });
    bar->addAction(actionExport);

    actionRandom = new QAction(QStringLiteral("Random Entry"), this);
    connect(actionRandom, &QAction::triggered, this, [this]() { randomEntry(); });
    bar->addAction(actionRandom);

    bar->addSeparator();

    actionSettings = new QAction(QStringLiteral("Settings..."), this);
    connect(actionSettings, &QAction::triggered, this, [this]() { openSettingsDialog(); });
    bar->addAction(actionSettings);

    actionUpload = new QAction(QStringLiteral("Upload"), this);
    actionUpload->setToolTip(QStringLiteral("Replace the cloud database with the one on this device"));
    connect(actionUpload, &QAction::triggered, this, [this]() { startTransfer(QStringLiteral("upload")); });
    bar->addAction(actionUpload);

    actionDownload = new QAction(QStringLiteral("Download"), this);
    actionDownload->setToolTip(QStringLiteral("Replace the database on this device with the cloud copy"));
    connect(actionDownload, &QAction::triggered, this, [this]() { startTransfer(QStringLiteral("download")); });
    bar->addAction(actionDownload);

    actionSyncSettings = new QAction(QStringLiteral("Drive Settings..."), this);
    connect(actionSyncSettings, &QAction::triggered, this, [this]() { openSyncDialog(); });
    bar->addAction(actionSyncSettings);

    bar->addSeparator();

    actionSecurity = new QAction(QStringLiteral("Encryption..."), this);
    connect(actionSecurity, &QAction::triggered, this, [this]() { openSecurityDialog(); });
    bar->addAction(actionSecurity);

    QWidget *spacer = new QWidget();
    spacer->setSizePolicy(QSizePolicy::Expanding, spacer->sizePolicy().verticalPolicy());
    bar->addWidget(spacer);

    toolbarHint = new QLabel(QString());
    bar->addWidget(toolbarHint);

    addToolBar(bar);
    toolbar = bar;
}

void MainWindow::buildCentral() {
    QSplitter *s = new QSplitter(Qt::Horizontal);
    s->setChildrenCollapsible(false);
    s->setHandleWidth(2);
    listPanel = buildListPanel();
    s->addWidget(listPanel);
    s->addWidget(buildEditorPanel());
    s->setStretchFactor(0, 0);
    s->setStretchFactor(1, 1);
    s->setSizes(QList<int>{290, 830});
    splitter = s;
    setCentralWidget(splitter);
}

QWidget *MainWindow::buildListPanel() {
    QWidget *panel = new QWidget();
    panel->setMinimumWidth(210);
    QVBoxLayout *layout = new QVBoxLayout(panel);
    layout->setContentsMargins(8, 8, 6, 6);
    layout->setSpacing(6);

    calendar = new DiaryCalendarWidget(panel);
    connect(calendar, &DiaryCalendarWidget::dateSelected, this,
            [this](const QString &dateStr) { onCalendarDateSelected(dateStr); });
    connect(calendar, &DiaryCalendarWidget::dateDoubleClicked, this,
            [this](const QString &dateStr) { onCalendarDateDoubleClicked(dateStr); });
    layout->addWidget(calendar);

    searchEdit = new QLineEdit();
    searchEdit->setPlaceholderText(QStringLiteral("Search title, content or date..."));
    searchEdit->setClearButtonEnabled(true);
    connect(searchEdit, &QLineEdit::textChanged, this, [this](const QString &) { refreshList(); });
    layout->addWidget(searchEdit);

    QHBoxLayout *sortRow = new QHBoxLayout();
    sortRow->setSpacing(6);
    QLabel *sortLabel = new QLabel(QStringLiteral("Sort"));
    sortLabel->setProperty("role", "hint");
    sortRow->addWidget(sortLabel);
    sortCombo = new QComboBox();
    for (const auto &pair : mainSortLabels()) sortCombo->addItem(pair.second, pair.first);
    connect(sortCombo, &QComboBox::currentIndexChanged, this, [this](int) { onSortChanged(); });
    sortRow->addWidget(sortCombo, 1);
    layout->addLayout(sortRow);

    QHBoxLayout *dirHeader = new QHBoxLayout();
    dirHeader->setSpacing(4);
    QLabel *dirLabel = new QLabel(QStringLiteral("Directory"));
    dirLabel->setProperty("role", "subtitle");
    dirHeader->addWidget(dirLabel);
    dirHeader->addStretch(1);

    expandAllBtn = new QPushButton(QStringLiteral("Expand"));
    expandAllBtn->setProperty("role", "iconBtn");
    expandAllBtn->setToolTip(QStringLiteral("Expand or collapse all folders"));
    connect(expandAllBtn, &QPushButton::clicked, this, [this]() { toggleExpandAll(); });
    dirHeader->addWidget(expandAllBtn);

    viewToggleBtn = new QPushButton(QStringLiteral("List"));
    viewToggleBtn->setProperty("role", "iconBtn");
    viewToggleBtn->setToolTip(QStringLiteral("Switch between Directory tree and flat List view"));
    connect(viewToggleBtn, &QPushButton::clicked, this, [this]() { toggleDirectoryView(); });
    dirHeader->addWidget(viewToggleBtn);

    layout->addLayout(dirHeader);

    dirStack = new QStackedWidget();

    treeWidget = new QTreeWidget();
    treeWidget->setHeaderHidden(true);
    treeWidget->setIndentation(9);
    treeWidget->setAnimated(true);
    treeWidget->setUniformRowHeights(true);
    connect(treeWidget, &QTreeWidget::currentItemChanged, this,
            [this](QTreeWidgetItem *current, QTreeWidgetItem *previous) { onTreeSelectionChanged(current, previous); });
    connect(treeWidget, &QTreeWidget::itemDoubleClicked, this,
            [this](QTreeWidgetItem *item, int column) { onTreeDoubleClicked(item, column); });
    connect(treeWidget, &QTreeWidget::itemExpanded, this,
            [this](QTreeWidgetItem *item) { onTreeItemExpanded(item); });
    connect(treeWidget, &QTreeWidget::itemCollapsed, this,
            [this](QTreeWidgetItem *item) { onTreeItemCollapsed(item); });
    dirStack->addWidget(treeWidget);

    listWidget = new QListWidget();
    listWidget->setUniformItemSizes(true);
    connect(listWidget, &QListWidget::currentItemChanged, this,
            [this](QListWidgetItem *current, QListWidgetItem *previous) { onSelectionChanged(current, previous); });
    connect(listWidget, &QListWidget::itemDoubleClicked, this,
            [this](QListWidgetItem *) { focusEditor(); });
    dirStack->addWidget(listWidget);

    layout->addWidget(dirStack, 1);

    countLabel = new QLabel(QString());
    countLabel->setProperty("role", "statLabel");
    layout->addWidget(countLabel);

    return panel;
}

QWidget *MainWindow::buildEditorPanel() {
    QWidget *panel = new QWidget();
    QVBoxLayout *layout = new QVBoxLayout(panel);
    layout->setContentsMargins(8, 10, 12, 8);
    layout->setSpacing(8);

    QHBoxLayout *header = new QHBoxLayout();
    header->setSpacing(8);

    QLabel *dateLabel = new QLabel(QStringLiteral("Date"));
    dateLabel->setProperty("role", "hint");
    header->addWidget(dateLabel);

    dateEdit = new QDateEdit();
    dateEdit->setDisplayFormat(QT_DATE_FORMAT);
    dateEdit->setCalendarPopup(true);
    dateEdit->setFixedWidth(114);
    connect(dateEdit, &QDateEdit::dateChanged, this, [this](const QDate &) { onDateEdited(); });
    header->addWidget(dateEdit);

    QLabel *titleLabel = new QLabel(QStringLiteral("Title"));
    titleLabel->setProperty("role", "hint");
    header->addWidget(titleLabel);

    titleEdit = new QLineEdit();
    titleEdit->setProperty("role", "heading");
    titleEdit->setPlaceholderText(QStringLiteral("Untitled"));
    connect(titleEdit, &QLineEdit::textChanged, this, [this](const QString &) { onTitleEdited(); });
    header->addWidget(titleEdit, 1);

    saveButton = new QLabel(QStringLiteral("Unsaved"));
    saveButton->setProperty("role", "badge");
    saveButton->setVisible(false);
    header->addWidget(saveButton);

    saveBtn = new QPushButton(QStringLiteral("Save"));
    connect(saveBtn, &QPushButton::clicked, this, [this]() { saveCurrent(); });
    saveBtn->setFixedWidth(68);
    header->addWidget(saveBtn);

    deleteBtn = new QPushButton(QStringLiteral("Delete"));
    deleteBtn->setProperty("flat", "true");
    deleteBtn->setProperty("danger", "true");
    connect(deleteBtn, &QPushButton::clicked, this, [this]() { deleteCurrent(); });
    deleteBtn->setFixedWidth(66);
    header->addWidget(deleteBtn);

    int rowHeight = 0;
    for (QWidget *widget : {static_cast<QWidget *>(dateEdit), static_cast<QWidget *>(titleEdit),
                            static_cast<QWidget *>(saveBtn), static_cast<QWidget *>(deleteBtn)}) {
        rowHeight = std::max(rowHeight, widget->sizeHint().height());
    }
    for (QWidget *widget : {static_cast<QWidget *>(dateEdit), static_cast<QWidget *>(titleEdit),
                            static_cast<QWidget *>(saveBtn), static_cast<QWidget *>(deleteBtn)}) {
        widget->setFixedHeight(rowHeight);
    }

    layout->addLayout(header);

    QFrame *line = new QFrame();
    line->setFrameShape(QFrame::HLine);
    line->setFixedHeight(1);
    line->setProperty("role", "divider");
    layout->addWidget(line);

    editor = new QTextEdit();
    editor->setProperty("role", "writing");
    editor->setAcceptRichText(false);
    editor->setPlaceholderText(QStringLiteral("How was your day? Write something down..."));
    connect(editor, &QTextEdit::textChanged, this, [this]() { onBodyChanged(); });
    layout->addWidget(editor, 1);

    QHBoxLayout *footer = new QHBoxLayout();
    footer->addStretch(1);
    wordCountLabel = new QLabel(QStringLiteral("Words: 0"));
    wordCountLabel->setProperty("role", "badge");
    footer->addWidget(wordCountLabel);
    layout->addLayout(footer);

    updateFooter();
    return panel;
}

void MainWindow::buildStatusbar() {
    QStatusBar *status = new QStatusBar(this);
    setStatusBar(status);
    statusLeft = new QLabel(QStringLiteral("Database: ") + storage->dbPath);
    status->addWidget(statusLeft);
    statusRight = new QLabel(QString());
    status->addPermanentWidget(statusRight);
}

void MainWindow::buildShortcuts() {
    auto add = [this](const QString &seq, std::function<void()> slot) {
        QAction *action = new QAction(this);
        action->setShortcut(QKeySequence(seq));
        connect(action, &QAction::triggered, this, [slot]() { slot(); });
        addAction(action);
    };
    add(QStringLiteral("Ctrl+N"), [this]() { newEntry(); });
    add(QStringLiteral("Ctrl+S"), [this]() { saveCurrent(); });
    add(QStringLiteral("Ctrl+F"), [this]() { searchEdit->setFocus(); });
    add(QStringLiteral("Ctrl+R"), [this]() { randomEntry(); });
    add(QStringLiteral("Ctrl+D"), [this]() { deleteCurrent(); });
    add(QStringLiteral("Ctrl+U"), [this]() { startTransfer(QStringLiteral("upload")); });
    add(QStringLiteral("Ctrl+Shift+D"), [this]() { startTransfer(QStringLiteral("download")); });
    add(QStringLiteral("Ctrl+E"), [this]() { openAnalysis(); });
    add(QStringLiteral("Ctrl+Shift+E"), [this]() { openExportDialog(); });
}

void MainWindow::restoreState() {
    const QString sortMode = settings->value(QStringLiteral("sort"), SORT_DATE_DESC).toString();
    int index = sortCombo->findData(sortMode);
    if (index >= 0) sortCombo->setCurrentIndex(index);
    QString viewMode = settings->value(QStringLiteral("directory_view"), VIEW_TREE).toString();
    if (viewMode.isEmpty()) viewMode = VIEW_TREE;
    if (viewMode != VIEW_TREE && viewMode != VIEW_LIST) viewMode = VIEW_TREE;
    setDirectoryView(viewMode);
    const QByteArray geometry = settings->value(QStringLiteral("geometry")).toByteArray();
    if (!geometry.isEmpty()) restoreGeometry(geometry);
    const QByteArray state = settings->value(QStringLiteral("splitter")).toByteArray();
    if (!state.isEmpty()) splitter->restoreState(state);
    restoreSidebarWidth();
    currentIdRestore = settings->value(QStringLiteral("current_entry"), QString()).toString();
}

void MainWindow::restoreSidebarWidth() {
    const QVariant raw = settings->value(QStringLiteral("sidebar_width"));
    if (!raw.isValid() || raw.isNull()) return;
    bool ok = false;
    int width = raw.toString().trimmed().toInt(&ok);
    if (!ok) {
        double d = raw.toString().trimmed().toDouble(&ok);
        if (ok) width = int(d);
    }
    if (!ok) return;
    const int floor = listPanel->minimumWidth();
    width = std::max(floor, std::min(width, SIDEBAR_MAX_WIDTH));
    const QList<int> sizes = splitter->sizes();
    if (sizes.size() != 2 || sizes.at(0) == width) return;
    splitter->setSizes(QList<int>{width, std::max(1, sizes.at(1) + sizes.at(0) - width)});
}

void MainWindow::saveSidebarWidth() {
    const QList<int> sizes = splitter->sizes();
    if (!sizes.isEmpty()) settings->setValue(QStringLiteral("sidebar_width"), sizes.at(0));
}

void MainWindow::setDirectoryView(const QString &mode) {
    const bool isTree = mode != VIEW_LIST;
    dirStack->setCurrentIndex(isTree ? 0 : 1);
    viewToggleBtn->setText(isTree ? QStringLiteral("List") : QStringLiteral("Tree"));
    expandAllBtn->setVisible(isTree);
    settings->setValue(QStringLiteral("directory_view"), isTree ? VIEW_TREE : VIEW_LIST);
}

void MainWindow::toggleDirectoryView() {
    const QString current = dirStack->currentIndex() == 0 ? VIEW_TREE : VIEW_LIST;
    setDirectoryView(current == VIEW_TREE ? VIEW_LIST : VIEW_TREE);
}

void MainWindow::toggleExpandAll() {
    bool anyCollapsed = false;
    for (int i = 0; i < treeWidget->topLevelItemCount(); ++i) {
        QTreeWidgetItem *yearItem = treeWidget->topLevelItem(i);
        if (!yearItem->isExpanded()) {
            anyCollapsed = true;
            break;
        }
        for (int j = 0; j < yearItem->childCount(); ++j) {
            if (!yearItem->child(j)->isExpanded()) {
                anyCollapsed = true;
                break;
            }
        }
        if (anyCollapsed) break;
    }
    if (anyCollapsed) {
        treeWidget->expandAll();
        expandAllBtn->setText(QStringLiteral("Collapse"));
    } else {
        treeWidget->collapseAll();
        expandAllBtn->setText(QStringLiteral("Expand"));
    }
}

QVector<DiaryEntry> MainWindow::visibleEntries() {
    const QString needle = searchEdit->text().trimmed();
    QVector<DiaryEntry> list;
    for (const DiaryEntry &e : entries) {
        if (needle.isEmpty() || e.matches(needle)) list.append(e);
    }
    QString mode = sortCombo->currentData().toString();
    if (mode.isEmpty()) mode = SORT_DATE_DESC;
    if (mode == SORT_DATE_ASC) {
        std::stable_sort(list.begin(), list.end(), [](const DiaryEntry &a, const DiaryEntry &b) {
            if (a.date != b.date) return a.date < b.date;
            return a.createdAt < b.createdAt;
        });
    } else if (mode == SORT_WORDS_DESC) {
        std::stable_sort(list.begin(), list.end(), [](const DiaryEntry &a, const DiaryEntry &b) {
            const int wa = a.wordCount();
            const int wb = b.wordCount();
            if (wa != wb) return wa > wb;
            return a.date < b.date;
        });
    } else if (mode == SORT_WORDS_ASC) {
        std::stable_sort(list.begin(), list.end(), [](const DiaryEntry &a, const DiaryEntry &b) {
            const int wa = a.wordCount();
            const int wb = b.wordCount();
            if (wa != wb) return wa < wb;
            return a.date < b.date;
        });
    } else {
        std::stable_sort(list.begin(), list.end(), [](const DiaryEntry &a, const DiaryEntry &b) {
            if (a.date != b.date) return a.date > b.date;
            return a.createdAt > b.createdAt;
        });
    }
    return list;
}

void MainWindow::refreshList() {
    const QString previous = currentId;
    loading = true;

    QSet<QString> dates;
    for (const DiaryEntry &e : entries) {
        if (!e.date.isEmpty()) dates.insert(e.date);
    }
    calendar->setEntryDates(dates);

    const QVector<DiaryEntry> visible = visibleEntries();
    listWidget->clear();
    for (const DiaryEntry &entry : visible) {
        QListWidgetItem *item = new QListWidgetItem(entry.listText());
        item->setData(Qt::UserRole, entry.id);
        const QString preview = entry.body.trimmed().replace(QLatin1Char('\n'), QLatin1Char(' ')).left(60);
        QString tip = entry.listText();
        if (!preview.isEmpty()) tip += QStringLiteral("\n") + preview + QStringLiteral("...");
        item->setToolTip(tip);
        listWidget->addItem(item);
        if (entry.id == previous) listWidget->setCurrentItem(item);
    }

    rebuildTree(visible, previous);

    const int total = entries.size();
    const int shown = listWidget->count();
    const QString needle = searchEdit->text().trimmed();
    if (!needle.isEmpty()) {
        countLabel->setText(QStringLiteral("Showing %1 of %2 entries")
                                .arg(formatNumber(shown), formatNumber(total)));
    } else {
        countLabel->setText(QStringLiteral("%1 %2")
                                .arg(formatNumber(total),
                                     total == 1 ? QStringLiteral("entry") : QStringLiteral("entries")));
    }
    loading = false;
}

void MainWindow::rebuildTree(const QVector<DiaryEntry> &visible, const QString &previousId) {
    treeWidget->clear();
    if (visible.isEmpty()) return;

    QString mode = sortCombo->currentData().toString();
    if (mode.isEmpty()) mode = SORT_DATE_DESC;
    const bool ascending = mode == SORT_DATE_ASC;
    const QString needle = searchEdit->text().trimmed();

    QMap<QString, QMap<QString, QVector<DiaryEntry>>> byYear;
    for (const DiaryEntry &entry : visible) {
        const QString yearKey = (entry.date.size() >= 4 && digitsOnly4(entry.date.left(4)))
                                    ? entry.date.left(4)
                                    : QStringLiteral("Other");
        const QString monthKey = entry.date.size() >= 7 ? entry.date.left(7) : yearKey;
        byYear[yearKey][monthKey].append(entry);
    }

    QStringList yearKeys = byYear.keys();
    if (!ascending) std::reverse(yearKeys.begin(), yearKeys.end());
    if (!treeInitialized && !yearKeys.isEmpty()) {
        const QString firstYear = yearKeys.first();
        QStringList monthKeys = byYear.value(firstYear).keys();
        if (!ascending) std::reverse(monthKeys.begin(), monthKeys.end());
        expandedGroups.insert(firstYear);
        if (!monthKeys.isEmpty()) expandedGroups.insert(monthKeys.first());
        treeInitialized = true;
    }

    QTreeWidgetItem *selectedItem = nullptr;
    for (const QString &year : yearKeys) {
        const auto months = byYear.value(year);
        int yearCount = 0;
        for (const auto &items : months) yearCount += items.size();
        QTreeWidgetItem *yearItem = new QTreeWidgetItem();
        yearItem->setText(0, QStringLiteral("%1  (%2)").arg(year).arg(yearCount));
        yearItem->setData(0, Qt::UserRole + 1, year);
        QFont yearFont = treeWidget->font();
        yearFont.setBold(true);
        yearItem->setFont(0, yearFont);
        treeWidget->addTopLevelItem(yearItem);

        bool expandYear = !needle.isEmpty() || expandedGroups.contains(year);

        QStringList monthKeys = months.keys();
        if (!ascending) std::reverse(monthKeys.begin(), monthKeys.end());
        for (const QString &month : monthKeys) {
            const QVector<DiaryEntry> &monthEntries = months[month];
            QTreeWidgetItem *monthItem = new QTreeWidgetItem();
            monthItem->setText(0, QStringLiteral("%1  (%2)").arg(month).arg(monthEntries.size()));
            monthItem->setData(0, Qt::UserRole + 1, month);
            yearItem->addChild(monthItem);
            bool expandMonth = !needle.isEmpty() || expandedGroups.contains(month);

            for (const DiaryEntry &entry : monthEntries) {
                QTreeWidgetItem *entryItem = new QTreeWidgetItem();
                entryItem->setText(0, QStringLiteral("%1  %2").arg(entry.date, entry.displayTitle()));
                entryItem->setData(0, Qt::UserRole, entry.id);
                const QString preview = entry.body.trimmed().replace(QLatin1Char('\n'), QLatin1Char(' ')).left(60);
                QString tip = entry.listText();
                if (!preview.isEmpty()) tip += QStringLiteral("\n") + preview + QStringLiteral("...");
                entryItem->setToolTip(0, tip);
                monthItem->addChild(entryItem);
                if (entry.id == previousId) {
                    selectedItem = entryItem;
                    expandYear = true;
                    expandMonth = true;
                    expandedGroups.insert(year);
                    expandedGroups.insert(month);
                }
            }
            monthItem->setExpanded(expandMonth);
        }
        yearItem->setExpanded(expandYear);
    }

    if (selectedItem) treeWidget->setCurrentItem(selectedItem);
}

void MainWindow::onTreeItemExpanded(QTreeWidgetItem *item) {
    const QString key = item->data(0, Qt::UserRole + 1).toString();
    if (!key.isEmpty()) expandedGroups.insert(key);
}

void MainWindow::onTreeItemCollapsed(QTreeWidgetItem *item) {
    const QString key = item->data(0, Qt::UserRole + 1).toString();
    if (!key.isEmpty()) expandedGroups.remove(key);
}

void MainWindow::onTreeSelectionChanged(QTreeWidgetItem *current, QTreeWidgetItem *previous) {
    Q_UNUSED(previous);
    if (loading || !current) return;
    const QString entryId = current->data(0, Qt::UserRole).toString();
    if (entryId.isEmpty() || entryId == currentId) return;
    if (!confirmDiscard()) {
        loading = true;
        if (currentId.isEmpty()) {
            treeWidget->setCurrentItem(nullptr);
            listWidget->setCurrentItem(nullptr);
        } else {
            selectItem(currentId);
        }
        loading = false;
        return;
    }
    loadEntry(entryId);
    loading = true;
    selectListOnly(entryId);
    loading = false;
}

void MainWindow::onTreeDoubleClicked(QTreeWidgetItem *item, int column) {
    Q_UNUSED(column);
    if (item && !item->data(0, Qt::UserRole).toString().isEmpty()) focusEditor();
}

void MainWindow::onCalendarDateSelected(const QString &dateStr) {
    QVector<DiaryEntry> matches;
    for (const DiaryEntry &e : visibleEntries()) {
        if (e.date == dateStr) matches.append(e);
    }
    if (matches.isEmpty()) {
        QVector<DiaryEntry> allMatches;
        for (const DiaryEntry &e : entries) {
            if (e.date == dateStr) allMatches.append(e);
        }
        std::stable_sort(allMatches.begin(), allMatches.end(), [](const DiaryEntry &a, const DiaryEntry &b) {
            return a.createdAt < b.createdAt;
        });
        if (allMatches.isEmpty()) {
            setStatus(QStringLiteral("No entries on %1 (double-click date to create one)").arg(dateStr));
            return;
        }
        if (!searchEdit->text().trimmed().isEmpty()) searchEdit->clear();
        matches = allMatches;
    }

    const DiaryEntry target = matches.first();
    if (target.id == currentId) return;
    if (!confirmDiscard()) {
        if (DiaryEntry *current = currentEntry()) calendar->setSelectedDate(current->date);
        return;
    }
    loadEntry(target.id);
    selectItem(target.id);
    setStatus(QStringLiteral("Selected ") + target.listText());
}

void MainWindow::onCalendarDateDoubleClicked(const QString &dateStr) {
    bool hasMatch = false;
    for (const DiaryEntry &e : entries) {
        if (e.date == dateStr) {
            hasMatch = true;
            break;
        }
    }
    if (hasMatch) {
        onCalendarDateSelected(dateStr);
        focusEditor();
        return;
    }
    if (!confirmDiscard()) return;
    DiaryEntry entry(dateStr);
    const QString id = entry.id;
    entries.insert(id, entry);
    refreshList();
    loadEntry(id);
    selectItem(id);
    markDirty();
    titleEdit->setFocus();
    setStatus(QStringLiteral("New entry: %1 (save it when you are done)").arg(dateStr));
}

void MainWindow::onSortChanged() {
    settings->setValue(QStringLiteral("sort"), sortCombo->currentData());
    refreshList();
}

void MainWindow::onSelectionChanged(QListWidgetItem *current, QListWidgetItem *previous) {
    Q_UNUSED(previous);
    if (loading || !current) return;
    const QString entryId = current->data(Qt::UserRole).toString();
    if (entryId == currentId) return;
    if (!confirmDiscard()) {
        loading = true;
        if (currentId.isEmpty()) {
            listWidget->setCurrentItem(nullptr);
            treeWidget->setCurrentItem(nullptr);
        } else {
            selectItem(currentId);
        }
        loading = false;
        return;
    }
    loadEntry(entryId);
    loading = true;
    selectTreeOnly(entryId);
    loading = false;
}

void MainWindow::selectListOnly(const QString &entryId) {
    for (int row = 0; row < listWidget->count(); ++row) {
        QListWidgetItem *item = listWidget->item(row);
        if (item->data(Qt::UserRole).toString() == entryId) {
            listWidget->setCurrentItem(item);
            return;
        }
    }
}

void MainWindow::selectTreeOnly(const QString &entryId) {
    for (int i = 0; i < treeWidget->topLevelItemCount(); ++i) {
        QTreeWidgetItem *yearItem = treeWidget->topLevelItem(i);
        for (int j = 0; j < yearItem->childCount(); ++j) {
            QTreeWidgetItem *monthItem = yearItem->child(j);
            for (int k = 0; k < monthItem->childCount(); ++k) {
                QTreeWidgetItem *entryItem = monthItem->child(k);
                if (entryItem->data(0, Qt::UserRole).toString() == entryId) {
                    yearItem->setExpanded(true);
                    monthItem->setExpanded(true);
                    treeWidget->setCurrentItem(entryItem);
                    return;
                }
            }
        }
    }
}

void MainWindow::selectItem(const QString &entryId) {
    if (entryId.isEmpty()) return;
    const bool wasLoading = loading;
    loading = true;
    selectListOnly(entryId);
    selectTreeOnly(entryId);
    loading = wasLoading;
}

void MainWindow::openInitialEntry() {
    const QString last = currentIdRestore;
    if (!last.isEmpty() && entries.contains(last)) {
        loadEntry(last);
        selectItem(last);
    } else if (listWidget->count() > 0) {
        listWidget->setCurrentRow(0);
    } else {
        newEntry();
    }
}

void MainWindow::snapshotBaseline(const DiaryEntry &entry) {
    baseline = entry.clone();
    savedTitle = entry.title;
    savedBody = entry.body;
    savedDate = entry.date;
}

void MainWindow::setEditorText(const QString &text) {
    QInputMethod *inputMethod = QGuiApplication::inputMethod();
    if (inputMethod && inputMethod->isVisible()) inputMethod->reset();
    editor->setPlainText(text);
    editor->moveCursor(QTextCursor::Start);
    applyBodyLineHeight();
}

void MainWindow::loadEntry(const QString &entryId) {
    auto it = entries.find(entryId);
    if (it == entries.end()) return;
    currentId = entryId;
    loading = true;
    dateEdit->setDate(strToQDate(it->date));
    titleEdit->setText(it->title);
    setEditorText(it->body);
    calendar->setSelectedDate(it->date);
    loading = false;
    snapshotBaseline(*it);
    dirty = false;
    saveButton->setVisible(false);
    updateFooter();
    settings->setValue(QStringLiteral("current_entry"), entryId);
}

DiaryEntry *MainWindow::currentEntry() {
    if (currentId.isEmpty()) return nullptr;
    auto it = entries.find(currentId);
    if (it == entries.end()) return nullptr;
    return &it.value();
}

void MainWindow::onDateEdited() {
    if (loading) return;
    DiaryEntry *entry = currentEntry();
    if (!entry) return;
    entry->date = qdateToStr(dateEdit->date());
    calendar->setSelectedDate(entry->date);
    markDirty(true);
}

void MainWindow::onTitleEdited() {
    if (loading) return;
    DiaryEntry *entry = currentEntry();
    if (!entry) return;
    entry->title = titleEdit->text();
    markDirty(true);
}

void MainWindow::onBodyChanged() {
    if (applyingLineHeight) return;
    if (!composing()) lineHeightTimer->start();
    if (loading) return;
    DiaryEntry *entry = currentEntry();
    if (!entry) return;
    entry->body = editor->toPlainText();
    markDirty(false, false);
    wordCountTimer->start();
}

bool MainWindow::composing() {
    QInputMethod *inputMethod = QGuiApplication::inputMethod();
    return inputMethod && inputMethod->isVisible();
}

void MainWindow::applyBodyLineHeight() {
    if (applyingLineHeight) return;
    applyingLineHeight = true;
    applyLineHeight(editor, bodyStyle().lineHeightPx(WRITING_FONT_SIZE));
    applyingLineHeight = false;
}

void MainWindow::markDirty(bool refreshList, bool updateFooterFlag) {
    DiaryEntry *entry = currentEntry();
    if (!entry) return;
    const bool changed = entry->title != savedTitle || entry->body != savedBody || entry->date != savedDate;
    dirty = changed;
    saveButton->setVisible(changed);
    if (changed && refreshList) {
        updateCurrentRow();
        queueRefresh();
    }
    if (updateFooterFlag) updateFooter();
}

void MainWindow::updateCurrentRow() {
    DiaryEntry *entry = currentEntry();
    if (!entry) return;
    QListWidgetItem *item = listWidget->currentItem();
    if (item && item->data(Qt::UserRole).toString() == entry->id) item->setText(entry->listText());
    QTreeWidgetItem *treeItem = treeWidget->currentItem();
    if (treeItem && treeItem->data(0, Qt::UserRole).toString() == entry->id) {
        treeItem->setText(0, QStringLiteral("%1  %2").arg(entry->date, entry->displayTitle()));
    }
}

void MainWindow::queueRefresh() {
    refreshQueued = true;
    listRefreshTimer->start();
}

void MainWindow::runQueuedRefresh() {
    refreshQueued = false;
    refreshList();
}

bool MainWindow::saveCurrent() {
    DiaryEntry *entry = currentEntry();
    if (!entry) return false;
    if (entry->isEmpty() && !storage->get(entry->id).has_value()) {
        const QString id = entry->id;
        dropUnsavedEntry(id);
        setStatus(QStringLiteral("Discarded an empty entry"));
        return false;
    }
    entry->updatedAt = nowIso();
    storage->save(*entry);
    snapshotBaseline(*entry);
    dirty = false;
    saveButton->setVisible(false);
    refreshList();
    selectItem(entry->id);
    updateFooter();
    setStatus(QStringLiteral("Saved \"%1\" (%2 words)")
                  .arg(entry->displayTitle(), formatNumber(entry->wordCount())));
    return true;
}

void MainWindow::newEntry() {
    if (!confirmDiscard()) return;
    DiaryEntry entry(todayStr());
    const QString id = entry.id;
    entries.insert(id, entry);
    refreshList();
    loadEntry(id);
    selectItem(id);
    markDirty();
    titleEdit->setFocus();
    setStatus(QStringLiteral("New entry: %1 (save it when you are done)").arg(entry.date));
}

void MainWindow::deleteCurrent() {
    DiaryEntry *entry = currentEntry();
    if (!entry) return;
    const QString id = entry->id;
    const QString listTextValue = entry->listText();
    const QString displayTitleValue = entry->displayTitle();
    QMessageBox confirm(this);
    confirm.setWindowTitle(QStringLiteral("Delete Entry"));
    confirm.setIcon(QMessageBox::Question);
    confirm.setText(QStringLiteral("Delete \"%1\"?").arg(listTextValue));
    confirm.setInformativeText(QStringLiteral("The deletion will sync to your other devices and cannot be undone."));
    confirm.setStandardButtons(QMessageBox::Yes | QMessageBox::Cancel);
    confirm.setDefaultButton(QMessageBox::Cancel);
    if (confirm.exec() != QMessageBox::Yes) return;

    storage->deleteEntry(id);
    entries.remove(id);
    currentId.clear();
    refreshList();
    if (listWidget->count() > 0) listWidget->setCurrentRow(0);
    else clearEditor();
    setStatus(QStringLiteral("Deleted \"%1\"").arg(displayTitleValue));
}

void MainWindow::randomEntry() {
    QVector<DiaryEntry> visible = visibleEntries();
    QVector<DiaryEntry> candidates;
    for (const DiaryEntry &e : visible) {
        if (e.id != currentId) candidates.append(e);
    }
    if (candidates.isEmpty()) candidates = visible;
    if (candidates.isEmpty()) {
        QMessageBox::information(this, QStringLiteral("Random Entry"),
                                 QStringLiteral("There are no entries to choose from."));
        return;
    }
    const DiaryEntry entry = candidates.at(QRandomGenerator::global()->bounded(candidates.size()));
    if (!confirmDiscard()) return;
    refreshList();
    loadEntry(entry.id);
    selectItem(entry.id);
    setStatus(QStringLiteral("Random entry: ") + entry.listText());
}

void MainWindow::clearEditor() {
    currentId.clear();
    loading = true;
    titleEdit->clear();
    editor->clear();
    dateEdit->setDate(strToQDate(todayStr()));
    loading = false;
    baseline.reset();
    savedTitle.clear();
    savedBody.clear();
    savedDate = todayStr();
    dirty = false;
    saveButton->setVisible(false);
    updateFooter();
}

void MainWindow::discardIfBlank() {
    DiaryEntry *entry = currentEntry();
    if (!entry || !entry->isEmpty()) return;
    if (storage->get(entry->id).has_value()) return;
    dropUnsavedEntry(entry->id);
}

bool MainWindow::confirmDiscard() {
    DiaryEntry *entry = currentEntry();
    if (!entry) return true;
    if (!dirty) {
        discardIfBlank();
        return true;
    }
    QMessageBox box(this);
    box.setWindowTitle(QStringLiteral("Unsaved Changes"));
    box.setIcon(QMessageBox::Warning);
    box.setText(QStringLiteral("\"%1\" has unsaved changes.").arg(entry->listText()));
    box.setStandardButtons(QMessageBox::Save | QMessageBox::Discard | QMessageBox::Cancel);
    box.setDefaultButton(QMessageBox::Save);
    const int choice = box.exec();
    if (choice == QMessageBox::Save) {
        if (saveCurrent()) return true;
        return currentEntry() == nullptr;
    }
    if (choice == QMessageBox::Discard) {
        revertUnsaved();
        return true;
    }
    return false;
}

void MainWindow::revertUnsaved() {
    const QString entryId = currentId;
    if (entryId.isEmpty()) return;
    if (!storage->get(entryId).has_value()) {
        dropUnsavedEntry(entryId);
        return;
    }
    if (baseline) entries[entryId] = baseline->clone();
    loadEntry(entryId);
}

void MainWindow::dropUnsavedEntry(const QString &entryId) {
    entries.remove(entryId);
    currentId.clear();
    baseline.reset();
    dirty = false;
    savedTitle.clear();
    savedBody.clear();
    refreshList();
    if (listWidget->count() > 0) listWidget->setCurrentRow(0);
    else clearEditor();
}

void MainWindow::updateWordCount() {
    const int words = countWords(editor->toPlainText());
    wordCountLabel->setText(QStringLiteral("Words: ") + formatNumber(words));
}

void MainWindow::updateFooter() {
    updateWordCount();
    const bool hasEntry = currentEntry() != nullptr;
    saveBtn->setEnabled(hasEntry);
    deleteBtn->setEnabled(hasEntry);
    titleEdit->setEnabled(hasEntry);
    editor->setEnabled(true);
    saveButton->setVisible(dirty);
}

void MainWindow::focusEditor() { editor->setFocus(); }

void MainWindow::setStatus(const QString &message) { statusRight->setText(message); }

void MainWindow::openSecurityDialog() {
    const EncryptionInfo info = storage->encryption();
    QMessageBox box(this);
    box.setWindowTitle(QStringLiteral("Encryption"));
    box.setIcon(QMessageBox::Information);
    box.setText(QStringLiteral("Diary Encryption"));
    box.setInformativeText(QStringLiteral("Status: ") + info.summary());
    QMap<QAbstractButton *, QString> actions;
    QPushButton *firstButton = nullptr;
    if (info.enabled) {
        QPushButton *change = box.addButton(QStringLiteral("Change Password..."), QMessageBox::ActionRole);
        QPushButton *remove = box.addButton(QStringLiteral("Remove Password"), QMessageBox::ActionRole);
        actions[change] = QStringLiteral("change");
        actions[remove] = QStringLiteral("remove");
        firstButton = change;
    } else {
        QPushButton *set = box.addButton(QStringLiteral("Set Password..."), QMessageBox::ActionRole);
        actions[set] = QStringLiteral("set");
        firstButton = set;
    }
    box.addButton(QStringLiteral("Cancel"), QMessageBox::RejectRole);
    if (firstButton) box.setDefaultButton(firstButton);
    box.exec();
    const QString action = actions.value(box.clickedButton());
    if (action == QLatin1String("change")) changePassword();
    else if (action == QLatin1String("remove")) removePassword();
    else if (action == QLatin1String("set")) setPassword();
}

void MainWindow::setPassword() {
    if (!confirmDiscard()) return;
    if (dirty && !saveCurrent()) return;
    const auto result = runPasswordDialog(this, MODE_SET);
    if (!result.second) return;
    try {
        storage->setPassword(*result.second);
    } catch (const PasswordTooShortError &exc) {
        QMessageBox::warning(this, QStringLiteral("Encryption"), QString::fromUtf8(exc.what()));
        return;
    } catch (const std::exception &exc) {
        QMessageBox::warning(this, QStringLiteral("Encryption"), QString::fromUtf8(exc.what()));
        return;
    }
    reloadAfterEncryptionChange();
    setStatus(QStringLiteral("Encryption enabled"));
    showEncryptionInfo();
}

void MainWindow::changePassword() {
    const auto result = runPasswordDialog(this, MODE_CHANGE);
    if (!result.second || !result.first) return;
    try {
        storage->changePassword(*result.first, *result.second);
    } catch (const WrongPasswordError &) {
        QMessageBox::warning(this, QStringLiteral("Encryption"),
                             QStringLiteral("The current password is incorrect."));
        return;
    } catch (const PasswordTooShortError &exc) {
        QMessageBox::warning(this, QStringLiteral("Encryption"), QString::fromUtf8(exc.what()));
        return;
    } catch (const std::exception &exc) {
        QMessageBox::warning(this, QStringLiteral("Encryption"), QString::fromUtf8(exc.what()));
        return;
    }
    setStatus(QStringLiteral("Password changed"));
}

void MainWindow::removePassword() {
    const auto result = runPasswordDialog(this, MODE_REMOVE);
    if (!result.first) return;
    try {
        storage->removePassword(*result.first);
    } catch (const WrongPasswordError &) {
        QMessageBox::warning(this, QStringLiteral("Encryption"),
                             QStringLiteral("The password is incorrect."));
        return;
    } catch (const std::exception &exc) {
        QMessageBox::warning(this, QStringLiteral("Encryption"), QString::fromUtf8(exc.what()));
        return;
    }
    reloadAfterEncryptionChange();
    setStatus(QStringLiteral("Encryption removed, entries are plain text again"));
}

void MainWindow::reloadAfterEncryptionChange() {
    entries = storage->loadAll();
    refreshList();
    if (!currentId.isEmpty() && entries.contains(currentId)) {
        loadEntry(currentId);
        selectItem(currentId);
    }
}

void MainWindow::showEncryptionInfo() {
    QMessageBox::information(
        this, QStringLiteral("Encryption"),
        QStringLiteral("Status: %1\n\n"
                       "Titles and entry text are encrypted with a key derived from your "
                       "password. The key is held in memory only, so MyDiary asks for the "
                       "password each time it starts.").arg(storage->encryption().summary()));
}

void MainWindow::openAnalysis() {
    if (dirty) saveCurrent();
    analysisWindow = new AnalysisWindow(this, [this]() {
        QVector<DiaryEntry> list;
        for (const DiaryEntry &e : entries) list.append(e);
        return list;
    });
    analysisWindow->show();
}

void MainWindow::openExportDialog() {
    if (dirty) {
        DiaryEntry *entry = currentEntry();
        QMessageBox box(this);
        box.setWindowTitle(QStringLiteral("Unsaved Changes"));
        box.setIcon(QMessageBox::Warning);
        box.setText(QStringLiteral("\"%1\" has unsaved changes.").arg(entry ? entry->listText() : QString()));
        box.setInformativeText(QStringLiteral("Save it before exporting? The export uses the entries as they are now."));
        box.setStandardButtons(QMessageBox::Save | QMessageBox::Discard | QMessageBox::Cancel);
        box.setDefaultButton(QMessageBox::Save);
        const int choice = box.exec();
        if (choice == QMessageBox::Cancel) return;
        if (choice == QMessageBox::Save) {
            if (!saveCurrent() && dirty) return;
        } else if (choice == QMessageBox::Discard) {
            revertUnsaved();
        }
    }

    QSet<QString> visibleIds;
    for (const DiaryEntry &entry : visibleEntries()) visibleIds.insert(entry.id);
    ExportDialog dialog(this, entries, visibleIds, storage->isEncrypted(), settings);
    dialog.exec();
    if (dialog.result) {
        setStatus(QStringLiteral("Exported %1 entries to %2")
                      .arg(formatNumber(dialog.result->entries), dialog.result->path));
    }
}

void MainWindow::openSettingsDialog() {
    if (runSettingsDialog(this, settings)) {
        applyTextStyles();
        calendar->grid->update();
    }
}

void MainWindow::applyTextStyles() {
    applyRoleFonts(this);
    applyBodyLineHeight();
    editor->viewport()->update();
}

void MainWindow::openSyncDialog() {
    SyncDialog dialog(this, storage);
    dialog.exec();
    setStatus(dialog.statusMessage.isEmpty() ? statusRight->text() : dialog.statusMessage);
}

void MainWindow::startTransfer(const QString &direction) {
    if (syncing) return;
    if (direction != QLatin1String("upload") && direction != QLatin1String("download")) return;
    const QString verb = direction == QLatin1String("upload") ? QStringLiteral("Upload") : QStringLiteral("Download");
    if (!confirmDiscard()) return;
    if (direction == QLatin1String("download") && !confirmDownload()) return;
    if (dirty && !saveCurrent()) return;
    syncing = true;
    setTransferEnabled(false);
    setStatus(verb + QStringLiteral("ing to Google Drive..."));

    syncThread = new SyncThread(storage, direction, this, true);
    connect(syncThread, &SyncThread::progress, this, [this](const QString &message) { setStatus(message); });
    connect(syncThread, &SyncThread::finishedOk, this, [this](const SyncReport &report) { onSyncDone(report); });
    connect(syncThread, &SyncThread::failed, this, [this](const QString &message) { onSyncFailed(message); });
    connect(syncThread, &QThread::finished, this, [this]() { onSyncThreadDone(); });
    syncThread->start();
}

bool MainWindow::confirmDownload() {
    const auto answer = QMessageBox::question(
        this, QStringLiteral("Replace the database on this device?"),
        QStringLiteral("Download replaces the diary on this computer with the copy in "
                       "Google Drive.\n\n"
                       "The copy that is here now is not kept, so anything that is only "
                       "here is lost."),
        QMessageBox::Yes | QMessageBox::No, QMessageBox::No);
    return answer == QMessageBox::Yes;
}

void MainWindow::setTransferEnabled(bool enabled) {
    actionUpload->setEnabled(enabled);
    actionDownload->setEnabled(enabled);
}

void MainWindow::onSyncDone(const SyncReport &report) {
    const bool opened = openDownloadedDiary(report);
    const QString current = currentId;
    entries = storage->loadAll();
    refreshList();
    if (!current.isEmpty() && entries.contains(current)) {
        loadEntry(current);
        selectItem(current);
    } else if (!current.isEmpty()) {
        clearEditor();
    }
    if (!opened) {
        setStatus(report.summary() + QStringLiteral(" - the diary stays locked until its password is entered"));
        statusLeft->setText(QStringLiteral("Database: ") + storage->dbPath);
        QMessageBox::warning(
            this, QStringLiteral("Diary Locked"),
            QStringLiteral("The downloaded diary is protected by a password that was not "
                           "given, so there is nothing to show.\n\n"
                           "Press Download again, or close and reopen MyDiary, and you "
                           "will be asked for it."));
        return;
    }
    setStatus(report.summary());
    statusLeft->setText(QStringLiteral("Database: ") + storage->dbPath);
    const QString details = report.details();
    if (!details.isEmpty()) {
        QMessageBox box(this);
        box.setIcon(report.errors.isEmpty() ? QMessageBox::Information : QMessageBox::Warning);
        box.setWindowTitle(QStringLiteral("Sync Details"));
        box.setText(report.summary());
        box.setInformativeText(details);
        box.exec();
    }
}

bool MainWindow::openDownloadedDiary(const SyncReport &report) {
    if (report.downloaded.isEmpty() || !storage->isLocked()) return true;
    return unlockStorage(*storage, this);
}

void MainWindow::onSyncFailed(const QString &message) {
    setStatus(QStringLiteral("Sync failed"));
    QMessageBox::warning(this, QStringLiteral("Sync Failed"), message);
}

void MainWindow::onSyncThreadDone() {
    syncing = false;
    setTransferEnabled(true);
    if (syncThread) {
        syncThread->deleteLater();
        syncThread = nullptr;
    }
}

void MainWindow::closeEvent(QCloseEvent *event) {
    if (syncThread && syncThread->isRunning()) {
        if (!syncThread->wait(3000)) {
            QMessageBox::information(this, QStringLiteral("Sync in Progress"),
                                     QStringLiteral("Please wait for the Google Drive transfer to finish before closing."));
            event->ignore();
            return;
        }
    }
    if (!confirmDiscard()) {
        event->ignore();
        return;
    }
    settings->setValue(QStringLiteral("geometry"), saveGeometry());
    settings->setValue(QStringLiteral("splitter"), splitter->saveState());
    saveSidebarWidth();
    settings->setValue(QStringLiteral("current_entry"), currentId);
    settings->sync();
    event->accept();
}

void MainWindow::showEvent(QShowEvent *event) {
    QMainWindow::showEvent(event);
    QTimer::singleShot(0, this, [this]() { updateFooter(); });
}

// --------------------------------------------------------------------------
// unlockStorage
// --------------------------------------------------------------------------

bool unlockStorage(LocalStorage &storage, QWidget *parent) {
    for (int attempt = 0; attempt < 3; ++attempt) {
        const auto result = runPasswordDialog(parent, MODE_UNLOCK);
        if (!result.first) return false;
        try {
            storage.unlock(*result.first);
            return true;
        } catch (const WrongPasswordError &) {
            QMessageBox::warning(parent, QStringLiteral("Unlock MyDiary"),
                                 QStringLiteral("That password is incorrect."));
        } catch (const std::exception &exc) {
            QMessageBox::warning(parent, QStringLiteral("Unlock MyDiary"), QString::fromUtf8(exc.what()));
        }
    }
    return false;
}

