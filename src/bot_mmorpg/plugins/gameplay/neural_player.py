"""One neural player per episode. All action choices come from the network."""

from __future__ import annotations

from .neural_ranker import NeuralRanker


def _observation(game):
    if game == "crafter":
        from . import crafter_observation as obs
    elif game == "minigrid":
        from . import doorkey_observation as obs
    else:
        raise ValueError("unknown neural player game")
    return obs


def specs(game):
    """Fixed order of candidate actions and input features for this game."""
    obs = _observation(game)
    return obs.ACTIONS, obs.FEATURES


class Player:
    def __init__(self, game, checkpoint):
        obs = _observation(game)
        keys = {"schema", "game", "network"}
        if game == "crafter":
            keys.add("terrain")
        if (
            not isinstance(checkpoint, dict)
            or set(checkpoint) != keys
            or checkpoint["schema"] != "neural-player.v1"
            or checkpoint["game"] != game
            or not isinstance(checkpoint["network"], dict)
        ):
            raise ValueError("invalid neural player checkpoint")
        self.model = NeuralRanker(
            checkpoint["network"], actions=obs.ACTIONS, features=obs.FEATURES
        )
        self.obs = obs
        self.encoder = obs.Encoder(checkpoint["terrain"]) if game == "crafter" else None

    def act(self, image, info=None):
        """Return a Crafter game code or a DoorKey index into CONTROLS."""
        if self.encoder is None:
            return self.model.predict(self.obs.candidates(image))
        if info is None:
            info = {}
        if not isinstance(info, dict) or not isinstance(
            info.get("inventory", {}), dict
        ):
            raise ValueError("expected a Crafter inventory")
        wood = info.get("inventory", {}).get("wood", 0)
        rows = self.encoder.encode(image, {"wood": wood})
        index = self.model.predict(rows)
        self.encoder.advance(index)
        return self.obs.CODES[index]
