import unittest

from backend.genie import model_preferences

class GeniePrivacyTest(unittest.TestCase):
    def test_saved_address_and_coordinates_are_excluded_from_preferences(self):
        profile={'diet':'veg','allergens':['egg'],'city':'Bengaluru','budget':500,
                 'address':'private address','latitude':12.9,'longitude':77.6}
        self.assertEqual(model_preferences(profile),{'diet':'veg','allergens':['egg'],'city':'Bengaluru','default_budget':500})

if __name__ == '__main__': unittest.main()
