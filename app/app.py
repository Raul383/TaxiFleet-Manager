from flask import Flask, session
from db import get_connection
from routes.auth import auth_bp
from routes.admin_flota import admin_flota_bp
from routes.admin_financiar import admin_financiar_bp
from routes.admin_mentenanta import admin_mentenanta_bp

app = Flask(__name__)
app.secret_key = "taxifleet_secret_key_local"

app.register_blueprint(auth_bp)
app.register_blueprint(admin_flota_bp)
app.register_blueprint(admin_financiar_bp)
app.register_blueprint(admin_mentenanta_bp)


@app.context_processor
def inject_alerte():
    if "user_id" not in session:
        return {"alerte_active": []}
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    if session.get("rol") == "Administrator":
        cur.execute("SELECT * FROM alerte WHERE rezolvata = FALSE ORDER BY data_generare DESC LIMIT 10")
    else:
        cur.execute(
            "SELECT * FROM alerte WHERE rezolvata = FALSE AND id_sofer = %s ORDER BY data_generare DESC LIMIT 10",
            (session.get("id_sofer"),),
        )
    alerte_active = cur.fetchall()
    cur.close()
    conn.close()
    return {"alerte_active": alerte_active}


if __name__ == "__main__":
    app.run(debug=True)
