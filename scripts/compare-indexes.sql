-- Compares exact search with pgvector's two index types on made-up data. Run: make compare-indexes
-- Everything lives in its own schema, which is dropped at the end.
--
-- Each vector blends 3 of 200 random "topics" with some noise. That gives overlapping groups, roughly
-- like real docs. Purely random vectors would make the indexes look worse than they are, and neatly
-- separated groups would make them look better.

\set ON_ERROR_STOP on
\set QUIET on
SET client_min_messages = warning;
SET max_parallel_maintenance_workers = 0; -- parallel builds need more shared memory than Docker gives
SET maintenance_work_mem = '512MB';

DROP SCHEMA IF EXISTS bench CASCADE;
CREATE SCHEMA bench;
CREATE EXTENSION IF NOT EXISTS vector;
SET search_path = bench, public;
SELECT setseed(0.42) \g /dev/null

-- `seed` is unused, but passing a column makes Postgres call this once per row.
CREATE FUNCTION noise(seed bigint) RETURNS vector LANGUAGE sql VOLATILE AS
  $$ SELECT array_agg(random() - 0.5)::vector FROM generate_series(1, 768) $$;

CREATE TABLE topics AS SELECT i AS id, noise(i) AS v FROM generate_series(1, 200) i;
CREATE FUNCTION fake_embedding(seed bigint) RETURNS vector LANGUAGE sql VOLATILE AS $$
  SELECT l2_normalize(sum(v) + noise(seed)) FROM (SELECT v FROM topics ORDER BY random() LIMIT 3) t
$$;

CREATE TABLE chunks (id bigint, embedding vector(768));
CREATE TABLE questions AS
  SELECT i AS id, fake_embedding(i) AS v, NULL::bigint[] AS truth FROM generate_series(1, 40) i;
CREATE TABLE results (
  n int, method text, build_s numeric, index_mb numeric, ms_per_query numeric, recall_pct numeric);

-- Time a top-5 search for every question. Recall is the share of the true top 5 that it found.
CREATE PROCEDURE measure(n int, method text, build_s numeric, index_name text) LANGUAGE plpgsql AS $$
DECLARE q record; found bigint[]; t timestamptz; ms numeric := 0; hits int := 0;
BEGIN
  CHECKPOINT; -- finish writing the data or index first, or the queries pay for it
  FOR pass IN 1..2 LOOP -- the first pass only warms the cache
    ms := 0; hits := 0;
    FOR q IN SELECT * FROM questions LOOP
      t := clock_timestamp();
      found := ARRAY(SELECT id FROM chunks ORDER BY embedding <=> q.v LIMIT 5);
      ms := ms + 1000 * extract(epoch FROM clock_timestamp() - t);
      IF method = 'exact' THEN UPDATE questions SET truth = found WHERE id = q.id; q.truth := found; END IF;
      hits := hits + (SELECT count(*) FROM unnest(found) f WHERE f = ANY (q.truth));
    END LOOP;
  END LOOP;
  INSERT INTO results SELECT n, method, round(build_s, 1),
    round(pg_relation_size(to_regclass(index_name)) / 1e6, 0),
    round(ms / (SELECT count(*) FROM questions), 2), round(hits * 100.0 / (SELECT count(*) * 5 FROM questions), 0);
END $$;

CREATE PROCEDURE compare(n int) LANGUAGE plpgsql AS $$
DECLARE t timestamptz; lists int := greatest(n / 1000, 10);
BEGIN
  INSERT INTO chunks SELECT i, fake_embedding(i)
    FROM generate_series((SELECT count(*) + 1 FROM chunks), n) i;
  ANALYZE chunks;
  CALL measure(n, 'exact', NULL, NULL);

  SET enable_seqscan = off; -- small tables would ignore the index
  t := clock_timestamp();
  CREATE INDEX hnsw_idx ON chunks USING hnsw (embedding vector_cosine_ops);
  CALL measure(n, 'hnsw', extract(epoch FROM clock_timestamp() - t), 'hnsw_idx');
  DROP INDEX hnsw_idx;

  t := clock_timestamp();
  EXECUTE format('CREATE INDEX ivf_idx ON chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = %s)', lists);
  -- IVFFlat sorts vectors into lists and searches only a few of them, called probes.
  CALL measure(n, 'ivfflat, default probes', extract(epoch FROM clock_timestamp() - t), 'ivf_idx');
  PERFORM set_config('ivfflat.probes', (lists / 2)::text, false);
  CALL measure(n, 'ivfflat, half the lists', NULL, 'ivf_idx');
  RESET ivfflat.probes;
  DROP INDEX ivf_idx;
  RESET enable_seqscan;
END $$;

\echo Comparing at 500, 5,000 and 50,000 chunks. This takes about a minute.
CALL compare(500);
CALL compare(5000);
CALL compare(50000);
\pset null -
SELECT n AS chunks, method, build_s, index_mb, ms_per_query, recall_pct FROM results;
DROP SCHEMA bench CASCADE;
