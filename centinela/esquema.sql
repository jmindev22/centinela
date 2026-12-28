-- Solo puede haber una cuenta: el id siempre vale 1.
CREATE TABLE administrador (
    id smallint PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    usuario text NOT NULL,
    contrasena text NOT NULL
);

CREATE TABLE servicios (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre text NOT NULL UNIQUE,
    tipo text NOT NULL CHECK (tipo IN ('web', 'puerto', 'dns', 'certificado')),
    destino text NOT NULL,
    puerto integer CHECK (puerto BETWEEN 1 AND 65535),
    pausado boolean NOT NULL DEFAULT false,
    -- Lo comprobado antes de cambiar el destino ya no sirve.
    cambiado timestamptz NOT NULL DEFAULT now(),
    CHECK ((tipo = 'puerto') = (puerto IS NOT NULL))
);

CREATE TABLE comprobaciones (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    servicio_id integer NOT NULL REFERENCES servicios ON DELETE CASCADE,
    momento timestamptz NOT NULL,
    estado text NOT NULL CHECK (estado IN ('bien', 'aviso', 'fallo')),
    detalle text NOT NULL,
    ms integer NOT NULL
);

CREATE INDEX ON comprobaciones (servicio_id, momento DESC);

CREATE TABLE caidas (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    servicio_id integer NOT NULL REFERENCES servicios ON DELETE CASCADE,
    motivo text NOT NULL,
    inicio timestamptz NOT NULL,
    fin timestamptz CHECK (fin >= inicio)
);

-- Un servicio no puede tener dos caídas abiertas a la vez.
CREATE UNIQUE INDEX ON caidas (servicio_id) WHERE fin IS NULL;
