import unittest
from unittest.mock import patch

from football.database import make_engine


class DatabaseEngineTests(unittest.TestCase):
    def test_supabase_transaction_pooler_disables_prepared_statements(self):
        url = (
            "postgresql+psycopg://postgres.example:secret@"
            "aws-0-us-east-1.pooler.supabase.com:6543/postgres"
        )
        sentinel = object()
        with patch("football.database.create_engine", return_value=sentinel) as create:
            engine = make_engine(url)

        self.assertIs(engine, sentinel)
        connect_args = create.call_args.kwargs["connect_args"]
        self.assertIsNone(connect_args["prepare_threshold"])
        self.assertEqual(connect_args["sslmode"], "require")


if __name__ == "__main__":
    unittest.main()
