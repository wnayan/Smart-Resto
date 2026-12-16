import sys

from PySide6.QtWidgets import QApplication, QDialog

from api.client import ApiClient
from ui.i18n import i18n
from ui.login_dialog import LoginDialog
from ui.main_window import MainWindow
from ui.styles import apply_theme_for_language


def run_desktop_app(base_url: str = "http://localhost:8000") -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    apply_theme_for_language(app, i18n.language)
    i18n.language_changed.connect(lambda lang: apply_theme_for_language(app, lang))

    api_client = ApiClient(base_url=base_url)

    while True:
        login = LoginDialog(api_client)
        if login.exec() != QDialog.DialogCode.Accepted:
            return 0

        relogin = {"requested": False}
        window = MainWindow(api_client)

        def _on_logout() -> None:
            relogin["requested"] = True

        window.logout_requested.connect(_on_logout)
        window.show()
        app.exec()

        if not relogin["requested"]:
            return 0


if __name__ == "__main__":
    sys.exit(run_desktop_app())
