from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from mysql.connector import Error
from auth_utils import role_required
from db import format_db_error, get_connection

admin_financiar_bp = Blueprint("admin_financiar", __name__)


@admin_financiar_bp.route("/financiar", methods=["GET", "POST"])
@role_required("Administrator")
def financiar():
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "create_plan":
                cur.execute(
                    """INSERT INTO planuri_tarifare
                       (denumire, procent_aplicatie, chirie_saptamanala, comision_flota_saptamanal, procent_taxe, prag_curse_bonus, valoare_bonus)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (
                        request.form["denumire"].strip(),
                        float(request.form["procent_aplicatie"]),
                        float(request.form["chirie_saptamanala"]),
                        float(request.form["comision_flota_saptamanal"]),
                        float(request.form["procent_taxe"]),
                        int(request.form["prag_curse_bonus"]),
                        float(request.form["valoare_bonus"]),
                    ),
                )
                conn.commit()
                flash("Plan tarifar adăugat.", "success")

            elif action == "update_plan":
                cur.execute(
                    """UPDATE planuri_tarifare
                       SET procent_aplicatie = %s, chirie_saptamanala = %s, comision_flota_saptamanal = %s,
                           procent_taxe = %s, prag_curse_bonus = %s, valoare_bonus = %s
                       WHERE id_plan = %s""",
                    (
                        float(request.form["procent_aplicatie"]),
                        float(request.form["chirie_saptamanala"]),
                        float(request.form["comision_flota_saptamanal"]),
                        float(request.form["procent_taxe"]),
                        int(request.form["prag_curse_bonus"]),
                        float(request.form["valoare_bonus"]),
                        int(request.form["id_plan"]),
                    ),
                )
                conn.commit()
                flash("Plan tarifar actualizat.", "success")

            elif action == "delete_plan":
                cur.execute("DELETE FROM planuri_tarifare WHERE id_plan = %s", (int(request.form["id_plan"]),))
                conn.commit()
                flash("Plan tarifar șters.", "success")

            elif action == "reconcile_tura":
                cur.execute(
                    """UPDATE ture_lucru
                       SET stare_reconciliere = %s, id_admin_verificare = %s
                       WHERE id_tura = %s""",
                    (request.form["stare_reconciliere"], session["user_id"], int(request.form["id_tura"])),
                )
                conn.commit()
                flash("Starea reconcilierii a fost actualizată.", "success")

            elif action == "add_ajustare":
                cur.execute(
                    """INSERT INTO ajustari_decont (id_sofer, id_admin, tip_ajustare, suma, descriere, data_fapta)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (
                        int(request.form["id_sofer"]),
                        session["user_id"],
                        request.form["tip_ajustare"],
                        float(request.form["suma"]),
                        request.form["descriere"].strip(),
                        request.form["data_fapta"],
                    ),
                )
                conn.commit()
                flash("Ajustare înregistrată.", "success")

            elif action == "generate_decont":
                id_sofer = int(request.form["id_sofer"])
                data_start = request.form["data_start"].replace("T", " ") + ":00"
                data_sfarsit = request.form["data_sfarsit"].replace("T", " ") + ":00"

                cur.execute(
                    """SELECT p.* FROM atribuiri_titulari at
                       JOIN autovehicule a ON at.id_vehicul = a.id_vehicul
                       JOIN planuri_tarifare p ON a.id_plan = p.id_plan
                       WHERE at.id_sofer = %s
                       ORDER BY at.data_sfarsit IS NULL DESC, at.data_inceput DESC LIMIT 1""",
                    (id_sofer,),
                )
                plan = cur.fetchone()
                if not plan:
                    flash("Șoferul nu are niciun autovehicul/plan atribuite!", "danger")
                    return redirect(url_for("admin_financiar.financiar"))

                cur.execute(
                    """SELECT id_tura, total_declarat,
                              TIMESTAMPDIFF(MINUTE, data_ora_plecare, data_ora_sosire) / 60.0 AS ore
                       FROM ture_lucru
                       WHERE id_sofer = %s AND stare_tura = 'Inchisa'
                         AND data_ora_plecare >= %s AND data_ora_plecare < %s""",
                    (id_sofer, data_start, data_sfarsit),
                )
                ture_period = cur.fetchall()
                total_declarat = sum(float(t["total_declarat"] or 0) for t in ture_period)
                total_ore = round(sum(float(t["ore"] or 0) for t in ture_period), 2)
                numar_ture_lungi = sum(1 for t in ture_period if float(t["ore"] or 0) > 10.0)
                flag_sub_48 = 1 if total_ore < 48.0 else 0

                cur.execute(
                    """SELECT COUNT(*) AS nr_curse, COALESCE(SUM(b.suma), 0) AS total_bonuri
                       FROM bonuri_digitale b
                       JOIN ture_lucru t ON b.id_tura = t.id_tura
                       WHERE t.id_sofer = %s AND t.data_ora_plecare >= %s AND t.data_ora_plecare < %s""",
                    (id_sofer, data_start, data_sfarsit),
                )
                bon_stats = cur.fetchone()
                nr_curse = int(bon_stats["nr_curse"])
                total_incasat = float(bon_stats["total_bonuri"])
                diferenta = round(total_declarat - total_incasat, 2)

                comision_app = round(total_incasat * float(plan["procent_aplicatie"]) / 100.0, 2)
                chirie = float(plan["chirie_saptamanala"])
                comision_flota = float(plan["comision_flota_saptamanal"])
                taxe = round(total_incasat * float(plan["procent_taxe"]) / 100.0, 2)
                net_calculat = round(total_incasat - comision_app - chirie - comision_flota - taxe, 2)

                if plan["prag_curse_bonus"] > 0 and nr_curse >= plan["prag_curse_bonus"]:
                    cur.execute(
                        """INSERT INTO ajustari_decont (id_sofer, id_admin, tip_ajustare, suma, descriere, data_fapta)
                           VALUES (%s, %s, 'Bonus curse', %s, %s, DATE(%s))""",
                        (
                            id_sofer,
                            session["user_id"],
                            float(plan["valoare_bonus"]),
                            f"Bonus automat ({nr_curse} / {plan['prag_curse_bonus']} curse)",
                            data_sfarsit,
                        ),
                    )

                cur.execute(
                    """SELECT id_ajustare, tip_ajustare, suma FROM ajustari_decont
                       WHERE id_sofer = %s AND id_decont IS NULL
                         AND data_fapta >= DATE(%s) AND data_fapta <= DATE(%s)""",
                    (id_sofer, data_start, data_sfarsit),
                )
                ajustari = cur.fetchall()
                total_ajustari = 0.0
                for aj in ajustari:
                    if aj["tip_ajustare"] == "Bonus curse":
                        total_ajustari += float(aj["suma"])
                    else:
                        total_ajustari -= float(aj["suma"])
                total_ajustari = round(total_ajustari, 2)

                cur.execute(
                    "SELECT datorie_noua FROM decont_saptamanal WHERE id_sofer = %s ORDER BY id_decont DESC LIMIT 1",
                    (id_sofer,),
                )
                ultim = cur.fetchone()
                datorie_anterioara = float(ultim["datorie_noua"]) if ultim else 0.0

                sold_final = round(net_calculat + total_ajustari - datorie_anterioara, 2)
                if sold_final >= 0:
                    suma_de_plata = sold_final
                    datorie_noua = 0.0
                else:
                    suma_de_plata = 0.0
                    datorie_noua = abs(sold_final)

                cur.execute(
                    """INSERT INTO decont_saptamanal
                       (id_sofer, id_plan, data_start, data_sfarsit, total_incasat, total_declarat, diferenta,
                        comision_aplicatie, chirie, comision_flota, taxe, net_calculat, total_ajustari,
                        datorie_anterioara, suma_de_plata, datorie_noua, total_ore_lucrate, numar_ture_lungi, flag_norma_sub_48)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        id_sofer, plan["id_plan"], data_start, data_sfarsit, total_incasat, total_declarat, diferenta,
                        comision_app, chirie, comision_flota, taxe, net_calculat, total_ajustari,
                        datorie_anterioara, suma_de_plata, datorie_noua, total_ore, numar_ture_lungi, flag_sub_48,
                    ),
                )
                id_decont_nou = cur.lastrowid

                cur.execute(
                    """UPDATE bonuri_digitale b
                       JOIN ture_lucru t ON b.id_tura = t.id_tura
                       SET b.id_decont = %s
                       WHERE t.id_sofer = %s AND t.data_ora_plecare >= %s AND t.data_ora_plecare < %s""",
                    (id_decont_nou, id_sofer, data_start, data_sfarsit),
                )
                if ajustari:
                    ids_aj = [str(a["id_ajustare"]) for a in ajustari]
                    cur.execute(f"UPDATE ajustari_decont SET id_decont = %s WHERE id_ajustare IN ({','.join(ids_aj)})", (id_decont_nou,))

                conn.commit()
                flash(f"Decont #{id_decont_nou} generat! Net de plată: {suma_de_plata:.2f} RON.", "success")

            elif action == "verify_decont":
                cur.execute(
                    "UPDATE decont_saptamanal SET stare_decont = 'Verificat', id_admin_verificare = %s WHERE id_decont = %s",
                    (session["user_id"], int(request.form["id_decont"])),
                )
                conn.commit()
                flash("Decont marcat ca Verificat.", "success")

            elif action == "pay_decont":
                cur.execute(
                    "UPDATE decont_saptamanal SET stare_decont = 'Achitat', id_admin_plata = %s, data_plata = NOW() WHERE id_decont = %s",
                    (session["user_id"], int(request.form["id_decont"])),
                )
                conn.commit()
                flash("Decont marcat ca Achitat.", "success")

            elif action == "delete_decont":
                id_dec = int(request.form["id_decont"])
                cur.execute("UPDATE bonuri_digitale SET id_decont = NULL WHERE id_decont = %s", (id_dec,))
                cur.execute("UPDATE ajustari_decont SET id_decont = NULL WHERE id_decont = %s", (id_dec,))
                cur.execute("DELETE FROM decont_saptamanal WHERE id_decont = %s", (id_dec,))
                conn.commit()
                flash("Decont șters.", "success")

        except Error as e:
            conn.rollback()
            flash(format_db_error(e), "danger")
        return redirect(url_for("admin_financiar.financiar"))

    cur.execute("SELECT * FROM planuri_tarifare ORDER BY id_plan")
    planuri = cur.fetchall()

    cur.execute(
        """SELECT t.id_tura, t.data_ora_plecare, t.total_declarat, t.stare_reconciliere,
                  a.nr_inmatriculare, CONCAT(s.nume, ' ', s.prenume) AS sofer_nume,
                  COUNT(b.id_bon) AS nr_bonuri, COALESCE(SUM(b.suma), 0) AS suma_bonuri
           FROM ture_lucru t
           JOIN autovehicule a ON t.id_vehicul = a.id_vehicul
           JOIN soferi s ON t.id_sofer = s.id_sofer
           LEFT JOIN bonuri_digitale b ON b.id_tura = t.id_tura
           WHERE t.stare_tura = 'Inchisa'
           GROUP BY t.id_tura
           ORDER BY t.id_tura DESC"""
    )
    reconcilieri = cur.fetchall()

    cur.execute(
        """SELECT d.*, CONCAT(s.nume, ' ', s.prenume) AS sofer_nume, p.denumire AS plan_nume
           FROM decont_saptamanal d
           JOIN soferi s ON d.id_sofer = s.id_sofer
           JOIN planuri_tarifare p ON d.id_plan = p.id_plan
           ORDER BY d.id_decont DESC"""
    )
    deconturi = cur.fetchall()

    cur.execute("SELECT id_sofer, nume, prenume FROM soferi WHERE status_activ = TRUE")
    lista_soferi = cur.fetchall()

    cur.close()
    conn.close()
    return render_template(
        "admin/financiar.html",
        planuri=planuri,
        reconcilieri=reconcilieri,
        deconturi=deconturi,
        soferi=lista_soferi,
    )
