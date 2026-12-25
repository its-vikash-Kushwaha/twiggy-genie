import unittest

from backend.security import RateLimiter

class RateLimiterTest(unittest.TestCase):
    def test_limits_per_key_and_expires_window(self):
        now=[100.0]
        limiter=RateLimiter(clock=lambda:now[0])
        self.assertTrue(limiter.allow(('user-a','login'),2))
        self.assertTrue(limiter.allow(('user-a','login'),2))
        self.assertFalse(limiter.allow(('user-a','login'),2))
        self.assertTrue(limiter.allow(('user-b','login'),2))
        now[0]+=60
        self.assertTrue(limiter.allow(('user-a','login'),2))

    def test_key_capacity_is_bounded_and_old_entries_expire(self):
        now=[100.0]
        limiter=RateLimiter(clock=lambda:now[0],max_keys=1)
        self.assertTrue(limiter.allow('a',1))
        self.assertFalse(limiter.allow('b',1))
        now[0]+=61
        self.assertTrue(limiter.allow('b',1))

if __name__ == '__main__': unittest.main()
