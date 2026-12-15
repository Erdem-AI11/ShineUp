"""The music of a running show, as the phone remote sees and controls it.

Two players can be there: "list", the presentation's playlist, and "slide", the music of the slide
on screen. The single-screen show and Live Control keep them in different places, so each gives its
own way to reach them; what the phone gets and may ask for is the same.
"""
import time

TRACKS_LIMIT = 200
NAME_LIMIT = 90
DRIFT_MS = 1500        # the phone counts the time on by itself; a bigger difference is a jump


def _number(value, low, high):
    """A number from the phone within its limits; None when it is not one."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return None
    return int(max(low, min(high, value)))


class PhoneMusic:
    """tracks(): the playlist. panel(make): its PlaylistPlayer, made (but not shown: on one screen
    it would cover the slide) when `make`. slide(): (SlideMusic, name) of the slide's music or None.
    set_slide_volume(percent): for a show whose slide music has a volume slider of its own."""

    def __init__(self, tracks, panel, slide, set_slide_volume=None):
        self.tracks, self.panel, self.slide, self.set_slide_volume = tracks, panel, slide, set_slide_volume
        self.sent = self.sent_names = None
        self.clocks = {}               # player -> (position, when, playing) as last sent

    # ----- what the phone shows --------------------------------------------------------------------
    @staticmethod
    def _player(audio):
        player = audio.player if audio is not None else None
        if player is None or player.source().isEmpty():
            return {"playing": False, "pos": 0, "len": 0}
        return {"playing": bool(player.isPlaying()), "pos": max(0, int(player.position())),
                "len": max(0, int(player.duration()))}

    @staticmethod
    def _volume(audio):
        output = getattr(audio, "output", None)
        return round(output.volume() * 100) if output is not None else 70

    def state(self):
        from app.widgets.music_player import track_name
        names = [track_name(track)[:NAME_LIMIT] for track in self.tracks()[:TRACKS_LIMIT]]
        playlist = slide = None
        if names:
            panel = self.panel(False)
            playlist = {"index": -1, "repeat": 0, "volume": 70, "playing": False, "pos": 0, "len": 0}
            if panel is not None:
                playlist = {"index": panel.index, "repeat": panel.repeat_count,
                            "volume": panel.transport.volume_value, **self._player(panel.audio)}
        own = self.slide()
        if own is not None:
            audio, name = own
            slide = {"name": str(name)[:NAME_LIMIT], "volume": self._volume(audio), **self._player(audio)}
        return names, {"list": playlist, "slide": slide}

    def changes(self, everything=False):
        """The message for the phone when something changed since the last one, else None."""
        names, state = self.state()
        now = time.monotonic()
        jumped = False
        steady = {}
        for key, player in state.items():
            if player is None:
                steady[key] = None
                continue
            steady[key] = {k: v for k, v in player.items() if k != "pos"}
            position, when, playing = self.clocks.get(key, (0, now, False))
            expected = position + ((now - when) * 1000 if playing else 0)
            jumped = jumped or abs(player["pos"] - expected) > DRIFT_MS
        if not everything and steady == self.sent and names == self.sent_names and not jumped:
            return None
        message = dict(state)
        if everything or names != self.sent_names:
            message["tracks"] = names
        self.sent, self.sent_names = steady, names
        self.clocks = {key: (p["pos"], now, p["playing"]) for key, p in state.items() if p is not None}
        return message

    # ----- what the phone asks for -------------------------------------------------------------------
    def command(self, target, action, value=None):
        if target == "list" and self.tracks():
            self._list(action, value)
        elif target == "slide":
            own = self.slide()
            if own is not None:
                self._slide(own[0], action, value)

    def _list(self, action, value):
        panel = self.panel(True)
        if panel is None:
            return
        if action == "toggle":
            panel.toggle()
        elif action == "next" and panel.index + 1 < len(panel.tracks):
            panel.step(1)
        elif action == "previous" and panel.index >= 0:
            # As players do: well into a track it starts again, at its beginning the one before comes.
            player = panel.audio.player
            if panel.index == 0 or (player is not None and player.position() > 4000):
                self._seek(panel.audio, 0)
            else:
                panel.step(-1)
        elif action == "play":
            index = _number(value, 0, len(panel.tracks) - 1)
            if index is not None:
                panel.start(index)
        elif action == "repeat":
            panel.cycle_repeat()
        elif action == "seek":
            self._seek(panel.audio, value)
        elif action == "volume":
            volume = _number(value, 0, 100)
            if volume is not None:
                panel.transport.volume.setValue(volume)

    def _slide(self, audio, action, value):
        if action == "toggle":
            audio.toggle()
        elif action == "seek":
            self._seek(audio, value)
        elif action == "volume":
            volume = _number(value, 0, 100)
            if volume is None:
                return
            if self.set_slide_volume is not None:
                self.set_slide_volume(volume)
            elif getattr(audio, "output", None) is not None:
                audio.output.setVolume(volume / 100)

    @staticmethod
    def _seek(audio, value):
        player = audio.player
        if player is None or player.source().isEmpty():
            return
        position = _number(value, 0, max(0, player.duration()))
        if position is not None:
            player.setPosition(position)
