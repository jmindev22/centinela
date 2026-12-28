-- Para bases de datos creadas antes de la conexión con el gestor de incidencias.
BEGIN;

ALTER TABLE servicios ADD COLUMN prioridad smallint NOT NULL DEFAULT 3 CHECK (prioridad BETWEEN 1 AND 4);
ALTER TABLE caidas ADD COLUMN incidencia integer, ADD COLUMN pendiente text;

COMMIT;
