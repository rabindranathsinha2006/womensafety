from flask_login import LoginManager
from flask_socketio import SocketIO
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()
socketio = SocketIO(async_mode="threading", cors_allowed_origins="*")

login_manager.login_view = "auth.login"
login_manager.login_message = "Please sign in to access your SHEGUARD dashboard."
login_manager.login_message_category = "warning"
