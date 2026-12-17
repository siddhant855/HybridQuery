-- Optional disposable database only. Local socket access is restricted to demo containers.
CREATE TABLE sales(region text, product text, revenue numeric(12,2), units integer, sold_on date, note text, email text);
INSERT INTO sales VALUES
  ('North','Atlas',600,1,'2026-01-01',NULL,'synthetic@example.org'),
  ('North','Beacon',800,3,'2026-01-02','bulk','synthetic@example.org'),
  ('North','Cedar',1000,5,'2026-01-03',NULL,'synthetic@example.org');
CREATE ROLE hq_reader LOGIN;
GRANT USAGE ON SCHEMA public TO hq_reader;
GRANT SELECT(region,product,revenue,units,sold_on,note) ON sales TO hq_reader;
ALTER ROLE hq_reader SET default_transaction_read_only = on;
