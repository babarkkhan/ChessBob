"""Local picker metadata. Chromium owns the Chess.com sessions and credentials."""

from dataclasses import asdict, dataclass, replace
from hashlib import scrypt
from hmac import compare_digest
import json
import os
from pathlib import Path
import re
from secrets import token_hex
import tempfile
import time


MAX_PROFILES = 4
PIN_LENGTH = 4
LEGACY_PIN_LENGTH = 6
PIN_ATTEMPTS = 5
PIN_LOCK_SECONDS = 60
PRIMARY = "primary"


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    enabled: bool = True


def pin_hash(pin, salt):
    return scrypt(pin.encode("ascii"), salt=bytes.fromhex(salt), n=16384, r=8, p=1, dklen=32).hex()


class Household:
    def __init__(self, directory, now=time.time):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.directory / "household.json"
        self.now = now
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            data = {"version": 2, "profiles": [asdict(Profile(PRIMARY, "Player 1")),
                                              asdict(Profile(token_hex(16), "Player 2"))],
                    "pin": None, "player_pins": {}}
            self._save(data)
            return
        self._validate(data)
        self.data = data
        if data["version"] == 1:
            legacy = data["pin"]
            self._save({**data, "version": 2, "player_pins": {},
                        "pin": {**legacy, "length": LEGACY_PIN_LENGTH} if legacy else None})

    @staticmethod
    def _valid_pin(record, lengths):
        return (re.fullmatch(r"[a-f0-9]{32}", record["salt"])
                and re.fullmatch(r"[a-f0-9]{64}", record["digest"])
                and type(record["failures"]) is int and 0 <= record["failures"] < PIN_ATTEMPTS
                and type(record["blocked_until"]) in (int, float) and record["blocked_until"] >= 0
                and record["length"] in lengths)

    @staticmethod
    def _validate(data):
        try:
            profiles = [Profile(**item) for item in data["profiles"]]
            ids = {profile.id for profile in profiles}
            version = data["version"]
            valid = (version in (1, 2) and 1 <= len(profiles) <= MAX_PROFILES
                     and len(ids) == len(profiles) and PRIMARY in ids
                     and all(item.id == PRIMARY or re.fullmatch(r"[a-f0-9]{32}", item.id)
                             for item in profiles)
                     and all(type(item.enabled) is bool and isinstance(item.name, str)
                             and 1 <= len(item.name) <= 24 and item.name.isprintable()
                             for item in profiles)
                     and any(item.enabled for item in profiles))
            pin = data["pin"]
            if pin is not None:
                if version == 1:
                    pin = {**pin, "length": LEGACY_PIN_LENGTH}
                valid = valid and Household._valid_pin(pin, (PIN_LENGTH, LEGACY_PIN_LENGTH))
            if version == 2:
                players = data["player_pins"]
                valid = (valid and isinstance(players, dict) and ids.issuperset(players)
                         and all(Household._valid_pin(record, (PIN_LENGTH,)) for record in players.values()))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Invalid ChessBob household settings") from exc
        if not valid:
            raise ValueError("Invalid ChessBob household settings")

    def _save(self, data):
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.directory,
                                         prefix=".household-", delete=False) as output:
            temporary = Path(output.name)
            try:
                json.dump(data, output, indent=2)
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
                output.close()
                os.replace(temporary, self.path)
            finally:
                temporary.unlink(missing_ok=True)
        self.data = data

    @property
    def profiles(self):
        return [Profile(**item) for item in self.data["profiles"]]

    def get(self, identity):
        return next((profile for profile in self.profiles if profile.id == identity), None)

    def browser_directory(self, identity):
        if self.get(identity) is None:
            raise ValueError("Unknown profile")
        # The primary profile deliberately retains the original browser directory.
        return self.directory / "profile" if identity == PRIMARY else self.directory / "profiles" / identity

    def _save_profiles(self, profiles):
        self._save({**self.data, "profiles": [asdict(item) for item in profiles]})

    def save_profile(self, name, identity=None, enabled=True):
        name = name.strip()
        if not 1 <= len(name) <= 24 or not name.isprintable():
            raise ValueError("Use a name with 1 to 24 printable characters.")
        profiles = self.profiles
        if any(item.name.casefold() == name.casefold() and item.id != identity for item in profiles):
            raise ValueError("A profile already uses that name.")
        if identity is None:
            if len(profiles) >= MAX_PROFILES:
                raise ValueError("ChessBob supports up to four profiles.")
            result = Profile(token_hex(16), name, enabled)
            profiles.append(result)
        else:
            current = self.get(identity)
            if current is None:
                raise ValueError("Unknown profile")
            result = replace(current, name=name, enabled=enabled)
            profiles = [result if item.id == identity else item for item in profiles]
        if not any(item.enabled for item in profiles):
            raise ValueError("Keep at least one profile enabled.")
        self._save_profiles(profiles)
        return result

    @property
    def has_pin(self):
        return self.data["pin"] is not None

    @property
    def parent_pin_length(self):
        return self.data["pin"]["length"] if self.has_pin else PIN_LENGTH

    @staticmethod
    def _new_pin(pin):
        if not isinstance(pin, str) or not re.fullmatch(rf"[0-9]{{{PIN_LENGTH}}}", pin):
            raise ValueError("Enter a four-digit PIN.")
        salt = token_hex(16)
        return {"salt": salt, "digest": pin_hash(pin, salt), "failures": 0,
                "blocked_until": 0, "length": PIN_LENGTH}

    def _pin(self, identity):
        return self.data["pin"] if identity is None else self.data["player_pins"].get(identity)

    def player_has_pin(self, identity):
        return self._pin(identity) is not None

    def _save_pin(self, identity, record):
        if identity is None:
            self._save({**self.data, "pin": record})
            return
        players = self.data["player_pins"].copy()
        if record is None:
            players.pop(identity, None)
        else:
            players[identity] = record
        self._save({**self.data, "player_pins": players})

    def set_pin(self, pin):
        self._set_new_pin(None, pin)

    def set_player_pin(self, identity, pin):
        if self.get(identity) is None or not self.has_pin:
            raise ValueError("Player PINs require a parent PIN and an existing profile.")
        if pin is None:
            self._save_pin(identity, None)
        else:
            self._set_new_pin(identity, pin)

    def _set_new_pin(self, identity, pin):
        record = self._new_pin(pin)
        existing_pins = [(None, self.data["pin"]), *self.data["player_pins"].items()]
        for owner, existing in existing_pins:
            if (owner != identity and existing and existing["length"] == PIN_LENGTH
                    and compare_digest(existing["digest"], pin_hash(pin, existing["salt"]))):
                raise ValueError("Choose a PIN that differs from the parent PIN and the other players' PINs.")
        self._save_pin(identity, record)

    def pin_retry_seconds(self, identity=None):
        pin = self._pin(identity)
        return max(0, int(pin["blocked_until"] - self.now() + 0.999)) if pin else 0

    def verify_pin(self, candidate, identity=None):
        pin = self._pin(identity)
        if not pin or pin["blocked_until"] > self.now():
            return False
        correct = (bool(re.fullmatch(rf"[0-9]{{{pin['length']}}}", candidate))
                   and compare_digest(pin["digest"], pin_hash(candidate, pin["salt"])))
        failures = 0 if correct else pin["failures"] + 1
        locked = failures >= PIN_ATTEMPTS
        updated = {**pin, "failures": 0 if locked else failures,
                   "blocked_until": self.now() + PIN_LOCK_SECONDS if locked else 0}
        self._save_pin(identity, updated)
        return correct
