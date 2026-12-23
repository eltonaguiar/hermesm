# MySQL Connection Quirks (shared hosting)

## Identity of the shared-host account

- On the fleet host (mysql.50webs.com) the MySQL user and the database both follow `ejaguiar1_<db>`; the password is the `<db>` suffix pattern documented in the local credentials file.
- Never print credentials. Read them into variables and connect.

## Classify the error before concluding the credentials are wrong

- `1045 Access denied` = authentication/authorization: wrong user, wrong password, or the account cannot see that database.
- `Packet sequence number wrong - got N expected M` mid-handshake, with a password that is otherwise valid, is a library/server auth-exchange incompatibility, not bad credentials. Retry the same credentials with a different client (`mysql.connector` when `pymysql` fails) before touching the password.
- `Access denied ... to database 'x'` after a successful login means the DATABASE NAME is wrong, not the password. Connect with no database selected and run `SHOW DATABASES` to discover the real names (`ejaguiar1_<db>`), then reconnect to the right one.

## Order of operations for a failing connection

1. Try the documented credentials with the default client.
2. On a protocol/handshake error, switch client library (do not change the password yet).
3. On connect-but-deny, enumerate databases with `SHOW DATABASES`; on `1045`, re-read the credentials file.
4. Only report a credential as invalid after steps 2 and 3 both fail.
