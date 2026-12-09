import unittest

from lab4.snakes_game import codec
from lab4.snakes_game.model import Config
from lab4.snakes_game.proto import snakes_pb2 as pb
from lab4.tests.fakes import FakeNet

CFG = Config(30, 30, 5, 1000)


def master_with_client():
    net = FakeNet()
    m = net.session("g", "master")
    m.start_as_master(CFG)
    c = net.session("g", "client")
    c.start_as_client(m.sock.addr, pb.PLAYING, CFG)
    net.run(0.5)
    return net, m, c


class MagnetTests(unittest.TestCase):
    def test_pulls_all_food_and_scores(self):
        net, m, c = master_with_client()
        me = m.world.player(m.my_id)
        score0, len0 = me.score, len(m.world.snake_of(m.my_id).cells)
        m.magnet()
        self.assertTrue(m.magnet_status(net.clock()))
        net.run(4.2)
        self.assertGreater(me.score, score0)
        self.assertGreater(m.magnet_growth + len(m.world.snake_of(m.my_id).cells), len0)

        self.assertEqual(len(m.world.foods), m.world.target_food())
        self.assertEqual(c.world.state_order, m.world.state_order)

    def test_food_moves_closer(self):
        net, m, c = master_with_client()
        w = m.world
        hx, hy = w.snake_of(m.my_id).cells[0]
        w.foods = [((hx + 6) % 30, hy)]
        m.magnet_on = True
        before = w.foods[0]
        m._magnet_pull()
        d = lambda f: min((f[0] - hx) % 30, (hx - f[0]) % 30) + min((f[1] - hy) % 30, (hy - f[1]) % 30)
        self.assertEqual(d(w.foods[0]), d(before) - 1)

    def test_food_never_enters_snakes_or_stacks(self):
        net, m, c = master_with_client()
        m.magnet()
        for _ in range(60):
            net.run(0.1)
            w = m.world
            cells = {x for s in w.snakes for x in s.cells}
            self.assertTrue(cells.isdisjoint(w.foods))
            self.assertEqual(len(set(w.foods)), len(w.foods))
            codec.world_from_proto(codec.world_to_state(w, m.my_id), w.config, "g", ("1.1.1.1", 1))

    def test_toggle_on_off(self):
        net, m, c = master_with_client()
        self.assertFalse(m.magnet_status(net.clock()))
        m.magnet()
        self.assertTrue(m.magnet_status(net.clock()))
        net.run(8.0)
        self.assertTrue(m.magnet_status(net.clock()))
        m.magnet()
        self.assertFalse(m.magnet_status(net.clock()))

    def test_off_does_not_pull(self):
        net, m, c = master_with_client()
        w = m.world
        hx, hy = w.snake_of(m.my_id).cells[0]
        w.foods = [((hx + 6) % 30, hy)]
        before = list(w.foods)
        m.magnet(); m.magnet()
        net.run(0.3)
        self.assertEqual(w.foods, before)

    def test_only_master_has_magnet(self):
        net, m, c = master_with_client()
        self.assertIsNone(c.magnet_status(net.clock()))
        c.magnet()
        self.assertFalse(c.magnet_on)

    def test_no_magnet_when_viewing(self):
        net, m, c = master_with_client()
        m.request_status(False)
        m.magnet()
        self.assertFalse(m.magnet_status(net.clock()))
        self.assertTrue(m.notices)


if __name__ == "__main__":
    unittest.main()
