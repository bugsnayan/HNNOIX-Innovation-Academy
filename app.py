"""
HNNOIX Innovation Academy – Inventor Registration Portal (HDBI Module 2)
Modular Flask application factory exporting `app` for local and Vercel deployment.
"""

from flask import Flask
from flask_wtf.csrf import CSRFProtect

from config import Config
from db import ensure_db, init_db
from routes.admin import admin_bp
from routes.public import cron_payment_reminders, public_bp, razorpay_webhook

csrf = CSRFProtect()


def create_app(test_config=None):
    """Create and configure the Flask application."""
    application = Flask(__name__)
    application.config.from_object(Config)
    if test_config:
        application.config.update(test_config)

    csrf.init_app(application)

    # Register public and protected admin blueprints
    application.register_blueprint(public_bp)
    application.register_blueprint(admin_bp)

    # Machine-to-machine endpoints authenticate via HMAC or CRON_SECRET instead of CSRF cookie
    csrf.exempt(razorpay_webhook)
    csrf.exempt(cron_payment_reminders)

    @application.context_processor
    def inject_brand_config():
        return {
            "org_name": Config.ORG_NAME,
            "support_email": Config.SUPPORT_EMAIL,
            "support_phone": Config.SUPPORT_PHONE,
            "org_address": Config.ORG_ADDRESS,
            "brand_primary_hex": Config.BRAND_PRIMARY_HEX,
            "brand_accent_hex": Config.BRAND_ACCENT_HEX,
        }

    @application.before_request
    def check_db_exists():
        """Ensure DB tables and seed records exist (handles fresh /tmp on serverless)."""
        ensure_db()

    with application.app_context():
        init_db()

    return application


app = create_app()

if __name__ == "__main__":
    app.run(debug=(Config.FLASK_ENV == "development"), port=5000)
