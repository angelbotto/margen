-- Deshace las empresas de Colmena (BOT-1306) antes de volver a una versión anterior del portal.
-- Con el portal y el worker detenidos, y un respaldo hecho:
--   sqlite3 /data/bottifact.sqlite3 < portal/migraciones/1306_vuelta.sql
-- No toca artefactos, permisos ni espacios. Se pierde de qué empresa era cada artefacto: al volver a subir quedan
-- como Personal, visibles en Colmena sólo para su dueño.
BEGIN;
-- La versión anterior no sabe cerrar estas credenciales cuando alguien sale de su empresa: se cierran aquí.
DELETE FROM sessions WHERE hash IN (SELECT hash FROM colmena_sessions);
DELETE FROM tokens WHERE hash IN (SELECT hash FROM colmena_sessions);
DELETE FROM limited_keys WHERE hash IN (SELECT hash FROM colmena_sessions);
UPDATE creator_connectors SET revoked=1 WHERE token_hash IN (SELECT hash FROM colmena_sessions);
-- La versión anterior supone que toda cuenta verificada tiene correo.
UPDATE users SET verified=0 WHERE email IS NULL AND verified=1;
-- Con IF EXISTS porque llegaron después (BOT-1761).
DROP TABLE IF EXISTS identity_checks;
DROP TABLE IF EXISTS identity_exits;
DROP TABLE access_requests;
DROP TABLE colmena_logouts;
DROP TABLE colmena_sessions;
DROP TABLE artifact_spaces;
DROP TABLE identity_spaces;
COMMIT;
