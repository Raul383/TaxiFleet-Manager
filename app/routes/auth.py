from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash
from auth_utils import login_required
from db import get_connection

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("admin_flota.index"))

    if request.method == "POST":
        identificator = request.form["identificator"].strip()
        parola = request.form["parola"]

        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT * FROM utilizatori WHERE nume_utilizator = %s OR email = %s",
            (identificator, identificator),
        )
        user = cur.fetchone()

        if not user or not check_password_hash(user["parola_hash"], parola):
            cur.close()
            conn.close()
            flash("Utilizator sau parolă incorectă.", "danger")
            return render_template("login.html")

        if user["rol"] == "Sofer":
            cur.execute("SELECT * FROM soferi WHERE id_utilizator = %s", (user["id_utilizator"],))
            sofer = cur.fetchone()
            if not sofer or not sofer["status_activ"]:
                cur.close()
                conn.close()
                flash("Contul de șofer este inactiv. Contactează administratorul.", "warning")
                return render_template("login.html")
            session["id_sofer"] = sofer["id_sofer"]
            session["nume_afisat"] = f"{sofer['nume']} {sofer['prenume']}"
        else:
            session["id_sofer"] = None
            session["nume_afisat"] = user["nume_utilizator"]

        session["user_id"] = user["id_utilizator"]
        session["rol"] = user["rol"]

        # Actualizare automată a alertelor la fiecare autentificare reușită
        cur.callproc("sp_genereaza_alerte")
        conn.commit()

        cur.close()
        conn.close()
        return redirect(url_for("admin_flota.index"))

    return render_template("login.html")


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("Te-ai deconectat.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/alerte/rezolva/<int:id_alerta>", methods=["POST"])
@login_required
def rezolva_alerta(id_alerta):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE alerte SET rezolvata = TRUE WHERE id_alerta = %s", (id_alerta,))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(request.referrer or url_for("admin_flota.index"))