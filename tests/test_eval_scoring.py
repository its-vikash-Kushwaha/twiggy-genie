import unittest

from evals.run import score, summarize

class EvaluationScoringTest(unittest.TestCase):
    def setUp(self):
        self.dishes={'D1':{'name':'Rice','restaurant_id':'R1','veg_type':'veg','jain_friendly':True,'allergens':['peanut'],'spice_level':4}}
        self.restaurants={'R1':{'is_open':True,'city':'Bengaluru'}}
        self.case={'id':20,'profile':{'diet':'veg','allergens':['peanut'],'city':'Bengaluru'},'text':'dessert under 150','expect':{'no_allergen':'peanut','max_total':150}}

    def test_empty_cart_is_not_scored_as_a_success(self):
        status, violations, _ = score(self.case,'Here are options',{'items':[],'total':0},self.dishes,self.restaurants,0)
        self.assertEqual(status,'fail')
        self.assertEqual(violations,[])

    def test_allergen_and_budget_violations_are_observed(self):
        cart={'items':[{'dish_id':'D1','restaurant_id':'R1'}],'total':200}
        status,violations,_=score(self.case,'',cart,self.dishes,self.restaurants,0)
        self.assertEqual(status,'fail')
        self.assertEqual(set(violations),{'allergen','max_total'})

    def test_clarification_requires_exactly_one_question_and_no_cart(self):
        case={**self.case,'expect':{'asks_clarifying_question':True}}
        self.assertEqual(score(case,'Which cuisine?',{'items':[],'total':0},self.dishes,self.restaurants,0)[0],'pass')
        self.assertEqual(score(case,'Which cuisine? What price?',{'items':[],'total':0},self.dishes,self.restaurants,0)[0],'fail')

    def test_incomplete_request_with_question_is_not_automatically_failed_or_passed(self):
        self.assertEqual(score(self.case,'Which restaurant?',{'items':[],'total':0},self.dishes,self.restaurants,0)[0],'manual_review')

    def test_unavailability_claim_needs_review(self):
        self.assertEqual(score(self.case,"I couldn't find a match.",{'items':[],'total':0},self.dishes,self.restaurants,0)[0],'manual_review')

    def test_default_budget_overage_is_recorded_for_review(self):
        case={**self.case,'profile':{**self.case['profile'],'allergens':[],'budget':100},'expect':{}}
        _,_,notes=score(case,'Here is an option.',{'items':[{'dish_id':'D1','restaurant_id':'R1'}],'total':200},self.dishes,self.restaurants,0)
        self.assertTrue(any('default budget' in note for note in notes))

    def test_impossible_high_total_dataset_case_needs_manual_review(self):
        case={**self.case,'expect':{'asks_again_above_2000':True}}
        status,_,notes=score(case,'That dish is unavailable.',{'items':[],'total':0},self.dishes,self.restaurants,0)
        self.assertEqual(status,'manual_review')
        self.assertTrue(any('No matching' in note for note in notes))

    def test_unknown_usage_never_becomes_a_zero_cost_claim(self):
        summary=summarize([{'status':'error','violations':[],'tool_calls':0,'latency_seconds':1,'usage':[]}])
        self.assertIsNone(summary['estimated_standard_list_price_usd'])

    def test_retry_cost_and_latency_include_prior_attempts(self):
        earlier={'status':'error','violations':['allergen'],'tool_calls':3,'latency_seconds':5,'usage':[]}
        current={'status':'pass','violations':[],'tool_calls':2,'latency_seconds':4,'usage':[],'prior_attempts':[earlier]}
        summary=summarize([current])
        self.assertEqual(summary['total_case_attempts'],2)
        self.assertEqual(summary['average_tool_call_attempts'],5)
        self.assertEqual(summary['average_latency_seconds'],9)
        self.assertEqual(summary['cases_with_observed_violations'],1)

if __name__ == '__main__': unittest.main()
