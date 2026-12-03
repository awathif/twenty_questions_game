import unittest

from postgres_database import split_schema_sql


class PostgresSchemaTests(unittest.TestCase):
    def test_comment_semicolons_do_not_split_sql_statements(self):
        script = """-- explanation; this is still one comment
CREATE TABLE sample(id integer);
-- another; explanation
CREATE INDEX sample_id_idx ON sample(id);
"""
        statements = split_schema_sql(script)
        self.assertEqual(len(statements), 2)
        self.assertTrue(statements[0].startswith("CREATE TABLE sample"))
        self.assertTrue(statements[1].startswith("CREATE INDEX sample_id_idx"))


if __name__ == "__main__":
    unittest.main()
