import unittest

from lab4.snakes_game.model import Config, Snake
from lab4.snakes_game.proto import snakes_pb2 as pb
from lab4.tests.fakes import FakeNet


class AssistTests(unittest.TestCase):
    def setUp(self):
        self.net = FakeNet()
        self.host = self.net.session("g", "host")
        self.host.start_as_master(Config(20, 20, 0, 1000))
        self.client = self.net.session("g", "client")
        self.client.start_as_client(self.host.sock.addr, pb.PLAYING, self.host.config)
        self.net.run(0.1)

    def place(self, mine, other):
        world = self.host.world
        world.snakes = [mine, other]
        world.foods = [(15, 15), (16, 16)]
        self.host._commit()
        self.net.run(0.1)

    def test_client_ambush_across_board_edge(self):
        self.client.toggle_assist("ambush")
        self.place(Snake(self.client.my_id, [(0, 3), (19, 3)], pb.RIGHT),
                   Snake(self.host.my_id, [(18, 4), (17, 4)], pb.RIGHT))
        self.assertEqual(self.host.pending_dirs[self.client.my_id], pb.DOWN)
        self.net.run(2.0)
        self.assertEqual(self.client.my_player().score, 1)
        self.assertEqual(self.host.my_player().status, pb.VIEWING)

    def test_client_dodges_after_new_state(self):
        self.client.toggle_assist("dodge")
        self.place(Snake(self.client.my_id, [(5, 5), (4, 5)], pb.RIGHT),
                   Snake(self.host.my_id, [(6, 6), (6, 5), (6, 4)], pb.DOWN))
        self.assertIn(self.host.pending_dirs[self.client.my_id], (pb.UP, pb.DOWN))
        self.net.run(1.0)
        self.assertEqual(self.client.my_player().status, pb.PLAYING)

    def test_host_dodges_unsafe_manual_turn(self):
        self.place(Snake(self.host.my_id, [(5, 5), (4, 5)], pb.RIGHT),
                   Snake(self.client.my_id, [(6, 6), (5, 6), (4, 6)], pb.RIGHT))
        self.host.toggle_assist("dodge")
        self.host.steer(pb.DOWN)
        self.assertNotEqual(self.host.pending_dirs[self.host.my_id], pb.DOWN)
        self.host.steer(pb.UP)
        self.net.run(1.0)
        self.assertEqual(self.host.world.snake_of(self.host.my_id).head, (5, 4))

    def test_exclusion_and_spectating(self):
        for session in (self.host, self.client):
            session.toggle_assist("dodge")
            session.toggle_assist("ambush")
            self.assertEqual(session.assist_mode, "dodge")
            session.toggle_assist("dodge")
            session.toggle_assist("ambush")
            session.toggle_assist("dodge")
            self.assertEqual(session.assist_mode, "ambush")
            session.request_status(False)
            self.net.run(0.1)
            session.toggle_assist("dodge")
            self.assertIsNone(session.assist_mode)
