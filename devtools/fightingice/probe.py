"""Probe: one Python AI (kicks when close, walks forward otherwise) vs the built-in MctsAi23i, through pyftg (gRPC)."""

import asyncio
import sys

from pyftg.aiinterface.ai_interface import AIInterface
from pyftg.aiinterface.command_center import CommandCenter
from pyftg.models.key import Key
from pyftg.grpc.asyncio.gateway import Gateway


class Probe(AIInterface):
    def name(self):
        return "Probe"

    def is_blind(self):
        return False

    def initialize(self, game_data, player_number):
        self.cc, self.key, self.p = CommandCenter(), Key(), player_number

    def get_non_delay_frame_data(self, frame_data):
        pass

    def get_information(self, frame_data, is_control, non_delay_frame_data=None):
        self.fd = frame_data
        self.cc.set_frame_data(frame_data, self.p)

    def get_screen_data(self, screen_data):
        pass

    def get_audio_data(self, audio_data):
        pass

    def input(self):
        return self.key

    def round_end(self, rr):
        print("ROUND", rr.remaining_hps, flush=True)

    def game_end(self):
        pass

    def processing(self):
        if self.fd.empty_flag or self.fd.current_frame_number <= 0:
            return
        if self.cc.get_skill_flag():
            self.key = self.cc.get_skill_key()
            return
        self.key.empty()
        self.cc.skill_cancel()
        me, op = (
            self.fd.character_data[0 if self.p else 1],
            self.fd.character_data[1 if self.p else 0],
        )
        self.cc.command_call("B" if abs(me.x - op.x) < 150 else "6")


async def main(port):
    g = Gateway(port=port)
    g.register_ai("Probe", Probe())
    await g.run_game(["ZEN", "ZEN"], ["Probe", "MctsAi23i"], 1)
    await g.close()


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 31415))
