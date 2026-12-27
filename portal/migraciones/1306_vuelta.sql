-- Deshace las empresas de Colmena (BOT-1306) antes de volver a una versión anterior del portal.
-- Con el portal y el worker detenidos, y un respaldo hecho:
--   sqlite3 /data/bottifact.sqlite3 < portal/migraciones/1306_vuelta.sql
-- No toca artefactos ni espacios, ni los permisos, salvo los de quien salió de su empresa. Se pierde de qué empresa era cada artefacto: al volver a subir quedan
-- como Personal, visibles en Colmena sólo para su dueño.
-- Los permisos borrados sólo vuelven desde el respaldo: revisa ahí si una app de Colmena apagada anotó como salida a quien sigue en su empresa. Y no se
-- borran los de quien salió sin que quedara anotado (antes de BOT-1761, o con Colmena sin contestar): la versión anterior se los abre.
BEGIN;
-- La versión anterior no sabe cerrar estas credenciales cuando alguien sale de su empresa: se cierran aquí.
DELETE FROM sessions WHERE hash IN (SELECT hash FROM colmena_sessions);
DELETE FROM tokens WHERE hash IN (SELECT hash FROM colmena_sessions);
DELETE FROM limited_keys WHERE hash IN (SELECT hash FROM colmena_sessions);
UPDATE creator_connectors SET revoked=1 WHERE token_hash IN (SELECT hash FROM colmena_sessions);
-- Tampoco sabe que alguien salió: el permiso `persona:` de quien consta que salió de la empresa del documento, y no ha vuelto, lo abriría otra vez.
CREATE TABLE IF NOT EXISTS identity_exits(issuer TEXT,subject TEXT,space TEXT,client TEXT,n INTEGER);
DELETE FROM grants WHERE EXISTS(SELECT 1 FROM artifact_spaces h
  JOIN identity_exits x ON x.issuer=h.issuer AND x.space=h.space WHERE h.artifact=grants.artifact AND x.subject=grants.email
    AND NOT EXISTS(SELECT 1 FROM identity_spaces s WHERE s.issuer=h.issuer AND s.subject=grants.email AND s.space=h.space));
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
