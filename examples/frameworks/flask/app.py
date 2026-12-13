from flask import Flask, render_template
from flask_babel import Babel, gettext as _

app = Flask(__name__)
babel = Babel(app)


@app.get("/login")
def login():
    return render_template("login.html", heading=_("Sign in to continue"))
