CREATE TABLE IF NOT EXISTS people (
  uid bigint PRIMARY KEY CHECK (uid > 0),
  name text NOT NULL,
  username text NOT NULL,
  total integer NOT NULL DEFAULT 0,
  issued integer NOT NULL DEFAULT 0,
  balance integer NOT NULL DEFAULT 0,
  v bigint NOT NULL DEFAULT 1,
  updated bigint NOT NULL,
  CHECK (total >= 3 * issued AND issued >= balance AND balance >= 0)
);
CREATE INDEX IF NOT EXISTS recent_people ON people(updated DESC);
CREATE TABLE IF NOT EXISTS rates (
  id smallint PRIMARY KEY CHECK (id = 1),
  chances smallint[] NOT NULL CHECK (array_length(chances,1) = 9 AND chances[8]=10 AND chances[9] BETWEEN 5 AND 7),
  rv integer NOT NULL DEFAULT 1
);
-- Обновляем только исходные шансы. Каждая ручная правка увеличивает rv.
INSERT INTO rates (id,chances) VALUES (1,ARRAY[16,13,10,8,5,17,15,10,6]::smallint[])
ON CONFLICT (id) DO UPDATE SET chances=EXCLUDED.chances, rv=rates.rv+1
WHERE rates.rv=1 AND rates.chances=ARRAY[24,19,15,11,8,5,2,10,6]::smallint[];
CREATE TABLE IF NOT EXISTS prizes (
  code text PRIMARY KEY,
  uid bigint NOT NULL REFERENCES people(uid),
  p smallint NOT NULL CHECK(p BETWEEN 0 AND 8),
  created bigint NOT NULL,
  used bigint NOT NULL DEFAULT 0,
  used_by bigint,
  chances smallint[] NOT NULL,
  rv integer NOT NULL,
  seq bigserial UNIQUE,
  CHECK ((used = 0 AND used_by IS NULL) OR (used > 0 AND used_by IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS prize_lookup ON prizes(uid,seq DESC);
CREATE INDEX IF NOT EXISTS active_prizes ON prizes(uid,seq DESC) WHERE used=0;
CREATE TABLE IF NOT EXISTS events (
  seq bigserial PRIMARY KEY, uid bigint NOT NULL REFERENCES people(uid),
  actor bigint NOT NULL, kind text NOT NULL, created bigint NOT NULL,
  p smallint, code text REFERENCES prizes(code), extra jsonb
);
CREATE INDEX IF NOT EXISTS event_lookup ON events(uid,seq DESC);
CREATE TABLE IF NOT EXISTS requests (
  actor bigint NOT NULL, key uuid NOT NULL, payload jsonb NOT NULL,
  response jsonb, created bigint NOT NULL, PRIMARY KEY (actor,key)
);
CREATE TABLE IF NOT EXISTS notices (
  id bigserial PRIMARY KEY, uid bigint NOT NULL, body text NOT NULL,
  attempts integer NOT NULL DEFAULT 0, wake bigint NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS polling (id smallint PRIMARY KEY, cursor_id bigint NOT NULL DEFAULT 0);
INSERT INTO polling(id) VALUES(1) ON CONFLICT DO NOTHING;
