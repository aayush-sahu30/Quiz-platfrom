-- Safe to run on every startup (IF NOT EXISTS everywhere).

CREATE TABLE IF NOT EXISTS quiz (
    id          SERIAL PRIMARY KEY,
    title       TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS question (
    id              SERIAL PRIMARY KEY,
    quiz_id         INT NOT NULL REFERENCES quiz(id) ON DELETE CASCADE,
    position        INT NOT NULL,
    body            TEXT NOT NULL,
    options         JSONB NOT NULL,
    correct_option  INT NOT NULL,
    points          INT NOT NULL DEFAULT 10,
    time_limit_sec  INT NOT NULL DEFAULT 30,
    UNIQUE (quiz_id, position)
);

CREATE TABLE IF NOT EXISTS room (
    id                   SERIAL PRIMARY KEY,
    quiz_id              INT NOT NULL REFERENCES quiz(id),
    code                 TEXT NOT NULL UNIQUE CHECK (char_length(code) = 6),
    status               TEXT NOT NULL DEFAULT 'lobby',   -- lobby | open | closed | finished
    current_pos          INT NOT NULL DEFAULT 0,
    question_started_at  TIMESTAMPTZ,
    question_deadline    TIMESTAMPTZ,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS participant (
    id             SERIAL PRIMARY KEY,
    room_id        INT NOT NULL REFERENCES room(id) ON DELETE CASCADE,
    roll_no        TEXT NOT NULL,
    name           TEXT NOT NULL,
    score          INT NOT NULL DEFAULT 0,
    total_time_ms  BIGINT NOT NULL DEFAULT 0,   -- summed over correct answers (tie-break)
    last_seen      TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- A secret only the first joining device receives, so a classmate who merely knows the
    -- room code and roll number cannot silently take over an existing session. NULL means
    -- "not protected yet" (rows created before this column existed); an admin can also clear
    -- it to let a student rejoin from a new device after losing their session.
    join_secret    TEXT,
    UNIQUE (room_id, roll_no)
);

-- Safe to re-run: adds the column to a database created before this change existed.
ALTER TABLE participant ADD COLUMN IF NOT EXISTS join_secret TEXT;

CREATE TABLE IF NOT EXISTS answer (
    id              BIGSERIAL PRIMARY KEY,
    room_id         INT NOT NULL REFERENCES room(id) ON DELETE CASCADE,
    participant_id  INT NOT NULL REFERENCES participant(id) ON DELETE CASCADE,
    question_id     INT NOT NULL REFERENCES question(id),
    submission_id   UUID NOT NULL UNIQUE,                 -- retries never score twice
    chosen_option   INT NOT NULL,
    is_correct      BOOLEAN NOT NULL,
    points_awarded  INT NOT NULL,
    response_ms     INT NOT NULL,
    received_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (participant_id, question_id)                  -- one answer per student per question
);

CREATE INDEX IF NOT EXISTS idx_participant_room_score ON participant (room_id, score DESC);
CREATE INDEX IF NOT EXISTS idx_answer_room_question   ON answer (room_id, question_id);
