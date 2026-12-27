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
    creado timestamptz NOT NULL DEFAULT now(),
    CHECK ((tipo = 'puerto') = (puerto IS NOT NULL))
);
