import os
import sys
from datetime import datetime
import numpy as np
import pandas as pd
import joblib
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, r2_score

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.db import get_connection

MODEL_PATH = os.path.join(os.path.dirname(__file__), "model_cerere.joblib")

def pregateste_features(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "zi_saptamana": df["zi_saptamana"],
        "ora": df["ora"],
        "este_weekend": (df["zi_saptamana"] >= 6).astype(int),
        "sin_ora": np.sin(2 * np.pi * df["ora"] / 24.0),
        "cos_ora": np.cos(2 * np.pi * df["ora"] / 24.0),
    })

def calculeaza_nivel_si_surge(curse_prezise: float, medie: float) -> tuple[str, float]:
    raport = curse_prezise / max(medie, 1.0)
    if raport < 0.70:
        return "Scazuta", 1.00
    if raport < 1.20:
        return "Normala", 1.00
    if raport < 1.60:
        mult = round(1.20 + (raport - 1.20) * 0.625, 2)
        return "Ridicata", min(mult, 1.45)
    mult = round(1.50 + (raport - 1.60) * 0.50, 2)
    return "Foarte ridicata", min(mult, 1.80)

def antreneaza_si_actualizeaza() -> dict:
    conn = get_connection()

    query = """
        SELECT
            DATE(data_ora) AS data_calendar,
            (WEEKDAY(data_ora) + 1) AS zi_saptamana,
            HOUR(data_ora) AS ora,
            COUNT(*) AS nr_curse
        FROM bonuri_digitale
        GROUP BY DATE(data_ora), (WEEKDAY(data_ora) + 1), HOUR(data_ora)
    """
    df = pd.read_sql(query, conn)

    if len(df) < 20:
        conn.close()
        raise RuntimeError("Prea putine date in bonuri_digitale. Ruleaza intai ml/generate_history.py!")

    X = pregateste_features(df)
    y = df["nr_curse"]

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    model = RandomForestRegressor(n_estimators=150, max_depth=10, random_state=42, n_jobs=-1)
    model.fit(X_train, y_train)

    y_pred = model.predict(X_test)
    mae = round(float(mean_absolute_error(y_test, y_pred)), 2)
    r2 = round(float(r2_score(y_test, y_pred)), 3)

    joblib.dump(model, MODEL_PATH)

    # Generam cele 168 de sloturi (7 zile x 24 ore)
    grid = pd.DataFrame([(z, h) for z in range(1, 8) for h in range(24)], columns=["zi_saptamana", "ora"])
    grid["curse_prezise"] = model.predict(pregateste_features(grid))

    medie_globala = float(grid["curse_prezise"].mean())
    versiune = f"rf-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

    randuri = []
    for _, row in grid.iterrows():
        nivel, mult = calculeaza_nivel_si_surge(row["curse_prezise"], medie_globala)
        randuri.append((int(row["zi_saptamana"]), int(row["ora"]), nivel, float(mult), versiune))

    cur = conn.cursor()
    cur.executemany(
        """
        INSERT INTO predictii_cerere (zi_saptamana, ora, nivel_cerere, multiplicator_sugerat, versiune_model)
        VALUES (%s, %s, %s, %s, %s)
        """,
        randuri,
    )
    conn.commit()
    cur.close()
    conn.close()

    return {"versiune": versiune, "sloturi": len(randuri), "mae": mae, "r2": r2}

if __name__ == "__main__":
    rezultat = antreneaza_si_actualizeaza()
    print(f"Gata! Versiune: {rezultat['versiune']} | Sloturi: {rezultat['sloturi']} | MAE: {rezultat['mae']} | R2: {rezultat['r2']}")