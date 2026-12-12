
from flask import Flask, redirect, url_for
from config import Config

from app.extensions import db, migrate, login_manager


def create_app():

    app = Flask(__name__)

    # Load application configuration
    app.config.from_object(Config)

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)

    login_manager.login_view = "auth.login"

    # Import models
    from app import models
    from app.models import User

    # User loader for Flask-Login
    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    # Import blueprints
    from app.auth.routes import auth
    from app.resident.routes import resident
    from app.admin.routes import admin
    from app.provider.routes import provider

    # Register blueprints
    app.register_blueprint(auth)
    app.register_blueprint(resident, url_prefix="/resident")
    app.register_blueprint(admin, url_prefix="/admin")
    app.register_blueprint(provider, url_prefix="/provider")

    # Homepage
    @app.route("/")
    def index():
        return redirect(url_for("auth.login"))

    return app
