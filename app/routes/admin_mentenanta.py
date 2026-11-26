from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from mysql.connector import Error
from auth_utils import role_required
from db import format_db_error, get_connection

admin_mentenanta_bp = Blueprint("admin_mentenanta", __name__)


@admin_mentenanta_bp.route("/mentenanta", methods=["GET", "POST"])
@role_required("Administrator")
def mentenanta():
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == "POST":
        action = request.form.get("action")
        try:
            # --- ATELIERE SERVICE ---
            if action == "create_atelier":
                cur.execute(
                    "INSERT INTO ateliere_service (denumire, telefon, adresa) VALUES (%s, %s, %s)",
                    (
                        request.form["denumire"].strip(),
                        request.form.get("telefon", "").strip() or None,
                        request.form.get("adresa", "").strip() or None,
                    ),
                )
                conn.commit()
                flash("Atelier service adăugat.", "success")

            elif action == "delete_atelier":
                cur.execute("DELETE FROM ateliere_service WHERE id_atelier = %s", (int(request.form["id_atelier"]),))
                conn.commit()
                flash("Atelier șters.", "success")

            # --- SESIZARI ---
            elif action == "inspect_sesizare":
                cur.execute(
                    """UPDATE sesizari
                       SET stare = %s,
                           id_admin_inspectie = %s,
                           data_inspectie = NOW(),
                           observatii_inspectie = %s
                       WHERE id_sesizare = %s""",
                    (
                        request.form["stare"],
                        session["user_id"],
                        request.form.get("observatii_inspectie", "").strip() or None,
                        int(request.form["id_sesizare"]),
                    ),
                )
                conn.commit()
                flash("Sesizare actualizată.", "success")

            elif action == "delete_sesizare":
                cur.execute("DELETE FROM sesizari WHERE id_sesizare = %s", (int(request.form["id_sesizare"]),))
                conn.commit()
                flash("Sesizare ștearsă.", "success")

            # --- INTERVENTII SERVICE ---
            elif action == "create_interventie":
                id_sesizare = request.form.get("id_sesizare") or None
                km_int = request.form.get("km_la_interventie") or None
                data_fin = request.form.get("data_finalizare") or None
                cost = request.form.get("cost_total") or 0
                cur.execute(
                    """INSERT INTO interventii
                       (id_vehicul, id_atelier, id_admin, id_sesizare, tip_interventie, stare,
                        data_interventie, data_finalizare, km_la_interventie, descriere, cost_total)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        int(request.form["id_vehicul"]),
                        int(request.form["id_atelier"]),
                        session["user_id"],
                        int(id_sesizare) if id_sesizare else None,
                        request.form["tip_interventie"],
                        request.form["stare"],
                        request.form["data_interventie"],
                        data_fin,
                        int(km_int) if km_int else None,
                        request.form.get("descriere", "").strip() or None,
                        float(cost),
                    ),
                )
                conn.commit()
                flash("Intervenție service înregistrată.", "success")

            elif action == "finalize_interventie":
                data_fin = request.form.get("data_finalizare") or None
                cur.execute(
                    """UPDATE interventii
                       SET stare = 'Finalizata',
                           data_finalizare = COALESCE(%s, CURDATE())
                       WHERE id_interventie = %s""",
                    (data_fin, int(request.form["id_interventie"])),
                )
                conn.commit()
                flash("Intervenție finalizată și vehicul readus la Disponibilă.", "success")

            elif action == "delete_interventie":
                cur.execute("DELETE FROM interventii WHERE id_interventie = %s", (int(request.form["id_interventie"]),))
                conn.commit()
                flash("Intervenție și piesele asociate (RB11) șterse.", "success")

            # --- PIESE INTERVENTIE ---
            elif action == "add_piesa":
                cur.execute(
                    """INSERT INTO piese_interventie (id_interventie, denumire_piesa, cantitate, pret_unitar)
                       VALUES (%s, %s, %s, %s)""",
                    (
                        int(request.form["id_interventie"]),
                        request.form["denumire_piesa"].strip(),
                        int(request.form["cantitate"]),
                        float(request.form["pret_unitar"]),
                    ),
                )
                conn.commit()
                flash("Piesă adăugată și cost total recalculat.", "success")

            elif action == "delete_piesa":
                cur.execute("DELETE FROM piese_interventie WHERE id_piesa = %s", (int(request.form["id_piesa"]),))
                conn.commit()
                flash("Piesă ștearsă.", "success")

            # --- ALIMENTARI ---
            elif action == "create_alimentare":
                data_ora = request.form["data_ora"].replace("T", " ") + ":00"
                rezervor_plin = 1 if request.form.get("rezervor_plin") else 0
                cur.execute(
                    """INSERT INTO alimentari (id_vehicul, id_sofer, data_ora, litri, suma, km_bord, rezervor_plin)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (
                        int(request.form["id_vehicul"]),
                        int(request.form["id_sofer"]),
                        data_ora,
                        float(request.form["litri"]),
                        float(request.form["suma"]),
                        int(request.form["km_bord"]),
                        rezervor_plin,
                    ),
                )
                conn.commit()
                flash("Alimentare înregistrată.", "success")

            elif action == "delete_alimentare":
                cur.execute("DELETE FROM alimentari WHERE id_alimentare = %s", (int(request.form["id_alimentare"]),))
                conn.commit()
                flash("Alimentare ștearsă.", "success")

        except Error as e:
            conn.rollback()
            flash(format_db_error(e), "danger")
        return redirect(url_for("admin_mentenanta.mentenanta"))

    cur.execute("SELECT * FROM ateliere_service ORDER BY denumire")
    ateliere = cur.fetchall()

    cur.execute(
        """SELECT se.*, a.nr_inmatriculare, CONCAT(s.nume, ' ', s.prenume) AS sofer_nume
           FROM sesizari se
           JOIN autovehicule a ON se.id_vehicul = a.id_vehicul
           JOIN soferi s ON se.id_sofer = s.id_sofer
           ORDER BY se.id_sesizare DESC"""
    )
    sesizari = cur.fetchall()

    cur.execute(
        """SELECT i.*, a.nr_inmatriculare, at.denumire AS atelier_nume
           FROM interventii i
           JOIN autovehicule a ON i.id_vehicul = a.id_vehicul
           JOIN ateliere_service at ON i.id_atelier = at.id_atelier
           ORDER BY i.id_interventie DESC"""
    )
    interventii = cur.fetchall()

    cur.execute("SELECT * FROM piese_interventie ORDER BY id_piesa")
    piese_pe_interventie = {}
    for p in cur.fetchall():
        piese_pe_interventie.setdefault(p["id_interventie"], []).append(p)

    cur.execute(
        """SELECT al.*, a.nr_inmatriculare, CONCAT(s.nume, ' ', s.prenume) AS sofer_nume
           FROM alimentari al
           JOIN autovehicule a ON al.id_vehicul = a.id_vehicul
           JOIN soferi s ON al.id_sofer = s.id_sofer
           ORDER BY al.data_ora DESC"""
    )
    alimentari = cur.fetchall()

    cur.execute("SELECT id_vehicul, nr_inmatriculare, km_curenti FROM autovehicule")
    masini = cur.fetchall()
    cur.execute("SELECT id_sofer, nume, prenume FROM soferi WHERE status_activ = TRUE")
    soferi = cur.fetchall()
    cur.execute(
        """SELECT se.id_sesizare, a.nr_inmatriculare, LEFT(se.descriere, 50) AS rezumat
           FROM sesizari se
           JOIN autovehicule a ON se.id_vehicul = a.id_vehicul
           WHERE se.stare IN ('Noua', 'Inspectata')
             AND se.id_sesizare NOT IN (SELECT id_sesizare FROM interventii WHERE id_sesizare IS NOT NULL)"""
    )
    sesizari_deschise = cur.fetchall()

    cur.close()
    conn.close()
    return render_template(
        "admin/mentenanta.html",
        ateliere=ateliere,
        sesizari=sesizari,
        interventii=interventii,
        piese_pe_interventie=piese_pe_interventie,
        alimentari=alimentari,
        masini=masini,
        soferi=soferi,
        sesizari_deschise=sesizari_deschise,
    )