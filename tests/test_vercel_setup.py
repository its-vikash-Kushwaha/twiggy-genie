import os
import unittest
from contextlib import closing
from unittest.mock import patch

from backend import config, database


class VercelConfigurationTest(unittest.TestCase):
    def test_deployment_hosts_allowlisted_without_trusting_request_host(self):
        with patch.dict(os.environ, {'VERCEL_URL':'demo.vercel.app', 'VERCEL_PROJECT_PRODUCTION_URL':'production.vercel.app'}, clear=True):
            hosts, origins = config.mcp_transport_allowlists()
        self.assertIn('demo.vercel.app', hosts)
        self.assertIn('https://production.vercel.app', origins)
        self.assertNotIn('attacker.vercel.app', hosts)

    def test_vercel_requires_durable_database(self):
        with patch.dict(os.environ, {'VERCEL':'1'}, clear=True):
            with self.assertRaisesRegex(RuntimeError, 'DATABASE_URL'):
                database.connect()


@unittest.skipUnless(os.getenv('TWIGGY_TEST_POSTGRES') == '1', 'Requires an isolated PostgreSQL DATABASE_URL')
class PostgreSQLInitializationTest(unittest.TestCase):
    def test_seed_is_idempotent_and_uses_private_schema(self):
        database.initialize()
        with closing(database.connect()) as db:
            before = db.execute('SELECT COUNT(*) AS n FROM restaurants').fetchone()['n']
            dishes = db.execute('SELECT COUNT(*) AS n FROM dishes').fetchone()['n']
            schema = db.execute('SELECT current_schema() AS name').fetchone()['name']
        database.initialize()
        with closing(database.connect()) as db:
            after = db.execute('SELECT COUNT(*) AS n FROM restaurants').fetchone()['n']
        self.assertEqual((before, after, dishes, schema), (120, 120, 3000, 'twiggy'))


if __name__ == '__main__': unittest.main()
