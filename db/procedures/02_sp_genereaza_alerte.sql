USE taxifleet;

DROP PROCEDURE IF EXISTS sp_genereaza_alerte;

DELIMITER //
CREATE PROCEDURE sp_genereaza_alerte()
BEGIN
    -- 1. Alerte pentru documente expirate (RB11)
    INSERT INTO alerte (tip_alerta, nivel, mesaj, id_document)
    SELECT
        'Document',
        'Expirat',
        CONCAT('Document EXPIRAT: ', td.denumire, ' (', COALESCE(a.nr_inmatriculare, CONCAT(s.nume, ' ', s.prenume)), ') - expirat la ', d.data_expirarii),
        d.id_document
    FROM documente d
    JOIN tipuri_document td ON d.id_tip = td.id_tip
    LEFT JOIN autovehicule a ON d.id_vehicul = a.id_vehicul
    LEFT JOIN soferi s ON d.id_sofer = s.id_sofer
    WHERE d.data_expirarii IS NOT NULL
      AND DATEDIFF(d.data_expirarii, CURDATE()) < 0
      AND NOT EXISTS (
          SELECT 1 FROM alerte al
          WHERE al.id_document = d.id_document
            AND al.nivel = 'Expirat'
            AND al.rezolvata = FALSE
      );

    -- 2. Alerte pentru documente care expira in <= 15 zile (RB11)
    INSERT INTO alerte (tip_alerta, nivel, mesaj, id_document)
    SELECT
        'Document',
        '15 zile',
        CONCAT('Document scadent (<=15 zile): ', td.denumire, ' (', COALESCE(a.nr_inmatriculare, CONCAT(s.nume, ' ', s.prenume)), ') - expira la ', d.data_expirarii),
        d.id_document
    FROM documente d
    JOIN tipuri_document td ON d.id_tip = td.id_tip
    LEFT JOIN autovehicule a ON d.id_vehicul = a.id_vehicul
    LEFT JOIN soferi s ON d.id_sofer = s.id_sofer
    WHERE d.data_expirarii IS NOT NULL
      AND DATEDIFF(d.data_expirarii, CURDATE()) BETWEEN 0 AND 15
      AND NOT EXISTS (
          SELECT 1 FROM alerte al
          WHERE al.id_document = d.id_document
            AND al.nivel = '15 zile'
            AND al.rezolvata = FALSE
      );

    -- 3. Alerte pentru documente care expira in 16..30 zile (RB11)
    INSERT INTO alerte (tip_alerta, nivel, mesaj, id_document)
    SELECT
        'Document',
        '30 zile',
        CONCAT('Document scadent (<=30 zile): ', td.denumire, ' (', COALESCE(a.nr_inmatriculare, CONCAT(s.nume, ' ', s.prenume)), ') - expira la ', d.data_expirarii),
        d.id_document
    FROM documente d
    JOIN tipuri_document td ON d.id_tip = td.id_tip
    LEFT JOIN autovehicule a ON d.id_vehicul = a.id_vehicul
    LEFT JOIN soferi s ON d.id_sofer = s.id_sofer
    WHERE d.data_expirarii IS NOT NULL
      AND DATEDIFF(d.data_expirarii, CURDATE()) BETWEEN 16 AND 30
      AND NOT EXISTS (
          SELECT 1 FROM alerte al
          WHERE al.id_document = d.id_document
            AND al.nivel = '30 zile'
            AND al.rezolvata = FALSE
      );

    -- 4. Alerte pentru revizie tehnica depasita (RB12)
    INSERT INTO alerte (tip_alerta, nivel, mesaj, id_vehicul)
    SELECT
        'Revizie',
        'Info',
        CONCAT('Revizie necesara pentru ', a.nr_inmatriculare, ': ', a.km_curenti, ' km (prag: ', a.prag_revizie_km, ' km)'),
        a.id_vehicul
    FROM autovehicule a
    WHERE a.prag_revizie_km IS NOT NULL
      AND a.km_curenti >= a.prag_revizie_km
      AND NOT EXISTS (
          SELECT 1 FROM alerte al
          WHERE al.id_vehicul = a.id_vehicul
            AND al.tip_alerta = 'Revizie'
            AND al.rezolvata = FALSE
      );
END //
DELIMITER ;