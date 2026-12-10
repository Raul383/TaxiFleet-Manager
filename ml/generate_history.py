import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.db import get_connection
import random
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

def cerere_simulata(zi_saptamana: int, ora: int) -> int:
    """Genereaza un numar realist de curse pe ora (zi: 1=Luni .. 7=Duminica)."""
    if zi_saptamana <= 5:  # Luni - Vineri
        if ora in (7, 8, 9):
            return random.randint(14, 22)
        if ora in (16, 17, 18, 19):
            return random.randint(16, 25)
        if 10 <= ora <= 15:
            return random.randint(7, 12)
        return random.randint(1, 5)
    else:  # Sambata - Duminica
        if ora in (22, 23, 0, 1, 2):
            return random.randint(18, 28)
        if 11 <= ora <= 20:
            return random.randint(9, 15)
        return random.randint(2, 6)

def main():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT id_vehicul FROM autovehicule LIMIT 1")
    id_vehicul = cur.fetchone()[0]
    cur.execute("SELECT id_sofer FROM soferi LIMIT 1")
    id_sofer = cur.fetchone()[0]

    acum = datetime.now().replace(minute=0, second=0, microsecond=0)
    start = acum - timedelta(days=60)

    # Tura istorica inchisa pentru legarea bonurilor de antrenare
    cur.execute(
        """
        INSERT INTO ture_lucru (id_vehicul, id_sofer, data_ora_plecare, km_plecare,
                                data_ora_sosire, km_sosire, total_declarat, stare_tura, stare_reconciliere)
        VALUES (%s, %s, %s, 100000, %s, 105000, 0, 'Inchisa', 'Verificata')
        """,
        (id_vehicul, id_sofer, start, acum - timedelta(hours=1)),
    )
    id_tura = cur.lastrowid

    bonuri = []
    idx = 1
    t = start
    while t < acum:
        zi = t.weekday() + 1
        ora = t.hour
        for _ in range(cerere_simulata(zi, ora)):
            moment_bon = t.replace(minute=random.randint(0, 59))
            suma = round(random.uniform(18.0, 65.0), 2)
            serie = f"HIST-{moment_bon.strftime('%Y%m%d%H%M')}-{idx:05d}"
            metoda = random.choice(["Numerar", "Card"])
            bonuri.append((id_tura, serie, suma, moment_bon, metoda))
            idx += 1
        t += timedelta(hours=1)

    cur.executemany(
        """
        INSERT INTO bonuri_digitale (id_tura, numar_serie, suma, data_ora, metoda_plata)
        VALUES (%s, %s, %s, %s, %s)
        """,
        bonuri,
    )
    conn.commit()
    print(f"Generate {len(bonuri)} bonuri istorice pe 60 de zile.")
    cur.close()
    conn.close()

if __name__ == "__main__":
    main()