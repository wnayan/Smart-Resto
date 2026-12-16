from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from api.client import ApiClient, ApiError
from ui.i18n import i18n, tr
from ui.widgets import LanguageToggleWidget


class LoginDialog(QDialog):
    """Desktop login dialog restricted to ADMIN and CASHIER roles."""

    def __init__(self, api_client: ApiClient, parent=None) -> None:
        super().__init__(parent)
        self.api_client = api_client
        self.setFixedSize(420, 330)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(12)

        top_bar = QHBoxLayout()
        top_bar.addStretch()
        self.lang_toggle = LanguageToggleWidget()
        top_bar.addWidget(self.lang_toggle)
        layout.addLayout(top_bar)

        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("PageTitle")
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle_lbl = QLabel()
        self.subtitle_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle_lbl.setStyleSheet("color: #64748b;")
        layout.addWidget(self.title_lbl)
        layout.addWidget(self.subtitle_lbl)

        form = QFormLayout()
        form.setSpacing(10)

        self.server_input = QLineEdit(self.api_client.base_url)
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("admin")
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)

        self.lbl_url = QLabel()
        self.lbl_user = QLabel()
        self.lbl_pass = QLabel()
        form.addRow(self.lbl_url, self.server_input)
        form.addRow(self.lbl_user, self.username_input)
        form.addRow(self.lbl_pass, self.password_input)
        layout.addLayout(form)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #dc2626; font-weight: 600;")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        self.login_btn = QPushButton()
        self.login_btn.clicked.connect(self._handle_login)
        self.password_input.returnPressed.connect(self._handle_login)
        layout.addWidget(self.login_btn)

        i18n.language_changed.connect(self.apply_translations)
        self.apply_translations()

    def apply_translations(self) -> None:
        self.setWindowTitle(tr("login_title"))
        self.title_lbl.setText(tr("app_name"))
        self.subtitle_lbl.setText(tr("login_subtitle"))
        self.lbl_url.setText(tr("api_url"))
        self.lbl_user.setText(tr("username"))
        self.lbl_pass.setText(tr("password"))
        self.login_btn.setText(tr("sign_in"))

    def _handle_login(self) -> None:
        server_url = self.server_input.text().strip().rstrip("/")
        username = self.username_input.text().strip()
        password = self.password_input.text()

        if not server_url or not username or not password:
            self.error_label.setText(tr("login_required_fields"))
            return

        self.api_client.base_url = server_url
        self.api_client._client.base_url = server_url  # noqa: SLF001

        self.login_btn.setEnabled(False)
        self.error_label.setText("")
        try:
            data = self.api_client.login(username, password)
            role = (data.get("role") or "").upper()
            if role not in ("ADMIN", "CASHIER"):
                self.api_client.logout()
                self.error_label.setText(tr("login_role_blocked", role=role))
                return
            self.accept()
        except ApiError as exc:
            self.error_label.setText(exc.message)
        finally:
            self.login_btn.setEnabled(True)
