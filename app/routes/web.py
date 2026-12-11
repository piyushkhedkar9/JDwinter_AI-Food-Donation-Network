from flask import Blueprint, redirect, render_template, session, url_for

from app import db
from app.models import User

web = Blueprint("web", __name__)


@web.route("/")
def home():
    return render_template("index.html")


@web.route("/login")
def login_page():
    return render_template("login.html")


@web.route("/register")
def register_page():
    return render_template("register.html")


@web.route("/verify-email")
def verify_email_page():
    return render_template("verify_email.html")


@web.route("/forgot-password")
def forgot_password_page():
    return render_template("forgot_password.html")


@web.route("/reset-password")
def reset_password_page():
    return render_template("reset_password.html")


@web.route("/donations")
def donations_page():
    return render_template("donations.html")


@web.route("/dashboard")
def dashboard_redirect():
    uid = session.get("user_id")
    if uid:
        user = db.session.get(User, uid)
        if user and user.role in ("donor", "ngo", "volunteer", "admin"):
            return redirect(url_for(f"web.{user.role}_dashboard"))
    return redirect(url_for("web.login_page"))


@web.route("/dashboard/donor")
def donor_dashboard():
    return render_template("donor_dashboard.html")


@web.route("/dashboard/ngo")
def ngo_dashboard():
    return render_template("ngo_dashboard.html")


@web.route("/dashboard/volunteer")
def volunteer_dashboard():
    return render_template("volunteer_dashboard.html")


@web.route("/dashboard/admin")
def admin_dashboard():
    return render_template("admin_dashboard.html")
