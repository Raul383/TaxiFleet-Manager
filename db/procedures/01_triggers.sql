USE taxifleet;

-- ==========================================================
-- TRIGGER RB2: Blocare deschidere tura daca exista acte expirate
-- ==========================================================
DROP TRIGGER IF EXISTS trg_verifica_documente_tura;
DELIMITER //
CREATE TRIGGER trg_verifica_documente_tura
BEFORE INSERT ON ture_lucru
FOR EACH ROW
BEGIN
    DECLARE v_expirate INT DEFAULT 0;

    SELECT COUNT(*) INTO v_expirate
    FROM documente d
    JOIN tipuri_document td ON d.id_tip = td.id_tip
    WHERE td.obligatoriu = TRUE
      AND d.data_expirarii IS NOT NULL
      AND d.data_expirarii < DATE(NEW.data_ora_plecare)
      AND (d.id_vehicul = NEW.id_vehicul OR d.id_sofer = NEW.id_sofer);

    IF v_expirate > 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'RB2 Incalcat: Vehiculul sau soferul are cel putin un document obligatoriu expirat!';
    END IF;
END //
DELIMITER ;

-- ==========================================================
-- TRIGGER RB11: Generare alerta la inserare/actualizare document
-- ==========================================================
DROP TRIGGER IF EXISTS trg_alerta_document_insert;
DROP TRIGGER IF EXISTS trg_alerta_document_update;

DELIMITER //
CREATE TRIGGER trg_alerta_document_insert
AFTER INSERT ON documente
FOR EACH ROW
BEGIN
    DECLARE v_zile INT;
    DECLARE v_nivel ENUM('30 zile','15 zile','Expirat','Info');
    DECLARE v_tip_nume VARCHAR(100);
    DECLARE v_titular VARCHAR(100);

    IF NEW.data_expirarii IS NOT NULL THEN
        SET v_zile = DATEDIFF(NEW.data_expirarii, CURDATE());
        IF v_zile <= 30 THEN
            IF v_zile < 0 THEN SET v_nivel = 'Expirat';
            ELSEIF v_zile <= 15 THEN SET v_nivel = '15 zile';
            ELSE SET v_nivel = '30 zile';
            END IF;

            SELECT denumire INTO v_tip_nume FROM tipuri_document WHERE id_tip = NEW.id_tip;
            IF NEW.id_vehicul IS NOT NULL THEN
                SELECT nr_inmatriculare INTO v_titular FROM autovehicule WHERE id_vehicul = NEW.id_vehicul;
            ELSE
                SELECT CONCAT(nume, ' ', prenume) INTO v_titular FROM soferi WHERE id_sofer = NEW.id_sofer;
            END IF;

            INSERT INTO alerte (tip_alerta, nivel, mesaj, id_document)
            VALUES (
                'Document',
                v_nivel,
                CONCAT('Document ', v_nivel, ': ', v_tip_nume, ' (', v_titular, ') - expira la ', NEW.data_expirarii),
                NEW.id_document
            );
        END IF;
    END IF;
END //

CREATE TRIGGER trg_alerta_document_update
AFTER UPDATE ON documente
FOR EACH ROW
BEGIN
    DECLARE v_zile INT;
    DECLARE v_nivel ENUM('30 zile','15 zile','Expirat','Info');
    DECLARE v_tip_nume VARCHAR(100);
    DECLARE v_titular VARCHAR(100);

    IF NEW.data_expirarii IS NOT NULL THEN
        SET v_zile = DATEDIFF(NEW.data_expirarii, CURDATE());
        IF v_zile <= 30 THEN
            IF v_zile < 0 THEN SET v_nivel = 'Expirat';
            ELSEIF v_zile <= 15 THEN SET v_nivel = '15 zile';
            ELSE SET v_nivel = '30 zile';
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM alerte
                WHERE id_document = NEW.id_document
                  AND nivel = v_nivel
                  AND rezolvata = FALSE
            ) THEN
                SELECT denumire INTO v_tip_nume FROM tipuri_document WHERE id_tip = NEW.id_tip;
                IF NEW.id_vehicul IS NOT NULL THEN
                    SELECT nr_inmatriculare INTO v_titular FROM autovehicule WHERE id_vehicul = NEW.id_vehicul;
                ELSE
                    SELECT CONCAT(nume, ' ', prenume) INTO v_titular FROM soferi WHERE id_sofer = NEW.id_sofer;
                END IF;

                INSERT INTO alerte (tip_alerta, nivel, mesaj, id_document)
                VALUES (
                    'Document',
                    v_nivel,
                    CONCAT('Document ', v_nivel, ': ', v_tip_nume, ' (', v_titular, ') - expira la ', NEW.data_expirarii),
                    NEW.id_document
                );
            END IF;
        END IF;
    END IF;
END //
DELIMITER ;

-- ==========================================================
-- TRIGGER RB12: Generare alerta la depasire prag revizie km
-- ==========================================================
DROP TRIGGER IF EXISTS trg_alerta_revizie_update;

DELIMITER //
CREATE TRIGGER trg_alerta_revizie_update
AFTER UPDATE ON autovehicule
FOR EACH ROW
BEGIN
    IF NEW.prag_revizie_km IS NOT NULL
       AND NEW.km_curenti >= NEW.prag_revizie_km
       AND NOT EXISTS (
           SELECT 1 FROM alerte
           WHERE id_vehicul = NEW.id_vehicul
             AND tip_alerta = 'Revizie'
             AND rezolvata = FALSE
       ) THEN
        INSERT INTO alerte (tip_alerta, nivel, mesaj, id_vehicul)
        VALUES (
            'Revizie',
            'Info',
            CONCAT('Revizie necesara pentru ', NEW.nr_inmatriculare, ': ', NEW.km_curenti, ' km (prag: ', NEW.prag_revizie_km, ' km)'),
            NEW.id_vehicul
        );
    END IF;
END //
DELIMITER ;

-- ==========================================================
-- TRIGGER RB3 & F1: Sincronizare status si km_curenti vehicul
-- ==========================================================
DROP TRIGGER IF EXISTS trg_tura_start_vehicul;
DROP TRIGGER IF EXISTS trg_tura_close_vehicul;
DROP TRIGGER IF EXISTS trg_tura_delete_vehicul;

DELIMITER //
CREATE TRIGGER trg_tura_start_vehicul
AFTER INSERT ON ture_lucru
FOR EACH ROW
BEGIN
    IF NEW.stare_tura IN ('Deschisa', 'Blocata') THEN
        UPDATE autovehicule
        SET status = 'In Tura'
        WHERE id_vehicul = NEW.id_vehicul;
    END IF;
END //

CREATE TRIGGER trg_tura_close_vehicul
AFTER UPDATE ON ture_lucru
FOR EACH ROW
BEGIN
    IF NEW.stare_tura = 'Inchisa' AND OLD.stare_tura <> 'Inchisa' THEN
        UPDATE autovehicule
        SET km_curenti = COALESCE(NEW.km_sosire, km_curenti),
            status = 'Disponibila'
        WHERE id_vehicul = NEW.id_vehicul;
    ELSEIF NEW.stare_tura = 'De completat' AND OLD.stare_tura IN ('Deschisa', 'Blocata') THEN
        UPDATE autovehicule
        SET status = 'Disponibila'
        WHERE id_vehicul = NEW.id_vehicul;
    END IF;
END //

CREATE TRIGGER trg_tura_delete_vehicul
AFTER DELETE ON ture_lucru
FOR EACH ROW
BEGIN
    IF OLD.stare_tura IN ('Deschisa', 'Blocata') THEN
        UPDATE autovehicule
        SET status = 'Disponibila'
        WHERE id_vehicul = OLD.id_vehicul;
    END IF;
END //
DELIMITER ;

-- ==========================================================
-- TRIGGER RB6: Calcul automat surge pe bonurile digitale
-- ==========================================================
DROP TRIGGER IF EXISTS trg_bon_surge_before_insert;

DELIMITER //
CREATE TRIGGER trg_bon_surge_before_insert
BEFORE INSERT ON bonuri_digitale
FOR EACH ROW
BEGIN
    DECLARE v_id_pred INT DEFAULT NULL;
    DECLARE v_mult DECIMAL(3,2) DEFAULT 1.00;

    SELECT id_predictie, multiplicator_sugerat
    INTO v_id_pred, v_mult
    FROM predictii_cerere
    WHERE zi_saptamana = (WEEKDAY(NEW.data_ora) + 1)
      AND ora = HOUR(NEW.data_ora)
    ORDER BY id_predictie DESC
    LIMIT 1;

    SET NEW.id_predictie = v_id_pred;
    SET NEW.multiplicator = COALESCE(v_mult, 1.00);
    SET NEW.suma_surge = ROUND(NEW.suma - (NEW.suma / NEW.multiplicator), 2);
END //
DELIMITER ;

-- ==========================================================
-- TRIGGER RB7: Reconciliere incasari si alerta la diferenta
-- ==========================================================
DROP TRIGGER IF EXISTS trg_tura_reconciliere_before_update;
DROP TRIGGER IF EXISTS trg_tura_alerta_diferenta;

DELIMITER //
CREATE TRIGGER trg_tura_reconciliere_before_update
BEFORE UPDATE ON ture_lucru
FOR EACH ROW
BEGIN
    DECLARE v_total_bonuri DECIMAL(10,2) DEFAULT 0.00;

    IF NEW.stare_tura = 'Inchisa' AND OLD.stare_tura <> 'Inchisa' THEN
        SELECT COALESCE(SUM(suma), 0.00)
        INTO v_total_bonuri
        FROM bonuri_digitale
        WHERE id_tura = NEW.id_tura;

        IF ABS(COALESCE(NEW.total_declarat, 0.00) - v_total_bonuri) < 0.01 THEN
            SET NEW.stare_reconciliere = 'Conforma';
        ELSE
            SET NEW.stare_reconciliere = 'Diferenta semnalata';
        END IF;
    END IF;
END //

CREATE TRIGGER trg_tura_alerta_diferenta
AFTER UPDATE ON ture_lucru
FOR EACH ROW
BEGIN
    DECLARE v_total_bonuri DECIMAL(10,2) DEFAULT 0.00;

    IF NEW.stare_tura = 'Inchisa'
       AND OLD.stare_tura <> 'Inchisa'
       AND NEW.stare_reconciliere = 'Diferenta semnalata' THEN
        SELECT COALESCE(SUM(suma), 0.00)
        INTO v_total_bonuri
        FROM bonuri_digitale
        WHERE id_tura = NEW.id_tura;

        INSERT INTO alerte (tip_alerta, nivel, mesaj, id_sofer, id_tura)
        VALUES (
            'Diferenta incasari',
            'Info',
            CONCAT('Diferenta la tura #', NEW.id_tura, ': declarat ', NEW.total_declarat, ' RON vs bonuri ', v_total_bonuri, ' RON'),
            NEW.id_sofer,
            NEW.id_tura
        );
    END IF;
END //
DELIMITER ;

-- ==========================================================
-- TRIGGER F5: Alerta la sesizare noua & sincronizare service
-- ==========================================================
DROP TRIGGER IF EXISTS trg_sesizare_alerta_insert;
DROP TRIGGER IF EXISTS trg_interventie_status_insert;
DROP TRIGGER IF EXISTS trg_interventie_status_update;
DROP TRIGGER IF EXISTS trg_piesa_cost_insert;
DROP TRIGGER IF EXISTS trg_piesa_cost_delete;

DELIMITER //
CREATE TRIGGER trg_sesizare_alerta_insert
AFTER INSERT ON sesizari
FOR EACH ROW
BEGIN
    DECLARE v_nr VARCHAR(15);
    SELECT nr_inmatriculare INTO v_nr FROM autovehicule WHERE id_vehicul = NEW.id_vehicul;

    INSERT INTO alerte (tip_alerta, nivel, mesaj, id_sofer, id_vehicul, id_sesizare)
    VALUES (
        'Sesizare',
        'Info',
        CONCAT('Sesizare noua pentru ', COALESCE(v_nr, 'vehicul'), ': ', LEFT(NEW.descriere, 140)),
        NEW.id_sofer,
        NEW.id_vehicul,
        NEW.id_sesizare
    );
END //

CREATE TRIGGER trg_interventie_status_insert
AFTER INSERT ON interventii
FOR EACH ROW
BEGIN
    IF NEW.stare = 'In desfasurare' THEN
        UPDATE autovehicule SET status = 'In Service' WHERE id_vehicul = NEW.id_vehicul;
    END IF;
    IF NEW.id_sesizare IS NOT NULL THEN
        UPDATE sesizari
        SET stare = IF(NEW.stare = 'Finalizata', 'Rezolvata', 'Trimisa la service')
        WHERE id_sesizare = NEW.id_sesizare;
    END IF;
END //

CREATE TRIGGER trg_interventie_status_update
AFTER UPDATE ON interventii
FOR EACH ROW
BEGIN
    IF NEW.stare = 'In desfasurare' THEN
        UPDATE autovehicule SET status = 'In Service' WHERE id_vehicul = NEW.id_vehicul;
    ELSEIF NEW.stare = 'Finalizata' AND OLD.stare <> 'Finalizata' THEN
        UPDATE autovehicule
        SET status = 'Disponibila',
            km_curenti = GREATEST(km_curenti, COALESCE(NEW.km_la_interventie, km_curenti))
        WHERE id_vehicul = NEW.id_vehicul;

        IF NEW.tip_interventie = 'Revizie' THEN
            UPDATE alerte
            SET rezolvata = TRUE
            WHERE id_vehicul = NEW.id_vehicul AND tip_alerta = 'Revizie' AND rezolvata = FALSE;
        END IF;

        IF NEW.id_sesizare IS NOT NULL THEN
            UPDATE sesizari SET stare = 'Rezolvata' WHERE id_sesizare = NEW.id_sesizare;
        END IF;
    END IF;
END //

CREATE TRIGGER trg_piesa_cost_insert
AFTER INSERT ON piese_interventie
FOR EACH ROW
BEGIN
    UPDATE interventii
    SET cost_total = (
        SELECT COALESCE(SUM(cantitate * pret_unitar), 0)
        FROM piese_interventie
        WHERE id_interventie = NEW.id_interventie
    )
    WHERE id_interventie = NEW.id_interventie;
END //

CREATE TRIGGER trg_piesa_cost_delete
AFTER DELETE ON piese_interventie
FOR EACH ROW
BEGIN
    UPDATE interventii
    SET cost_total = (
        SELECT COALESCE(SUM(cantitate * pret_unitar), 0)
        FROM piese_interventie
        WHERE id_interventie = OLD.id_interventie
    )
    WHERE id_interventie = OLD.id_interventie;
END //
DELIMITER ;