



from google.protobuf import descriptor as _descriptor
from google.protobuf import descriptor_pool as _descriptor_pool
from google.protobuf import symbol_database as _symbol_database
from google.protobuf.internal import builder as _builder


_sym_db = _symbol_database.Default()




DESCRIPTOR = _descriptor_pool.Default().AddSerializedFile(b'\n\x0csnakes.proto\x12\tsnakes.v2\"\xcf\x01\n\nGamePlayer\x12\x0c\n\x04name\x18\x01 \x02(\t\x12\n\n\x02id\x18\x02 \x02(\x05\x12\x12\n\nip_address\x18\x03 \x01(\t\x12\x0c\n\x04port\x18\x04 \x01(\x05\x12!\n\x04role\x18\x05 \x02(\x0e\x32\x13.snakes.v2.NodeRole\x12*\n\x04type\x18\x06 \x01(\x0e\x32\x15.snakes.v2.PlayerType:\x05HUMAN\x12\r\n\x05score\x18\x07 \x02(\x05\x12\'\n\x06status\x18\x08 \x02(\x0e\x32\x17.snakes.v2.PlayerStatus\"i\n\nGameConfig\x12\x11\n\x05width\x18\x01 \x01(\x05:\x02\x34\x30\x12\x12\n\x06height\x18\x02 \x01(\x05:\x02\x33\x30\x12\x16\n\x0b\x66ood_static\x18\x03 \x01(\x05:\x01\x31\x12\x1c\n\x0estate_delay_ms\x18\x05 \x01(\x05:\x04\x31\x30\x30\x30\"5\n\x0bGamePlayers\x12&\n\x07players\x18\x01 \x03(\x0b\x32\x15.snakes.v2.GamePlayer\"\xe1\x02\n\tGameState\x12\x13\n\x0bstate_order\x18\x01 \x02(\x05\x12*\n\x06snakes\x18\x02 \x03(\x0b\x32\x1a.snakes.v2.GameState.Snake\x12)\n\x05\x66oods\x18\x03 \x03(\x0b\x32\x1a.snakes.v2.GameState.Coord\x12\'\n\x07players\x18\x04 \x02(\x0b\x32\x16.snakes.v2.GamePlayers\x12\x16\n\x0enext_player_id\x18\x05 \x02(\x05\x1a#\n\x05\x43oord\x12\x0c\n\x01x\x18\x01 \x01(\x11:\x01\x30\x12\x0c\n\x01y\x18\x02 \x01(\x11:\x01\x30\x1a\x81\x01\n\x05Snake\x12\x11\n\tplayer_id\x18\x01 \x02(\x05\x12*\n\x06points\x18\x02 \x03(\x0b\x32\x1a.snakes.v2.GameState.Coord\x12,\n\x0ehead_direction\x18\x04 \x02(\x0e\x32\x14.snakes.v2.DirectionJ\x04\x08\x03\x10\x04R\x05state\"\x93\x01\n\x10GameAnnouncement\x12\'\n\x07players\x18\x01 \x02(\x0b\x32\x16.snakes.v2.GamePlayers\x12%\n\x06\x63onfig\x18\x02 \x02(\x0b\x32\x15.snakes.v2.GameConfig\x12\x16\n\x08\x63\x61n_join\x18\x03 \x01(\x08:\x04true\x12\x11\n\tgame_name\x18\x04 \x02(\tJ\x04\x08\x05\x10\x06\"\xe5\n\n\x0bGameMessage\x12\x0f\n\x07msg_seq\x18\x01 \x02(\x03\x12\x11\n\tsender_id\x18\n \x01(\x05\x12\x13\n\x0breceiver_id\x18\x0b \x01(\x05\x12\x18\n\x10protocol_version\x18\r \x02(\r\x12\x11\n\tgame_name\x18\x11 \x01(\t\x12.\n\x04ping\x18\x02 \x01(\x0b\x32\x1e.snakes.v2.GameMessage.PingMsgH\x00\x12\x30\n\x05steer\x18\x03 \x01(\x0b\x32\x1f.snakes.v2.GameMessage.SteerMsgH\x00\x12,\n\x03\x61\x63k\x18\x04 \x01(\x0b\x32\x1d.snakes.v2.GameMessage.AckMsgH\x00\x12\x30\n\x05state\x18\x05 \x01(\x0b\x32\x1f.snakes.v2.GameMessage.StateMsgH\x00\x12>\n\x0c\x61nnouncement\x18\x06 \x01(\x0b\x32&.snakes.v2.GameMessage.AnnouncementMsgH\x00\x12.\n\x04join\x18\x07 \x01(\x0b\x32\x1e.snakes.v2.GameMessage.JoinMsgH\x00\x12\x30\n\x05\x65rror\x18\x08 \x01(\x0b\x32\x1f.snakes.v2.GameMessage.ErrorMsgH\x00\x12\x44\n\x10node_role_change\x18\t \x01(\x0b\x32(.snakes.v2.GameMessage.NodeRoleChangeMsgH\x00\x12\x36\n\x08\x64iscover\x18\x0c \x01(\x0b\x32\".snakes.v2.GameMessage.DiscoverMsgH\x00\x12L\n\x14player_status_change\x18\x0f \x01(\x0b\x32,.snakes.v2.GameMessage.PlayerStatusChangeMsgH\x00\x12\x30\n\x05leave\x18\x10 \x01(\x0b\x32\x1f.snakes.v2.GameMessage.LeaveMsgH\x00\x1a\t\n\x07PingMsg\x1a\x33\n\x08SteerMsg\x12\'\n\tdirection\x18\x01 \x02(\x0e\x32\x14.snakes.v2.Direction\x1a\x08\n\x06\x41\x63kMsg\x1a/\n\x08StateMsg\x12#\n\x05state\x18\x01 \x02(\x0b\x32\x14.snakes.v2.GameState\x1a=\n\x0f\x41nnouncementMsg\x12*\n\x05games\x18\x01 \x03(\x0b\x32\x1b.snakes.v2.GameAnnouncement\x1a\r\n\x0b\x44iscoverMsg\x1a\x9d\x01\n\x07JoinMsg\x12\x31\n\x0bplayer_type\x18\x01 \x01(\x0e\x32\x15.snakes.v2.PlayerType:\x05HUMAN\x12\x13\n\x0bplayer_name\x18\x03 \x02(\t\x12\x11\n\tgame_name\x18\x04 \x02(\t\x12\x31\n\x10requested_status\x18\x06 \x02(\x0e\x32\x17.snakes.v2.PlayerStatusJ\x04\x08\x05\x10\x06\x1a\x36\n\x08\x45rrorMsg\x12\x15\n\rerror_message\x18\x01 \x02(\t\x12\x13\n\x0brequest_seq\x18\x02 \x02(\x03\x1a~\n\x11NodeRoleChangeMsg\x12(\n\x0bsender_role\x18\x01 \x01(\x0e\x32\x13.snakes.v2.NodeRole\x12*\n\rreceiver_role\x18\x02 \x01(\x0e\x32\x13.snakes.v2.NodeRole\x12\x13\n\x0bstate_order\x18\x03 \x02(\x05\x1aS\n\x15PlayerStatusChangeMsg\x12\'\n\x06status\x18\x01 \x02(\x0e\x32\x17.snakes.v2.PlayerStatusJ\x04\x08\x02\x10\x03R\x0bstate_order\x1a\n\n\x08LeaveMsgB\x06\n\x04TypeJ\x04\x08\x0e\x10\x0f*4\n\x08NodeRole\x12\n\n\x06NORMAL\x10\x00\x12\n\n\x06MASTER\x10\x01\x12\n\n\x06\x44\x45PUTY\x10\x02\"\x04\x08\x03\x10\x03*(\n\x0cPlayerStatus\x12\x0b\n\x07PLAYING\x10\x00\x12\x0b\n\x07VIEWING\x10\x01*\"\n\nPlayerType\x12\t\n\x05HUMAN\x10\x00\x12\t\n\x05ROBOT\x10\x01*2\n\tDirection\x12\x06\n\x02UP\x10\x01\x12\x08\n\x04\x44OWN\x10\x02\x12\x08\n\x04LEFT\x10\x03\x12\t\n\x05RIGHT\x10\x04\x42)\n\x1ame.ippolitov.fit.snakes.v2B\x0bSnakesProto')

_globals = globals()
_builder.BuildMessageAndEnumDescriptors(DESCRIPTOR, _globals)
_builder.BuildTopDescriptorsAndMessages(DESCRIPTOR, 'snakes_pb2', _globals)
if _descriptor._USE_C_DESCRIPTORS == False:
  _globals['DESCRIPTOR']._options = None
  _globals['DESCRIPTOR']._serialized_options = b'\n\032me.ippolitov.fit.snakes.v2B\013SnakesProto'
  _globals['_NODEROLE']._serialized_start=2289
  _globals['_NODEROLE']._serialized_end=2341
  _globals['_PLAYERSTATUS']._serialized_start=2343
  _globals['_PLAYERSTATUS']._serialized_end=2383
  _globals['_PLAYERTYPE']._serialized_start=2385
  _globals['_PLAYERTYPE']._serialized_end=2419
  _globals['_DIRECTION']._serialized_start=2421
  _globals['_DIRECTION']._serialized_end=2471
  _globals['_GAMEPLAYER']._serialized_start=28
  _globals['_GAMEPLAYER']._serialized_end=235
  _globals['_GAMECONFIG']._serialized_start=237
  _globals['_GAMECONFIG']._serialized_end=342
  _globals['_GAMEPLAYERS']._serialized_start=344
  _globals['_GAMEPLAYERS']._serialized_end=397
  _globals['_GAMESTATE']._serialized_start=400
  _globals['_GAMESTATE']._serialized_end=753
  _globals['_GAMESTATE_COORD']._serialized_start=586
  _globals['_GAMESTATE_COORD']._serialized_end=621
  _globals['_GAMESTATE_SNAKE']._serialized_start=624
  _globals['_GAMESTATE_SNAKE']._serialized_end=753
  _globals['_GAMEANNOUNCEMENT']._serialized_start=756
  _globals['_GAMEANNOUNCEMENT']._serialized_end=903
  _globals['_GAMEMESSAGE']._serialized_start=906
  _globals['_GAMEMESSAGE']._serialized_end=2287
  _globals['_GAMEMESSAGE_PINGMSG']._serialized_start=1633
  _globals['_GAMEMESSAGE_PINGMSG']._serialized_end=1642
  _globals['_GAMEMESSAGE_STEERMSG']._serialized_start=1644
  _globals['_GAMEMESSAGE_STEERMSG']._serialized_end=1695
  _globals['_GAMEMESSAGE_ACKMSG']._serialized_start=1697
  _globals['_GAMEMESSAGE_ACKMSG']._serialized_end=1705
  _globals['_GAMEMESSAGE_STATEMSG']._serialized_start=1707
  _globals['_GAMEMESSAGE_STATEMSG']._serialized_end=1754
  _globals['_GAMEMESSAGE_ANNOUNCEMENTMSG']._serialized_start=1756
  _globals['_GAMEMESSAGE_ANNOUNCEMENTMSG']._serialized_end=1817
  _globals['_GAMEMESSAGE_DISCOVERMSG']._serialized_start=1819
  _globals['_GAMEMESSAGE_DISCOVERMSG']._serialized_end=1832
  _globals['_GAMEMESSAGE_JOINMSG']._serialized_start=1835
  _globals['_GAMEMESSAGE_JOINMSG']._serialized_end=1992
  _globals['_GAMEMESSAGE_ERRORMSG']._serialized_start=1994
  _globals['_GAMEMESSAGE_ERRORMSG']._serialized_end=2048
  _globals['_GAMEMESSAGE_NODEROLECHANGEMSG']._serialized_start=2050
  _globals['_GAMEMESSAGE_NODEROLECHANGEMSG']._serialized_end=2176
  _globals['_GAMEMESSAGE_PLAYERSTATUSCHANGEMSG']._serialized_start=2178
  _globals['_GAMEMESSAGE_PLAYERSTATUSCHANGEMSG']._serialized_end=2261
  _globals['_GAMEMESSAGE_LEAVEMSG']._serialized_start=2263
  _globals['_GAMEMESSAGE_LEAVEMSG']._serialized_end=2273
