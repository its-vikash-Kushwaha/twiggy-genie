import asyncio
import unittest
from unittest.mock import patch

from backend import genie


class AllergenGuardTest(unittest.TestCase):
    def test_direct_conflicts_and_negative_constraints(self):
        self.assertTrue(genie.direct_allergen_conflict('egg fried rice please', ['egg']))
        self.assertTrue(genie.direct_allergen_conflict('I want prawn curry', ['shellfish']))
        self.assertFalse(genie.direct_allergen_conflict('egg-free rice please', ['egg']))
        self.assertFalse(genie.direct_allergen_conflict('vegetarian dinner without dairy', ['dairy']))
        self.assertFalse(genie.direct_allergen_conflict('order eggplant', ['egg']))

    def test_direct_conflict_never_streams_model_suggestion(self):
        profile = {'diet': 'nonveg', 'allergens': ['egg'], 'city': 'Bengaluru', 'budget': 500}
        async def run():
            return ''.join([part async for part in genie.stream_chat('allergen-test', 'Bearer test', 'egg fried rice please', profile)])
        with patch.object(genie, 'load_history', return_value=[]), patch.object(genie, 'save_history'), \
             patch.object(genie, 'mcp_session', side_effect=AssertionError('model path must not run')):
            output = asyncio.run(run())
        self.assertIn('saved allergy', output)
        self.assertIn('event: done', output)
        self.assertNotIn('chicken fried rice', output)


if __name__ == '__main__':
    unittest.main()
