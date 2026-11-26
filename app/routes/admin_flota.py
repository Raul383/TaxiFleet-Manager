from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from mysql.connector import Error
from werkzeug.security import generate_password_hash
from auth_utils import login_required, role_required
from db import format_db_error, get_connection

admin_flota_bp = Blueprint("admin_flota", __name__)


@admin_flota_bp.route("/")
@login_required
def index():
    if session.get("rol") == "Sofer":
        return render_template("sofer/dashboard.html")

    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS total FROM autovehicule")
    total_auto = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) AS total FROM soferi WHERE status_activ = TRUE")
    total_soferi = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) AS total FROM ture_lucru")
    total_ture = cur.fetchone()["total"]
    cur.execute("SELECT * FROM v_documente_scadente ORDER BY zile_ramase ASC")
    scadente = cur.fetchall()
    cur.close()
    conn.close()
    return render_template(
        "admin/index.html",
        total_auto=total_auto,
        total_soferi=total_soferi,
        total_ture=total_ture,
        scadente=scadente,
    )


@admin_flota_bp.route("/autovehicule", methods=["GET", "POST"])
@role_required("Administrator")
def autovehicule():
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "create":
                prag_revizie = request.form.get("prag_revizie_km", "").strip()
                cur.execute(
                    """INSERT INTO autovehicule
                       (nr_inmatriculare, serie_sasiu, marca, model, an_fabricatie, km_curenti, prag_revizie_km, id_plan)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        request.form["nr_inmatriculare"].upper().strip(),
                        request.form["serie_sasiu"].upper().strip(),
                        request.form["marca"].strip(),
                        request.form["model"].strip(),
                        int(request.form["an_fabricatie"]),
                        int(request.form["km_curenti"]),
                        int(prag_revizie) if prag_revizie else None,
                        int(request.form["id_plan"]),
                    ),
                )
                conn.commit()
                flash("Autovehicul adăugat cu succes.", "success")
            elif action == "update":
                prag_revizie = request.form.get("prag_revizie_km", "").strip()
                cur.execute(
                    """UPDATE autovehicule
                       SET km_curenti = %s, prag_revizie_km = %s, status = %s
                       WHERE id_vehicul = %s""",
                    (
                        int(request.form["km_curenti"]),
                        int(prag_revizie) if prag_revizie else None,
                        request.form["status"],
                        int(request.form["id_vehicul"]),
                    ),
                )
                conn.commit()
                flash("Autovehicul actualizat.", "success")
            elif action == "delete":
                cur.execute("DELETE FROM autovehicule WHERE id_vehicul = %s", (int(request.form["id_vehicul"]),))
                conn.commit()
                flash("Autovehicul șters.", "success")
        except Error as e:
            conn.rollback()
            flash(format_db_error(e), "danger")
        return redirect(url_for("admin_flota.autovehicule"))

    cur.execute(
        """SELECT a.*, p.denumire AS plan_nume
           FROM autovehicule a
           JOIN planuri_tarifare p ON a.id_plan = p.id_plan
           ORDER BY a.id_vehicul DESC"""
    )
    lista = cur.fetchall()
    cur.execute("SELECT id_plan, denumire FROM planuri_tarifare")
    planuri = cur.fetchall()
    cur.close()
    conn.close()
    return render_template("admin/autovehicule.html", lista=lista, planuri=planuri)


@admin_flota_bp.route("/soferi", methods=["GET", "POST"])
@role_required("Administrator")
def soferi():
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "create":
                username = f"{request.form['nume'].lower()}_{request.form['prenume'].lower()}".replace(" ", "")
                email_form = request.form.get("email", "").strip()
                email = email_form if email_form else f"{username}@taxifleet.ro"
                parola_hash = generate_password_hash("1234")
                cur.execute(
                    "INSERT INTO utilizatori (nume_utilizator, email, parola_hash, rol) VALUES (%s, %s, %s, 'Sofer')",
                    (username, email, parola_hash),
                )
                id_utilizator = cur.lastrowid
                adresa = request.form.get("adresa", "").strip() or None
                cur.execute(
                    "INSERT INTO soferi (id_utilizator, nume, prenume, cnp, telefon, adresa) VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        id_utilizator,
                        request.form["nume"].strip(),
                        request.form["prenume"].strip(),
                        request.form["cnp"].strip(),
                        request.form["telefon"].strip(),
                        adresa,
                    ),
                )
                conn.commit()
                flash(f"Șofer adăugat (cont: {username} / parolă: 1234).", "success")
            elif action == "update":
                adresa = request.form.get("adresa", "").strip() or None
                cur.execute(
                    "UPDATE soferi SET telefon = %s, adresa = %s, status_activ = %s WHERE id_sofer = %s",
                    (
                        request.form["telefon"].strip(),
                        adresa,
                        1 if request.form.get("status_activ") == "1" else 0,
                        int(request.form["id_sofer"]),
                    ),
                )
                conn.commit()
                flash("Date șofer actualizate.", "success")
            elif action == "reset_password":
                parola_hash = generate_password_hash("1234")
                cur.execute(
                    """UPDATE utilizatori u
                       JOIN soferi s ON u.id_utilizator = s.id_utilizator
                       SET u.parola_hash = %s
                       WHERE s.id_sofer = %s""",
                    (parola_hash, int(request.form["id_sofer"])),
                )
                conn.commit()
                flash("Parola șoferului a fost resetată la 1234.", "info")
            elif action == "delete":
                id_sofer = int(request.form["id_sofer"])
                cur.execute("SELECT id_utilizator FROM soferi WHERE id_sofer = %s", (id_sofer,))
                row = cur.fetchone()
                cur.execute("DELETE FROM soferi WHERE id_sofer = %s", (id_sofer,))
                if row:
                    cur.execute("DELETE FROM utilizatori WHERE id_utilizator = %s", (row["id_utilizator"],))
                conn.commit()
                flash("Șoferul și contul asociat au fost șterse.", "success")
        except Error as e:
            conn.rollback()
            flash(format_db_error(e), "danger")
        return redirect(url_for("admin_flota.soferi"))

    cur.execute(
        """SELECT s.*, u.nume_utilizator, u.email
           FROM soferi s
           JOIN utilizatori u ON s.id_utilizator = u.id_utilizator
           ORDER BY s.id_sofer DESC"""
    )
    lista = cur.fetchall()
    cur.close()
    conn.close()
    return render_template("admin/soferi.html", lista=lista)


@admin_flota_bp.route("/documente", methods=["GET", "POST"])
@role_required("Administrator")
def documente():
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "create":
                id_vehicul = request.form.get("id_vehicul") or None
                id_sofer = request.form.get("id_sofer") or None
                data_exp = request.form.get("data_expirarii") or None
                nr_doc = request.form.get("numar_document", "").strip() or None
                cur.execute(
                    """INSERT INTO documente (id_tip, id_vehicul, id_sofer, numar_document, data_emiterii, data_expirarii)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (
                        int(request.form["id_tip"]),
                        int(id_vehicul) if id_vehicul else None,
                        int(id_sofer) if id_sofer else None,
                        nr_doc,
                        request.form["data_emiterii"],
                        data_exp,
                    ),
                )
                conn.commit()
                flash("Document înregistrat.", "success")
            elif action == "update":
                data_exp = request.form.get("data_expirarii") or None
                nr_doc = request.form.get("numar_document", "").strip() or None
                cur.execute(
                    """UPDATE documente
                       SET numar_document = %s, data_emiterii = %s, data_expirarii = %s
                       WHERE id_document = %s""",
                    (
                        nr_doc,
                        request.form["data_emiterii"],
                        data_exp,
                        int(request.form["id_document"]),
                    ),
                )
                conn.commit()
                flash("Document actualizat.", "success")
            elif action == "delete":
                cur.execute("DELETE FROM documente WHERE id_document = %s", (int(request.form["id_document"]),))
                conn.commit()
                flash("Document șters.", "success")
        except Error as e:
            conn.rollback()
            flash(format_db_error(e), "danger")
        return redirect(url_for("admin_flota.documente"))

    cur.execute(
        """SELECT d.*, td.denumire AS tip_nume, td.categorie,
                  a.nr_inmatriculare, CONCAT(s.nume, ' ', s.prenume) AS sofer_nume,
                  DATEDIFF(d.data_expirarii, CURDATE()) AS zile_ramase
           FROM documente d
           JOIN tipuri_document td ON d.id_tip = td.id_tip
           LEFT JOIN autovehicule a ON d.id_vehicul = a.id_vehicul
           LEFT JOIN soferi s ON d.id_sofer = s.id_sofer
           ORDER BY d.id_document DESC"""
    )
    lista = cur.fetchall()
    cur.execute("SELECT id_tip, denumire, categorie FROM tipuri_document")
    tipuri = cur.fetchall()
    cur.execute("SELECT id_vehicul, nr_inmatriculare FROM autovehicule")
    masini = cur.fetchall()
    cur.execute("SELECT id_sofer, nume, prenume FROM soferi WHERE status_activ = TRUE")
    lista_soferi = cur.fetchall()
    cur.close()
    conn.close()
    return render_template("admin/documente.html", lista=lista, tipuri=tipuri, masini=masini, soferi=lista_soferi)


@admin_flota_bp.route("/ture", methods=["GET", "POST"])
@role_required("Administrator")
def ture():
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action in ("create", "start"):
                data_plecare = request.form.get("data_ora_plecare") or request.form.get("data_plecare")
                cur.execute(
                    """INSERT INTO ture_lucru (id_vehicul, id_sofer, data_ora_plecare, km_plecare, stare_tura)
                       VALUES (%s, %s, %s, %s, 'Deschisa')""",
                    (
                        int(request.form["id_vehicul"]),
                        int(request.form["id_sofer"]),
                        data_plecare.replace("T", " ") + ":00",
                        int(request.form["km_plecare"]),
                    ),
                )
                conn.commit()
                flash("Tură pornită (vehicul trecut în status În Tură).", "success")
            elif action == "add_bon":
                id_tura = int(request.form["id_tura"])
                data_bon_raw = (request.form.get("data_ora") or "").strip()
                data_bon = data_bon_raw.replace("T", " ")
                if len(data_bon) == 16:
                    data_bon += ":00"
                serie = (request.form.get("numar_serie") or "").strip()
                if not serie:
                    serie = f"BON-{id_tura}-{data_bon_raw.replace('-', '').replace('T', '').replace(':', '')}"
                cur.execute(
                    """INSERT INTO bonuri_digitale (id_tura, numar_serie, suma, data_ora, metoda_plata)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (
                        id_tura,
                        serie,
                        float(request.form["suma"]),
                        data_bon,
                        request.form["metoda_plata"],
                    ),
                )
                cur.execute(
                    "UPDATE ture_lucru SET data_ora_ultima_activitate = %s WHERE id_tura = %s",
                    (data_bon, id_tura),
                )
                conn.commit()
                flash("Bon digital înregistrat (surge calculat automat).", "success")
            elif action == "close":
                data_sosire_raw = (request.form.get("data_ora_sosire") or "").strip()
                data_sosire = data_sosire_raw.replace("T", " ")
                if len(data_sosire) == 16:
                    data_sosire += ":00"
                suma = request.form.get("total_declarat") or 0
                cur.execute(
                    """UPDATE ture_lucru
                       SET data_ora_sosire = %s,
                           km_sosire = %s,
                           total_declarat = %s,
                           stare_tura = 'Inchisa'
                       WHERE id_tura = %s""",
                    (
                        data_sosire,
                        int(request.form["km_sosire"]),
                        float(suma),
                        int(request.form["id_tura"]),
                    ),
                )
                conn.commit()
                flash("Tură închisă, kilometraj actualizat și reconciliere calculată.", "success")
            elif action == "verify":
                cur.execute(
                    """UPDATE ture_lucru
                       SET stare_reconciliere = 'Verificata',
                           id_admin_verificare = %s,
                           data_verificare = NOW()
                       WHERE id_tura = %s AND stare_tura = 'Inchisa'""",
                    (session["user_id"], int(request.form["id_tura"])),
                )
                conn.commit()
                flash("Tură marcată ca verificată.", "info")
            elif action == "delete":
                cur.execute("DELETE FROM ture_lucru WHERE id_tura = %s", (int(request.form["id_tura"]),))
                conn.commit()
                flash("Tură ștearsă.", "success")
        except Error as e:
            conn.rollback()
            flash(format_db_error(e), "danger")
        return redirect(url_for("admin_flota.ture"))

    cur.execute(
        """SELECT t.*, a.nr_inmatriculare, CONCAT(s.nume, ' ', s.prenume) AS sofer_nume,
                  COALESCE((SELECT SUM(b.suma) FROM bonuri_digitale b WHERE b.id_tura = t.id_tura), 0) AS total_bonuri,
                  (SELECT COUNT(*) FROM bonuri_digitale b WHERE b.id_tura = t.id_tura) AS nr_bonuri
           FROM ture_lucru t
           JOIN autovehicule a ON t.id_vehicul = a.id_vehicul
           JOIN soferi s ON t.id_sofer = s.id_sofer
           ORDER BY t.id_tura DESC"""
    )
    lista = cur.fetchall()

    cur.execute("SELECT * FROM bonuri_digitale ORDER BY data_ora DESC")
    bonuri_toate = cur.fetchall()
    bonuri_pe_tura = {}
    for b in bonuri_toate:
        bonuri_pe_tura.setdefault(b["id_tura"], []).append(b)

    cur.execute("SELECT id_vehicul, nr_inmatriculare, km_curenti FROM autovehicule WHERE status = 'Disponibila'")
    masini = cur.fetchall()
    cur.execute("SELECT id_sofer, nume, prenume FROM soferi WHERE status_activ = TRUE")
    lista_soferi = cur.fetchall()
    cur.close()
    conn.close()
    return render_template(
        "admin/ture.html",
        lista=lista,
        bonuri_pe_tura=bonuri_pe_tura,
        masini=masini,
        soferi=lista_soferi,
    )


@admin_flota_bp.route("/atribuiri", methods=["GET", "POST"])
@role_required("Administrator")
def atribuiri():
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "create":
                cur.execute(
                    "INSERT INTO atribuiri_titulari (id_vehicul, id_sofer, data_inceput) VALUES (%s, %s, %s)",
                    (int(request.form["id_vehicul"]), int(request.form["id_sofer"]), request.form["data_inceput"]),
                )
                conn.commit()
                flash("Atribuire înregistrată.", "success")
            elif action == "close":
                cur.execute(
                    "UPDATE atribuiri_titulari SET data_sfarsit = CURDATE() WHERE id_atribuire = %s",
                    (int(request.form["id_atribuire"]),),
                )
                conn.commit()
                flash("Atribuire încheiată astăzi.", "success")
            elif action == "delete":
                cur.execute("DELETE FROM atribuiri_titulari WHERE id_atribuire = %s", (int(request.form["id_atribuire"]),))
                conn.commit()
                flash("Atribuire ștearsă.", "success")
        except Error as e:
            conn.rollback()
            flash(format_db_error(e), "danger")
        return redirect(url_for("admin_flota.atribuiri"))

    cur.execute(
        """SELECT at.*, a.nr_inmatriculare, a.marca, CONCAT(s.nume, ' ', s.prenume) AS sofer_nume
           FROM atribuiri_titulari at
           JOIN autovehicule a ON at.id_vehicul = a.id_vehicul
           JOIN soferi s ON at.id_sofer = s.id_sofer
           ORDER BY at.id_atribuire DESC"""
    )
    lista = cur.fetchall()
    cur.execute("SELECT id_vehicul, nr_inmatriculare, marca, model FROM autovehicule")
    masini = cur.fetchall()
    cur.execute("SELECT id_sofer, nume, prenume FROM soferi WHERE status_activ = TRUE")
    lista_soferi = cur.fetchall()
    cur.close()
    conn.close()
    return render_template("admin/atribuiri.html", lista=lista, masini=masini, soferi=lista_soferi)


@admin_flota_bp.route("/contracte", methods=["GET", "POST"])
@role_required("Administrator")
def contracte():
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "create":
                cur.execute(
                    """INSERT INTO contracte_comodat (id_vehicul, id_sofer, numar_contract, data_inceput, data_sfarsit)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (
                        int(request.form["id_vehicul"]),
                        int(request.form["id_sofer"]),
                        request.form["numar_contract"].strip(),
                        request.form["data_inceput"],
                        request.form["data_sfarsit"],
                    ),
                )
                conn.commit()
                flash("Contract de comodat înregistrat.", "success")
            elif action == "delete":
                cur.execute("DELETE FROM contracte_comodat WHERE id_contract = %s", (int(request.form["id_contract"]),))
                conn.commit()
                flash("Contract de comodat șters.", "success")
        except Error as e:
            conn.rollback()
            flash(format_db_error(e), "danger")
        return redirect(url_for("admin_flota.contracte"))

    cur.execute(
        """SELECT cc.*, a.nr_inmatriculare, a.marca, a.model,
                  CONCAT(s.nume, ' ', s.prenume) AS sofer_nume,
                  (cc.data_sfarsit >= CURDATE()) AS este_activ
           FROM contracte_comodat cc
           JOIN autovehicule a ON cc.id_vehicul = a.id_vehicul
           JOIN soferi s ON cc.id_sofer = s.id_sofer
           ORDER BY cc.id_contract DESC"""
    )
    lista = cur.fetchall()
    cur.execute("SELECT id_vehicul, nr_inmatriculare, marca, model FROM autovehicule")
    masini = cur.fetchall()
    cur.execute("SELECT id_sofer, nume, prenume FROM soferi WHERE status_activ = TRUE")
    lista_soferi = cur.fetchall()
    cur.close()
    conn.close()
    return render_template("admin/contracte.html", lista=lista, masini=masini, soferi=lista_soferi)