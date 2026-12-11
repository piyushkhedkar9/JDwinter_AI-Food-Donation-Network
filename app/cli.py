import click
from flask import current_app
from flask.cli import with_appcontext

from app import db
from app.models import User
from app.services.donation_service import expire_overdue_donations, seed_demo_data
from app.utils.security import validate_password_strength
from app.utils.validators import validate_email


def register_cli(app) -> None:
    @app.cli.command("seed-demo")
    @with_appcontext
    def seed_demo_command() -> None:
        """Seed demo accounts and sample donations (refuses in production)."""
        if current_app.config.get("ENV") == "production":
            raise click.ClickException("Refusing to seed demo data when ENV=production.")
        seed_demo_data()
        click.echo("Demo accounts and sample donations seeded.")

    @app.cli.command("create-admin")
    @click.option("--email", prompt="Admin email")
    @click.option("--name", prompt="Full name", default="Platform Admin")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    @with_appcontext
    def create_admin_command(email: str, name: str, password: str) -> None:
        """Create a verified platform administrator account."""
        clean_email = email.strip().lower()
        if not validate_email(clean_email):
            raise click.ClickException("Invalid email address.")
        pw_err = validate_password_strength(password, clean_email)
        if pw_err:
            raise click.ClickException(pw_err)
        if User.query.filter_by(email=clean_email).first():
            raise click.ClickException("An account with this email already exists.")

        admin = User(
            full_name=name.strip(),
            email=clean_email,
            role="admin",
            email_verified=True,
            is_active=True,
        )
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        click.echo(f"Created admin account: {clean_email}")

    @app.cli.command("expire-donations")
    @with_appcontext
    def expire_donations_command() -> None:
        """Expire all overdue available/requested donations."""
        count = expire_overdue_donations()
        click.echo(f"Expired {count} overdue donation(s).")
