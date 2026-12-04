from flask import Blueprint, render_template

web = Blueprint("web", __name__)


@web.route("/")
def home():
    return render_template("index.html")


@web.route("/donations")
def donations_page():
    return render_template("donations.html")


@web.route("/dashboard")
def dashboard_page():
    return render_template("dashboard.html")
