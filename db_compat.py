"""Small psycopg adapter for the SQLite-style service layer."""
class PostgresConnection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, params=()):
        statement = sql.replace("BEGIN IMMEDIATE", "BEGIN").replace("?", "%s")
        return self.raw.execute(statement, params or ())

    def executescript(self, script):
        # Serialize cold-start schema creation across simultaneous serverless instances.
        self.raw.execute("SELECT pg_advisory_xact_lock(731904221)")
        for statement in script.split(";"):
            statement = statement.strip()
            if statement:
                self.raw.execute(statement)

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        self.raw.close()
