-- Para bases de datos creadas antes del límite de intentos y del cierre de sesiones.
BEGIN;

ALTER TABLE administrador ADD COLUMN sesion uuid NOT NULL DEFAULT gen_random_uuid();

CREATE TABLE intentos (
    ip text NOT NULL,
    momento timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ON intentos (ip, momento);

COMMIT;
