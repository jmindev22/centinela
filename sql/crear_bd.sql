-- Solo para desarrollo en local. Ejecutar una vez con el usuario postgres.
CREATE ROLE centinela LOGIN PASSWORD 'centinela';
CREATE DATABASE centinela OWNER centinela;
CREATE DATABASE centinela_test OWNER centinela;
