import unittest

from dns_cache import DnsCache
from dns_message import EMPTY_ANSWER, Answer, encode_name, parse_response
from testutil import a, cname, make_response


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class ParseTests(unittest.TestCase):
    def test_chain_and_min_ttl(self):
        data = make_response("www.a.com", [
            cname("www.a.com", "cdn.b.net", 300),
            cname("cdn.b.net", "edge.b.net", 60),
            a("edge.b.net", "1.1.1.1", 120),
            a("edge.b.net", "2.2.2.2", 30),
            a("evil.com", "6.6.6.6", 999),
        ])
        ans = parse_response(data, "www.a.com")
        self.assertEqual(ans.addresses, ("1.1.1.1", "2.2.2.2"))
        self.assertEqual(ans.cnames, (("www.a.com", "cdn.b.net", 300), ("cdn.b.net", "edge.b.net", 60)))
        self.assertEqual((ans.a_name, ans.a_ttl), ("edge.b.net", 30))

    def test_loop_and_errors(self):
        loop = make_response("a.com", [cname("a.com", "b.com", 10), cname("b.com", "a.com", 10)])
        self.assertEqual(parse_response(loop, "a.com"), EMPTY_ANSWER)
        self.assertEqual(parse_response(make_response("a.com", [], rcode=3), "a.com"), EMPTY_ANSWER)
        self.assertIsNone(parse_response(make_response("a.com", []), "other.com"))

    def _truncated(self, cut, tc):
        data = bytearray(make_response("www.test", [
            cname("www.test", "edge.test", 100),
            a("edge.test", "1.1.1.1", 50),
            a("edge.test", "2.2.2.2", 40),
            a("edge.test", "3.3.3.3", 30),
        ]))
        if tc:
            data[2] |= 0x02  
        return parse_response(bytes(data[:-cut]), "www.test")

    def test_truncated_response_keeps_records_parsed_before_cut(self):
        for cut in (3, 8, 14):  
            ans = self._truncated(cut, tc=True)
            self.assertEqual(ans.addresses, ("1.1.1.1", "2.2.2.2"), cut)
            self.assertEqual(ans.cnames, (("www.test", "edge.test", 100),))
            self.assertEqual(ans.a_ttl, 40)

    def test_malformed_response_without_tc_is_error(self):
        self.assertEqual(self._truncated(3, tc=False), EMPTY_ANSWER)

    def test_truncated_response_without_addresses_is_error(self):
        data = bytearray(make_response("www.test", [cname("www.test", "edge.test", 100), a("edge.test", "1.1.1.1", 50)]))
        data[2] |= 0x02
        self.assertEqual(parse_response(bytes(data[:-3]), "www.test"), EMPTY_ANSWER)


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.cache = DnsCache(8, 3600, self.clock)

    def test_direct_ttl(self):
        self.cache.put(Answer(("1.1.1.1",), (), "a.com", 10))
        self.assertEqual(self.cache.get("a.com"), ["1.1.1.1"])
        self.clock.t += 10
        self.assertIsNone(self.cache.get("a.com"))

    def test_chain_uses_min_ttl(self):
        ans = Answer(("1.1.1.1",), (("w.a.com", "e.b.net", 10),), "e.b.net", 1000)
        self.cache.put(ans)
        self.assertEqual(self.cache.get("w.a.com"), ["1.1.1.1"])
        self.clock.t += 11
        self.assertIsNone(self.cache.get("w.a.com"))
        self.assertEqual(self.cache.get("e.b.net"), ["1.1.1.1"])  

    def test_shared_target(self):
        self.cache.put(Answer(("1.1.1.1",), (("x.com", "t.net", 100),), "t.net", 100))
        self.cache.put(Answer(("1.1.1.1",), (("y.com", "t.net", 100),), "t.net", 100))
        self.assertEqual(self.cache.get("x.com"), ["1.1.1.1"])
        self.assertEqual(self.cache.get("y.com"), ["1.1.1.1"])

    def test_zero_ttl_and_clamp(self):
        self.cache.put(Answer(("1.1.1.1",), (), "z.com", 0))
        self.assertIsNone(self.cache.get("z.com"))
        self.cache.put(Answer(("1.1.1.1",), (), "l.com", 10 ** 9))
        self.clock.t += 3601
        self.assertIsNone(self.cache.get("l.com"))

    def test_size_bound_lru(self):
        cache = DnsCache(3, 3600, self.clock)
        for n in ("a", "b", "c"):
            cache.put(Answer(("1.1.1.1",), (), n + ".com", 100))
        cache.get("a.com")  
        cache.put(Answer(("1.1.1.1",), (), "d.com", 100))
        self.assertEqual(len(cache), 3)
        self.assertIsNone(cache.get("b.com"))
        self.assertIsNotNone(cache.get("a.com"))

    def test_returns_copy_and_disabled(self):
        self.cache.put(Answer(("1.1.1.1",), (), "a.com", 100))
        self.cache.get("a.com").pop()
        self.assertEqual(self.cache.get("a.com"), ["1.1.1.1"])
        off = DnsCache(0, 3600, self.clock)
        off.put(Answer(("1.1.1.1",), (), "a.com", 100))
        self.assertIsNone(off.get("a.com"))

    def test_a_replaced_by_cname_drops_stale_address(self):
        self.cache.put(Answer(("9.9.9.9",), (), "x.com", 1000))  
        self.cache.put(Answer(("1.1.1.1",), (("x.com", "t.net", 10),), "t.net", 1000))
        self.assertEqual(self.cache.get("x.com"), ["1.1.1.1"])
        self.clock.t += 11  
        self.assertIsNone(self.cache.get("x.com"))

    def test_cname_replaced_by_a_drops_stale_chain(self):
        self.cache.put(Answer(("1.1.1.1",), (("x.com", "t.net", 1000),), "t.net", 1000))
        self.cache.put(Answer(("2.2.2.2",), (), "x.com", 1000))  
        self.assertEqual(self.cache.get("x.com"), ["2.2.2.2"])  

    def test_uncacheable_new_type_still_drops_old_one(self):
        self.cache.put(Answer(("9.9.9.9",), (), "x.com", 1000))
        self.cache.put(Answer(("1.1.1.1",), (("x.com", "t.net", 0),), "t.net", 1000))  
        self.assertIsNone(self.cache.get("x.com"))


if __name__ == "__main__":
    unittest.main()
