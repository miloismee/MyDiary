#include "app.h"

#include <QApplication>
#include <QStringList>

int main(int argc, char *argv[])
{
    QStringList args;
    for (int i = 0; i < argc; ++i)
        args << QString::fromLocal8Bit(argv[i]);

    applyLocale();
    QCoreApplication::setAttribute(Qt::AA_DontUseNativeMenuBar, true);

    QApplication app(argc, argv);
    app.setApplicationName(APP_NAME);
    app.setApplicationDisplayName(QStringLiteral("MyDiary - Import from Word"));
    app.setApplicationVersion(APP_VERSION);
    applyTheme(&app);

    LocalStorage storage;
    storage.ensure();
    if (storage.isLocked() && !unlockStorage(storage))
        return 0;

    ImportWindow window(nullptr, &storage);
    if (args.size() > 1)
        window.setPath(args[1]);
    window.show();
    return app.exec();
}
