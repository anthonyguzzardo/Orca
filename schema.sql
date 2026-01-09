-- Orca Database Schema

-- Jobs table: tracks all orchestrated Claude jobs
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    -- status: pending, running, waiting_for_input, complete, error

    -- The system prompt / instructions for Claude
    system_prompt TEXT,

    -- Initial task description
    initial_task TEXT NOT NULL,

    -- Latest Claude response (full text including status)
    last_response TEXT,

    -- Parsed status from last response
    parsed_status TEXT,

    -- Error message if status=error
    error_message TEXT,

    -- Timestamps
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at TEXT,

    -- Notification tracking
    last_notified_at TEXT,
    notification_count INTEGER DEFAULT 0
);

-- Messages table: full conversation history for each job
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    role TEXT NOT NULL, -- 'user' or 'assistant'
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Human inputs: responses from the human when status=WAITING_FOR_INPUT
CREATE TABLE IF NOT EXISTS human_inputs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    input_text TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    processed INTEGER DEFAULT 0
);

-- Indexes for common queries
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_messages_job_id ON messages(job_id);
CREATE INDEX IF NOT EXISTS idx_human_inputs_job_id ON human_inputs(job_id, processed);
